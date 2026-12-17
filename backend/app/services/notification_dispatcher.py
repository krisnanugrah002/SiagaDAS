import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models import (
    Alert,
    AlertDelivery,
    AlertStation,
    AssemblyPoint,
    Das,
    MessageTemplate,
    Nagari,
    Resident,
    Role,
    Station,
    User,
    VolunteerAssignment,
)
from app.services.alert_workflow import AlertHookEvent, register_alert_dispatch_hook
from app.services.notification_channels import (
    ChannelSendResult,
    NotificationChannel,
    SirenChannel,
    SmsMockChannel,
    WebNotificationChannel,
    WhatsAppChannel,
)

logger = logging.getLogger("siagadas.notification_dispatcher")

_wa_channel_override: NotificationChannel | None = None


def set_whatsapp_channel_override(channel: NotificationChannel | None) -> None:
    """Mengganti instance WhatsAppChannel sementara (untuk keperluan pengujian retry FAILED)."""
    global _wa_channel_override
    _wa_channel_override = channel


def get_whatsapp_channel() -> NotificationChannel:
    """Mengembalikan adaptor WhatsAppChannel aktif (override jika ada, atau default config)."""
    return _wa_channel_override if _wa_channel_override is not None else WhatsAppChannel()


def get_web_channel() -> WebNotificationChannel:
    """Mengembalikan adaptor WebNotificationChannel."""
    return WebNotificationChannel()


def get_sms_channel() -> SmsMockChannel:
    """Mengembalikan adaptor SmsMockChannel untuk catatan warga SMS_ONLY."""
    return SmsMockChannel()


def get_siren_channel() -> SirenChannel:
    """Mengembalikan adaptor SirenChannel."""
    return SirenChannel()


async def resolve_target_nagaris_for_alert(db: AsyncSession, alert: Alert) -> list[Nagari]:
    """Menentukan daftar Nagari terdampak dari alert.nagari_id + t_alert_station (atau semua DAS)."""
    nagari_ids: set[str] = set()
    if alert.nagari_id is not None:
        nagari_ids.add(alert.nagari_id)

    station_nagaris = (
        await db.execute(
            select(Station.nagari_id)
            .join(AlertStation, AlertStation.station_code == Station.station_code)
            .where(AlertStation.alert_id == alert.alert_id)
        )
    ).scalars().all()
    for n_id in station_nagaris:
        if n_id:
            nagari_ids.add(n_id)

    stmt = select(Nagari).where(Nagari.is_active.is_(True), Nagari.das_id == alert.das_id)
    if nagari_ids:
        stmt = stmt.where(Nagari.nagari_id.in_(sorted(nagari_ids)))
    stmt = stmt.order_by(Nagari.nagari_id.asc())
    return list((await db.execute(stmt)).scalars().all())


async def get_active_template(
    db: AsyncSession,
    *,
    channel: str,
    alert_level: str,
) -> MessageTemplate | None:
    """Mengambil templat pesan aktif berdasarkan kanal dan level/jenis peringatan."""
    return (
        await db.execute(
            select(MessageTemplate)
            .where(
                MessageTemplate.channel == channel,
                MessageTemplate.alert_level == alert_level,
                MessageTemplate.is_active.is_(True),
            )
            .order_by(MessageTemplate.template_id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def get_primary_assembly_point(
    db: AsyncSession,
    *,
    nagari_id: str,
    das_id: str,
) -> AssemblyPoint | None:
    """Mengambil titik kumpul utama untuk nagari terkait (atau fallback dalam DAS yang sama)."""
    ap = (
        await db.execute(
            select(AssemblyPoint)
            .where(AssemblyPoint.nagari_id == nagari_id, AssemblyPoint.is_active.is_(True))
            .order_by(AssemblyPoint.assembly_point_id.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if ap is not None:
        return ap

    return (
        await db.execute(
            select(AssemblyPoint)
            .join(Nagari, AssemblyPoint.nagari_id == Nagari.nagari_id)
            .where(Nagari.das_id == das_id, AssemblyPoint.is_active.is_(True))
            .order_by(AssemblyPoint.assembly_point_id.asc())
            .limit(1)
        )
    ).scalar_one_or_none()


def _build_gmaps_url(lat: float, lng: float) -> str:
    """Membuat tautan Google Maps arah jalan kaki ke titik kumpul."""
    return f"https://www.google.com/maps/dir/?api=1&destination={lat:.6f},{lng:.6f}&travelmode=walking"


async def render_alert_message_for_nagari(
    db: AsyncSession,
    *,
    alert: Alert,
    das_name: str,
    nagari: Nagari,
    template: MessageTemplate | None,
    template_level: str,
    resident_name: str = "Warga",
) -> str:
    """Merender isi pesan notifikasi dengan status, nagari/DAS, titik kumpul, Google Maps, dan URL publik."""
    ap = await get_primary_assembly_point(db, nagari_id=nagari.nagari_id, das_id=alert.das_id)
    if ap is not None:
        ap_name = ap.point_name
        gmaps_url = _build_gmaps_url(float(ap.latitude), float(ap.longitude))
    elif nagari.center_lat is not None and nagari.center_lng is not None:
        ap_name = f"Posko Kantor Wali {nagari.nagari_name}"
        gmaps_url = _build_gmaps_url(float(nagari.center_lat), float(nagari.center_lng))
    else:
        ap_name = f"Posko Kantor Wali {nagari.nagari_name}"
        gmaps_url = "https://www.google.com/maps"

    public_url = f"{settings.PUBLIC_BASE_URL.rstrip('/')}/publik/{nagari.slug}"

    if template is not None:
        rendered = template.body_text
        replacements = {
            "{{nagari_name}}": nagari.nagari_name,
            "{{das_name}}": das_name,
            "{{assembly_point_name}}": ap_name,
            "{{gmaps_dir_url}}": gmaps_url,
            "{{public_info_url}}": public_url,
            "{{alert_id}}": str(alert.alert_id),
            "{{resident_name}}": resident_name,
        }
        for placeholder, value in replacements.items():
            rendered = rendered.replace(placeholder, value)
        return rendered

    if template_level == "FALSE_ALARM_CLARIFICATION":
        return (
            f"KLARIFIKASI RESMI – {nagari.nagari_name} ({das_name})\n"
            f"Peringatan #{alert.alert_id} dinyatakan BATAL (alarm palsu). "
            f"Info resmi: {public_url}"
        )

    return (
        f"STATUS {alert.alert_level} – {nagari.nagari_name} ({das_name})\n"
        f"Titik kumpul: {ap_name}\n"
        f"Navigasi: {gmaps_url}\n"
        f"Status, jalur resmi & hotline: {public_url}"
    )


async def _ensure_no_phone_volunteer_assignments(
    db: AsyncSession,
    *,
    nagaris: list[Nagari],
    das_id: str,
) -> int:
    """Memastikan warga NO_PHONE di nagari terdampak memiliki penugasan pendampingan relawan aktif."""
    nagari_ids = [n.nagari_id for n in nagaris]
    if not nagari_ids:
        return 0

    no_phone_residents = (
        await db.execute(
            select(Resident).where(
                Resident.nagari_id.in_(nagari_ids),
                Resident.is_active.is_(True),
                Resident.comm_category == "NO_PHONE",
            )
        )
    ).scalars().all()
    if not no_phone_residents:
        return 0

    res_ids = [r.resident_id for r in no_phone_residents]
    existing_assigned_res_ids = set(
        (
            await db.execute(
                select(VolunteerAssignment.resident_id).where(
                    VolunteerAssignment.resident_id.in_(res_ids),
                    VolunteerAssignment.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )

    unassigned = [r for r in no_phone_residents if r.resident_id not in existing_assigned_res_ids]
    if not unassigned:
        return 0

    volunteers = (
        await db.execute(
            select(User)
            .join(Role, User.role_id == Role.role_id)
            .where(
                User.is_active.is_(True),
                Role.role_code.in_(["A4", "A4_KOORD"]),
            )
            .order_by(User.user_id.asc())
        )
    ).scalars().all()

    created_count = 0
    for resident in unassigned:
        chosen = next(
            (v for v in volunteers if v.nagari_id == resident.nagari_id),
            None,
        ) or next((v for v in volunteers if v.das_id == das_id), None)
        if chosen is None and volunteers:
            chosen = volunteers[0]
        if chosen is None:
            continue

        db.add(
            VolunteerAssignment(
                nagari_id=resident.nagari_id,
                volunteer_user_id=chosen.user_id,
                resident_id=resident.resident_id,
                priority_level=1,
                is_active=True,
                notes="Penugasan otomatis pendampingan pintu ke pintu warga NO_PHONE saat SIAGA/AWAS.",
            )
        )
        created_count += 1

    return created_count


async def _record_and_send_delivery(
    db: AsyncSession,
    *,
    alert_id: int,
    template: MessageTemplate | None,
    channel_adapter: NotificationChannel,
    recipient_type: str,
    resident_id: int | None,
    user_id: int | None,
    recipient_contact: str | None,
    message: str,
    existing_keys: set[tuple[str, int | None, int | None, int | None]],
) -> AlertDelivery | None:
    """Mengirim pesan melalui NotificationChannel dan menyimpan log t_alert_delivery tanpa duplikasi."""
    tpl_id = template.template_id if template is not None else None
    dedup_key = (channel_adapter.channel_name, tpl_id, resident_id, user_id)
    if dedup_key in existing_keys:
        return None

    now_ts = datetime.now(timezone.utc)
    result: ChannelSendResult = await channel_adapter.send(
        recipient=recipient_contact,
        message=message,
        template_name=template.wa_template_name if template is not None else None,
    )

    row = AlertDelivery(
        alert_id=alert_id,
        template_id=tpl_id,
        channel=channel_adapter.channel_name,
        recipient_type=recipient_type,
        resident_id=resident_id,
        user_id=user_id,
        siren_id=None,
        provider_message_id=result.provider_message_id,
        delivery_status=result.delivery_status,
        failure_reason=result.failure_reason,
        queued_at=now_ts,
        sent_at=now_ts if result.success else None,
    )
    db.add(row)
    existing_keys.add(dedup_key)
    return row


async def _get_existing_delivery_keys(
    db: AsyncSession,
    alert_id: int,
) -> set[tuple[str, int | None, int | None, int | None]]:
    """Mengambil kunci deduplikasi pengiriman eksisting untuk suatu alert_id."""
    rows = (
        await db.execute(
            select(
                AlertDelivery.channel,
                AlertDelivery.template_id,
                AlertDelivery.resident_id,
                AlertDelivery.user_id,
            ).where(AlertDelivery.alert_id == alert_id)
        )
    ).all()
    return {(r[0], r[1], r[2], r[3]) for r in rows}


async def _load_internal_users_for_alert(
    db: AsyncSession,
    *,
    das_id: str,
    nagari_ids: list[str],
    include_bpbd: bool,
) -> list[tuple[User, str]]:
    """Mengambil pengguna internal (relawan A4/A4_KOORD di DAS, A3 nagari, dan opsional A1 BPBD)."""
    rows = (
        await db.execute(
            select(User, Role.role_code)
            .join(Role, User.role_id == Role.role_id)
            .where(
                User.is_active.is_(True),
                Role.role_code.in_(["A1", "A3", "A4", "A4_KOORD"]),
            )
            .order_by(User.user_id.asc())
        )
    ).all()

    matched: list[tuple[User, str]] = []
    nagari_set = set(nagari_ids)
    for user, role_code in rows:
        if role_code == "A1":
            if include_bpbd:
                matched.append((user, role_code))
        elif role_code == "A3":
            if user.nagari_id in nagari_set:
                matched.append((user, role_code))
        elif role_code in {"A4", "A4_KOORD"}:
            if user.das_id == das_id or user.nagari_id in nagari_set:
                matched.append((user, role_code))
    return matched


async def dispatch_alert_notifications(db: AsyncSession, alert_id: int) -> list[AlertDelivery]:
    """Mengeksekusi pengiriman multikanal (WA/Web/SMS_DIRECT) & auto-assign NO_PHONE untuk suatu alert."""
    alert = (await db.execute(select(Alert).where(Alert.alert_id == alert_id))).scalar_one_or_none()
    if alert is None:
        return []

    das_name = (
        await db.execute(select(Das.das_name).where(Das.das_id == alert.das_id))
    ).scalar_one_or_none() or alert.das_id
    nagaris = await resolve_target_nagaris_for_alert(db, alert)
    if not nagaris:
        return []

    wa_channel = get_whatsapp_channel()
    web_channel = get_web_channel()
    sms_channel = get_sms_channel()
    existing_keys = await _get_existing_delivery_keys(db, alert.alert_id)
    created: list[AlertDelivery] = []

    nagari_ids = [n.nagari_id for n in nagaris]
    primary_nagari = nagaris[0]

    # Kasus 1: WASPADA (hanya internal BPBD & relawan, tanpa warga dan tanpa sirine)
    if alert.alert_level == "WASPADA" and alert.confirmation_status in {"AUTO_SENT", "CONFIRMED"}:
        wa_tpl = await get_active_template(db, channel="WHATSAPP", alert_level="WASPADA")
        internal_users = await _load_internal_users_for_alert(
            db, das_id=alert.das_id, nagari_ids=nagari_ids, include_bpbd=True
        )
        msg_text = await render_alert_message_for_nagari(
            db,
            alert=alert,
            das_name=das_name,
            nagari=primary_nagari,
            template=wa_tpl,
            template_level="WASPADA",
        )
        for user, _role_code in internal_users:
            if user.phone_number:
                row_wa = await _record_and_send_delivery(
                    db,
                    alert_id=alert.alert_id,
                    template=wa_tpl,
                    channel_adapter=wa_channel,
                    recipient_type="VOLUNTEER",
                    resident_id=None,
                    user_id=user.user_id,
                    recipient_contact=user.phone_number,
                    message=msg_text,
                    existing_keys=existing_keys,
                )
                if row_wa is not None:
                    created.append(row_wa)

            row_web = await _record_and_send_delivery(
                db,
                alert_id=alert.alert_id,
                template=None,
                channel_adapter=web_channel,
                recipient_type="VOLUNTEER",
                resident_id=None,
                user_id=user.user_id,
                recipient_contact=user.username,
                message=msg_text,
                existing_keys=existing_keys,
            )
            if row_web is not None:
                created.append(row_web)

        await db.commit()
        return created

    # Kasus 2: SIAGA / AWAS (CONFIRMED atau FAILSAFE_SENT)
    if alert.alert_level in {"SIAGA", "AWAS"} and alert.confirmation_status in {
        "CONFIRMED",
        "FAILSAFE_SENT",
    }:
        wa_tpl = await get_active_template(db, channel="WHATSAPP", alert_level=alert.alert_level)
        nagari_map = {n.nagari_id: n for n in nagaris}

        # Pastikan warga NO_PHONE otomatis masuk daftar pendampingan relawan (dan tidak dikirim WA)
        await _ensure_no_phone_volunteer_assignments(db, nagaris=nagaris, das_id=alert.das_id)

        residents = (
            await db.execute(
                select(Resident)
                .where(Resident.nagari_id.in_(nagari_ids), Resident.is_active.is_(True))
                .order_by(Resident.resident_id.asc())
            )
        ).scalars().all()

        for res in residents:
            if res.comm_category == "NO_PHONE":
                continue
            nag = nagari_map.get(res.nagari_id, primary_nagari)
            msg_text = await render_alert_message_for_nagari(
                db,
                alert=alert,
                das_name=das_name,
                nagari=nag,
                template=wa_tpl,
                template_level=alert.alert_level,
                resident_name=res.full_name,
            )
            if res.comm_category == "WHATSAPP" and res.wa_opt_in_status == "OPTED_IN":
                row = await _record_and_send_delivery(
                    db,
                    alert_id=alert.alert_id,
                    template=wa_tpl,
                    channel_adapter=wa_channel,
                    recipient_type="RESIDENT",
                    resident_id=res.resident_id,
                    user_id=None,
                    recipient_contact=res.phone_number,
                    message=msg_text,
                    existing_keys=existing_keys,
                )
                if row is not None:
                    created.append(row)
            elif res.comm_category == "SMS_ONLY":
                row = await _record_and_send_delivery(
                    db,
                    alert_id=alert.alert_id,
                    template=None,
                    channel_adapter=sms_channel,
                    recipient_type="RESIDENT",
                    resident_id=res.resident_id,
                    user_id=None,
                    recipient_contact=res.phone_number,
                    message=msg_text,
                    existing_keys=existing_keys,
                )
                if row is not None:
                    created.append(row)

        internal_users = await _load_internal_users_for_alert(
            db, das_id=alert.das_id, nagari_ids=nagari_ids, include_bpbd=True
        )
        internal_msg = await render_alert_message_for_nagari(
            db,
            alert=alert,
            das_name=das_name,
            nagari=primary_nagari,
            template=wa_tpl,
            template_level=alert.alert_level,
        )
        for user, role_code in internal_users:
            if role_code in {"A4", "A4_KOORD"} and user.phone_number:
                row_wa = await _record_and_send_delivery(
                    db,
                    alert_id=alert.alert_id,
                    template=wa_tpl,
                    channel_adapter=wa_channel,
                    recipient_type="VOLUNTEER",
                    resident_id=None,
                    user_id=user.user_id,
                    recipient_contact=user.phone_number,
                    message=internal_msg,
                    existing_keys=existing_keys,
                )
                if row_wa is not None:
                    created.append(row_wa)

            row_web = await _record_and_send_delivery(
                db,
                alert_id=alert.alert_id,
                template=None,
                channel_adapter=web_channel,
                recipient_type="VOLUNTEER",
                resident_id=None,
                user_id=user.user_id,
                recipient_contact=user.username,
                message=internal_msg,
                existing_keys=existing_keys,
            )
            if row_web is not None:
                created.append(row_web)

        await db.commit()
        return created

    return created


async def dispatch_false_alarm_clarification(
    db: AsyncSession,
    alert_id: int,
) -> tuple[int, int, int]:
    """Mengirim pesan klarifikasi alarm palsu (FALSE_ALARM_CLARIFICATION) & memperbarui clarification_sent_at."""
    alert = (await db.execute(select(Alert).where(Alert.alert_id == alert_id))).scalar_one_or_none()
    if alert is None or alert.confirmation_status != "CANCELLED_FALSE_ALARM":
        return 0, 0, 0

    das_name = (
        await db.execute(select(Das.das_name).where(Das.das_id == alert.das_id))
    ).scalar_one_or_none() or alert.das_id
    nagaris = await resolve_target_nagaris_for_alert(db, alert)
    if not nagaris:
        return 0, 0, 0

    clar_tpl = await get_active_template(
        db, channel="WHATSAPP", alert_level="FALSE_ALARM_CLARIFICATION"
    )
    wa_channel = get_whatsapp_channel()
    existing_keys = await _get_existing_delivery_keys(db, alert.alert_id)
    nagari_ids = [n.nagari_id for n in nagaris]
    nagari_map = {n.nagari_id: n for n in nagaris}
    primary_nagari = nagaris[0]

    processed = 0
    sent_count = 0
    failed_count = 0

    residents = (
        await db.execute(
            select(Resident).where(
                Resident.nagari_id.in_(nagari_ids),
                Resident.is_active.is_(True),
                Resident.comm_category == "WHATSAPP",
                Resident.wa_opt_in_status == "OPTED_IN",
            )
        )
    ).scalars().all()

    for res in residents:
        nag = nagari_map.get(res.nagari_id, primary_nagari)
        msg_text = await render_alert_message_for_nagari(
            db,
            alert=alert,
            das_name=das_name,
            nagari=nag,
            template=clar_tpl,
            template_level="FALSE_ALARM_CLARIFICATION",
            resident_name=res.full_name,
        )
        row = await _record_and_send_delivery(
            db,
            alert_id=alert.alert_id,
            template=clar_tpl,
            channel_adapter=wa_channel,
            recipient_type="RESIDENT",
            resident_id=res.resident_id,
            user_id=None,
            recipient_contact=res.phone_number,
            message=msg_text,
            existing_keys=existing_keys,
        )
        if row is not None:
            processed += 1
            if row.delivery_status == "SENT":
                sent_count += 1
            else:
                failed_count += 1

    internal_users = await _load_internal_users_for_alert(
        db, das_id=alert.das_id, nagari_ids=nagari_ids, include_bpbd=False
    )
    clar_msg = await render_alert_message_for_nagari(
        db,
        alert=alert,
        das_name=das_name,
        nagari=primary_nagari,
        template=clar_tpl,
        template_level="FALSE_ALARM_CLARIFICATION",
    )
    for user, role_code in internal_users:
        if role_code not in {"A4", "A4_KOORD"} or not user.phone_number:
            continue
        row = await _record_and_send_delivery(
            db,
            alert_id=alert.alert_id,
            template=clar_tpl,
            channel_adapter=wa_channel,
            recipient_type="VOLUNTEER",
            resident_id=None,
            user_id=user.user_id,
            recipient_contact=user.phone_number,
            message=clar_msg,
            existing_keys=existing_keys,
        )
        if row is not None:
            processed += 1
            if row.delivery_status == "SENT":
                sent_count += 1
            else:
                failed_count += 1

    if sent_count > 0 and alert.clarification_sent_at is None:
        alert.clarification_sent_at = datetime.now(timezone.utc)

    await db.commit()
    return processed, sent_count, failed_count


async def retry_failed_deliveries(
    db: AsyncSession,
    *,
    alert_id: int,
    delivery_ids: list[int] | None = None,
) -> tuple[int, int, int]:
    """Memicu ulang pengiriman t_alert_delivery yang berstatus FAILED untuk suatu alert_id."""
    alert = (await db.execute(select(Alert).where(Alert.alert_id == alert_id))).scalar_one_or_none()
    if alert is None:
        return 0, 0, 0

    stmt = select(AlertDelivery).where(
        AlertDelivery.alert_id == alert_id,
        AlertDelivery.delivery_status == "FAILED",
    )
    if delivery_ids:
        stmt = stmt.where(AlertDelivery.delivery_id.in_(delivery_ids))
    failed_rows = (await db.execute(stmt.order_by(AlertDelivery.delivery_id.asc()))).scalars().all()
    if not failed_rows:
        return 0, 0, 0

    das_name = (
        await db.execute(select(Das.das_name).where(Das.das_id == alert.das_id))
    ).scalar_one_or_none() or alert.das_id
    nagaris = await resolve_target_nagaris_for_alert(db, alert)
    nagari_map = {n.nagari_id: n for n in nagaris}
    fallback_nagari = nagaris[0] if nagaris else None

    wa_channel = get_whatsapp_channel()
    web_channel = get_web_channel()
    sms_channel = get_sms_channel()
    siren_channel = get_siren_channel()

    processed = 0
    sent_count = 0
    failed_count = 0

    for row in failed_rows:
        template: MessageTemplate | None = None
        if row.template_id is not None:
            template = (
                await db.execute(
                    select(MessageTemplate).where(MessageTemplate.template_id == row.template_id)
                )
            ).scalar_one_or_none()

        recipient_contact: str | None = row.siren_id
        resident_name = "Warga"
        target_nagari = fallback_nagari
        if row.resident_id is not None:
            res = (
                await db.execute(select(Resident).where(Resident.resident_id == row.resident_id))
            ).scalar_one_or_none()
            if res is not None:
                recipient_contact = res.phone_number
                resident_name = res.full_name
                target_nagari = nagari_map.get(res.nagari_id, fallback_nagari)
        elif row.user_id is not None:
            usr = (
                await db.execute(select(User).where(User.user_id == row.user_id))
            ).scalar_one_or_none()
            if usr is not None:
                recipient_contact = usr.username if row.channel == "WEB" else usr.phone_number
                resident_name = usr.full_name

        if target_nagari is not None:
            tpl_level = template.alert_level if template is not None else alert.alert_level
            message = await render_alert_message_for_nagari(
                db,
                alert=alert,
                das_name=das_name,
                nagari=target_nagari,
                template=template,
                template_level=tpl_level,
                resident_name=resident_name,
            )
        else:
            message = f"STATUS {alert.alert_level} – {das_name}"

        adapter: NotificationChannel
        if row.channel == "WHATSAPP":
            adapter = wa_channel
        elif row.channel == "SMS_DIRECT" or row.channel == "SMS_FALLBACK":
            adapter = sms_channel
        elif row.channel == "SIREN":
            adapter = siren_channel
        else:
            adapter = web_channel

        result = await adapter.send(
            recipient=recipient_contact,
            message=message,
            template_name=template.wa_template_name if template is not None else None,
        )
        now_ts = datetime.now(timezone.utc)
        processed += 1
        if result.success:
            row.delivery_status = result.delivery_status
            row.provider_message_id = result.provider_message_id
            row.failure_reason = None
            row.sent_at = now_ts
            sent_count += 1
        else:
            row.delivery_status = "FAILED"
            row.failure_reason = result.failure_reason
            failed_count += 1

    await db.commit()
    return processed, sent_count, failed_count


async def handle_notification_dispatch_hook(event: AlertHookEvent) -> None:
    """Hook BE-09/BE-08 -> BE-11 untuk pengiriman multikanal dan klarifikasi alarm palsu."""
    async with AsyncSessionLocal() as db:
        if event.event_type == "ALERT_DISPATCHED":
            await dispatch_alert_notifications(db, event.alert_id)
        elif event.event_type == "ALERT_CANCELLED":
            await dispatch_false_alarm_clarification(db, event.alert_id)


def ensure_notification_hook_registered() -> None:
    """Mendaftarkan hook BE-11 ke alert workflow secara idempoten."""
    register_alert_dispatch_hook(handle_notification_dispatch_hook)
