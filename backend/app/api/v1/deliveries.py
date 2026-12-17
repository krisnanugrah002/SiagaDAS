from collections import defaultdict

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import (
    AuthenticatedUser,
    enforce_nagari_scope,
    require_permission,
    require_roles,
)
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import (
    Alert,
    AlertDelivery,
    Das,
    Nagari,
    Resident,
    Siren,
    User,
    VolunteerAssignment,
)
from app.schemas.notification import (
    AlertDeliveryItemOut,
    AlertDeliveryListResponse,
    ChannelDeliverySummaryOut,
    DeliveryActionSummaryResponse,
    DeliveryRetryRequest,
    VolunteerAssistanceItemOut,
    VolunteerAssistanceListResponse,
)
from app.services.alert_workflow import _get_alert_or_404
from app.services.notification_dispatcher import (
    dispatch_false_alarm_clarification,
    ensure_notification_hook_registered,
    get_active_template,
    render_alert_message_for_nagari,
    resolve_target_nagaris_for_alert,
    retry_failed_deliveries,
)

router = APIRouter(prefix="/alerts", tags=["Pengiriman Multikanal & Pendampingan"])

ensure_notification_hook_registered()


def _enforce_alert_nagari_access(current_user: AuthenticatedUser, alert: Alert) -> None:
    """Memastikan A3 hanya mengakses log/daftar pada wilayah nagari atau DAS miliknya."""
    if current_user.role_code == "A3":
        if alert.nagari_id is not None:
            enforce_nagari_scope(current_user, alert.nagari_id)
        elif alert.das_id != current_user.das_id:
            enforce_nagari_scope(current_user, "__CROSS_DAS__")


@router.get(
    "/{alert_id}/deliveries",
    response_model=AlertDeliveryListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_alert_deliveries(
    alert_id: int,
    channel: str | None = Query(default=None),
    delivery_status: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(require_permission("alert_delivery", "R")),
    db: AsyncSession = Depends(get_db),
) -> AlertDeliveryListResponse:
    """Mengambil log pengiriman t_alert_delivery dan progres per kanal untuk satu alert."""
    alert = await _get_alert_or_404(db, alert_id)
    _enforce_alert_nagari_access(current_user, alert)

    all_rows = (
        await db.execute(
            select(AlertDelivery)
            .where(AlertDelivery.alert_id == alert_id)
            .order_by(AlertDelivery.delivery_id.asc())
        )
    ).scalars().all()

    # Ringkasan progres per kanal dihitung dari seluruh delivery milik alert
    counts_by_channel: dict[str, dict[str, int]] = defaultdict(
        lambda: {"total": 0, "queued": 0, "sent": 0, "delivered": 0, "failed": 0, "acked": 0}
    )
    for row in all_rows:
        bucket = counts_by_channel[row.channel]
        bucket["total"] += 1
        key = row.delivery_status.lower()
        if key in bucket:
            bucket[key] += 1

    channel_summary = [
        ChannelDeliverySummaryOut(channel=ch, **stats)
        for ch, stats in sorted(counts_by_channel.items())
    ]

    filtered_rows = [
        row
        for row in all_rows
        if (channel is None or row.channel == channel)
        and (delivery_status is None or row.delivery_status == delivery_status)
    ]

    resident_ids = sorted({r.resident_id for r in filtered_rows if r.resident_id is not None})
    user_ids = sorted({r.user_id for r in filtered_rows if r.user_id is not None})
    siren_ids = sorted({r.siren_id for r in filtered_rows if r.siren_id is not None})

    residents_map = (
        {
            res.resident_id: res
            for res in (
                await db.execute(select(Resident).where(Resident.resident_id.in_(resident_ids)))
            )
            .scalars()
            .all()
        }
        if resident_ids
        else {}
    )
    users_map = (
        {
            usr.user_id: usr
            for usr in (await db.execute(select(User).where(User.user_id.in_(user_ids))))
            .scalars()
            .all()
        }
        if user_ids
        else {}
    )
    sirens_map = (
        {
            srn.siren_id: srn
            for srn in (await db.execute(select(Siren).where(Siren.siren_id.in_(siren_ids))))
            .scalars()
            .all()
        }
        if siren_ids
        else {}
    )

    items: list[AlertDeliveryItemOut] = []
    for row in filtered_rows:
        recipient_name = "-"
        recipient_contact: str | None = None
        if row.resident_id is not None and row.resident_id in residents_map:
            res = residents_map[row.resident_id]
            recipient_name = res.full_name
            recipient_contact = res.phone_number
        elif row.user_id is not None and row.user_id in users_map:
            usr = users_map[row.user_id]
            recipient_name = usr.full_name
            recipient_contact = usr.username if row.channel == "WEB" else usr.phone_number
        elif row.siren_id is not None and row.siren_id in sirens_map:
            srn = sirens_map[row.siren_id]
            recipient_name = srn.siren_name
            recipient_contact = srn.siren_id

        items.append(
            AlertDeliveryItemOut(
                delivery_id=row.delivery_id,
                alert_id=row.alert_id,
                template_id=row.template_id,
                channel=row.channel,
                recipient_type=row.recipient_type,
                resident_id=row.resident_id,
                user_id=row.user_id,
                siren_id=row.siren_id,
                recipient_name=recipient_name,
                recipient_contact=recipient_contact,
                provider_message_id=row.provider_message_id,
                delivery_status=row.delivery_status,
                failure_reason=row.failure_reason,
                queued_at=row.queued_at,
                sent_at=row.sent_at,
                delivered_or_acked_at=row.delivered_or_acked_at,
            )
        )

    # Preview pesan yang ter-render untuk tiap nagari target
    das_name = (
        await db.execute(select(Das.das_name).where(Das.das_id == alert.das_id))
    ).scalar_one_or_none() or alert.das_id
    nagaris = await resolve_target_nagaris_for_alert(db, alert)
    tpl_level = (
        "FALSE_ALARM_CLARIFICATION"
        if alert.confirmation_status == "CANCELLED_FALSE_ALARM"
        else alert.alert_level
    )
    wa_tpl = await get_active_template(db, channel="WHATSAPP", alert_level=tpl_level)
    rendered_messages: dict[str, str] = {}
    for nag in nagaris:
        rendered_messages[nag.nagari_id] = await render_alert_message_for_nagari(
            db,
            alert=alert,
            das_name=das_name,
            nagari=nag,
            template=wa_tpl,
            template_level=tpl_level,
        )

    return AlertDeliveryListResponse(
        alert_id=alert_id,
        rendered_messages=rendered_messages,
        channel_summary=channel_summary,
        total=len(items),
        items=items,
    )


@router.post(
    "/{alert_id}/deliveries/retry-failed",
    response_model=DeliveryActionSummaryResponse,
    status_code=status.HTTP_200_OK,
)
async def retry_alert_failed_deliveries(
    alert_id: int,
    payload: DeliveryRetryRequest | None = Body(default=None),
    _current_user: AuthenticatedUser = Depends(require_roles("A1", "A7")),
    db: AsyncSession = Depends(get_db),
) -> DeliveryActionSummaryResponse:
    """Memicu ulang seluruh (atau sebagian) pengiriman berstatus FAILED untuk satu peringatan."""
    await _get_alert_or_404(db, alert_id)
    processed, sent_count, failed_count = await retry_failed_deliveries(
        db,
        alert_id=alert_id,
        delivery_ids=payload.delivery_ids if payload is not None else None,
    )
    return DeliveryActionSummaryResponse(
        alert_id=alert_id,
        processed_count=processed,
        sent_count=sent_count,
        failed_count=failed_count,
    )


@router.post(
    "/{alert_id}/send-clarification",
    response_model=DeliveryActionSummaryResponse,
    status_code=status.HTTP_200_OK,
)
async def trigger_false_alarm_clarification(
    alert_id: int,
    _current_user: AuthenticatedUser = Depends(require_permission("alert", "E")),
    db: AsyncSession = Depends(get_db),
) -> DeliveryActionSummaryResponse:
    """Mengirim (atau mengirim ulang yang gagal) klarifikasi alarm palsu via WhatsApp."""
    alert = await _get_alert_or_404(db, alert_id)
    if alert.confirmation_status != "CANCELLED_FALSE_ALARM":
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="INVALID_STATUS_TRANSITION",
            message=(
                f"Peringatan #{alert_id} berstatus '{alert.confirmation_status}'. "
                "Klarifikasi alarm palsu hanya dapat dikirim untuk peringatan CANCELLED_FALSE_ALARM."
            ),
        )

    processed_new, sent_new, failed_new = await dispatch_false_alarm_clarification(db, alert_id)
    processed_retry, sent_retry, failed_retry = await retry_failed_deliveries(
        db, alert_id=alert_id
    )
    return DeliveryActionSummaryResponse(
        alert_id=alert_id,
        processed_count=processed_new + processed_retry,
        sent_count=sent_new + sent_retry,
        failed_count=failed_new + failed_retry,
    )


@router.get(
    "/{alert_id}/volunteer-assistance",
    response_model=VolunteerAssistanceListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_alert_volunteer_assistance(
    alert_id: int,
    current_user: AuthenticatedUser = Depends(
        require_roles("A1", "A3", "A4", "A4_KOORD", "A6", "A7")
    ),
    db: AsyncSession = Depends(get_db),
) -> VolunteerAssistanceListResponse:
    """Mengambil daftar pendampingan pintu ke pintu relawan (warga NO_PHONE/rentan) untuk alert."""
    alert = await _get_alert_or_404(db, alert_id)
    _enforce_alert_nagari_access(current_user, alert)

    nagaris = await resolve_target_nagaris_for_alert(db, alert)
    nagari_ids = [n.nagari_id for n in nagaris]
    if not nagari_ids:
        return VolunteerAssistanceListResponse(alert_id=alert_id, total=0, items=[])

    stmt = (
        select(VolunteerAssignment, Resident, Nagari.nagari_name, User)
        .join(Resident, VolunteerAssignment.resident_id == Resident.resident_id)
        .join(Nagari, VolunteerAssignment.nagari_id == Nagari.nagari_id)
        .join(User, VolunteerAssignment.volunteer_user_id == User.user_id)
        .where(
            VolunteerAssignment.is_active.is_(True),
            Resident.is_active.is_(True),
            VolunteerAssignment.nagari_id.in_(nagari_ids),
        )
        .order_by(VolunteerAssignment.priority_level.asc(), VolunteerAssignment.assignment_id.asc())
    )
    if current_user.role_code == "A4":
        stmt = stmt.where(VolunteerAssignment.volunteer_user_id == current_user.user_id)
    elif current_user.role_code == "A3" and current_user.nagari_id is not None:
        stmt = stmt.where(VolunteerAssignment.nagari_id == current_user.nagari_id)

    rows = (await db.execute(stmt)).all()
    items = [
        VolunteerAssistanceItemOut(
            assignment_id=assign.assignment_id,
            nagari_id=assign.nagari_id,
            nagari_name=nag_name,
            resident_id=res.resident_id,
            resident_name=res.full_name,
            dusun_name=res.dusun_name,
            comm_category=res.comm_category,
            is_vulnerable=res.is_vulnerable,
            vulnerability_type=res.vulnerability_type,
            volunteer_user_id=vol.user_id,
            volunteer_name=vol.full_name,
            volunteer_phone=vol.phone_number,
            priority_level=assign.priority_level,
            notes=assign.notes,
        )
        for assign, res, nag_name, vol in rows
    ]
    return VolunteerAssistanceListResponse(alert_id=alert_id, total=len(items), items=items)
