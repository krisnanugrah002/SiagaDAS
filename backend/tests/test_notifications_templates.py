from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import (
    Alert,
    AlertDelivery,
    AlertStation,
    AuditLog,
    MessageTemplate,
    Resident,
    Station,
    Telemetry,
    VolunteerAssignment,
)
from app.services.notification_channels import ChannelSendResult, NotificationChannel
from app.services.notification_dispatcher import set_whatsapp_channel_override

TOKEN_DAS1_T01 = "siagadas-dev-device-das1-t01"


class _AlwaysFailWhatsAppChannel(NotificationChannel):
    """Stub WhatsAppChannel yang selalu gagal untuk menguji pencatatan FAILED & retry."""

    channel_name = "WHATSAPP"

    async def send(
        self,
        *,
        recipient: str | None,
        message: str,
        template_name: str | None = None,
    ) -> ChannelSendResult:
        return ChannelSendResult(
            success=False,
            delivery_status="FAILED",
            failure_reason="Simulasi gangguan Meta Cloud API (503).",
        )


async def _login(client: AsyncClient, username: str) -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": "SiagaDAS2026!"},
    )
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_message_template_crud_and_rbac() -> None:
    """Memastikan CRUD t_message_template (GET A1/A7, POST/PATCH khusus A7, 409 duplikat)."""
    created_template_ids: list[int] = []
    tpl_code = "WA_TEST_BE11_CUSTOM"

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            admin_token = await _login(client, "admin_siagadas")
            pusdalops_token = await _login(client, "pusdalops")
            relawan_token = await _login(client, "relawan_indarung")

            # A1 & A7 bisa list templat; A4 ditolak 403
            list_a1 = await client.get(
                "/api/v1/templates?channel=WHATSAPP",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert list_a1.status_code == 200
            assert list_a1.json()["total"] >= 5

            list_a4 = await client.get(
                "/api/v1/templates",
                headers={"Authorization": f"Bearer {relawan_token}"},
            )
            assert list_a4.status_code == 403

            # A1 tidak boleh create/update -> 403
            create_a1 = await client.post(
                "/api/v1/templates",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={
                    "template_code": tpl_code,
                    "channel": "WHATSAPP",
                    "alert_level": "SIAGA",
                    "body_text": "Uji",
                },
            )
            assert create_a1.status_code == 403

            # A7 create templat baru -> 201
            create_a7 = await client.post(
                "/api/v1/templates",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "template_code": tpl_code,
                    "channel": "WEB",
                    "alert_level": "SIAGA",
                    "wa_template_name": None,
                    "wa_approval_status": "DRAFT",
                    "body_text": "Peringatan SIAGA di {{nagari_name}}",
                    "is_active": False,
                },
            )
            assert create_a7.status_code == 201
            tpl_id = create_a7.json()["template_id"]
            created_template_ids.append(tpl_id)

            # Duplikat template_code -> 409
            dup_res = await client.post(
                "/api/v1/templates",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "template_code": tpl_code,
                    "channel": "WEB",
                    "alert_level": "SIAGA",
                    "body_text": "Duplikat",
                },
            )
            assert dup_res.status_code == 409

            # A7 PATCH templat
            patch_res = await client.patch(
                f"/api/v1/templates/{tpl_id}",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "body_text": "Peringatan SIAGA diperbarui untuk {{nagari_name}}",
                    "wa_approval_status": "APPROVED",
                },
            )
            assert patch_res.status_code == 200
            assert patch_res.json()["wa_approval_status"] == "APPROVED"
            assert "diperbarui" in patch_res.json()["body_text"]
    finally:
        async with AsyncSessionLocal() as session:
            if created_template_ids:
                await session.execute(
                    delete(MessageTemplate).where(
                        MessageTemplate.template_id.in_(created_template_ids)
                    )
                )
            await session.commit()


@pytest.mark.asyncio
async def test_siaga_awas_delivery_content_sms_mock_and_no_phone_auto_assignment() -> None:
    """Memastikan isi pesan SIAGA/AWAS lengkap, SMS_ONLY tercatat, dan NO_PHONE auto masuk pendampingan."""
    created_alert_ids: list[int] = []
    temp_resident_id: int | None = None
    auto_assignment_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        # Tambah 1 warga NO_PHONE belum punya penugasan untuk membuktikan auto-assign saat AWAS
        async with AsyncSessionLocal() as session:
            extra_res = Resident(
                nagari_id="NGR-01",
                dusun_name="Dusun Uji BE11",
                full_name="Warga Uji Tanpa Ponsel BE11",
                comm_category="NO_PHONE",
                phone_number=None,
                wa_opt_in_status="NOT_APPLICABLE",
                is_vulnerable=True,
                vulnerability_type="TANPA_PONSEL",
                is_active=True,
            )
            session.add(extra_res)
            await session.flush()
            temp_resident_id = extra_res.resident_id
            await session.commit()

        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            pusdalops_token = await _login(client, "pusdalops")
            relawan_token = await _login(client, "relawan_indarung")

            man_res = await client.post(
                "/api/v1/alerts/manual",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={
                    "das_id": "DAS1",
                    "nagari_id": "NGR-01",
                    "alert_level": "AWAS",
                    "reason": "Uji distribusi multikanal AWAS BE-11.",
                },
            )
            assert man_res.status_code == 201
            alert_id = man_res.json()["alert_id"]
            created_alert_ids.append(alert_id)

            deliv_res = await client.get(
                f"/api/v1/alerts/{alert_id}/deliveries",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert deliv_res.status_code == 200
            d_body = deliv_res.json()

            # Cek AC 1: isi pesan memuat status, nagari/DAS, titik kumpul utama, GMap walking, /publik/{slug}
            rendered = d_body["rendered_messages"]["NGR-01"]
            assert "AWAS" in rendered
            assert "Nagari Indarung" in rendered
            assert "DAS Batang Arau" in rendered
            assert "Masjid Raya Indarung" in rendered
            assert "https://www.google.com/maps/dir/?api=1&destination=" in rendered
            assert "travelmode=walking" in rendered
            assert "/publik/indarung" in rendered

            channels_present = {s["channel"] for s in d_body["channel_summary"]}
            assert {"WHATSAPP", "SMS_DIRECT", "WEB", "SIREN"}.issubset(channels_present)

            # Pastikan warga NO_PHONE tidak pernah masuk t_alert_delivery WA/SMS
            no_phone_ids_check = {
                item["resident_id"]
                for item in d_body["items"]
                if item["resident_id"] == temp_resident_id
            }
            assert no_phone_ids_check == set()

            # Cek AC 3: Warga NO_PHONE otomatis masuk daftar pendampingan relawan
            assist_res = await client.get(
                f"/api/v1/alerts/{alert_id}/volunteer-assistance",
                headers={"Authorization": f"Bearer {relawan_token}"},
            )
            assert assist_res.status_code == 200
            assist_items = assist_res.json()["items"]
            assert any(item["resident_id"] == temp_resident_id for item in assist_items)

        async with AsyncSessionLocal() as session:
            assigns = (
                await session.execute(
                    select(VolunteerAssignment).where(
                        VolunteerAssignment.resident_id == temp_resident_id
                    )
                )
            ).scalars().all()
            assert len(assigns) == 1
            auto_assignment_ids = [a.assignment_id for a in assigns]
    finally:
        async with AsyncSessionLocal() as session:
            if auto_assignment_ids:
                await session.execute(
                    delete(VolunteerAssignment).where(
                        VolunteerAssignment.assignment_id.in_(auto_assignment_ids)
                    )
                )
            if temp_resident_id is not None:
                await session.execute(
                    delete(Resident).where(Resident.resident_id == temp_resident_id)
                )
            if created_alert_ids:
                await session.execute(
                    delete(AlertDelivery).where(AlertDelivery.alert_id.in_(created_alert_ids))
                )
                await session.execute(
                    delete(AuditLog).where(
                        AuditLog.entity_name == "t_alert",
                        AuditLog.entity_id.in_([str(i) for i in created_alert_ids]),
                    )
                )
                await session.execute(delete(Alert).where(Alert.alert_id.in_(created_alert_ids)))
            await session.commit()


@pytest.mark.asyncio
async def test_failed_delivery_retry_and_false_alarm_clarification_and_waspada() -> None:
    """Memastikan FAILED tercatat & bisa di-retry, klarifikasi alarm palsu terkirim, dan WASPADA internal."""
    wib = timezone(timedelta(hours=7))
    t_waspada = datetime(2027, 8, 1, 9, 0, 0, tzinfo=wib)
    created_alert_ids: list[int] = []

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            pusdalops_token = await _login(client, "pusdalops")

            # 1. Simulasikan WhatsApp gagal saat trigger SIAGA -> delivery_status = FAILED
            set_whatsapp_channel_override(_AlwaysFailWhatsAppChannel())
            try:
                siaga_res = await client.post(
                    "/api/v1/alerts/manual",
                    headers={"Authorization": f"Bearer {pusdalops_token}"},
                    json={
                        "das_id": "DAS1",
                        "nagari_id": "NGR-01",
                        "alert_level": "SIAGA",
                        "reason": "Uji kegagalan WA & retry BE-11.",
                    },
                )
                assert siaga_res.status_code == 201
                siaga_id = siaga_res.json()["alert_id"]
                created_alert_ids.append(siaga_id)
            finally:
                set_whatsapp_channel_override(None)

            failed_check = await client.get(
                f"/api/v1/alerts/{siaga_id}/deliveries?delivery_status=FAILED",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert failed_check.status_code == 200
            assert failed_check.json()["total"] >= 2
            assert all(item["channel"] == "WHATSAPP" for item in failed_check.json()["items"])

            # 2. Retry FAILED setelah channel pulih -> semua FAILED berubah menjadi SENT
            retry_res = await client.post(
                f"/api/v1/alerts/{siaga_id}/deliveries/retry-failed",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert retry_res.status_code == 200
            r_body = retry_res.json()
            assert r_body["processed_count"] == failed_check.json()["total"]
            assert r_body["sent_count"] == r_body["processed_count"]
            assert r_body["failed_count"] == 0

            # 3. Cancel false alarm -> auto-kirim FALSE_ALARM_CLARIFICATION & set clarification_sent_at
            cancel_res = await client.post(
                f"/api/v1/alerts/{siaga_id}/cancel-false-alarm",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
                json={"reason": "Debit air kembali turun normal."},
            )
            assert cancel_res.status_code == 200
            assert cancel_res.json()["clarification_sent_at"] is not None

            # Panggil send-clarification manual juga aman (idempoten)
            clar_manual = await client.post(
                f"/api/v1/alerts/{siaga_id}/send-clarification",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert clar_manual.status_code == 200

            # 4. WASPADA otomatis via telemetry -> hanya internal (VOLUNTEER), nol RESIDENT & SIREN
            tel_waspada = await client.post(
                "/api/v1/telemetry",
                headers={"Authorization": f"Bearer {TOKEN_DAS1_T01}"},
                json={
                    "station_code": "DAS1-T01",
                    "recorded_at": t_waspada.isoformat(),
                    "rainfall_mm": 27.0,
                    "water_level_cm": 110.0,
                    "battery_pct": 92,
                },
            )
            assert tel_waspada.status_code == 201
            waspada_id = tel_waspada.json()["alert_id"]
            assert waspada_id is not None
            created_alert_ids.append(waspada_id)

            waspada_deliv = await client.get(
                f"/api/v1/alerts/{waspada_id}/deliveries",
                headers={"Authorization": f"Bearer {pusdalops_token}"},
            )
            assert waspada_deliv.status_code == 200
            w_items = waspada_deliv.json()["items"]
            assert len(w_items) >= 1
            assert all(item["recipient_type"] == "VOLUNTEER" for item in w_items)
            assert all(item["channel"] != "SIREN" for item in w_items)
    finally:
        set_whatsapp_channel_override(None)
        async with AsyncSessionLocal() as session:
            if created_alert_ids:
                await session.execute(
                    delete(AlertDelivery).where(AlertDelivery.alert_id.in_(created_alert_ids))
                )
                await session.execute(
                    delete(AuditLog).where(
                        AuditLog.entity_name == "t_alert",
                        AuditLog.entity_id.in_([str(i) for i in created_alert_ids]),
                    )
                )
                await session.execute(
                    delete(AlertStation).where(AlertStation.alert_id.in_(created_alert_ids))
                )
                await session.execute(delete(Alert).where(Alert.alert_id.in_(created_alert_ids)))
            await session.execute(
                delete(Telemetry).where(
                    Telemetry.station_code == "DAS1-T01",
                    Telemetry.recorded_at == t_waspada,
                )
            )
            st = (
                await session.execute(select(Station).where(Station.station_code == "DAS1-T01"))
            ).scalar_one()
            st.health_status = "OFFLINE"
            st.battery_pct = 100
            st.last_seen_at = None
            await session.commit()
