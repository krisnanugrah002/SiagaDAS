from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import (
    AssemblyPoint,
    DrillAttendance,
    DrillSchedule,
    ReadinessReport,
    Resident,
)


async def _login(client: AsyncClient, username: str) -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": "SiagaDAS2026!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_drill_schedule_attendance_calculation_recap_and_rbac() -> None:
    """Memastikan CRUD t_drill_schedule, kalkulasi travel_minutes & is_on_time, rekap, dan RBAC A4_KOORD."""
    created_drill_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            koord_token = await _login(client, "koord_relawan")
            nagari_a3_token = await _login(client, "nagari_indarung")
            admin_token = await _login(client, "admin_siagadas")

            async with AsyncSessionLocal() as session:
                ap = (
                    await session.execute(
                        select(AssemblyPoint)
                        .where(AssemblyPoint.nagari_id == "NGR-01", AssemblyPoint.is_active.is_(True))
                        .limit(1)
                    )
                ).scalar_one()
                res_ngr1 = (
                    await session.execute(
                        select(Resident)
                        .where(Resident.nagari_id == "NGR-01", Resident.is_active.is_(True))
                        .limit(1)
                    )
                ).scalar_one()

            scheduled_at = datetime(2026, 12, 18, 7, 0, 0, tzinfo=timezone.utc)

            # 1. RBAC: hanya A4_KOORD yang boleh membuat jadwal latihan; A3 & A7 ditolak 403
            forbid_a3 = await client.post(
                "/api/v1/drills",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "assembly_point_id": ap.assembly_point_id,
                    "title": "Ditolak A3",
                    "scheduled_at": scheduled_at.isoformat(),
                    "golden_time_minutes": 20,
                },
            )
            assert forbid_a3.status_code == 403

            forbid_a7 = await client.post(
                "/api/v1/drills",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "assembly_point_id": ap.assembly_point_id,
                    "title": "Ditolak A7",
                    "scheduled_at": scheduled_at.isoformat(),
                    "golden_time_minutes": 20,
                },
            )
            assert forbid_a7.status_code == 403

            # 2. A4_KOORD membuat jadwal latihan (golden_time_minutes = 20)
            create_drill = await client.post(
                "/api/v1/drills",
                headers={"Authorization": f"Bearer {koord_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "assembly_point_id": ap.assembly_point_id,
                    "title": "Simulasi BE-14 Indarung",
                    "scheduled_at": scheduled_at.isoformat(),
                    "golden_time_minutes": 20,
                    "target_participants": 30,
                    "drill_status": "ONGOING",
                },
            )
            assert create_drill.status_code == 201
            drill = create_drill.json()
            drill_id = drill["drill_id"]
            created_drill_ids.append(drill_id)

            # 3. Catat kehadiran: < golden_time (14 menit) -> is_on_time=True, auto-fill participant_name
            att1 = await client.post(
                f"/api/v1/drills/{drill_id}/attendances",
                headers={"Authorization": f"Bearer {koord_token}"},
                json={
                    "resident_id": res_ngr1.resident_id,
                    "started_at": scheduled_at.isoformat(),
                    "arrived_at": (scheduled_at + timedelta(minutes=14)).isoformat(),
                },
            )
            assert att1.status_code == 201
            assert att1.json()["travel_minutes"] == 14.0
            assert att1.json()["is_on_time"] is True
            assert att1.json()["participant_name"] == res_ngr1.full_name

            # 4. Batas tepat golden_time (20 menit == 20) -> is_on_time=True
            att2 = await client.post(
                f"/api/v1/drills/{drill_id}/attendances",
                headers={"Authorization": f"Bearer {koord_token}"},
                json={
                    "participant_name": "Peserta Batas Tepat",
                    "started_at": scheduled_at.isoformat(),
                    "arrived_at": (scheduled_at + timedelta(minutes=20)).isoformat(),
                },
            )
            assert att2.status_code == 201
            assert att2.json()["travel_minutes"] == 20.0
            assert att2.json()["is_on_time"] is True

            # 5. Tanpa started_at: fallback ke scheduled_at (24 menit > 20) -> is_on_time=False
            att3 = await client.post(
                f"/api/v1/drills/{drill_id}/attendances",
                headers={"Authorization": f"Bearer {koord_token}"},
                json={
                    "participant_name": "Peserta Terlambat",
                    "arrived_at": (scheduled_at + timedelta(minutes=24)).isoformat(),
                },
            )
            assert att3.status_code == 201
            assert att3.json()["travel_minutes"] == 24.0
            assert att3.json()["is_on_time"] is False

            # Waktu tiba lebih awal dari waktu berangkat -> 400
            bad_time = await client.post(
                f"/api/v1/drills/{drill_id}/attendances",
                headers={"Authorization": f"Bearer {koord_token}"},
                json={
                    "participant_name": "Invalid Time",
                    "started_at": scheduled_at.isoformat(),
                    "arrived_at": (scheduled_at - timedelta(minutes=5)).isoformat(),
                },
            )
            assert bad_time.status_code == 400

            # 6. Daftar kehadiran & rekap persentase (2 dari 3 tepat waktu = 66.67%)
            att_list = await client.get(
                f"/api/v1/drills/{drill_id}/attendances",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
            )
            assert att_list.status_code == 200
            assert att_list.json()["total"] == 3
            assert att_list.json()["on_time_count"] == 2
            assert att_list.json()["late_count"] == 1
            assert att_list.json()["on_time_percentage"] == 66.67

            recap_res = await client.get(
                "/api/v1/drills/recap?nagari_id=NGR-01",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert recap_res.status_code == 200
            recap = recap_res.json()
            assert recap["total_drills"] >= 1
            assert recap["total_participants"] >= 3
            assert recap["on_time_participants"] >= 2
            assert recap["active_nagaris_count"] == 1
            assert recap["nagari_activity_percentage"] == 100.0

            # 7. Ubah golden_time_minutes ke 25 -> att3 otomatis berubah is_on_time=True
            patch_drill = await client.patch(
                f"/api/v1/drills/{drill_id}",
                headers={"Authorization": f"Bearer {koord_token}"},
                json={"golden_time_minutes": 25, "drill_status": "COMPLETED"},
            )
            assert patch_drill.status_code == 200
            assert patch_drill.json()["on_time_count"] == 3
            assert patch_drill.json()["on_time_percentage"] == 100.0
    finally:
        async with AsyncSessionLocal() as session:
            if created_drill_ids:
                await session.execute(
                    delete(DrillAttendance).where(DrillAttendance.drill_id.in_(created_drill_ids))
                )
                await session.execute(
                    delete(DrillSchedule).where(DrillSchedule.drill_id.in_(created_drill_ids))
                )
            await session.commit()


@pytest.mark.asyncio
async def test_readiness_report_crud_duplicate_and_rbac() -> None:
    """Memastikan CRUD t_readiness_report khusus A3, tolak duplikat 409 per bulan, dan baca untuk aktor lain."""
    created_report_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            nagari_a3_token = await _login(client, "nagari_indarung")
            koord_token = await _login(client, "koord_relawan")
            admin_token = await _login(client, "admin_siagadas")

            # A4_KOORD & A7 hanya boleh READ, tidak boleh CREATE
            for token in (koord_token, admin_token):
                forbid_rep = await client.post(
                    "/api/v1/readiness-reports",
                    headers={"Authorization": f"Bearer {token}"},
                    json={
                        "nagari_id": "NGR-01",
                        "period_year": 2026,
                        "period_month": 11,
                        "route_check_status": "SIAP",
                        "siren_check_status": "NORMAL",
                        "volunteer_ready_count": 12,
                    },
                )
                assert forbid_rep.status_code == 403

            # A3 lintas nagari ditolak 403
            cross_rep = await client.post(
                "/api/v1/readiness-reports",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={
                    "nagari_id": "NGR-02",
                    "period_year": 2026,
                    "period_month": 11,
                    "route_check_status": "SIAP",
                    "siren_check_status": "NORMAL",
                    "volunteer_ready_count": 10,
                },
            )
            assert cross_rep.status_code == 403

            # A3 kirim laporan NGR-01 periode 11/2026
            create_rep = await client.post(
                "/api/v1/readiness-reports",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "period_year": 2026,
                    "period_month": 11,
                    "route_check_status": "PERLU_PERBAIKAN",
                    "siren_check_status": "NORMAL",
                    "volunteer_ready_count": 20,
                    "summary_notes": "Perlu pemangkasan ranting jalur lereng timur.",
                },
            )
            assert create_rep.status_code == 201
            rep = create_rep.json()
            created_report_ids.append(rep["readiness_report_id"])

            # Duplikat nagari + bulan + tahun yang sama ditolak 409 CONFLICT
            dup_rep = await client.post(
                "/api/v1/readiness-reports",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "period_year": 2026,
                    "period_month": 11,
                    "route_check_status": "SIAP",
                    "siren_check_status": "NORMAL",
                    "volunteer_ready_count": 22,
                },
            )
            assert dup_rep.status_code == 409

            # Koreksi via PATCH oleh A3 berhasil
            patch_rep = await client.patch(
                f"/api/v1/readiness-reports/{rep['readiness_report_id']}",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={"route_check_status": "SIAP", "volunteer_ready_count": 25},
            )
            assert patch_rep.status_code == 200
            assert patch_rep.json()["route_check_status"] == "SIAP"
            assert patch_rep.json()["volunteer_ready_count"] == 25

            # A7 bisa membaca daftar laporan kesiapsiagaan
            list_a7 = await client.get(
                "/api/v1/readiness-reports?nagari_id=NGR-01&period_year=2026&period_month=11",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert list_a7.status_code == 200
            assert list_a7.json()["total"] == 1
    finally:
        async with AsyncSessionLocal() as session:
            if created_report_ids:
                await session.execute(
                    delete(ReadinessReport).where(
                        ReadinessReport.readiness_report_id.in_(created_report_ids)
                    )
                )
            await session.commit()
