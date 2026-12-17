import asyncio
import json
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import pytest
import uvicorn
import websockets
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import Alert, AlertDelivery, AuditLog, Siren
from app.services.alert_workflow import run_failsafe_check

TOKEN_SRN_01 = "siagadas-dev-siren-srn-01"
TOKEN_SRN_02 = "siagadas-dev-siren-srn-02"


async def _login_pusdalops(client: AsyncClient) -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"username": "pusdalops", "password": "SiagaDAS2026!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@asynccontextmanager
async def _run_live_ws_server() -> AsyncIterator[int]:
    """Menjalankan uvicorn server di event loop pytest yang sama untuk uji WebSocket nyata."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)
    try:
        yield port
    finally:
        server.should_exit = True
        await task


@pytest.mark.asyncio
async def test_get_das_sirens_and_rest_heartbeat_ack_auth() -> None:
    """Memastikan GET /das/{das_id}/sirens (slug & ID) serta REST heartbeat/ACK & auth berjalan."""
    created_alert_ids: list[int] = []
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            pusdalops_token = await _login_pusdalops(client)

            # Slug das1 & ID DAS1 sama-sama mengembalikan 6 sirine
            res_slug = await client.get("/api/v1/das/das1/sirens")
            res_id = await client.get(
                "/api/v1/das/DAS1/sirens",
                headers={"Authorization": f"Bearer {settings.SIREN_HUB_TOKEN}"},
            )
            bad_auth = await client.get(
                "/api/v1/das/das1/sirens",
                headers={"Authorization": "Bearer token-salah"},
            )
            not_found_das = await client.get("/api/v1/das/das99/sirens")

            assert res_slug.status_code == 200
            assert res_id.status_code == 200
            assert bad_auth.status_code == 401
            assert not_found_das.status_code == 404

            data = res_slug.json()
            assert data["das_id"] == "DAS1"
            assert len(data["sirens"]) == 6
            srn01 = next(s for s in data["sirens"] if s["siren_id"] == "SRN-01")
            assert srn01["nagari_slug"] == "indarung"
            assert len(srn01["assembly_points"]) >= 1

            # REST heartbeat: auth 401/403/404 dan 200 OK
            hb_no_auth = await client.post("/api/v1/sirens/SRN-01/heartbeat")
            hb_mismatch = await client.post(
                "/api/v1/sirens/SRN-01/heartbeat",
                headers={"Authorization": f"Bearer {TOKEN_SRN_02}"},
            )
            hb_404 = await client.post(
                "/api/v1/sirens/SRN-99/heartbeat",
                headers={"Authorization": f"Bearer {settings.SIREN_HUB_TOKEN}"},
            )
            hb_ok = await client.post(
                "/api/v1/sirens/SRN-01/heartbeat",
                headers={"Authorization": f"Bearer {TOKEN_SRN_01}"},
                json={},
            )
            assert hb_no_auth.status_code == 401
            assert hb_mismatch.status_code == 403
            assert hb_404.status_code == 404
            assert hb_ok.status_code == 200
            assert hb_ok.json()["online_status"] == "ONLINE"

            # Manual WASPADA -> ADR-03: tidak masuk active-alerts sirine & tidak buat delivery SIREN
            waspada_res = await client.post(
                "/api/v1/alerts/manual",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={
                    "das_id": "DAS1",
                    "nagari_id": "NGR-01",
                    "alert_level": "WASPADA",
                    "reason": "Uji ADR-03 waspada tidak bunyikan sirine",
                },
            )
            assert waspada_res.status_code == 201
            waspada_id = waspada_res.json()["alert_id"]
            created_alert_ids.append(waspada_id)

            active_after_waspada = await client.get("/api/v1/das/das1/sirens/active-alerts")
            assert active_after_waspada.status_code == 200
            assert active_after_waspada.json()["alerts"] == []

            # Manual SIAGA -> masuk active-alerts, lalu REST ACK mengubah delivery_status = ACKED
            siaga_res = await client.post(
                "/api/v1/alerts/manual",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={
                    "das_id": "DAS1",
                    "nagari_id": "NGR-01",
                    "alert_level": "SIAGA",
                    "reason": "Uji REST ACK sirine",
                },
            )
            assert siaga_res.status_code == 201
            siaga_id = siaga_res.json()["alert_id"]
            created_alert_ids.append(siaga_id)

            active_before_ack = await client.get("/api/v1/das/das1/sirens/active-alerts")
            assert len(active_before_ack.json()["alerts"]) == 1
            assert active_before_ack.json()["alerts"][0]["siren_ids"] == ["SRN-01"]

            ack_res = await client.post(
                "/api/v1/sirens/SRN-01/ack",
                headers={"Authorization": f"Bearer {settings.SIREN_HUB_TOKEN}"},
                json={
                    "alert_id": siaga_id,
                    "acked_by": "Petugas Nagari Indarung",
                },
            )
            assert ack_res.status_code == 200
            assert ack_res.json()["delivery_status"] == "ACKED"

            active_after_ack = await client.get("/api/v1/das/das1/sirens/active-alerts")
            assert active_after_ack.json()["alerts"] == []

        async with AsyncSessionLocal() as session:
            waspada_deliveries = (
                await session.execute(
                    select(AlertDelivery).where(
                        AlertDelivery.alert_id == waspada_id,
                        AlertDelivery.channel == "SIREN",
                    )
                )
            ).scalars().all()
            assert waspada_deliveries == []

            siaga_delivery = (
                await session.execute(
                    select(AlertDelivery).where(
                        AlertDelivery.alert_id == siaga_id,
                        AlertDelivery.channel == "SIREN",
                        AlertDelivery.siren_id == "SRN-01",
                    )
                )
            ).scalar_one()
            assert siaga_delivery.delivery_status == "ACKED"
    finally:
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
            for s in (
                await session.execute(select(Siren).where(Siren.siren_id == "SRN-01"))
            ).scalars().all():
                s.online_status = "OFFLINE"
                s.last_heartbeat_at = None
            await session.commit()


@pytest.mark.asyncio
async def test_websocket_hub_alert_failsafe_cancel_heartbeat_and_ack() -> None:
    """Menguji aliran penuh WebSocket /ws/v1/sirens/das/{das_id}: HEARTBEAT, ALERT, FAILSAFE, CANCEL, ACK."""
    created_alert_ids: list[int] = []
    async with _run_live_ws_server() as port:
        base_http = f"http://127.0.0.1:{port}"
        ws_url_ok = f"ws://127.0.0.1:{port}/ws/v1/sirens/das/das1?token={settings.SIREN_HUB_TOKEN}"
        ws_url_bad = f"ws://127.0.0.1:{port}/ws/v1/sirens/das/das1?token=token-palsu"

        # 1. Token salah ditolak saat koneksi WebSocket
        with pytest.raises(Exception):
            async with websockets.connect(ws_url_bad) as ws_bad:
                await ws_bad.recv()

        try:
            async with websockets.connect(ws_url_ok) as ws, AsyncClient(base_url=base_http) as client:
                pusdalops_token = await _login_pusdalops(client)

                # 2. HEARTBEAT WS menyalakan SRN-01 & SRN-03, dan menandai sirene lain di DAS1 OFFLINE
                await ws.send(
                    json.dumps(
                        {
                            "type": "HEARTBEAT",
                            "das_id": "DAS1",
                            "siren_ids": ["SRN-01", "SRN-03"],
                            "sent_at": "2027-07-01T08:00:00+07:00",
                        }
                    )
                )
                hb_reply = json.loads(await asyncio.wait_for(ws.recv(), timeout=3))
                assert hb_reply["type"] == "HEARTBEAT_OK"
                assert set(hb_reply["online_siren_ids"]) == {"SRN-01", "SRN-03"}

                # 3. Trigger MANUAL AWAS di NGR-01 -> WS terima ALERT
                man_res = await client.post(
                    "/api/v1/alerts/manual",
                    headers={"Authorization": f"Bearer {pusdalops_token}"},
                    json={
                        "das_id": "DAS1",
                        "nagari_id": "NGR-01",
                        "alert_level": "AWAS",
                        "reason": "Luapan tinggi di Indarung",
                        "message": "Segera mengungsi ke Masjid Raya.",
                    },
                )
                assert man_res.status_code == 201
                alert_id_1 = man_res.json()["alert_id"]
                created_alert_ids.append(alert_id_1)

                ws_alert = json.loads(await asyncio.wait_for(ws.recv(), timeout=3))
                assert ws_alert["type"] == "ALERT"
                assert ws_alert["alert_id"] == alert_id_1
                assert ws_alert["level"] == "AWAS"
                assert ws_alert["siren_ids"] == ["SRN-01"]
                assert ws_alert["confirmation_status"] == "CONFIRMED"
                assert ws_alert["public_info_url"].endswith("/publik/indarung")
                assert len(ws_alert["assembly_points"]) >= 1
                assert "travelmode=walking" in ws_alert["assembly_points"][0]["gmaps_dir_url"]

                # 4. Kirim ACK via WS -> terima ACK_OK & status t_alert_delivery jadi ACKED
                await ws.send(
                    json.dumps(
                        {
                            "type": "ACK",
                            "alert_id": alert_id_1,
                            "siren_id": "SRN-01",
                            "acked_by": "Petugas Posko Indarung",
                            "acked_at": "2027-07-01T08:01:00+07:00",
                        }
                    )
                )
                ack_reply = json.loads(await asyncio.wait_for(ws.recv(), timeout=3))
                assert ack_reply["type"] == "ACK_OK"
                assert ack_reply["delivery_status"] == "ACKED"

                # 5. Pembatalan Alarm Palsu -> WS terima ALERT_CANCELLED
                cancel_res = await client.post(
                    f"/api/v1/alerts/{alert_id_1}/cancel-false-alarm",
                    headers={"Authorization": f"Bearer {pusdalops_token}"},
                    json={"reason": "Kondisi kembali aman."},
                )
                assert cancel_res.status_code == 200

                ws_cancel = json.loads(await asyncio.wait_for(ws.recv(), timeout=3))
                assert ws_cancel["type"] == "ALERT_CANCELLED"
                assert ws_cancel["alert_id"] == alert_id_1
                assert ws_cancel["confirmation_status"] == "CANCELLED_FALSE_ALARM"
                assert ws_cancel["is_false_alarm"] is True
                assert ws_cancel["siren_ids"] == ["SRN-01"]

                # 6. Auto Fail-Safe 90s -> WS terima ALERT FAILSAFE_SENT
                now_utc = datetime.now(timezone.utc)
                async with AsyncSessionLocal() as session:
                    pending_fs = Alert(
                        das_id="DAS1",
                        nagari_id="NGR-02",
                        alert_level="SIAGA",
                        source_type="MULTI_SENSOR",
                        confirmation_status="PENDING",
                        validation_summary={"trigger_station": "DAS1-T02"},
                        confirmation_deadline_at=now_utc - timedelta(seconds=2),
                        cap_identifier="urn:siagadas:test:ws-failsafe-001",
                        triggered_at=now_utc - timedelta(seconds=92),
                    )
                    session.add(pending_fs)
                    await session.flush()
                    fs_id = pending_fs.alert_id
                    created_alert_ids.append(fs_id)
                    await session.commit()

                    await run_failsafe_check(session, now=now_utc)

                ws_fs = json.loads(await asyncio.wait_for(ws.recv(), timeout=3))
                assert ws_fs["type"] == "ALERT"
                assert ws_fs["alert_id"] == fs_id
                assert ws_fs["confirmation_status"] == "FAILSAFE_SENT"
                assert ws_fs["siren_ids"] == ["SRN-02"]

            async with AsyncSessionLocal() as session:
                sirens = {
                    s.siren_id: s
                    for s in (
                        await session.execute(
                            select(Siren).where(Siren.siren_id.in_(["SRN-01", "SRN-02", "SRN-03"]))
                        )
                    )
                    .scalars()
                    .all()
                }
                assert sirens["SRN-01"].online_status == "ONLINE"
                assert sirens["SRN-03"].online_status == "ONLINE"
                assert sirens["SRN-02"].online_status == "OFFLINE"
        finally:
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
                for s in (
                    await session.execute(
                        select(Siren).where(Siren.siren_id.in_(["SRN-01", "SRN-02", "SRN-03"]))
                    )
                ).scalars().all():
                    s.online_status = "OFFLINE"
                    s.last_heartbeat_at = None
                await session.commit()
