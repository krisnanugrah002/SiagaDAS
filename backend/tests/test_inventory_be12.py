import csv
import io

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import CriticalAsset, Resident, User, VolunteerAssignment


async def _login(client: AsyncClient, username: str) -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": "SiagaDAS2026!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_resident_crud_filters_rbac_and_soft_delete() -> None:
    """Memastikan CRUD t_resident, filter query, cakupan RBAC (A1/A3/A4/A6/A7), dan soft delete."""
    created_resident_ids: list[int] = []
    created_assignment_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            admin_token = await _login(client, "admin_siagadas")
            pusdalops_token = await _login(client, "pusdalops")
            nagari_a3_token = await _login(client, "nagari_indarung")
            relawan_token = await _login(client, "relawan_indarung")
            pimpinan_token = await _login(client, "pimpinan_mitra")

            # 1. A7 membuat 1 warga di NGR-01 dan 1 warga di NGR-02
            res_ngr1 = await client.post(
                "/api/v1/residents",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "dusun_name": "Dusun Uji BE12",
                    "full_name": "Warga Uji NGR01",
                    "comm_category": "WHATSAPP",
                    "phone_number": "6281299001101",
                    "is_vulnerable": True,
                    "vulnerability_type": "LANSIA",
                    "notes": "Uji BE-12 NGR-01",
                },
            )
            assert res_ngr1.status_code == 201
            r1 = res_ngr1.json()
            created_resident_ids.append(r1["resident_id"])
            assert r1["wa_opt_in_status"] == "PENDING"
            assert r1["das_id"] == "DAS1"

            res_ngr2 = await client.post(
                "/api/v1/residents",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "nagari_id": "NGR-02",
                    "dusun_name": "Dusun Uji Banda Buat",
                    "full_name": "Warga Uji NGR02",
                    "comm_category": "NO_PHONE",
                    "is_vulnerable": True,
                    "vulnerability_type": "TANPA_PONSEL",
                },
            )
            assert res_ngr2.status_code == 201
            r2 = res_ngr2.json()
            created_resident_ids.append(r2["resident_id"])

            # 2. Filter kombinasi: comm_category, vulnerability_type, nagari_id, das_id, search
            filtered_a1 = await client.get(
                "/api/v1/residents?nagari_id=NGR-01&comm_category=WHATSAPP&vulnerability_type=LANSIA&das_id=DAS1&search=Warga Uji NGR01",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert filtered_a1.status_code == 200
            assert filtered_a1.json()["total"] == 1
            assert filtered_a1.json()["items"][0]["resident_id"] == r1["resident_id"]

            # 3. Cakupan A3: hanya NGR-01; akses lintas nagari NGR-02 ditolak 403
            list_a3 = await client.get(
                "/api/v1/residents",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
            )
            assert list_a3.status_code == 200
            a3_ids = {item["resident_id"] for item in list_a3.json()["items"]}
            assert r1["resident_id"] in a3_ids
            assert r2["resident_id"] not in a3_ids

            cross_query = await client.get(
                "/api/v1/residents?nagari_id=NGR-02",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
            )
            assert cross_query.status_code == 403

            cross_create = await client.post(
                "/api/v1/residents",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={
                    "nagari_id": "NGR-02",
                    "dusun_name": "Dusun Terlarang",
                    "full_name": "Lintas Nagari",
                    "comm_category": "NO_PHONE",
                },
            )
            assert cross_create.status_code == 403

            cross_patch = await client.patch(
                f"/api/v1/residents/{r2['resident_id']}",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={"full_name": "Tidak Sah"},
            )
            assert cross_patch.status_code == 403

            # 4. Cakupan A4: sebelum ditugaskan tidak terlihat; setelah ditugaskan terlihat
            before_a4 = await client.get(
                f"/api/v1/residents?search=Warga Uji NGR01",
                headers={"Authorization": f"Bearer {relawan_token}"},
            )
            assert before_a4.status_code == 200
            assert before_a4.json()["total"] == 0

            async with AsyncSessionLocal() as session:
                relawan_user = (
                    await session.execute(select(User).where(User.username == "relawan_indarung"))
                ).scalar_one()

            assign_res = await client.post(
                "/api/v1/volunteer-assignments",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "volunteer_user_id": relawan_user.user_id,
                    "resident_id": r1["resident_id"],
                    "priority_level": 1,
                },
            )
            assert assign_res.status_code == 201
            created_assignment_ids.append(assign_res.json()["assignment_id"])

            after_a4 = await client.get(
                "/api/v1/residents?search=Warga Uji NGR01",
                headers={"Authorization": f"Bearer {relawan_token}"},
            )
            assert after_a4.status_code == 200
            assert after_a4.json()["total"] == 1

            # 5. Cakupan A6: phone_number disamarkan (None) agar PII tidak bocor
            list_a6 = await client.get(
                "/api/v1/residents?search=Warga Uji NGR01",
                headers={"Authorization": f"Bearer {pimpinan_token}"},
            )
            assert list_a6.status_code == 200
            assert list_a6.json()["items"][0]["phone_number"] is None

            # 6. A3 PATCH & soft DELETE pada warga NGR-01
            patch_a3 = await client.patch(
                f"/api/v1/residents/{r1['resident_id']}",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={"comm_category": "SMS_ONLY", "phone_number": "6281299009999"},
            )
            assert patch_a3.status_code == 200
            assert patch_a3.json()["comm_category"] == "SMS_ONLY"
            assert patch_a3.json()["wa_opt_in_status"] == "NOT_APPLICABLE"

            del_a3 = await client.delete(
                f"/api/v1/residents/{r1['resident_id']}",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
            )
            assert del_a3.status_code == 200
            assert del_a3.json()["is_active"] is False

            after_del = await client.get(
                "/api/v1/residents?search=Warga Uji NGR01",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert after_del.status_code == 200
            assert after_del.json()["total"] == 0
    finally:
        async with AsyncSessionLocal() as session:
            if created_assignment_ids:
                await session.execute(
                    delete(VolunteerAssignment).where(
                        VolunteerAssignment.assignment_id.in_(created_assignment_ids)
                    )
                )
            if created_resident_ids:
                await session.execute(
                    delete(Resident).where(Resident.resident_id.in_(created_resident_ids))
                )
            await session.commit()


@pytest.mark.asyncio
async def test_resident_csv_export_and_import() -> None:
    """Memastikan GET /residents/export.csv dan POST /residents/import berjalan sesuai RBAC & validasi baris."""
    imported_names = ["CSV Warga Valid 1", "CSV Warga Valid 2"]

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            nagari_a3_token = await _login(client, "nagari_indarung")
            pimpinan_token = await _login(client, "pimpinan_mitra")

            # 1. Import CSV campuran (2 valid NGR-01, 1 kategori salah, 1 lintas nagari NGR-02 untuk A3)
            csv_content = "\n".join(
                [
                    "nagari_id,dusun_name,full_name,comm_category,phone_number,is_vulnerable,vulnerability_type,notes",
                    "NGR-01,Dusun CSV,CSV Warga Valid 1,WHATSAPP,6281377770001,true,LANSIA,Impor uji 1",
                    "NGR-01,Dusun CSV,CSV Warga Valid 2,NO_PHONE,,true,TANPA_PONSEL,Impor uji 2",
                    "NGR-01,Dusun CSV,CSV Warga Invalid Kategori,TELEGRAM,6281377770002,false,,Gagal kategori",
                    "NGR-02,Dusun Luar,CSV Lintas Nagari,NO_PHONE,,false,,Ditolak scope A3",
                ]
            )
            import_res = await client.post(
                "/api/v1/residents/import",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                files={"file": ("residents_be12.csv", csv_content.encode("utf-8"), "text/csv")},
            )
            assert import_res.status_code == 200
            body = import_res.json()
            assert body["total_rows"] == 4
            assert body["imported_count"] == 2
            assert body["skipped_count"] == 2
            assert len(body["errors"]) == 2

            # 2. Export CSV sesuai filter (A3 mendapat phone_number)
            export_a3 = await client.get(
                "/api/v1/residents/export.csv?search=CSV Warga Valid",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
            )
            assert export_a3.status_code == 200
            assert "text/csv" in export_a3.headers["content-type"]
            rows_a3 = list(csv.DictReader(io.StringIO(export_a3.text.lstrip("\ufeff"))))
            assert len(rows_a3) == 2
            wa_row = next(r for r in rows_a3 if r["full_name"] == "CSV Warga Valid 1")
            assert wa_row["phone_number"] == "6281377770001"

            # 3. Export CSV untuk A6 harus mengosongkan phone_number
            export_a6 = await client.get(
                "/api/v1/residents/export.csv?search=CSV Warga Valid 1",
                headers={"Authorization": f"Bearer {pimpinan_token}"},
            )
            assert export_a6.status_code == 200
            rows_a6 = list(csv.DictReader(io.StringIO(export_a6.text.lstrip("\ufeff"))))
            assert len(rows_a6) == 1
            assert rows_a6[0]["phone_number"] == ""
    finally:
        async with AsyncSessionLocal() as session:
            await session.execute(
                delete(Resident).where(Resident.full_name.in_(imported_names))
            )
            await session.commit()


@pytest.mark.asyncio
async def test_critical_asset_and_volunteer_assignment_crud() -> None:
    """Memastikan CRUD t_critical_asset dan t_volunteer_assignment termasuk dropdown relawan dan validasi."""
    created_asset_ids: list[int] = []
    created_resident_ids: list[int] = []
    created_assignment_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            admin_token = await _login(client, "admin_siagadas")
            nagari_a3_token = await _login(client, "nagari_indarung")
            koord_token = await _login(client, "koord_relawan")
            pusdalops_token = await _login(client, "pusdalops")

            # --- Critical Assets ---
            asset_res = await client.post(
                "/api/v1/critical-assets",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "asset_name": "Jembatan Uji BE12",
                    "asset_category": "JEMBATAN",
                    "latitude": -0.9545,
                    "longitude": 100.461,
                    "capacity": 50,
                    "notes": "Aset uji",
                },
            )
            assert asset_res.status_code == 201
            asset = asset_res.json()
            created_asset_ids.append(asset["asset_id"])

            list_asset = await client.get(
                "/api/v1/critical-assets?nagari_id=NGR-01&asset_category=JEMBATAN&search=Jembatan Uji",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert list_asset.status_code == 200
            assert list_asset.json()["total"] == 1

            patch_asset = await client.patch(
                f"/api/v1/critical-assets/{asset['asset_id']}",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={"capacity": 75, "notes": None},
            )
            assert patch_asset.status_code == 200
            assert patch_asset.json()["capacity"] == 75
            assert patch_asset.json()["notes"] is None

            # A1 tidak boleh create/delete aset kritis
            forbid_asset = await client.post(
                "/api/v1/critical-assets",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "asset_name": "Ilegal",
                    "asset_category": "LAINNYA",
                    "latitude": -0.95,
                    "longitude": 100.46,
                },
            )
            assert forbid_asset.status_code == 403

            del_asset = await client.delete(
                f"/api/v1/critical-assets/{asset['asset_id']}",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
            )
            assert del_asset.status_code == 200
            assert del_asset.json()["is_active"] is False

            # --- Volunteer Assignments ---
            vol_list = await client.get(
                "/api/v1/volunteer-assignments/volunteers?nagari_id=NGR-01",
                headers={"Authorization": f"Bearer {koord_token}"},
            )
            assert vol_list.status_code == 200
            volunteers = vol_list.json()["items"]
            relawan_item = next(v for v in volunteers if v["username"] == "relawan_indarung")

            # Buat warga NGR-01 dan NGR-02 untuk uji penugasan
            r1_res = await client.post(
                "/api/v1/residents",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "dusun_name": "Dusun Relawan",
                    "full_name": "Warga Dampingan Uji",
                    "comm_category": "NO_PHONE",
                    "is_vulnerable": True,
                    "vulnerability_type": "DISABILITAS",
                },
            )
            assert r1_res.status_code == 201
            r1_id = r1_res.json()["resident_id"]
            created_resident_ids.append(r1_id)

            r2_res = await client.post(
                "/api/v1/residents",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "nagari_id": "NGR-02",
                    "dusun_name": "Dusun Luar",
                    "full_name": "Warga Luar NGR02",
                    "comm_category": "NO_PHONE",
                },
            )
            assert r2_res.status_code == 201
            r2_id = r2_res.json()["resident_id"]
            created_resident_ids.append(r2_id)

            # Penduduk lintas nagari ditolak 400
            mismatch_res = await client.post(
                "/api/v1/volunteer-assignments",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "volunteer_user_id": relawan_item["user_id"],
                    "resident_id": r2_id,
                    "priority_level": 1,
                },
            )
            assert mismatch_res.status_code == 400

            # A4_KOORD membuat & memperbarui prioritas penugasan
            assign_res = await client.post(
                "/api/v1/volunteer-assignments",
                headers={"Authorization": f"Bearer {koord_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "volunteer_user_id": relawan_item["user_id"],
                    "resident_id": r1_id,
                    "priority_level": 1,
                    "notes": "Prioritas tinggi kursi roda",
                },
            )
            assert assign_res.status_code == 201
            assign_id = assign_res.json()["assignment_id"]
            created_assignment_ids.append(assign_id)

            # Duplikat aktif ditolak 409
            dup_res = await client.post(
                "/api/v1/volunteer-assignments",
                headers={"Authorization": f"Bearer {koord_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "volunteer_user_id": relawan_item["user_id"],
                    "resident_id": r1_id,
                    "priority_level": 2,
                },
            )
            assert dup_res.status_code == 409

            patch_assign = await client.patch(
                f"/api/v1/volunteer-assignments/{assign_id}",
                headers={"Authorization": f"Bearer {koord_token}"},
                json={"priority_level": 2},
            )
            assert patch_assign.status_code == 200
            assert patch_assign.json()["priority_level"] == 2

            # A4_KOORD hanya memiliki hak CRU (bukan D) -> 403 saat DELETE
            forbid_del = await client.delete(
                f"/api/v1/volunteer-assignments/{assign_id}",
                headers={"Authorization": f"Bearer {koord_token}"},
            )
            assert forbid_del.status_code == 403

            # A3 memiliki hak CRUD -> berhasil soft delete
            del_assign = await client.delete(
                f"/api/v1/volunteer-assignments/{assign_id}",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
            )
            assert del_assign.status_code == 200
            assert del_assign.json()["is_active"] is False
    finally:
        async with AsyncSessionLocal() as session:
            if created_assignment_ids:
                await session.execute(
                    delete(VolunteerAssignment).where(
                        VolunteerAssignment.assignment_id.in_(created_assignment_ids)
                    )
                )
            if created_resident_ids:
                await session.execute(
                    delete(Resident).where(Resident.resident_id.in_(created_resident_ids))
                )
            if created_asset_ids:
                await session.execute(
                    delete(CriticalAsset).where(CriticalAsset.asset_id.in_(created_asset_ids))
                )
            await session.commit()
