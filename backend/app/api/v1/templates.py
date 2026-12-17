from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_permission
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import MessageTemplate
from app.schemas.notification import (
    MessageTemplateCreateRequest,
    MessageTemplateListResponse,
    MessageTemplateOut,
    MessageTemplateUpdateRequest,
    TemplateAlertLevel,
    TemplateChannel,
)

router = APIRouter(prefix="/templates", tags=["Templat Pesan"])


def _to_template_out(tpl: MessageTemplate) -> MessageTemplateOut:
    """Mengonversi model MessageTemplate menjadi schema respons."""
    return MessageTemplateOut(
        template_id=tpl.template_id,
        template_code=tpl.template_code,
        channel=tpl.channel,  # type: ignore[arg-type]
        alert_level=tpl.alert_level,  # type: ignore[arg-type]
        wa_template_name=tpl.wa_template_name,
        wa_approval_status=tpl.wa_approval_status,  # type: ignore[arg-type]
        body_text=tpl.body_text,
        is_active=tpl.is_active,
        updated_by=tpl.updated_by,
        updated_at=tpl.updated_at,
    )


@router.get("", response_model=MessageTemplateListResponse, status_code=status.HTTP_200_OK)
async def list_message_templates(
    channel: TemplateChannel | None = Query(default=None),
    alert_level: TemplateAlertLevel | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    _current_user: AuthenticatedUser = Depends(require_permission("template", "R")),
    db: AsyncSession = Depends(get_db),
) -> MessageTemplateListResponse:
    """Mengambil daftar templat pesan multikanal (t_message_template)."""
    filters = []
    if channel:
        filters.append(MessageTemplate.channel == channel)
    if alert_level:
        filters.append(MessageTemplate.alert_level == alert_level)
    if is_active is not None:
        filters.append(MessageTemplate.is_active.is_(is_active))

    count_stmt = select(func.count(MessageTemplate.template_id))
    stmt = select(MessageTemplate).order_by(MessageTemplate.template_id.asc())
    if filters:
        count_stmt = count_stmt.where(*filters)
        stmt = stmt.where(*filters)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (await db.execute(stmt)).scalars().all()
    return MessageTemplateListResponse(
        total=total,
        items=[_to_template_out(row) for row in rows],
    )


@router.post("", response_model=MessageTemplateOut, status_code=status.HTTP_201_CREATED)
async def create_message_template(
    payload: MessageTemplateCreateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("template", "C")),
    db: AsyncSession = Depends(get_db),
) -> MessageTemplateOut:
    """Membuat templat pesan multikanal baru (khusus Admin A7)."""
    tpl = MessageTemplate(
        template_code=payload.template_code,
        channel=payload.channel,
        alert_level=payload.alert_level,
        wa_template_name=payload.wa_template_name,
        wa_approval_status=payload.wa_approval_status,
        body_text=payload.body_text,
        is_active=payload.is_active,
        updated_by=current_user.user_id,
        updated_at=datetime.now(timezone.utc),
    )
    db.add(tpl)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="DUPLICATE_RECORD",
            message=f"Templat dengan kode '{payload.template_code}' sudah terdaftar.",
        ) from exc

    await db.refresh(tpl)
    return _to_template_out(tpl)


@router.patch(
    "/{template_id}",
    response_model=MessageTemplateOut,
    status_code=status.HTTP_200_OK,
)
async def update_message_template(
    template_id: int,
    payload: MessageTemplateUpdateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("template", "U")),
    db: AsyncSession = Depends(get_db),
) -> MessageTemplateOut:
    """Memperbarui templat pesan multikanal atau menonaktifkannya (khusus Admin A7)."""
    tpl = (
        await db.execute(
            select(MessageTemplate).where(MessageTemplate.template_id == template_id)
        )
    ).scalar_one_or_none()
    if tpl is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Templat pesan dengan ID {template_id} tidak ditemukan.",
        )

    if payload.channel is not None:
        tpl.channel = payload.channel
    if payload.alert_level is not None:
        tpl.alert_level = payload.alert_level
    if payload.wa_template_name is not None:
        tpl.wa_template_name = payload.wa_template_name
    if payload.wa_approval_status is not None:
        tpl.wa_approval_status = payload.wa_approval_status
    if payload.body_text is not None:
        tpl.body_text = payload.body_text
    if payload.is_active is not None:
        tpl.is_active = payload.is_active

    tpl.updated_by = current_user.user_id
    tpl.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(tpl)
    return _to_template_out(tpl)
