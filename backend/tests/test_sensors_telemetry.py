from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.security import hash_token
from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import DeviceToken, Station, Telemetry

DEV_TOKEN_DAS1_T01 = "siagadas-dev-device-das1-t01"


@pytest.mark.asyncio
async def test_list_sensors_optional_auth_and_strict_fields() -> None:
    """Memastikan GET /api/v1/sensors mengembalikan 3 DAS & 42 titik tanpa/dengan token."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        public_res = await client.get("/api/v1/sensors")
        device_res = await client.get(
            "/api/v1/sensors",
            headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
        )
        bad_res = await client.get(
            "/api/v1/sensors",
            headers={"Authorization": "Bearer token-salah"},
        )

    assert public_res.status_code == 200
    body = public_res.json()
    assert len(body["das_list"]) == 3
    assert len(body["stations"]) == 42
    sample_keys = set(body["stations"][0].keys())
    assert sample_keys == {
        "station_code",
        "das_id",
        "nagari_id",
        "station_name",
        "position_zone",
        "latitude",
        "longitude",
        "health_status",
        "battery_pct",
    }
    assert device_res.status_code == 200
    assert bad_res.status_code == 401


@pytest.mark.asyncio
async def test_get_sensor_config_auth_and_threshold() -> None:
    """Memastikan validasi token perangkat (401/403/404) dan ambang aktif pada GET /config."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        no_auth = await client.get("/api/v1/sensors/DAS1-T01/config")
        bad_auth = await client.get(
            "/api/v1/sensors/DAS1-T01/config",
            headers={"Authorization": "Bearer token-tidak-ada"},
        )
        mismatch = await client.get(
            "/api/v1/sensors/DAS1-T02/config",
            headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
        )
        not_found = await client.get(
            "/api/v1/sensors/DAS9-T99/config",
            headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
        )
        ok_res = await client.get(
            "/api/v1/sensors/DAS1-T01/config",
            headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
        )

    assert no_auth.status_code == 401
    assert no_auth.json()["error"]["code"] == "INVALID_DEVICE_TOKEN"
    assert bad_auth.status_code == 401
    assert mismatch.status_code == 403
    assert mismatch.json()["error"]["code"] == "STATION_TOKEN_MISMATCH"
    assert not_found.status_code == 404

    assert ok_res.status_code == 200
    cfg = ok_res.json()
    assert cfg["station_code"] == "DAS1-T01"
    assert cfg["nagari_id"] == "NGR-01"
    assert cfg["position_zone"] == "HULU"
    assert cfg["offline_timeout_minutes"] == 15
    assert cfg["recommended_interval_seconds"] == 10
    assert cfg["threshold"]["waspada_rain_mm"] == 25.0
    assert cfg["threshold"]["awas_water_cm"] == 250.0


@pytest.mark.asyncio
async def test_revoked_device_token_returns_401() -> None:
    """Memastikan token perangkat yang sudah di-revoke ditolak dengan 401."""
    raw_revoked = "siagadas-test-revoked-token"
    revoked_hash = hash_token(raw_revoked)
    async with AsyncSessionLocal() as session:
        tok = DeviceToken(
            station_code="DAS1-T01",
            token_hash=revoked_hash,
            token_label="Test Revoked",
            is_active=False,
            revoked_at=datetime.now(timezone.utc),
        )
        session.add(tok)
        await session.commit()

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            res = await client.get(
                "/api/v1/sensors/DAS1-T01/config",
                headers={"Authorization": f"Bearer {raw_revoked}"},
            )
        assert res.status_code == 401
        assert res.json()["error"]["code"] == "INVALID_DEVICE_TOKEN"
    finally:
        async with AsyncSessionLocal() as session:
            await session.execute(delete(DeviceToken).where(DeviceToken.token_hash == revoked_hash))
            await session.commit()


@pytest.mark.asyncio
async def test_ingest_telemetry_validation_mismatch_and_success() -> None:
    """Memastikan validasi 400/401/403/409, penyimpanan recorded_at, dan update ONLINE."""
    wib = timezone(timedelta(hours=7))
    recorded_ts = datetime(2027, 1, 10, 8, 0, 0, tzinfo=wib)
    recorded_iso = recorded_ts.isoformat()

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Tanpa token -> 401
            no_auth = await client.post(
                "/api/v1/telemetry",
                json={
                    "station_code": "DAS1-T01",
                    "recorded_at": recorded_iso,
                    "rainfall_mm": 10.0,
                    "water_level_cm": 90.0,
                },
            )
            assert no_auth.status_code == 401

            # 2. Token milik DAS1-T01 dipakai untuk DAS1-T02 -> 403
            mismatch = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
                json={
                    "station_code": "DAS1-T02",
                    "recorded_at": recorded_iso,
                    "rainfall_mm": 10.0,
                    "water_level_cm": 90.0,
                },
            )
            assert mismatch.status_code == 403
            assert mismatch.json()["error"]["code"] == "STATION_TOKEN_MISMATCH"

            # 3. Nilai negatif & baterai di luar 0-100 -> 400
            neg_rain = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
                json={
                    "station_code": "DAS1-T01",
                    "recorded_at": recorded_iso,
                    "rainfall_mm": -1.5,
                    "water_level_cm": 90.0,
                },
            )
            neg_water = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
                json={
                    "station_code": "DAS1-T01",
                    "recorded_at": recorded_iso,
                    "rainfall_mm": 5.0,
                    "water_level_cm": -10.0,
                },
            )
            bad_batt = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
                json={
                    "station_code": "DAS1-T01",
                    "recorded_at": recorded_iso,
                    "rainfall_mm": 5.0,
                    "water_level_cm": 90.0,
                    "battery_pct": 105,
                },
            )
            assert neg_rain.status_code == 400
            assert neg_water.status_code == 400
            assert bad_batt.status_code == 400

            # 4. Payload valid (SIAGA threshold untuk HULU: water >= 190) -> 201 Created
            ok_res = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
                json={
                    "station_code": "DAS1-T01",
                    "recorded_at": recorded_iso,
                    "rainfall_mm": 35.2,
                    "water_level_cm": 200.0,
                    "battery_pct": 78,
                    "buffered": False,
                    "local_alarm_triggered": False,
                },
            )
            assert ok_res.status_code == 201
            ok_body = ok_res.json()
            assert ok_body["status"] == "ACCEPTED"
            assert ok_body["station_code"] == "DAS1-T01"
            assert ok_body["evaluated_level"] == "SIAGA"
            assert ok_body["alert_id"] is None
            assert ok_body["is_anomaly_flag"] is False
            assert datetime.fromisoformat(ok_body["recorded_at"]) == recorded_ts

            # 5. Duplikat (station_code, recorded_at) -> 409 DUPLICATE_RECORD
            dup_res = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
                json={
                    "station_code": "DAS1-T01",
                    "recorded_at": recorded_iso,
                    "rainfall_mm": 35.2,
                    "water_level_cm": 200.0,
                    "battery_pct": 78,
                },
            )
            assert dup_res.status_code == 409
            assert dup_res.json()["error"]["code"] == "DUPLICATE_RECORD"

        # Pastikan t_station ter-update menjadi ONLINE, battery_pct = 78, last_seen_at terisi
        async with AsyncSessionLocal() as session:
            station = (
                await session.execute(select(Station).where(Station.station_code == "DAS1-T01"))
            ).scalar_one()
            assert station.health_status == "ONLINE"
            assert station.battery_pct == 78
            assert station.last_seen_at is not None
    finally:
        # Bersihkan data uji agar database kembali ke kondisi seed awal
        async with AsyncSessionLocal() as session:
            await session.execute(
                delete(Telemetry).where(
                    Telemetry.station_code == "DAS1-T01",
                    Telemetry.recorded_at == recorded_ts,
                )
            )
            station = (
                await session.execute(select(Station).where(Station.station_code == "DAS1-T01"))
            ).scalar_one()
            station.health_status = "OFFLINE"
            station.battery_pct = 100
            station.last_seen_at = None
            await session.commit()
