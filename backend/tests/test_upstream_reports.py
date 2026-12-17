from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import Alert, AlertStation, AuditLog, Station, Telemetry, UpstreamReport

TOKEN_DAS1_T01 = "siagadas-dev-device-das1-t01"


async def _login(client: AsyncClient, username: str) -> str:
    """Helper login untuk mendapatkan Bearer JWT token pengguna uji."""
    res = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": "SiagaDAS2026!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_upstream_report_idempotent_create_and_scope() -> None:
    """Memastikan POST idempoten berdasarkan client_report_id dan menegakkan cakupan DAS."""
    wib = timezone(timedelta(hours=7))
    reported_at = datetime(2027, 5, 1, 9, 15, 0, tzinfo=wib)
    cid_1 = "test-be07-idemp-001"
    cid_2 = "test-be07-koord-002"
    created_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            relawan_token = await _login(client, "relawan_indarung")
            koord_token = await _login(client, "koord_relawan")
            pusdalops_token = await _login(client, "pusdalops")

            # 1. Tanpa token -> 401
            unauth = await client.post(
                "/api/v1/upstream-reports",
                json={
                    "client_report_id": cid_1,
                    "nagari_id": "NGR-01",
                    "category": "DEBIT_NAIK",
                    "reported_at": reported_at.isoformat(),
                },
            )
            assert unauth.status_code == 401

            # 2. A1 tidak berhak membuat laporan hulu -> 403
            forbidden_create = await client.post(
                "/api/v1/upstream-reports",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={
                    "client_report_id": cid_1,
                    "nagari_id": "NGR-01",
                    "category": "DEBIT_NAIK",
                    "reported_at": reported_at.isoformat(),
                },
            )
            assert forbidden_create.status_code == 403

            # 3. Relawan (A4) kirim laporan baru -> 201 Created
            r1 = await client.post(
                "/api/v1/upstream-reports",
                headers={"Authorization": f"Bearer {relawan_token}"},
                json={
                    "client_report_id": cid_1,
                    "nagari_id": "NGR-01",
                    "category": "DEBIT_NAIK",
                    "description": "Air sungai keruh dan naik cepat di hulu Indarung.",
                    "photo_path": "/uploads/upstream/ind-001.jpg",
                    "latitude": -0.945123,
                    "longitude": 100.461234,
                    "reported_at": reported_at.isoformat(),
                },
            )
            assert r1.status_code == 201
            b1 = r1.json()
            assert b1["client_report_id"] == cid_1
            assert b1["nagari_id"] == "NGR-01"
            assert b1["das_id"] == "DAS1"
            assert b1["validation_status"] == "PENDING"
            assert b1["is_duplicate"] is False
            created_ids.append(b1["upstream_report_id"])

            # 4. Pengiriman ulang dengan client_report_id sama -> 200 OK tanpa baris ganda
            r1_replay = await client.post(
                "/api/v1/upstream-reports",
                headers={"Authorization": f"Bearer {relawan_token}"},
                json={
                    "client_report_id": cid_1,
                    "nagari_id": "NGR-01",
                    "category": "DEBIT_NAIK",
                    "description": "Air sungai keruh dan naik cepat di hulu Indarung.",
                    "reported_at": reported_at.isoformat(),
                },
            )
            assert r1_replay.status_code == 200
            b1_replay = r1_replay.json()
            assert b1_replay["upstream_report_id"] == b1["upstream_report_id"]
            assert b1_replay["is_duplicate"] is True

            # 5. Pelapor lain memakai client_report_id milik relawan_indarung -> 409
            conflict_res = await client.post(
                "/api/v1/upstream-reports",
                headers={"Authorization": f"Bearer {koord_token}"},
                json={
                    "client_report_id": cid_1,
                    "nagari_id": "NGR-01",
                    "category": "HUJAN_LEBAT",
                    "reported_at": reported_at.isoformat(),
                },
            )
            assert conflict_res.status_code == 409

            # 6. Koordinator (DAS1) boleh kirim ke nagari lain dalam DAS1 (NGR-02), tapi ditolak di DAS2 (NGR-07)
            cross_das = await client.post(
                "/api/v1/upstream-reports",
                headers={"Authorization": f"Bearer {koord_token}"},
                json={
                    "client_report_id": cid_2,
                    "nagari_id": "NGR-07",
                    "category": "HUJAN_LEBAT",
                    "reported_at": reported_at.isoformat(),
                },
            )
            assert cross_das.status_code == 403

            r2 = await client.post(
                "/api/v1/upstream-reports",
                headers={"Authorization": f"Bearer {koord_token}"},
                json={
                    "client_report_id": cid_2,
                    "nagari_id": "NGR-02",
                    "category": "MATERIAL_LONGSOR",
                    "description": "Longsoran kecil di tebing hulu DAS1.",
                    "reported_at": (reported_at + timedelta(minutes=2)).isoformat(),
                },
            )
            assert r2.status_code == 201
            created_ids.append(r2.json()["upstream_report_id"])

            # 7. Validasi format (kategori salah / reported_at tanpa tz -> 400, nagari tidak ada -> 404)
            bad_cat = await client.post(
                "/api/v1/upstream-reports",
                headers={"Authorization": f"Bearer {relawan_token}"},
                json={
                    "client_report_id": "test-be07-bad-cat",
                    "nagari_id": "NGR-01",
                    "category": "TIDAK_VALID",
                    "reported_at": reported_at.isoformat(),
                },
            )
            assert bad_cat.status_code == 400

            missing_nagari = await client.post(
                "/api/v1/upstream-reports",
                headers={"Authorization": f"Bearer {relawan_token}"},
                json={
                    "client_report_id": "test-be07-no-nagari",
                    "nagari_id": "NGR-99",
                    "category": "AMAN",
                    "reported_at": reported_at.isoformat(),
                },
            )
            assert missing_nagari.status_code == 404

        async with AsyncSessionLocal() as session:
            count_cid_1 = (
                await session.execute(
                    select(func.count(UpstreamReport.upstream_report_id)).where(
                        UpstreamReport.client_report_id == cid_1
                    )
                )
            ).scalar_one()
            assert count_cid_1 == 1
    finally:
        async with AsyncSessionLocal() as session:
            if created_ids:
                await session.execute(
                    delete(UpstreamReport).where(UpstreamReport.upstream_report_id.in_(created_ids))
                )
            await session.commit()


@pytest.mark.asyncio
async def test_upstream_report_rbac_list_and_verify_reject_with_audit_log() -> None:
    """Memastikan filter RBAC pada GET serta verifikasi/tolak oleh A1 + pencatatan t_audit_log."""
    wib = timezone(timedelta(hours=7))
    t0 = datetime(2027, 5, 2, 10, 0, 0, tzinfo=wib)
    cid_a4 = "test-be07-list-a4-001"
    cid_koord = "test-be07-list-koord-002"
    created_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            relawan_token = await _login(client, "relawan_indarung")
            koord_token = await _login(client, "koord_relawan")
            nagari_token = await _login(client, "nagari_indarung")
            pusdalops_token = await _login(client, "pusdalops")

            res_a4 = await client.post(
                "/api/v1/upstream-reports",
                headers={"Authorization": f"Bearer {relawan_token}"},
                json={
                    "client_report_id": cid_a4,
                    "nagari_id": "NGR-01",
                    "category": "AIR_KERUH",
                    "description": "Air sungai berubah coklat pekat.",
                    "reported_at": t0.isoformat(),
                },
            )
            assert res_a4.status_code == 201
            id_a4 = res_a4.json()["upstream_report_id"]
            created_ids.append(id_a4)

            res_koord = await client.post(
                "/api/v1/upstream-reports",
                headers={"Authorization": f"Bearer {koord_token}"},
                json={
                    "client_report_id": cid_koord,
                    "nagari_id": "NGR-02",
                    "category": "HUJAN_LEBAT",
                    "description": "Hujan deras di NGR-02.",
                    "reported_at": (t0 + timedelta(minutes=1)).isoformat(),
                },
            )
            assert res_koord.status_code == 201
            id_koord = res_koord.json()["upstream_report_id"]
            created_ids.append(id_koord)

            # A4 hanya melihat laporan miliknya sendiri
            list_a4 = await client.get(
                "/api/v1/upstream-reports",
                headers={"Authorization": f"Bearer {relawan_token}"},
            )
            assert list_a4.status_code == 200
            a4_item_ids = {item["upstream_report_id"] for item in list_a4.json()["items"]}
            assert id_a4 in a4_item_ids
            assert id_koord not in a4_item_ids

            # A3 hanya melihat laporan nagari miliknya (NGR-01), dan akses nagari lain ditolak 403
            list_a3 = await client.get(
                "/api/v1/upstream-reports",
                headers={"Authorization": f"Bearer {nagari_token}"},
            )
            assert list_a3.status_code == 200
            assert all(item["nagari_id"] == "NGR-01" for item in list_a3.json()["items"])

            list_a3_other = await client.get(
                "/api/v1/upstream-reports?nagari_id=NGR-02",
                headers={"Authorization": f"Bearer {nagari_token}"},
            )
            assert list_a3_other.status_code == 403

            # Non-A1 tidak bisa verify / reject -> 403
            non_a1_verify = await client.post(
                f"/api/v1/upstream-reports/{id_a4}/verify",
                headers={"Authorization": f"Bearer {koord_token}"},
            )
            assert non_a1_verify.status_code == 403

            # A1 verify id_a4 (PENDING -> VERIFIED)
            verify_res = await client.post(
                f"/api/v1/upstream-reports/{id_a4}/verify",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={"reason": "Terverifikasi lewat pos pantau visual."},
            )
            assert verify_res.status_code == 200
            v_body = verify_res.json()
            assert v_body["validation_status"] == "VERIFIED"
            assert v_body["verified_by"] is not None
            assert v_body["verifier_name"] is not None

            # A1 reject id_koord (PENDING -> REJECTED)
            reject_res = await client.post(
                f"/api/v1/upstream-reports/{id_koord}/reject",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={"reason": "Laporan ganda tanpa bukti pendukung."},
            )
            assert reject_res.status_code == 200
            assert reject_res.json()["validation_status"] == "REJECTED"

            # Tidak bisa diproses ulang setelah keluar dari PENDING -> 409
            reverify = await client.post(
                f"/api/v1/upstream-reports/{id_a4}/verify",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert reverify.status_code == 409

            # ID tidak ada -> 404
            missing_verify = await client.post(
                "/api/v1/upstream-reports/99999999/verify",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert missing_verify.status_code == 404

            # Filter status VERIFIED
            filtered_verified = await client.get(
                "/api/v1/upstream-reports?validation_status=VERIFIED&das_id=DAS1",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert filtered_verified.status_code == 200
            verified_ids = {item["upstream_report_id"] for item in filtered_verified.json()["items"]}
            assert id_a4 in verified_ids
            assert id_koord not in verified_ids

        async with AsyncSessionLocal() as session:
            audit_rows = (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.entity_name == "t_upstream_report",
                        AuditLog.entity_id.in_([str(id_a4), str(id_koord)]),
                    )
                )
            ).scalars().all()
            actions = {row.entity_id: row.action_type for row in audit_rows}
            assert actions[str(id_a4)] == "UPSTREAM_REPORT_VERIFIED"
            assert actions[str(id_koord)] == "UPSTREAM_REPORT_REJECTED"
    finally:
        async with AsyncSessionLocal() as session:
            if created_ids:
                await session.execute(
                    delete(AuditLog).where(
                        AuditLog.entity_name == "t_upstream_report",
                        AuditLog.entity_id.in_([str(i) for i in created_ids]),
                    )
                )
                await session.execute(
                    delete(UpstreamReport).where(UpstreamReport.upstream_report_id.in_(created_ids))
                )
            await session.commit()


@pytest.mark.asyncio
async def test_verified_upstream_report_via_api_supports_cross_validation() -> None:
    """Memastikan laporan hulu yang diverifikasi via API BE-07 mendukung validasi silang BE-08."""
    wib = timezone(timedelta(hours=7))
    report_ts = datetime(2027, 5, 3, 11, 0, 0, tzinfo=wib)
    tel_ts = report_ts + timedelta(minutes=2)
    cid = "test-be07-be08-e2e-001"
    created_report_ids: list[int] = []
    created_alert_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            relawan_token = await _login(client, "relawan_indarung")
            pusdalops_token = await _login(client, "pusdalops")

            rep = await client.post(
                "/api/v1/upstream-reports",
                headers={"Authorization": f"Bearer {relawan_token}"},
                json={
                    "client_report_id": cid,
                    "nagari_id": "NGR-01",
                    "category": "DEBIT_NAIK",
                    "description": "Debit hulu naik pesat.",
                    "reported_at": report_ts.isoformat(),
                },
            )
            assert rep.status_code == 201
            report_id = rep.json()["upstream_report_id"]
            created_report_ids.append(report_id)

            ver = await client.post(
                f"/api/v1/upstream-reports/{report_id}/verify",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert ver.status_code == 200

            tel = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {TOKEN_DAS1_T01}"},
                json={
                    "station_code": "DAS1-T01",
                    "recorded_at": tel_ts.isoformat(),
                    "rainfall_mm": 43.0,
                    "water_level_cm": 200.0,
                    "battery_pct": 89,
                },
            )
            assert tel.status_code == 201
            tel_body = tel.json()
            assert tel_body["evaluated_level"] == "SIAGA"
            assert tel_body["is_anomaly_flag"] is False
            assert tel_body["alert_id"] is not None
            created_alert_ids.append(tel_body["alert_id"])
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
                    Telemetry.recorded_at == tel_ts,
                )
            )
            if created_report_ids:
                await session.execute(
                    delete(AuditLog).where(
                        AuditLog.entity_name == "t_upstream_report",
                        AuditLog.entity_id.in_([str(i) for i in created_report_ids]),
                    )
                )
                await session.execute(
                    delete(UpstreamReport).where(UpstreamReport.upstream_report_id.in_(created_report_ids))
                )
            st = (
                await session.execute(select(Station).where(Station.station_code == "DAS1-T01"))
            ).scalar_one()
            st.health_status = "OFFLINE"
            st.battery_pct = 100
            st.last_seen_at = None
            await session.commit()
