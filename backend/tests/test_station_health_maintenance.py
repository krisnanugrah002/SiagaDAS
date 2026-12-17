from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import Station, StationMaintenance, Telemetry
from app.services.station_health import run_station_health_check


@pytest.mark.asyncio
async def test_health_job_marks_offline_respects_maintenance_and_detects_flatline() -> None:
    """Memastikan job mendeteksi OFFLINE > 15 menit, menjaga MAINTENANCE, dan mendeteksi FLATLINE."""
    now = datetime(2027, 2, 1, 10, 0, 0, tzinfo=timezone.utc)
    touched_stations = ["DAS1-T02", "DAS1-T03", "DAS1-T04", "DAS1-T05", "DAS1-T06"]

    try:
        async with AsyncSessionLocal() as session:
            stations = {
                s.station_code: s
                for s in (
                    await session.execute(
                        select(Station).where(Station.station_code.in_(touched_stations))
                    )
                )
                .scalars()
                .all()
            }

            # DAS1-T02: ONLINE tapi > 15 menit tanpa data -> harus jadi OFFLINE
            stations["DAS1-T02"].health_status = "ONLINE"
            stations["DAS1-T02"].last_seen_at = now - timedelta(minutes=16)

            # DAS1-T03: MAINTENANCE > 15 menit -> tetap MAINTENANCE
            stations["DAS1-T03"].health_status = "MAINTENANCE"
            stations["DAS1-T03"].last_seen_at = now - timedelta(minutes=30)

            # DAS1-T04: ONLINE baru 5 menit lalu -> tetap ONLINE
            stations["DAS1-T04"].health_status = "ONLINE"
            stations["DAS1-T04"].last_seen_at = now - timedelta(minutes=5)

            # DAS1-T05: 5 bacaan identik non-zero -> harus jadi FLATLINE + is_anomaly_flag = True
            stations["DAS1-T05"].health_status = "ONLINE"
            stations["DAS1-T05"].last_seen_at = now - timedelta(minutes=1)
            for idx in range(5):
                session.add(
                    Telemetry(
                        station_code="DAS1-T05",
                        recorded_at=now - timedelta(minutes=5 - idx),
                        rainfall_mm=Decimal("12.50"),
                        water_level_cm=Decimal("140.00"),
                        battery_pct=85,
                        buffered=False,
                        local_alarm_triggered=False,
                        is_anomaly_flag=False,
                    )
                )

            # DAS1-T06: 5 bacaan identik (0 mm, 0 cm) -> kondisi kering normal, bukan FLATLINE
            stations["DAS1-T06"].health_status = "ONLINE"
            stations["DAS1-T06"].last_seen_at = now - timedelta(minutes=1)
            for idx in range(5):
                session.add(
                    Telemetry(
                        station_code="DAS1-T06",
                        recorded_at=now - timedelta(minutes=5 - idx),
                        rainfall_mm=Decimal("0.00"),
                        water_level_cm=Decimal("0.00"),
                        battery_pct=90,
                        buffered=False,
                        local_alarm_triggered=False,
                        is_anomaly_flag=False,
                    )
                )

            await session.commit()

            summary = await run_station_health_check(
                session,
                now=now,
                offline_timeout_minutes=15,
                flatline_window=5,
            )

            assert "DAS1-T02" in summary.marked_offline
            assert "DAS1-T03" not in summary.marked_offline
            assert "DAS1-T04" not in summary.marked_offline
            assert "DAS1-T05" in summary.marked_flatline
            assert "DAS1-T06" not in summary.marked_flatline

            refreshed = {
                s.station_code: s
                for s in (
                    await session.execute(
                        select(Station).where(Station.station_code.in_(touched_stations))
                    )
                )
                .scalars()
                .all()
            }
            assert refreshed["DAS1-T02"].health_status == "OFFLINE"
            assert refreshed["DAS1-T03"].health_status == "MAINTENANCE"
            assert refreshed["DAS1-T04"].health_status == "ONLINE"
            assert refreshed["DAS1-T05"].health_status == "FLATLINE"
            assert refreshed["DAS1-T06"].health_status == "ONLINE"

            t5_rows = (
                await session.execute(
                    select(Telemetry).where(Telemetry.station_code == "DAS1-T05")
                )
            ).scalars().all()
            assert len(t5_rows) == 5
            assert all(r.is_anomaly_flag is True for r in t5_rows)

            t6_rows = (
                await session.execute(
                    select(Telemetry).where(Telemetry.station_code == "DAS1-T06")
                )
            ).scalars().all()
            assert all(r.is_anomaly_flag is False for r in t6_rows)
    finally:
        async with AsyncSessionLocal() as session:
            await session.execute(
                delete(Telemetry).where(Telemetry.station_code.in_(["DAS1-T05", "DAS1-T06"]))
            )
            for st in (
                await session.execute(
                    select(Station).where(Station.station_code.in_(touched_stations))
                )
            ).scalars().all():
                st.health_status = "OFFLINE"
                st.last_seen_at = None
            await session.commit()


@pytest.mark.asyncio
async def test_maintenance_crud_and_rbac_for_a2() -> None:
    """Memastikan A2 dapat membuat, membaca, dan memperbarui riwayat perawatan titik."""
    created_ids: list[int] = []
    performed_at = datetime(2027, 2, 1, 9, 30, 0, tzinfo=timezone(timedelta(hours=7)))

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # Tanpa token -> 401
            assert (await client.get("/api/v1/sensors/maintenance")).status_code == 401

            tokens: dict[str, str] = {}
            for uname in ["pusdalops", "sensor_mgr", "nagari_indarung"]:
                res = await client.post(
                    "/api/v1/auth/login",
                    json={"username": uname, "password": "SiagaDAS2026!"},
                )
                tokens[uname] = res.json()["access_token"]

            # A3 tidak berwenang -> 403
            a3_res = await client.get(
                "/api/v1/sensors/maintenance",
                headers={"Authorization": f"Bearer {tokens['nagari_indarung']}"},
            )
            assert a3_res.status_code == 403

            # A1 hanya boleh baca (R), ditolak saat POST (403)
            a1_create = await client.post(
                "/api/v1/sensors/DAS1-T01/maintenance",
                headers={"Authorization": f"Bearer {tokens['pusdalops']}"},
                json={
                    "activity_type": "KALIBRASI",
                    "notes": "Coba buat dari A1",
                    "performed_at": performed_at.isoformat(),
                },
            )
            assert a1_create.status_code == 403

            # A2 membuat catatan kalibrasi + set status MAINTENANCE -> 201 Created
            a2_create = await client.post(
                "/api/v1/sensors/DAS1-T01/maintenance",
                headers={"Authorization": f"Bearer {tokens['sensor_mgr']}"},
                json={
                    "activity_type": "KALIBRASI",
                    "calibration_diff_pct": 1.25,
                    "notes": "Kalibrasi sensor ultrasonik oleh tim sensor.",
                    "performed_at": performed_at.isoformat(),
                    "set_health_status": "MAINTENANCE",
                },
            )
            assert a2_create.status_code == 201
            created = a2_create.json()
            created_ids.append(created["maintenance_id"])
            assert created["station_code"] == "DAS1-T01"
            assert created["activity_type"] == "KALIBRASI"
            assert created["calibration_diff_pct"] == 1.25
            assert created["station_health_status"] == "MAINTENANCE"

            # A1 & A2 dapat melihat riwayat per stasiun dan global
            a1_list = await client.get(
                "/api/v1/sensors/DAS1-T01/maintenance",
                headers={"Authorization": f"Bearer {tokens['pusdalops']}"},
            )
            assert a1_list.status_code == 200
            assert a1_list.json()["total"] >= 1
            assert any(
                item["maintenance_id"] == created["maintenance_id"]
                for item in a1_list.json()["items"]
            )

            # A2 memperbarui catatan perawatan dan mengubah status stasiun kembali ke ONLINE
            a2_patch = await client.patch(
                f"/api/v1/sensors/maintenance/{created['maintenance_id']}",
                headers={"Authorization": f"Bearer {tokens['sensor_mgr']}"},
                json={
                    "notes": "Kalibrasi selesai, sensor aktif kembali.",
                    "set_health_status": "ONLINE",
                },
            )
            assert a2_patch.status_code == 200
            patched = a2_patch.json()
            assert patched["notes"] == "Kalibrasi selesai, sensor aktif kembali."
            assert patched["station_health_status"] == "ONLINE"
    finally:
        async with AsyncSessionLocal() as session:
            if created_ids:
                await session.execute(
                    delete(StationMaintenance).where(
                        StationMaintenance.maintenance_id.in_(created_ids)
                    )
                )
            st = (
                await session.execute(select(Station).where(Station.station_code == "DAS1-T01"))
            ).scalar_one()
            st.health_status = "OFFLINE"
            await session.commit()
