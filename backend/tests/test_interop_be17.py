from datetime import datetime, timezone
import uuid
import xml.etree.ElementTree as ET

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import Alert, AuditLog


async def _login(client: AsyncClient, username: str) -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": "SiagaDAS2026!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_audit_logs_readonly_pagination_and_rbac() -> None:
    """Memastikan /api/v1/audit-logs bersifat read-only, mendukung pagination/filter, dan khusus A7."""
    created_audit_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncSessionLocal() as session:
            marker = f"BE17_ENTITY_{uuid.uuid4().hex[:8]}"
            log1 = AuditLog(
                actor_label="admin_siagadas (A7)",
                action_type="BE17_TEST_CREATE",
                entity_name="t_threshold_version",
                entity_id=marker,
                new_value={"test": 1},
                created_at=datetime.now(timezone.utc),
            )
            log2 = AuditLog(
                actor_label="admin_siagadas (A7)",
                action_type="BE17_TEST_ACTIVATE",
                entity_name="t_threshold_version",
                entity_id=marker,
                old_value={"is_active": False},
                new_value={"is_active": True},
                created_at=datetime.now(timezone.utc),
            )
            session.add_all([log1, log2])
            await session.commit()
            await session.refresh(log1)
            await session.refresh(log2)
            created_audit_ids.extend([log1.audit_id, log2.audit_id])

        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            admin_token = await _login(client, "admin_siagadas")
            pusdalops_token = await _login(client, "pusdalops")
            pimpinan_token = await _login(client, "pimpinan_mitra")

            # A1 & A6 ditolak 403 sesuai RBAC_MATRIX
            for token in (pusdalops_token, pimpinan_token):
                forbid = await client.get(
                    "/api/v1/audit-logs",
                    headers={"Authorization": f"Bearer {token}"},
                )
                assert forbid.status_code == 403

            # A7 baca dengan filter & pagination
            res_p1 = await client.get(
                f"/api/v1/audit-logs?entity_name=t_threshold_version&search={marker}&limit=1&offset=0",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert res_p1.status_code == 200
            body_p1 = res_p1.json()
            assert body_p1["total"] == 2
            assert len(body_p1["items"]) == 1

            res_p2 = await client.get(
                f"/api/v1/audit-logs?entity_name=t_threshold_version&search={marker}&limit=1&offset=1",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert res_p2.status_code == 200
            assert len(res_p2.json()["items"]) == 1
            assert res_p2.json()["items"][0]["audit_id"] != body_p1["items"][0]["audit_id"]

            # Pastikan tidak ada operasi POST/PUT/PATCH/DELETE (immutable)
            for method in ("POST", "PUT", "PATCH", "DELETE"):
                target = "/api/v1/audit-logs" if method == "POST" else f"/api/v1/audit-logs/{log1.audit_id}"
                res_mut = await client.request(
                    method,
                    target,
                    headers={"Authorization": f"Bearer {admin_token}"},
                )
                assert res_mut.status_code in (404, 405)
    finally:
        async with AsyncSessionLocal() as session:
            if created_audit_ids:
                await session.execute(
                    delete(AuditLog).where(AuditLog.audit_id.in_(created_audit_ids))
                )
            await session.commit()


@pytest.mark.asyncio
async def test_interop_cap_xml_json_and_geojson_for_a6() -> None:
    """Memastikan ekspor CAP XML/JSON v1.2 dan GeoJSON RFC 7946 valid untuk mitra BMKG/DPU (A6)."""
    created_alert_ids: list[int] = []
    cap_ns = "{urn:oasis:names:tc:emergency:cap:1.2}"

    transport = ASGITransport(app=app)
    try:
        now = datetime.now(timezone.utc)
        async with AsyncSessionLocal() as session:
            a1 = Alert(
                das_id="DAS1",
                nagari_id="NGR-01",
                alert_level="AWAS",
                source_type="MULTI_SENSOR",
                confirmation_status="CONFIRMED",
                validation_summary={"message": "Debit Batang Arau melampaui batas AWAS."},
                cap_identifier=f"CAP-BE17-ALR-{uuid.uuid4().hex[:8]}",
                is_false_alarm=False,
                confirmed_at=now,
                triggered_at=now,
            )
            a2 = Alert(
                das_id="DAS1",
                nagari_id="NGR-01",
                alert_level="SIAGA",
                source_type="MULTI_SENSOR",
                confirmation_status="CANCELLED_FALSE_ALARM",
                validation_summary={"false_alarm_reason": "Koreksi pembacaan alat."},
                cap_identifier=f"CAP-BE17-CNC-{uuid.uuid4().hex[:8]}",
                is_false_alarm=True,
                confirmed_at=now,
                resolved_at=now,
                triggered_at=now,
            )
            session.add_all([a1, a2])
            await session.commit()
            await session.refresh(a1)
            await session.refresh(a2)
            created_alert_ids.extend([a1.alert_id, a2.alert_id])

        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            pimpinan_token = await _login(client, "pimpinan_mitra")
            nagari_a3_token = await _login(client, "nagari_indarung")

            # A3 ditolak 403 pada endpoint interop mitra A6
            for ep in (
                "/api/v1/interop/cap.json",
                "/api/v1/interop/cap.xml",
                "/api/v1/interop/geojson",
            ):
                forbid = await client.get(
                    ep,
                    headers={"Authorization": f"Bearer {nagari_a3_token}"},
                )
                assert forbid.status_code == 403

            # 1. Single CAP XML + parsing standar XML
            single_xml_res = await client.get(
                f"/api/v1/interop/cap/{a1.alert_id}.xml",
                headers={"Authorization": f"Bearer {pimpinan_token}"},
            )
            assert single_xml_res.status_code == 200
            assert "application/cap+xml" in single_xml_res.headers["content-type"]
            root = ET.fromstring(single_xml_res.text)
            assert root.tag == f"{cap_ns}alert"
            assert root.findtext(f"{cap_ns}identifier") == a1.cap_identifier
            assert root.findtext(f"{cap_ns}msgType") == "Alert"
            info_el = root.find(f"{cap_ns}info")
            assert info_el is not None
            assert info_el.findtext(f"{cap_ns}urgency") == "Immediate"
            assert info_el.findtext(f"{cap_ns}severity") == "Extreme"
            assert info_el.findtext(f"{cap_ns}certainty") == "Observed"

            # 2. CAP XML Feed untuk DAS1
            feed_xml_res = await client.get(
                "/api/v1/interop/cap.xml?das_id=DAS1",
                headers={"Authorization": f"Bearer {pimpinan_token}"},
            )
            assert feed_xml_res.status_code == 200
            feed_root = ET.fromstring(feed_xml_res.text)
            assert feed_root.tag == f"{cap_ns}alerts"
            assert len(feed_root.findall(f"{cap_ns}alert")) >= 2

            # 3. Single & Feed CAP JSON (cek juga msgType=Cancel untuk alarm palsu)
            single_cancel_json = await client.get(
                f"/api/v1/interop/cap/{a2.alert_id}.json",
                headers={"Authorization": f"Bearer {pimpinan_token}"},
            )
            assert single_cancel_json.status_code == 200
            cancel_obj = single_cancel_json.json()
            assert cancel_obj["msgType"] == "Cancel"
            assert "references" in cancel_obj
            assert cancel_obj["info"][0]["event"] == "Banjir Bandang"

            feed_json_res = await client.get(
                "/api/v1/interop/cap.json?das_id=DAS1&alert_level=AWAS",
                headers={"Authorization": f"Bearer {pimpinan_token}"},
            )
            assert feed_json_res.status_code == 200
            assert feed_json_res.json()["spec_version"] == "CAP-1.2"
            assert any(item["identifier"] == a1.cap_identifier for item in feed_json_res.json()["alerts"])

            # 4. GeoJSON FeatureCollection RFC 7946 (all & layer=routes)
            geo_all = await client.get(
                "/api/v1/interop/geojson?layer=all&das_id=DAS1",
                headers={"Authorization": f"Bearer {pimpinan_token}"},
            )
            assert geo_all.status_code == 200
            geo_data = geo_all.json()
            assert geo_data["type"] == "FeatureCollection"
            assert geo_data["total_features"] == len(geo_data["features"])
            layers_present = {f["properties"]["layer"] for f in geo_data["features"]}
            assert {"routes", "assembly_points", "stations", "critical_assets"}.issubset(layers_present)

            for feat in geo_data["features"]:
                assert feat["type"] == "Feature"
                assert feat["geometry"]["type"] in ("Point", "LineString", "MultiLineString")

            geo_routes = await client.get(
                "/api/v1/interop/geojson?layer=routes&nagari_id=NGR-01",
                headers={"Authorization": f"Bearer {pimpinan_token}"},
            )
            assert geo_routes.status_code == 200
            assert geo_routes.json()["total_features"] >= 2
            assert all(f["properties"]["layer"] == "routes" for f in geo_routes.json()["features"])
    finally:
        async with AsyncSessionLocal() as session:
            if created_alert_ids:
                await session.execute(
                    delete(Alert).where(Alert.alert_id.in_(created_alert_ids))
                )
            await session.commit()
