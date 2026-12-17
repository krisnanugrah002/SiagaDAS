from datetime import datetime, timedelta, timezone
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import Alert, AssemblyPoint, EvacuationRoute


async def _login(client: AsyncClient, username: str) -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": "SiagaDAS2026!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_assembly_point_and_evacuation_route_crud_and_rbac() -> None:
    """Memastikan CRUD t_assembly_point & t_evacuation_route, validasi GeoJSON, version_no, 409 conflict, & RBAC."""
    created_ap_ids: list[int] = []
    created_route_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            admin_token = await _login(client, "admin_siagadas")
            pusdalops_token = await _login(client, "pusdalops")
            nagari_a3_token = await _login(client, "nagari_indarung")

            # 1. A3 membuat titik kumpul di NGR-01 (dan ditolak 403 di NGR-02)
            ap1_res = await client.post(
                "/api/v1/assembly-points",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "point_name": "Titik Kumpul Uji BE13",
                    "address_desc": "Jl. Uji Evakuasi No. 10",
                    "latitude": -0.9525,
                    "longitude": 100.464,
                    "capacity": 250,
                },
            )
            assert ap1_res.status_code == 201
            ap1 = ap1_res.json()
            created_ap_ids.append(ap1["assembly_point_id"])
            assert "maps/search/?api=1" in ap1["gmaps_search_url"]
            assert "travelmode=walking" in ap1["gmaps_dir_url"]

            cross_ap = await client.post(
                "/api/v1/assembly-points",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={
                    "nagari_id": "NGR-02",
                    "point_name": "Lintas Nagari",
                    "latitude": -0.952,
                    "longitude": 100.435,
                },
            )
            assert cross_ap.status_code == 403

            # A7 membuat titik kumpul di NGR-02 untuk uji mismatch nagari
            ap2_res = await client.post(
                "/api/v1/assembly-points",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "nagari_id": "NGR-02",
                    "point_name": "Titik Kumpul NGR02 Uji",
                    "latitude": -0.952,
                    "longitude": 100.435,
                },
            )
            assert ap2_res.status_code == 201
            ap2_id = ap2_res.json()["assembly_point_id"]
            created_ap_ids.append(ap2_id)

            # A1 bisa READ tapi ditolak 403 saat CREATE
            list_a1 = await client.get(
                "/api/v1/assembly-points?nagari_id=NGR-01&search=Titik Kumpul Uji BE13",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert list_a1.status_code == 200
            assert list_a1.json()["total"] == 1

            forbid_a1 = await client.post(
                "/api/v1/assembly-points",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "point_name": "Ilegal A1",
                    "latitude": -0.95,
                    "longitude": 100.46,
                },
            )
            assert forbid_a1.status_code == 403

            # 2. Validasi GeoJSON & mismatch nagari pada jalur evakuasi
            bad_geojson = await client.post(
                "/api/v1/evacuation-routes",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "assembly_point_id": ap1["assembly_point_id"],
                    "route_name": "GeoJSON Invalid",
                    "geojson_geom": {"type": "LineString", "coordinates": [[100.46, -0.95]]},
                },
            )
            assert bad_geojson.status_code == 400

            mismatch_route = await client.post(
                "/api/v1/evacuation-routes",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "assembly_point_id": ap2_id,
                    "route_name": "Mismatch Nagari",
                    "geojson_geom": {
                        "type": "LineString",
                        "coordinates": [[100.46, -0.955], [100.464, -0.9525]],
                    },
                },
            )
            assert mismatch_route.status_code == 400

            # 3. Buat jalur evakuasi valid, cek filter condition_status & version_no increment
            route_res = await client.post(
                "/api/v1/evacuation-routes",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={
                    "nagari_id": "NGR-01",
                    "assembly_point_id": ap1["assembly_point_id"],
                    "route_name": "Jalur Uji BE13",
                    "geojson_geom": {
                        "type": "LineString",
                        "coordinates": [[100.461, -0.9555], [100.464, -0.9525]],
                    },
                    "length_meters": 450.5,
                    "estimated_minutes": 6,
                    "condition_status": "PERLU_PERBAIKAN",
                },
            )
            assert route_res.status_code == 201
            route = route_res.json()
            created_route_ids.append(route["route_id"])
            assert route["version_no"] == 1
            assert route["condition_status"] == "PERLU_PERBAIKAN"

            # 4. Hapus titik kumpul saat masih ada jalur aktif ditolak 409 CONFLICT
            conflict_del = await client.delete(
                f"/api/v1/assembly-points/{ap1['assembly_point_id']}",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
            )
            assert conflict_del.status_code == 409

            # 5. Update jalur menaikkan version_no (+1)
            patch_route = await client.patch(
                f"/api/v1/evacuation-routes/{route['route_id']}",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
                json={"condition_status": "TERPUTUS", "estimated_minutes": 15},
            )
            assert patch_route.status_code == 200
            assert patch_route.json()["version_no"] == 2
            assert patch_route.json()["condition_status"] == "TERPUTUS"

            # 6. Soft delete jalur dulu, lalu titik kumpul berhasil di-soft-delete
            del_route = await client.delete(
                f"/api/v1/evacuation-routes/{route['route_id']}",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
            )
            assert del_route.status_code == 200
            assert del_route.json()["is_active"] is False

            del_ap = await client.delete(
                f"/api/v1/assembly-points/{ap1['assembly_point_id']}",
                headers={"Authorization": f"Bearer {nagari_a3_token}"},
            )
            assert del_ap.status_code == 200
            assert del_ap.json()["is_active"] is False
    finally:
        async with AsyncSessionLocal() as session:
            if created_route_ids:
                await session.execute(
                    delete(EvacuationRoute).where(EvacuationRoute.route_id.in_(created_route_ids))
                )
            if created_ap_ids:
                await session.execute(
                    delete(AssemblyPoint).where(AssemblyPoint.assembly_point_id.in_(created_ap_ids))
                )
            await session.commit()


@pytest.mark.asyncio
async def test_public_nagari_endpoint_without_auth_and_privacy() -> None:
    """Memastikan GET /api/v1/public/nagari/{nagari_slug} dapat diakses tanpa JWT, aman dari PII t_user, dan memfilter status alert."""
    created_alert_ids: list[int] = []
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Akses tanpa token saat tidak ada alert aktif (atau kondisi baseline)
            not_found = await client.get("/api/v1/public/nagari/nagari-fiktif")
            assert not_found.status_code == 404

            # Pastikan tidak ada alert uji tertinggal & uji perilaku status PENDING vs CONFIRMED
            now = datetime.now(timezone.utc)
            async with AsyncSessionLocal() as session:
                pending_alert = Alert(
                    das_id="DAS1",
                    nagari_id="NGR-01",
                    alert_level="SIAGA",
                    source_type="MULTI_SENSOR",
                    confirmation_status="PENDING",
                    validation_summary={"message": "Pending 90 detik belum boleh tampil publik"},
                    confirmation_deadline_at=now + timedelta(seconds=90),
                    cap_identifier=f"CAP-BE13-PEND-{uuid.uuid4().hex[:8]}",
                    is_false_alarm=False,
                    triggered_at=now,
                )
                cancelled_alert = Alert(
                    das_id="DAS1",
                    nagari_id="NGR-01",
                    alert_level="AWAS",
                    source_type="CONFIRMED" if False else "MANUAL",
                    confirmation_status="CANCELLED_FALSE_ALARM",
                    validation_summary={"message": "Alarm palsu sudah dibatalkan"},
                    cap_identifier=f"CAP-BE13-CANC-{uuid.uuid4().hex[:8]}",
                    is_false_alarm=True,
                    triggered_at=now,
                )
                session.add_all([pending_alert, cancelled_alert])
                await session.commit()
                await session.refresh(pending_alert)
                await session.refresh(cancelled_alert)
                created_alert_ids.extend([pending_alert.alert_id, cancelled_alert.alert_id])

            res_normal = await client.get("/api/v1/public/nagari/indarung")
            assert res_normal.status_code == 200
            data_normal = res_normal.json()
            assert data_normal["nagari_id"] == "NGR-01"
            assert data_normal["nagari_name"] == "Nagari Indarung"
            assert data_normal["das_name"] == "DAS Batang Arau"
            assert data_normal["current_status"] == "NORMAL"
            assert data_normal["active_alert"] is None
            assert len(data_normal["assembly_points"]) >= 2
            assert all("gmaps_dir_url" in ap and "gmaps_search_url" in ap for ap in data_normal["assembly_points"])
            assert len(data_normal["evacuation_routes"]) >= 2
            assert all(r["geojson_geom"]["type"] == "LineString" for r in data_normal["evacuation_routes"])

            # Hotline mencakup BPBD (global) & NGR-01 terurut display_order, tanpa nomor pribadi t_user
            categories = [h["category"] for h in data_normal["hotlines"]]
            assert "BPBD" in categories
            assert "WALI_NAGARI" in categories
            raw_text = res_normal.text
            assert "0811660100" not in raw_text

            # 2. Alert CONFIRMED AWAS langsung muncul di endpoint publik
            async with AsyncSessionLocal() as session:
                confirmed_alert = Alert(
                    das_id="DAS1",
                    nagari_id="NGR-01",
                    alert_level="AWAS",
                    source_type="MULTI_SENSOR",
                    confirmation_status="CONFIRMED",
                    validation_summary={"message": "Debit Batang Arau Indarung melewati ambang AWAS."},
                    cap_identifier=f"CAP-BE13-CONF-{uuid.uuid4().hex[:8]}",
                    is_false_alarm=False,
                    confirmed_at=now,
                    triggered_at=now,
                )
                session.add(confirmed_alert)
                await session.commit()
                await session.refresh(confirmed_alert)
                created_alert_ids.append(confirmed_alert.alert_id)

            res_awas = await client.get("/api/v1/public/nagari/indarung")
            assert res_awas.status_code == 200
            data_awas = res_awas.json()
            assert data_awas["current_status"] == "AWAS"
            assert data_awas["active_alert"] is not None
            assert data_awas["active_alert"]["alert_id"] == confirmed_alert.alert_id
            assert data_awas["active_alert"]["alert_level"] == "AWAS"
            assert "ambang AWAS" in data_awas["active_alert"]["message"]
    finally:
        async with AsyncSessionLocal() as session:
            if created_alert_ids:
                await session.execute(
                    delete(Alert).where(Alert.alert_id.in_(created_alert_ids))
                )
            await session.commit()
