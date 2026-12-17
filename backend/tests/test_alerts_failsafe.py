import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import Alert, AlertDelivery, AlertStation, AuditLog, Station, Telemetry
from app.services.alert_workflow import (
    AlertHookEvent,
    register_alert_dispatch_hook,
    run_failsafe_check,
    unregister_alert_dispatch_hook,
)

TOKEN_DAS1_T01 = "siagadas-dev-device-das1-t01"
TOKEN_DAS1_T02 = "siagadas-dev-device-das1-t02"


async def _login(client: AsyncClient, username: str) -> str:
    """Helper login untuk mendapatkan Bearer JWT token pengguna uji."""
    res = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": "SiagaDAS2026!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_failsafe_90s_worker_transitions_expired_pending_and_audits() -> None:
    """Memastikan alert PENDING lewat 90 detik otomatis berubah menjadi FAILSAFE / FAILSAFE_SENT."""
    now_utc = datetime(2027, 6, 1, 10, 0, 0, tzinfo=timezone.utc)
    expired_alert_id: int | None = None
    fresh_alert_id: int | None = None
    emitted: list[AlertHookEvent] = []

    async def _hook(event: AlertHookEvent) -> None:
        emitted.append(event)

    register_alert_dispatch_hook(_hook)
    try:
        async with AsyncSessionLocal() as session:
            expired = Alert(
                das_id="DAS1",
                nagari_id="NGR-01",
                alert_level="AWAS",
                source_type="MULTI_SENSOR",
                confirmation_status="PENDING",
                validation_summary={"trigger_station": "DAS1-T01"},
                confirmation_deadline_at=now_utc - timedelta(seconds=1),
                cap_identifier="urn:siagadas:test:failsafe-exp-001",
                triggered_at=now_utc - timedelta(seconds=91),
            )
            fresh = Alert(
                das_id="DAS2",
                nagari_id="NGR-07",
                alert_level="SIAGA",
                source_type="MULTI_SENSOR",
                confirmation_status="PENDING",
                validation_summary={"trigger_station": "DAS2-T01"},
                confirmation_deadline_at=now_utc + timedelta(seconds=45),
                cap_identifier="urn:siagadas:test:failsafe-fresh-002",
                triggered_at=now_utc - timedelta(seconds=45),
            )
            session.add_all([expired, fresh])
            await session.flush()
            expired_alert_id = expired.alert_id
            fresh_alert_id = fresh.alert_id
            await session.commit()

            summary = await run_failsafe_check(session, now=now_utc)
            assert expired_alert_id in summary.triggered_alert_ids
            assert fresh_alert_id not in summary.triggered_alert_ids

        async with AsyncSessionLocal() as session:
            exp_db = (
                await session.execute(select(Alert).where(Alert.alert_id == expired_alert_id))
            ).scalar_one()
            fresh_db = (
                await session.execute(select(Alert).where(Alert.alert_id == fresh_alert_id))
            ).scalar_one()
            assert exp_db.source_type == "FAILSAFE"
            assert exp_db.confirmation_status == "FAILSAFE_SENT"
            assert exp_db.confirmed_at == now_utc
            assert exp_db.cap_xml_payload is not None
            root = ET.fromstring(exp_db.cap_xml_payload)
            assert root.tag.endswith("alert")

            assert fresh_db.confirmation_status == "PENDING"

            audit = (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.entity_name == "t_alert",
                        AuditLog.entity_id == str(expired_alert_id),
                        AuditLog.action_type == "ALERT_FAILSAFE_SENT",
                    )
                )
            ).scalar_one()
            assert audit.actor_label == "SYSTEM:FAILSAFE_WORKER"

        assert any(
            ev.alert_id == expired_alert_id
            and ev.event_type == "ALERT_DISPATCHED"
            and ev.confirmation_status == "FAILSAFE_SENT"
            for ev in emitted
        )
    finally:
        unregister_alert_dispatch_hook(_hook)
        async with AsyncSessionLocal() as session:
            ids = [i for i in (expired_alert_id, fresh_alert_id) if i is not None]
            if ids:
                await session.execute(
                    delete(AlertDelivery).where(AlertDelivery.alert_id.in_(ids))
                )
                await session.execute(
                    delete(AuditLog).where(
                        AuditLog.entity_name == "t_alert",
                        AuditLog.entity_id.in_([str(i) for i in ids]),
                    )
                )
                await session.execute(delete(Alert).where(Alert.alert_id.in_(ids)))
            await session.commit()


@pytest.mark.asyncio
async def test_confirm_reject_and_get_alerts_with_evidence_and_audit() -> None:
    """Memastikan A1 dapat confirm/reject PENDING, CAP XML & audit log dibuat, dan GET mengembalikan bukti."""
    wib = timezone(timedelta(hours=7))
    t1 = datetime(2027, 6, 2, 8, 0, 0, tzinfo=wib)
    t2 = t1 + timedelta(seconds=10)
    created_alert_ids: list[int] = []
    emitted: list[AlertHookEvent] = []

    async def _hook(event: AlertHookEvent) -> None:
        emitted.append(event)

    register_alert_dispatch_hook(_hook)
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            pusdalops_token = await _login(client, "pusdalops")
            nagari_token = await _login(client, "nagari_indarung")
            admin_token = await _login(client, "admin_siagadas")

            # Buat alert PENDING via 2 sensor (BE-08)
            r1 = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {TOKEN_DAS1_T01}"},
                json={
                    "station_code": "DAS1-T01",
                    "recorded_at": t1.isoformat(),
                    "rainfall_mm": 60.0,
                    "water_level_cm": 265.0,
                    "battery_pct": 87,
                },
            )
            assert r1.status_code == 201
            r2 = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {TOKEN_DAS1_T02}"},
                json={
                    "station_code": "DAS1-T02",
                    "recorded_at": t2.isoformat(),
                    "rainfall_mm": 62.0,
                    "water_level_cm": 270.0,
                    "battery_pct": 86,
                },
            )
            assert r2.status_code == 201
            alert_id = r2.json()["alert_id"]
            assert alert_id is not None
            created_alert_ids.append(alert_id)

            # Non-A1 tidak boleh confirm -> 403
            forbidden_confirm = await client.post(
                f"/api/v1/alerts/{alert_id}/confirm",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert forbidden_confirm.status_code == 403

            # Detail GET sebelum confirm memuat bukti t_alert_station & assembly_points NGR-01
            detail_before = await client.get(
                f"/api/v1/alerts/{alert_id}",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert detail_before.status_code == 200
            d_body = detail_before.json()
            assert d_body["confirmation_status"] == "PENDING"
            assert len(d_body["stations"]) >= 2
            assert len(d_body["assembly_points"]) >= 1

            # A3 tidak bisa filter nagari lain -> 403
            a3_cross = await client.get(
                "/api/v1/alerts?nagari_id=NGR-02",
                headers={"Authorization": f"Bearer {nagari_token}"},
            )
            assert a3_cross.status_code == 403

            # A1 confirm -> CONFIRMED + CAP XML + audit + hook
            confirm_res = await client.post(
                f"/api/v1/alerts/{alert_id}/confirm",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={"notes": "Dikonfirmasi operator shift pagi."},
            )
            assert confirm_res.status_code == 200
            c_body = confirm_res.json()
            assert c_body["confirmation_status"] == "CONFIRMED"
            assert c_body["confirmed_by"] is not None
            assert c_body["cap_xml_payload"] is not None
            root = ET.fromstring(c_body["cap_xml_payload"])
            assert root.findtext("{urn:oasis:names:tc:emergency:cap:1.2}msgType") == "Alert"

            # Tidak bisa reject atau confirm ulang setelah CONFIRMED -> 409
            reconfirm = await client.post(
                f"/api/v1/alerts/{alert_id}/confirm",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert reconfirm.status_code == 409

            # Buat alert PENDING ke-2 untuk uji reject
            async with AsyncSessionLocal() as session:
                pending_2 = Alert(
                    das_id="DAS2",
                    nagari_id="NGR-07",
                    alert_level="SIAGA",
                    source_type="MULTI_SENSOR",
                    confirmation_status="PENDING",
                    validation_summary={"trigger_station": "DAS2-T01"},
                    confirmation_deadline_at=t1 + timedelta(seconds=90),
                    cap_identifier="urn:siagadas:test:reject-001",
                    triggered_at=t1,
                )
                session.add(pending_2)
                await session.flush()
                reject_id = pending_2.alert_id
                created_alert_ids.append(reject_id)
                await session.commit()

            emitted_before_reject = len(emitted)
            reject_res = await client.post(
                f"/api/v1/alerts/{reject_id}/reject",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={"reason": "Hasil cek CCTV/relawan menunjukkan arus normal."},
            )
            assert reject_res.status_code == 200
            assert reject_res.json()["confirmation_status"] == "REJECTED"
            assert reject_res.json()["resolved_at"] is not None
            # Reject tidak memicu dispatch sirine/notifikasi
            assert len(emitted) == emitted_before_reject

        async with AsyncSessionLocal() as session:
            audits = (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.entity_name == "t_alert",
                        AuditLog.entity_id.in_([str(alert_id), str(reject_id)]),
                    )
                )
            ).scalars().all()
            action_by_id = {a.entity_id: a.action_type for a in audits}
            assert action_by_id[str(alert_id)] == "ALERT_CONFIRMED"
            assert action_by_id[str(reject_id)] == "ALERT_REJECTED"
    finally:
        unregister_alert_dispatch_hook(_hook)
        async with AsyncSessionLocal() as session:
            if created_alert_ids:
                await session.execute(
                    delete(AlertDelivery).where(AlertDelivery.alert_id.in_(created_alert_ids))
                )
                await session.execute(
                    delete(AuditLog).where(
                        AuditLog.entity_name == "t_alert",
                        AuditLog.entity_id.in_([str(i) for i in created_alert_ids]),
                    )
                )
                await session.execute(
                    delete(AlertStation).where(AlertStation.alert_id.in_(created_alert_ids))
                )
                await session.execute(delete(Alert).where(Alert.alert_id.in_(created_alert_ids)))
            await session.execute(
                delete(Telemetry).where(
                    Telemetry.station_code.in_(["DAS1-T01", "DAS1-T02"]),
                    Telemetry.recorded_at.in_([t1, t2]),
                )
            )
            for st in (
                await session.execute(
                    select(Station).where(Station.station_code.in_(["DAS1-T01", "DAS1-T02"]))
                )
            ).scalars().all():
                st.health_status = "OFFLINE"
                st.battery_pct = 100
                st.last_seen_at = None
            await session.commit()


@pytest.mark.asyncio
async def test_manual_alert_and_cancel_false_alarm_48h() -> None:
    """Memastikan manual trigger (A1) dan cancel-false-alarm (+48 jam, CAP Cancel, audit log)."""
    created_alert_ids: list[int] = []
    emitted: list[AlertHookEvent] = []

    async def _hook(event: AlertHookEvent) -> None:
        emitted.append(event)

    register_alert_dispatch_hook(_hook)
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            pusdalops_token = await _login(client, "pusdalops")
            relawan_token = await _login(client, "relawan_indarung")

            # Non-A1 ditolak -> 403
            forbidden_manual = await client.post(
                "/api/v1/alerts/manual",
                headers={"Authorization": f"Bearer {relawan_token}"},
                json={
                    "das_id": "DAS1",
                    "alert_level": "SIAGA",
                    "reason": "Coba trigger dari relawan",
                },
            )
            assert forbidden_manual.status_code == 403

            # nagari_id tidak sesuai das_id -> 400
            mismatch_nagari = await client.post(
                "/api/v1/alerts/manual",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={
                    "das_id": "DAS1",
                    "nagari_id": "NGR-07",  # DAS2
                    "alert_level": "SIAGA",
                    "reason": "Salah wilayah nagari",
                },
            )
            assert mismatch_nagari.status_code == 400

            # Pemicu manual valid (tanpa nagari_id -> seluruh DAS1, level AWAS)
            manual_res = await client.post(
                "/api/v1/alerts/manual",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={
                    "das_id": "DAS1",
                    "nagari_id": "NGR-01",
                    "alert_level": "AWAS",
                    "reason": "Laporan darurat visual bendungan hulu meluap.",
                    "message": "Segera evakuasi ke titik kumpul aman.",
                },
            )
            assert manual_res.status_code == 201
            m_body = manual_res.json()
            alert_id = m_body["alert_id"]
            created_alert_ids.append(alert_id)
            assert m_body["source_type"] == "MANUAL"
            assert m_body["confirmation_status"] == "CONFIRMED"
            assert m_body["alert_level"] == "AWAS"
            assert m_body["cap_xml_payload"] is not None

            # Manual WASPADA juga diizinkan sesuai konfirmasi
            manual_waspada = await client.post(
                "/api/v1/alerts/manual",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={
                    "das_id": "DAS2",
                    "alert_level": "WASPADA",
                    "reason": "Potensi hujan ekstrem malam hari.",
                },
            )
            assert manual_waspada.status_code == 201
            created_alert_ids.append(manual_waspada.json()["alert_id"])

            # Cancel false alarm pada alert CONFIRMED -> CANCELLED_FALSE_ALARM + 48 jam
            cancel_res = await client.post(
                f"/api/v1/alerts/{alert_id}/cancel-false-alarm",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={"reason": "Air surut cepat dan tidak ada kiriman banjir dari hulu."},
            )
            assert cancel_res.status_code == 200
            c_body = cancel_res.json()
            assert c_body["confirmation_status"] == "CANCELLED_FALSE_ALARM"
            assert c_body["is_false_alarm"] is True
            assert c_body["clarification_deadline_at"] is not None
            assert c_body["resolved_at"] is not None

            clar_dt = datetime.fromisoformat(c_body["clarification_deadline_at"])
            res_dt = datetime.fromisoformat(c_body["resolved_at"])
            assert (clar_dt - res_dt).total_seconds() == pytest.approx(48 * 3600, abs=1.0)

            cancel_xml = ET.fromstring(c_body["cap_xml_payload"])
            assert cancel_xml.findtext("{urn:oasis:names:tc:emergency:cap:1.2}msgType") == "Cancel"

            # Cancel ulang pada status CANCELLED_FALSE_ALARM -> 409
            recancel = await client.post(
                f"/api/v1/alerts/{alert_id}/cancel-false-alarm",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={"reason": "Ulang"},
            )
            assert recancel.status_code == 409

            # Pastikan list alerts dengan filter bekerja
            list_res = await client.get(
                "/api/v1/alerts?das_id=DAS1&confirmation_status=CANCELLED_FALSE_ALARM",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert list_res.status_code == 200
            assert any(item["alert_id"] == alert_id for item in list_res.json()["items"])

        assert any(
            ev.alert_id == alert_id and ev.event_type == "ALERT_CANCELLED" for ev in emitted
        )

        async with AsyncSessionLocal() as session:
            audit_actions = (
                await session.execute(
                    select(AuditLog.action_type).where(
                        AuditLog.entity_name == "t_alert",
                        AuditLog.entity_id == str(alert_id),
                    )
                )
            ).scalars().all()
            assert "ALERT_MANUAL_TRIGGERED" in audit_actions
            assert "ALERT_CANCELLED_FALSE_ALARM" in audit_actions
    finally:
        unregister_alert_dispatch_hook(_hook)
        async with AsyncSessionLocal() as session:
            if created_alert_ids:
                await session.execute(
                    delete(AlertDelivery).where(AlertDelivery.alert_id.in_(created_alert_ids))
                )
                await session.execute(
                    delete(AuditLog).where(
                        AuditLog.entity_name == "t_alert",
                        AuditLog.entity_id.in_([str(i) for i in created_alert_ids]),
                    )
                )
                await session.execute(delete(Alert).where(Alert.alert_id.in_(created_alert_ids)))
            await session.commit()
