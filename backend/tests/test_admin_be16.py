import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.security import hash_token
from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    Das,
    DeviceToken,
    EmergencyContact,
    Nagari,
    Role,
    Siren,
    Station,
    ThresholdVersion,
    User,
)


async def _login(client: AsyncClient, username: str, password: str = "SiagaDAS2026!") -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_users_and_roles_crud_reset_password_and_audit() -> None:
    """Memastikan CRUD t_user, update t_role, reset password, RBAC A7, dan pencatatan t_audit_log."""
    created_user_ids: list[int] = []
    created_audit_entities: list[tuple[str, str]] = []
    original_role_desc: str | None = None
    target_role_id: int | None = None

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            admin_token = await _login(client, "admin_siagadas")
            a1_token = await _login(client, "pusdalops")
            a2_token = await _login(client, "sensor_mgr")

            # 1. RBAC: non-A7 ditolak 403 untuk user_management
            for tok in (a1_token, a2_token):
                r_forbidden = await client.get(
                    "/api/v1/users",
                    headers={"Authorization": f"Bearer {tok}"},
                )
                assert r_forbidden.status_code == 403
                r_roles_forbidden = await client.get(
                    "/api/v1/roles",
                    headers={"Authorization": f"Bearer {tok}"},
                )
                assert r_roles_forbidden.status_code == 403

            # 2. List & PATCH Role (kemudian dikembalikan ke deskripsi awal di finally)
            roles_res = await client.get(
                "/api/v1/roles",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert roles_res.status_code == 200
            roles_items = roles_res.json()["items"]
            assert len(roles_items) >= 7
            a4_role = next(r for r in roles_items if r["role_code"] == "A4")
            target_role_id = a4_role["role_id"]
            original_role_desc = a4_role["description"]

            patch_role_res = await client.patch(
                f"/api/v1/roles/{target_role_id}",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"description": "Deskripsi sementara uji BE-16"},
            )
            assert patch_role_res.status_code == 200
            assert patch_role_res.json()["description"] == "Deskripsi sementara uji BE-16"
            created_audit_entities.append(("t_role", str(target_role_id)))

            # 3. Create User + Duplicate username rejected 409
            create_res = await client.post(
                "/api/v1/users",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "role_id": target_role_id,
                    "nagari_id": "NGR-01",
                    "username": "uji_be16_relawan",
                    "full_name": "Relawan Uji BE16",
                    "email": "uji.be16@siagadas.local",
                    "phone_number": "6281200001616",
                    "password": "PasswordAwal123!",
                    "agency_name": "Tim Siaga Nagari",
                },
            )
            assert create_res.status_code == 201, create_res.text
            created_user = create_res.json()
            user_id = created_user["user_id"]
            created_user_ids.append(user_id)
            created_audit_entities.append(("t_user", str(user_id)))
            assert created_user["das_id"] == "DAS1"
            assert created_user["role_code"] == "A4"

            dup_res = await client.post(
                "/api/v1/users",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "role_id": target_role_id,
                    "username": "uji_be16_relawan",
                    "full_name": "Duplikat",
                    "password": "PasswordAwal123!",
                },
            )
            assert dup_res.status_code == 409

            # 4. Update User
            patch_user_res = await client.patch(
                f"/api/v1/users/{user_id}",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"full_name": "Relawan Uji BE16 Updated", "das_id": None, "nagari_id": None},
            )
            assert patch_user_res.status_code == 200
            assert patch_user_res.json()["full_name"] == "Relawan Uji BE16 Updated"
            assert patch_user_res.json()["das_id"] is None
            assert patch_user_res.json()["nagari_id"] is None

            # 5. Reset password (auto-generate & verify login)
            reset_res = await client.post(
                f"/api/v1/users/{user_id}/reset-password",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert reset_res.status_code == 200
            reset_body = reset_res.json()
            assert reset_body["generated"] is True
            temp_pw = reset_body["temporary_password"]
            assert temp_pw and len(temp_pw) >= 8

            await _login(client, "uji_be16_relawan", password=temp_pw)

            # 6. Soft-deactivate user & verify login ditolak
            del_res = await client.delete(
                f"/api/v1/users/{user_id}",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert del_res.status_code == 200
            assert del_res.json()["is_active"] is False

            blocked_login = await client.post(
                "/api/v1/auth/login",
                json={"username": "uji_be16_relawan", "password": temp_pw},
            )
            assert blocked_login.status_code == 403

        async with AsyncSessionLocal() as session:
            audit_rows = (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.entity_name == "t_user",
                        AuditLog.entity_id == str(created_user_ids[0]),
                    )
                )
            ).scalars().all()
            action_types = {row.action_type for row in audit_rows}
            assert {
                "USER_CREATED",
                "USER_UPDATED",
                "USER_PASSWORD_RESET",
                "USER_DEACTIVATED",
            }.issubset(action_types)
            for row in audit_rows:
                if row.new_value:
                    assert "password_hash" not in row.new_value
                    assert "temporary_password" not in row.new_value
    finally:
        async with AsyncSessionLocal() as session:
            if target_role_id is not None:
                role_obj = await session.get(Role, target_role_id)
                if role_obj is not None:
                    role_obj.description = original_role_desc
            for ent_name, ent_id in created_audit_entities:
                await session.execute(
                    delete(AuditLog).where(
                        AuditLog.entity_name == ent_name,
                        AuditLog.entity_id == ent_id,
                    )
                )
            if created_user_ids:
                await session.execute(delete(User).where(User.user_id.in_(created_user_ids)))
            await session.commit()


@pytest.mark.asyncio
async def test_master_data_device_tokens_sirens_and_emergency_contacts() -> None:
    """Memastikan CRUD t_das, t_nagari, t_station, t_siren, t_device_token, t_emergency_contact & audit."""
    test_das_id = "DAST16"
    test_nagari_id = "NGR-T16"
    test_station_code = "TST16-01"
    test_siren_id = "SRN-T16"
    created_token_ids: list[int] = []
    created_contact_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            admin_token = await _login(client, "admin_siagadas")
            a1_token = await _login(client, "pusdalops")
            a3_token = await _login(client, "nagari_indarung")

            # 1. RBAC: A1 bisa baca master_data, A3 ditolak 403, non-A7 ditolak POST 403
            assert (
                await client.get("/api/v1/das", headers={"Authorization": f"Bearer {a1_token}"})
            ).status_code == 200
            assert (
                await client.get("/api/v1/das", headers={"Authorization": f"Bearer {a3_token}"})
            ).status_code == 403
            assert (
                await client.post(
                    "/api/v1/das",
                    headers={"Authorization": f"Bearer {a1_token}"},
                    json={"das_id": "X", "das_name": "X", "url_slug": "x"},
                )
            ).status_code == 403

            # 2. DAS CRUD
            das_res = await client.post(
                "/api/v1/das",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "das_id": test_das_id,
                    "das_name": "DAS Uji BE16",
                    "url_slug": "das-uji-be16",
                    "description": "DAS sementara uji BE16",
                },
            )
            assert das_res.status_code == 201, das_res.text

            assert (
                await client.patch(
                    f"/api/v1/das/{test_das_id}",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    json={"das_name": "DAS Uji BE16 Updated"},
                )
            ).status_code == 200

            # 3. Nagari CRUD
            nagari_res = await client.post(
                "/api/v1/nagaris",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "nagari_id": test_nagari_id,
                    "das_id": test_das_id,
                    "nagari_name": "Nagari Uji BE16",
                    "slug": "nagari-uji-be16",
                    "district_name": "Kec. Uji",
                    "pilot_cluster": 2,
                    "center_lat": -0.912345,
                    "center_lng": 100.412345,
                },
            )
            assert nagari_res.status_code == 201, nagari_res.text

            assert (
                await client.patch(
                    f"/api/v1/nagaris/{test_nagari_id}",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    json={"district_name": "Kec. Uji Updated"},
                )
            ).status_code == 200

            # 4. Station CRUD + Device Token Issue/Verify/Revoke
            station_res = await client.post(
                "/api/v1/stations",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "station_code": test_station_code,
                    "das_id": test_das_id,
                    "nagari_id": test_nagari_id,
                    "station_name": "Pos Uji BE16",
                    "position_zone": "HULU",
                    "pilot_cluster": 2,
                    "latitude": -0.915,
                    "longitude": 100.415,
                    "health_status": "ONLINE",
                    "battery_pct": 95.5,
                },
            )
            assert station_res.status_code == 201, station_res.text

            tok1_res = await client.post(
                "/api/v1/device-tokens",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "station_code": test_station_code,
                    "token_label": "Token Uji 1",
                },
            )
            assert tok1_res.status_code == 201, tok1_res.text
            tok1 = tok1_res.json()
            created_token_ids.append(tok1["token_id"])
            raw_token_1 = tok1["raw_token"]
            assert raw_token_1.startswith("sgd_")

            # Token berfungsi ke endpoint sensor config
            cfg_ok = await client.get(
                f"/api/v1/sensors/{test_station_code}/config",
                headers={"Authorization": f"Bearer {raw_token_1}"},
            )
            assert cfg_ok.status_code == 200

            # Terbitkan token kedua dengan revoke_existing=True -> token 1 otomatis dicabut
            tok2_res = await client.post(
                "/api/v1/device-tokens",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "station_code": test_station_code,
                    "token_label": "Token Uji 2",
                    "revoke_existing": True,
                },
            )
            assert tok2_res.status_code == 201
            tok2 = tok2_res.json()
            created_token_ids.append(tok2["token_id"])
            raw_token_2 = tok2["raw_token"]

            assert (
                await client.get(
                    f"/api/v1/sensors/{test_station_code}/config",
                    headers={"Authorization": f"Bearer {raw_token_1}"},
                )
            ).status_code == 401
            assert (
                await client.get(
                    f"/api/v1/sensors/{test_station_code}/config",
                    headers={"Authorization": f"Bearer {raw_token_2}"},
                )
            ).status_code == 200

            # Cabut token ke-2 secara eksplisit via /device-tokens/{id}/revoke lalu terbitkan ke-3
            rev_res = await client.post(
                f"/api/v1/device-tokens/{tok2['token_id']}/revoke",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert rev_res.status_code == 200
            assert rev_res.json()["is_active"] is False

            assert (
                await client.get(
                    f"/api/v1/sensors/{test_station_code}/config",
                    headers={"Authorization": f"Bearer {raw_token_2}"},
                )
            ).status_code == 401

            tok3_res = await client.post(
                "/api/v1/device-tokens",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"station_code": test_station_code, "token_label": "Token Uji 3"},
            )
            assert tok3_res.status_code == 201
            tok3 = tok3_res.json()
            created_token_ids.append(tok3["token_id"])
            raw_token_3 = tok3["raw_token"]

            # Soft-delete station -> otomatis mencabut token ke-3
            del_st = await client.delete(
                f"/api/v1/stations/{test_station_code}",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert del_st.status_code == 200
            assert del_st.json()["is_active"] is False

            assert (
                await client.get(
                    f"/api/v1/sensors/{test_station_code}/config",
                    headers={"Authorization": f"Bearer {raw_token_3}"},
                )
            ).status_code == 401

            # 5. Siren Master CRUD & Rotate Token
            siren_res = await client.post(
                "/api/v1/sirens",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "siren_id": test_siren_id,
                    "nagari_id": test_nagari_id,
                    "siren_name": "Sirene Uji BE16",
                    "siren_type": "SIRENE_FISIK",
                    "latitude": -0.916,
                    "longitude": 100.416,
                    "power_source": "HYBRID",
                },
            )
            assert siren_res.status_code == 201, siren_res.text
            siren_body = siren_res.json()
            assert siren_body["has_token"] is True
            assert siren_body["raw_token"] and siren_body["raw_token"].startswith("srn_")

            rot_res = await client.post(
                f"/api/v1/sirens/{test_siren_id}/rotate-token",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert rot_res.status_code == 200
            rotated_raw = rot_res.json()["raw_token"]
            assert rotated_raw != siren_body["raw_token"]

            async with AsyncSessionLocal() as session:
                siren_db = await session.get(Siren, test_siren_id)
                assert siren_db is not None
                assert siren_db.siren_token_hash == hash_token(rotated_raw)

            del_srn = await client.delete(
                f"/api/v1/sirens/{test_siren_id}",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert del_srn.status_code == 200
            assert del_srn.json()["is_active"] is False

            # 6. Emergency Contact CRUD + Akses Publik GET
            contact_res = await client.post(
                "/api/v1/emergency-contacts",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "nagari_id": test_nagari_id,
                    "label": "Posko Darurat Uji BE16",
                    "phone_number": "0751-998877",
                    "category": "BPBD",
                    "display_order": 1,
                },
            )
            assert contact_res.status_code == 201, contact_res.text
            contact_id = contact_res.json()["contact_id"]
            created_contact_ids.append(contact_id)
            assert contact_res.json()["das_id"] == test_das_id

            # Publik tanpa Authorization header bisa membaca
            pub_get = await client.get(f"/api/v1/emergency-contacts?nagari_id={test_nagari_id}")
            assert pub_get.status_code == 200
            assert pub_get.json()["total"] == 1

            # Soft-deactivate -> hilang dari daftar publik default, masih muncul bila include_inactive=true
            del_contact = await client.delete(
                f"/api/v1/emergency-contacts/{contact_id}",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert del_contact.status_code == 200
            assert del_contact.json()["is_active"] is False

            pub_after = await client.get(f"/api/v1/emergency-contacts?nagari_id={test_nagari_id}")
            assert pub_after.status_code == 200
            assert pub_after.json()["total"] == 0

            admin_with_inactive = await client.get(
                f"/api/v1/emergency-contacts?nagari_id={test_nagari_id}&include_inactive=true"
            )
            assert admin_with_inactive.status_code == 200
            assert admin_with_inactive.json()["total"] == 1

            # Soft-deactivate Nagari & DAS
            assert (
                await client.delete(
                    f"/api/v1/nagaris/{test_nagari_id}",
                    headers={"Authorization": f"Bearer {admin_token}"},
                )
            ).json()["is_active"] is False
            assert (
                await client.delete(
                    f"/api/v1/das/{test_das_id}",
                    headers={"Authorization": f"Bearer {admin_token}"},
                )
            ).json()["is_active"] is False

        async with AsyncSessionLocal() as session:
            audit_rows = (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.entity_id.in_(
                            [
                                test_das_id,
                                test_nagari_id,
                                test_station_code,
                                test_siren_id,
                                *[str(tid) for tid in created_token_ids],
                                *[str(cid) for cid in created_contact_ids],
                            ]
                        )
                    )
                )
            ).scalars().all()
            actions = {r.action_type for r in audit_rows}
            assert {
                "DAS_CREATED",
                "DAS_UPDATED",
                "DAS_DEACTIVATED",
                "NAGARI_CREATED",
                "NAGARI_UPDATED",
                "NAGARI_DEACTIVATED",
                "STATION_CREATED",
                "STATION_DEACTIVATED",
                "DEVICE_TOKEN_ISSUED",
                "DEVICE_TOKEN_REVOKED",
                "SIREN_CREATED",
                "SIREN_TOKEN_ROTATED",
                "SIREN_DEACTIVATED",
                "EMERGENCY_CONTACT_CREATED",
                "EMERGENCY_CONTACT_DEACTIVATED",
            }.issubset(actions)
    finally:
        async with AsyncSessionLocal() as session:
            audit_ids = [
                test_das_id,
                test_nagari_id,
                test_station_code,
                test_siren_id,
                *[str(tid) for tid in created_token_ids],
                *[str(cid) for cid in created_contact_ids],
            ]
            await session.execute(delete(AuditLog).where(AuditLog.entity_id.in_(audit_ids)))
            if created_contact_ids:
                await session.execute(
                    delete(EmergencyContact).where(EmergencyContact.contact_id.in_(created_contact_ids))
                )
            if created_token_ids:
                await session.execute(delete(DeviceToken).where(DeviceToken.token_id.in_(created_token_ids)))
            await session.execute(delete(Siren).where(Siren.siren_id == test_siren_id))
            await session.execute(delete(Station).where(Station.station_code == test_station_code))
            await session.execute(delete(Nagari).where(Nagari.nagari_id == test_nagari_id))
            await session.execute(delete(Das).where(Das.das_id == test_das_id))
            await session.commit()


@pytest.mark.asyncio
async def test_threshold_versioning_supersedes_old_and_allows_optional_refs() -> None:
    """Memastikan versi ambang baru menandai versi lama SUPERSEDED, dpu/bmkg opsional, dan tercatat ke audit."""
    test_das_id = "DASTH6"
    test_nagari_id = "NGR-TH16"
    test_station_code = "TST-TH01"
    created_threshold_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            admin_token = await _login(client, "admin_siagadas")
            a1_token = await _login(client, "pusdalops")
            a6_token = await _login(client, "pimpinan_mitra")
            a3_token = await _login(client, "nagari_indarung")

            assert (
                await client.post(
                    "/api/v1/das",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    json={"das_id": test_das_id, "das_name": "DAS TH16", "url_slug": "das-th16"},
                )
            ).status_code == 201
            assert (
                await client.post(
                    "/api/v1/nagaris",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    json={
                        "nagari_id": test_nagari_id,
                        "das_id": test_das_id,
                        "nagari_name": "Nagari TH16",
                        "slug": "nagari-th16",
                        "district_name": "Kec. TH16",
                    },
                )
            ).status_code == 201
            assert (
                await client.post(
                    "/api/v1/stations",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    json={
                        "station_code": test_station_code,
                        "das_id": test_das_id,
                        "nagari_id": test_nagari_id,
                        "station_name": "Stasiun Threshold Uji",
                        "position_zone": "HULU",
                        "latitude": -0.92,
                        "longitude": 100.42,
                    },
                )
            ).status_code == 201

            # RBAC: A1 & A6 bisa read thresholds, A3 ditolak 403, A1 ditolak create 403
            assert (
                await client.get("/api/v1/thresholds", headers={"Authorization": f"Bearer {a1_token}"})
            ).status_code == 200
            assert (
                await client.get("/api/v1/thresholds", headers={"Authorization": f"Bearer {a6_token}"})
            ).status_code == 200
            assert (
                await client.get("/api/v1/thresholds", headers={"Authorization": f"Bearer {a3_token}"})
            ).status_code == 403

            # Validasi urutan ambang: waspada > siaga ditolak 400
            bad_order = await client.post(
                "/api/v1/thresholds",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "station_code": test_station_code,
                    "waspada_rain_mm": 50,
                    "siaga_rain_mm": 30,
                    "awas_rain_mm": 70,
                    "waspada_water_cm": 120,
                    "siaga_water_cm": 180,
                    "awas_water_cm": 250,
                    "change_reason": "Uji validasi urutan",
                },
            )
            assert bad_order.status_code == 400

            # 1. Buat v1 DRAFT tanpa dpu_approval_ref dan bmkg_approval_ref (opsional)
            v1_res = await client.post(
                "/api/v1/thresholds",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "station_code": test_station_code,
                    "waspada_rain_mm": 20,
                    "siaga_rain_mm": 35,
                    "awas_rain_mm": 50,
                    "waspada_water_cm": 120,
                    "siaga_water_cm": 180,
                    "awas_water_cm": 250,
                    "change_reason": "Versi awal tanpa ref DPU/BMKG",
                },
            )
            assert v1_res.status_code == 201, v1_res.text
            v1 = v1_res.json()
            created_threshold_ids.append(v1["threshold_version_id"])
            assert v1["version_no"] == 1
            assert v1["approval_status"] == "DRAFT"
            assert v1["is_active"] is False
            assert v1["dpu_approval_ref"] is None
            assert v1["bmkg_approval_ref"] is None

            # Update DRAFT v1 sebelum aktivasi
            v1_patch = await client.patch(
                f"/api/v1/thresholds/{v1['threshold_version_id']}",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"awas_water_cm": 260, "change_reason": "Penyesuaian TMA Awas v1"},
            )
            assert v1_patch.status_code == 200
            assert v1_patch.json()["awas_water_cm"] == 260.0

            # Aktivasi v1
            v1_act = await client.post(
                f"/api/v1/thresholds/{v1['threshold_version_id']}/activate",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert v1_act.status_code == 200, v1_act.text
            assert v1_act.json()["activated"]["approval_status"] == "APPROVED"
            assert v1_act.json()["activated"]["is_active"] is True
            assert v1_act.json()["superseded_version_ids"] == []

            # Versi APPROVED tidak boleh di-PATCH langsung -> 409
            assert (
                await client.patch(
                    f"/api/v1/thresholds/{v1['threshold_version_id']}",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    json={"awas_water_cm": 270},
                )
            ).status_code == 409

            # 2. Buat v2 langsung aktif (dengan ref opsional) -> otomatis menandai v1 SUPERSEDED
            v2_res = await client.post(
                "/api/v1/thresholds",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "station_code": test_station_code,
                    "waspada_rain_mm": 22,
                    "siaga_rain_mm": 38,
                    "awas_rain_mm": 55,
                    "waspada_water_cm": 130,
                    "siaga_water_cm": 200,
                    "awas_water_cm": 280,
                    "dpu_approval_ref": "DPU-SUMBAR/2026/09",
                    "bmkg_approval_ref": "BMKG-PDG/2026/11",
                    "change_reason": "Kalibrasi musim penghujan",
                    "activate_immediately": True,
                },
            )
            assert v2_res.status_code == 201, v2_res.text
            v2 = v2_res.json()
            created_threshold_ids.append(v2["threshold_version_id"])
            assert v2["version_no"] == 2
            assert v2["approval_status"] == "APPROVED"
            assert v2["is_active"] is True
            assert v2["dpu_approval_ref"] == "DPU-SUMBAR/2026/09"
            assert v2["bmkg_approval_ref"] == "BMKG-PDG/2026/11"

            # Pastikan histori v1 tidak dihapus & berstatus SUPERSEDED
            list_res = await client.get(
                f"/api/v1/thresholds?station_code={test_station_code}",
                headers={"Authorization": f"Bearer {a1_token}"},
            )
            assert list_res.status_code == 200
            versions = list_res.json()["items"]
            assert len(versions) == 2
            by_ver = {item["version_no"]: item for item in versions}
            assert by_ver[1]["approval_status"] == "SUPERSEDED"
            assert by_ver[1]["is_active"] is False
            assert by_ver[1]["effective_to"] is not None
            assert by_ver[2]["approval_status"] == "APPROVED"
            assert by_ver[2]["is_active"] is True

        async with AsyncSessionLocal() as session:
            audit_rows = (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.entity_name == "t_threshold_version",
                        AuditLog.entity_id.in_([str(tid) for tid in created_threshold_ids]),
                    )
                )
            ).scalars().all()
            actions = {row.action_type for row in audit_rows}
            assert {
                "THRESHOLD_CREATED",
                "THRESHOLD_UPDATED",
                "THRESHOLD_ACTIVATED",
                "THRESHOLD_SUPERSEDED",
            }.issubset(actions)
    finally:
        async with AsyncSessionLocal() as session:
            ent_ids = [
                test_das_id,
                test_nagari_id,
                test_station_code,
                *[str(tid) for tid in created_threshold_ids],
            ]
            await session.execute(delete(AuditLog).where(AuditLog.entity_id.in_(ent_ids)))
            if created_threshold_ids:
                await session.execute(
                    delete(ThresholdVersion).where(
                        ThresholdVersion.threshold_version_id.in_(created_threshold_ids)
                    )
                )
            await session.execute(delete(Station).where(Station.station_code == test_station_code))
            await session.execute(delete(Nagari).where(Nagari.nagari_id == test_nagari_id))
            await session.execute(delete(Das).where(Das.das_id == test_das_id))
            await session.commit()
