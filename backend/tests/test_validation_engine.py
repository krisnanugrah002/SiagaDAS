from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import Alert, AlertDelivery, AlertStation, Station, Telemetry, UpstreamReport, User

TOKEN_DAS1_T01 = "siagadas-dev-device-das1-t01"
TOKEN_DAS1_T02 = "siagadas-dev-device-das1-t02"
TOKEN_DAS1_T03 = "siagadas-dev-device-das1-t03"
TOKEN_DAS2_T01 = "siagadas-dev-device-das2-t01"


@pytest.mark.asyncio
async def test_waspada_creates_auto_waspada_auto_sent_without_deadline() -> None:
    """Memastikan ambang WASPADA otomatis membuat AUTO_WASPADA / AUTO_SENT tanpa antrean sirine."""
    wib = timezone(timedelta(hours=7))
    t0 = datetime(2027, 4, 1, 8, 0, 0, tzinfo=wib)
    created_alert_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            res = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {TOKEN_DAS1_T01}"},
                json={
                    "station_code": "DAS1-T01",
                    "recorded_at": t0.isoformat(),
                    "rainfall_mm": 28.0,  # HULU waspada_rain = 25
                    "water_level_cm": 110.0,
                    "battery_pct": 90,
                },
            )

        assert res.status_code == 201
        body = res.json()
        assert body["evaluated_level"] == "WASPADA"
        assert body["is_anomaly_flag"] is False
        assert body["alert_id"] is not None
        created_alert_ids.append(body["alert_id"])

        async with AsyncSessionLocal() as session:
            alert = (
                await session.execute(select(Alert).where(Alert.alert_id == body["alert_id"]))
            ).scalar_one()
            assert alert.alert_level == "WASPADA"
            assert alert.source_type == "AUTO_WASPADA"
            assert alert.confirmation_status == "AUTO_SENT"
            assert alert.confirmation_deadline_at is None
    finally:
        async with AsyncSessionLocal() as session:
            if created_alert_ids:
                await session.execute(
                    delete(AlertDelivery).where(AlertDelivery.alert_id.in_(created_alert_ids))
                )
                await session.execute(
                    delete(AlertStation).where(AlertStation.alert_id.in_(created_alert_ids))
                )
                await session.execute(delete(Alert).where(Alert.alert_id.in_(created_alert_ids)))
            await session.execute(
                delete(Telemetry).where(
                    Telemetry.station_code == "DAS1-T01",
                    Telemetry.recorded_at == t0,
                )
            )
            st = (
                await session.execute(select(Station).where(Station.station_code == "DAS1-T01"))
            ).scalar_one()
            st.health_status = "OFFLINE"
            st.battery_pct = 100
            st.last_seen_at = None
            await session.commit()


@pytest.mark.asyncio
async def test_single_sensor_spike_held_and_multi_sensor_creates_pending_90s() -> None:
    """Memastikan lonjakan 1 sensor ditahan (is_anomaly_flag=true), lalu multi-sensor membuat PENDING +90s."""
    wib = timezone(timedelta(hours=7))
    t1 = datetime(2027, 4, 2, 9, 0, 0, tzinfo=wib)
    t2 = t1 + timedelta(seconds=10)
    t3 = t1 + timedelta(seconds=20)
    created_alert_ids: list[int] = []
    touched_codes = ["DAS1-T01", "DAS1-T02", "DAS1-T03"]

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Lonjakan tunggal DAS1-T01 (SIAGA) tanpa pendukung -> ditahan sebagai anomali
            r1 = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {TOKEN_DAS1_T01}"},
                json={
                    "station_code": "DAS1-T01",
                    "recorded_at": t1.isoformat(),
                    "rainfall_mm": 42.0,  # HULU siaga_rain = 40
                    "water_level_cm": 200.0,  # HULU siaga_water = 190
                    "battery_pct": 85,
                },
            )
            assert r1.status_code == 201
            b1 = r1.json()
            assert b1["evaluated_level"] == "SIAGA"
            assert b1["is_anomaly_flag"] is True
            assert b1["alert_id"] is None

            # 2. Sensor ke-2 DAS1-T02 (SIAGA) dalam 15 menit -> lolos validasi silang, buat PENDING +90s
            r2 = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {TOKEN_DAS1_T02}"},
                json={
                    "station_code": "DAS1-T02",
                    "recorded_at": t2.isoformat(),
                    "rainfall_mm": 45.0,
                    "water_level_cm": 210.0,
                    "battery_pct": 84,
                },
            )
            assert r2.status_code == 201
            b2 = r2.json()
            assert b2["evaluated_level"] == "SIAGA"
            assert b2["is_anomaly_flag"] is False
            assert b2["alert_id"] is not None
            created_alert_ids.append(b2["alert_id"])

            # 3. Sensor ke-3 DAS1-T03 (AWAS) -> eskalasi alert PENDING yang sama (tanpa duplikat baris PENDING)
            r3 = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {TOKEN_DAS1_T03}"},
                json={
                    "station_code": "DAS1-T03",
                    "recorded_at": t3.isoformat(),
                    "rainfall_mm": 62.0,  # HULU awas_rain = 55
                    "water_level_cm": 265.0,  # HULU awas_water = 250
                    "battery_pct": 83,
                },
            )
            assert r3.status_code == 201
            b3 = r3.json()
            assert b3["evaluated_level"] == "AWAS"
            assert b3["is_anomaly_flag"] is False
            assert b3["alert_id"] == b2["alert_id"]

        async with AsyncSessionLocal() as session:
            alert = (
                await session.execute(select(Alert).where(Alert.alert_id == b2["alert_id"]))
            ).scalar_one()
            assert alert.source_type == "MULTI_SENSOR"
            assert alert.confirmation_status == "PENDING"
            assert alert.alert_level == "AWAS"
            assert alert.confirmation_deadline_at is not None
            delta_sec = (alert.confirmation_deadline_at - alert.triggered_at).total_seconds()
            assert delta_sec == pytest.approx(90.0, abs=0.01)

            evidences = (
                await session.execute(
                    select(AlertStation).where(AlertStation.alert_id == alert.alert_id)
                )
            ).scalars().all()
            evidence_stations = {ev.station_code for ev in evidences}
            assert {"DAS1-T01", "DAS1-T02", "DAS1-T03"}.issubset(evidence_stations)
    finally:
        async with AsyncSessionLocal() as session:
            if created_alert_ids:
                await session.execute(
                    delete(AlertDelivery).where(AlertDelivery.alert_id.in_(created_alert_ids))
                )
                await session.execute(
                    delete(AlertStation).where(AlertStation.alert_id.in_(created_alert_ids))
                )
                await session.execute(delete(Alert).where(Alert.alert_id.in_(created_alert_ids)))
            await session.execute(
                delete(Telemetry).where(
                    Telemetry.station_code.in_(touched_codes),
                    Telemetry.recorded_at.in_([t1, t2, t3]),
                )
            )
            for st in (
                await session.execute(
                    select(Station).where(Station.station_code.in_(touched_codes))
                )
            ).scalars().all():
                st.health_status = "OFFLINE"
                st.battery_pct = 100
                st.last_seen_at = None
            await session.commit()


@pytest.mark.asyncio
async def test_single_sensor_supported_by_verified_upstream_report_triggers_pending() -> None:
    """Memastikan 1 sensor SIAGA + 1 laporan hulu VERIFIED lolos validasi silang menjadi PENDING."""
    wib = timezone(timedelta(hours=7))
    report_ts = datetime(2027, 4, 3, 10, 0, 0, tzinfo=wib)
    tel_ts = report_ts + timedelta(minutes=3)
    client_rep_id = "test-be08-upstream-verified-001"
    created_alert_ids: list[int] = []

    try:
        async with AsyncSessionLocal() as session:
            reporter = (
                await session.execute(select(User).where(User.username == "relawan_indarung"))
            ).scalar_one()
            verifier = (
                await session.execute(select(User).where(User.username == "pusdalops"))
            ).scalar_one()
            session.add(
                UpstreamReport(
                    client_report_id=client_rep_id,
                    nagari_id="NGR-07",  # DAS2
                    reporter_id=reporter.user_id,
                    category="DEBIT_NAIK",
                    description="Debit Sungai Batang Kuranji naik drastis.",
                    validation_status="VERIFIED",
                    verified_by=verifier.user_id,
                    reported_at=report_ts,
                )
            )
            await session.commit()

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            res = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {TOKEN_DAS2_T01}"},
                json={
                    "station_code": "DAS2-T01",
                    "recorded_at": tel_ts.isoformat(),
                    "rainfall_mm": 44.0,
                    "water_level_cm": 205.0,
                    "battery_pct": 88,
                },
            )

        assert res.status_code == 201
        body = res.json()
        assert body["evaluated_level"] == "SIAGA"
        assert body["is_anomaly_flag"] is False
        assert body["alert_id"] is not None
        created_alert_ids.append(body["alert_id"])

        async with AsyncSessionLocal() as session:
            alert = (
                await session.execute(select(Alert).where(Alert.alert_id == body["alert_id"]))
            ).scalar_one()
            assert alert.das_id == "DAS2"
            assert alert.source_type == "MULTI_SENSOR"
            assert alert.confirmation_status == "PENDING"
            assert len(alert.validation_summary["verified_upstream_report_ids"]) == 1
    finally:
        async with AsyncSessionLocal() as session:
            if created_alert_ids:
                await session.execute(
                    delete(AlertDelivery).where(AlertDelivery.alert_id.in_(created_alert_ids))
                )
                await session.execute(
                    delete(AlertStation).where(AlertStation.alert_id.in_(created_alert_ids))
                )
                await session.execute(delete(Alert).where(Alert.alert_id.in_(created_alert_ids)))
            await session.execute(
                delete(Telemetry).where(
                    Telemetry.station_code == "DAS2-T01",
                    Telemetry.recorded_at == tel_ts,
                )
            )
            await session.execute(
                delete(UpstreamReport).where(UpstreamReport.client_report_id == client_rep_id)
            )
            st = (
                await session.execute(select(Station).where(Station.station_code == "DAS2-T01"))
            ).scalar_one()
            st.health_status = "OFFLINE"
            st.battery_pct = 100
            st.last_seen_at = None
            await session.commit()
