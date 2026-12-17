from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import Alert, AlertStation, Station, SyncBatch, Telemetry

DEV_TOKEN_DAS1_T01 = "siagadas-dev-device-das1-t01"


@pytest.mark.asyncio
async def test_batch_auth_mismatch_and_validation() -> None:
    """Memastikan POST /telemetry/batch menolak token invalid (401), mismatch (403), dan payload buruk (400)."""
    wib = timezone(timedelta(hours=7))
    rec_ts = datetime(2027, 1, 10, 7, 50, 0, tzinfo=wib).isoformat()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        no_auth = await client.post(
            "/api/v1/telemetry/batch",
            json={
                "station_code": "DAS1-T01",
                "records": [
                    {
                        "recorded_at": rec_ts,
                        "rainfall_mm": 10.0,
                        "water_level_cm": 100.0,
                        "battery_pct": 80,
                    }
                ],
            },
        )
        mismatch = await client.post(
            "/api/v1/telemetry/batch",
            headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
            json={
                "station_code": "DAS1-T02",
                "records": [
                    {
                        "recorded_at": rec_ts,
                        "rainfall_mm": 10.0,
                        "water_level_cm": 100.0,
                    }
                ],
            },
        )
        bad_payload = await client.post(
            "/api/v1/telemetry/batch",
            headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
            json={
                "station_code": "DAS1-T01",
                "records": [
                    {
                        "recorded_at": rec_ts,
                        "rainfall_mm": -5.0,
                        "water_level_cm": 100.0,
                    }
                ],
            },
        )

    assert no_auth.status_code == 401
    assert mismatch.status_code == 403
    assert mismatch.json()["error"]["code"] == "STATION_TOKEN_MISMATCH"
    assert bad_payload.status_code == 400
    assert bad_payload.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.asyncio
async def test_batch_idempotent_dedup_local_edge_and_sync_history_api() -> None:
    """Memastikan batch sync idempoten, membuat alert LOCAL_EDGE, dan tercatat di API sync-batches."""
    wib = timezone(timedelta(hours=7))
    t1 = datetime(2027, 1, 10, 7, 50, 0, tzinfo=wib)
    t2 = datetime(2027, 1, 10, 7, 55, 0, tzinfo=wib)

    batch_payload = {
        "station_code": "DAS1-T01",
        "records": [
            {
                "recorded_at": t1.isoformat(),
                "rainfall_mm": 62.0,
                "water_level_cm": 220.0,
                "battery_pct": 74,
                "buffered": True,
                "local_alarm_triggered": False,
            },
            {
                "recorded_at": t2.isoformat(),
                "rainfall_mm": 88.5,
                "water_level_cm": 295.0,
                "battery_pct": 73,
                "buffered": True,
                "local_alarm_triggered": True,
            },
        ],
    }

    created_batch_ids: list[int] = []
    created_alert_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Pengiriman batch pertama
            res1 = await client.post(
                "/api/v1/telemetry/batch",
                headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
                json=batch_payload,
            )
            assert res1.status_code == 200
            body1 = res1.json()
            assert body1["station_code"] == "DAS1-T01"
            assert body1["sync_status"] == "COMPLETED"
            assert body1["total_records"] == 2
            assert body1["inserted_count"] == 2
            assert body1["duplicate_count"] == 0
            assert len(body1["local_edge_alerts_created"]) == 1
            created_batch_ids.append(body1["sync_batch_id"])
            created_alert_ids.extend(body1["local_edge_alerts_created"])

            # 2. Pengiriman batch identik kedua -> duplikat dihitung tanpa crash & tanpa alert ganda
            res2 = await client.post(
                "/api/v1/telemetry/batch",
                headers={"Authorization": f"Bearer {DEV_TOKEN_DAS1_T01}"},
                json=batch_payload,
            )
            assert res2.status_code == 200
            body2 = res2.json()
            assert body2["sync_status"] == "COMPLETED"
            assert body2["total_records"] == 2
            assert body2["inserted_count"] == 0
            assert body2["duplicate_count"] == 2
            assert body2["local_edge_alerts_created"] == []
            created_batch_ids.append(body2["sync_batch_id"])

            # Verifikasi t_alert LOCAL_EDGE & t_telemetry di DB
            async with AsyncSessionLocal() as session:
                alert = (
                    await session.execute(
                        select(Alert).where(Alert.alert_id == created_alert_ids[0])
                    )
                ).scalar_one()
                assert alert.source_type == "LOCAL_EDGE"
                assert alert.alert_level == "AWAS"
                assert alert.das_id == "DAS1"
                assert alert.nagari_id == "NGR-01"

                evidence = (
                    await session.execute(
                        select(AlertStation).where(AlertStation.alert_id == alert.alert_id)
                    )
                ).scalar_one()
                assert evidence.station_code == "DAS1-T01"
                assert evidence.exceeded_metric == "BOTH"

                telemetry_rows = (
                    await session.execute(
                        select(Telemetry).where(
                            Telemetry.station_code == "DAS1-T01",
                            Telemetry.recorded_at.in_([t1, t2]),
                        )
                    )
                ).scalars().all()
                assert len(telemetry_rows) == 2

            # 3. Verifikasi GET /api/v1/telemetry/sync-batches (RBAC & hasil)
            assert (await client.get("/api/v1/telemetry/sync-batches")).status_code == 401

            login_a3 = await client.post(
                "/api/v1/auth/login",
                json={"username": "nagari_indarung", "password": "SiagaDAS2026!"},
            )
            a3_token = login_a3.json()["access_token"]
            forbidden = await client.get(
                "/api/v1/telemetry/sync-batches",
                headers={"Authorization": f"Bearer {a3_token}"},
            )
            assert forbidden.status_code == 403

            login_a2 = await client.post(
                "/api/v1/auth/login",
                json={"username": "sensor_mgr", "password": "SiagaDAS2026!"},
            )
            a2_token = login_a2.json()["access_token"]
            hist_res = await client.get(
                "/api/v1/telemetry/sync-batches?station_code=DAS1-T01",
                headers={"Authorization": f"Bearer {a2_token}"},
            )
            assert hist_res.status_code == 200
            hist_body = hist_res.json()
            assert hist_body["total"] >= 2
            batch_ids_returned = {item["sync_batch_id"] for item in hist_body["items"]}
            assert set(created_batch_ids).issubset(batch_ids_returned)
    finally:
        async with AsyncSessionLocal() as session:
            if created_alert_ids:
                await session.execute(
                    delete(AlertStation).where(AlertStation.alert_id.in_(created_alert_ids))
                )
                await session.execute(delete(Alert).where(Alert.alert_id.in_(created_alert_ids)))
            await session.execute(
                delete(Telemetry).where(
                    Telemetry.station_code == "DAS1-T01",
                    Telemetry.recorded_at.in_([t1, t2]),
                )
            )
            if created_batch_ids:
                await session.execute(
                    delete(SyncBatch).where(SyncBatch.sync_batch_id.in_(created_batch_ids))
                )
            station = (
                await session.execute(select(Station).where(Station.station_code == "DAS1-T01"))
            ).scalar_one()
            station.health_status = "OFFLINE"
            station.battery_pct = 100
            station.last_seen_at = None
            await session.commit()
