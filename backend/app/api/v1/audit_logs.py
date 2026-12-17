from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_permission
from app.db.session import get_db
from app.models import AuditLog, User
from app.schemas.interop import AuditLogListResponse, AuditLogOut

router = APIRouter(prefix="/audit-logs", tags=["Jejak Audit Sistem (Read-Only)"])


@router.get("", response_model=AuditLogListResponse, status_code=status.HTTP_200_OK)
async def list_audit_logs(
    entity_name: str | None = Query(default=None),
    action_type: str | None = Query(default=None),
    user_id: int | None = Query(default=None),
    actor_label: str | None = Query(default=None),
    search: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _current_user: AuthenticatedUser = Depends(require_permission("audit_log", "R")),
    db: AsyncSession = Depends(get_db),
) -> AuditLogListResponse:
    """Mengambil daftar t_audit_log secara read-only dengan pagination (khusus Admin A7)."""
    filters: list[Any] = []
    if entity_name:
        filters.append(AuditLog.entity_name == entity_name.strip())
    if action_type:
        filters.append(AuditLog.action_type == action_type.strip())
    if user_id is not None:
        filters.append(AuditLog.user_id == user_id)
    if actor_label and actor_label.strip():
        filters.append(AuditLog.actor_label.ilike(f"%{actor_label.strip()}%"))
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                AuditLog.entity_name.ilike(pattern),
                AuditLog.entity_id.ilike(pattern),
                AuditLog.action_type.ilike(pattern),
                AuditLog.actor_label.ilike(pattern),
            )
        )
    if date_from is not None:
        filters.append(AuditLog.created_at >= date_from)
    if date_to is not None:
        filters.append(AuditLog.created_at <= date_to)

    count_stmt = select(func.count(AuditLog.audit_id))
    stmt = (
        select(AuditLog, User.username)
        .outerjoin(User, AuditLog.user_id == User.user_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.audit_id.desc())
        .limit(limit)
        .offset(offset)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        stmt = stmt.where(*filters)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (await db.execute(stmt)).all()
    items = [
        AuditLogOut(
            audit_id=log.audit_id,
            user_id=log.user_id,
            username=username,
            actor_label=log.actor_label,
            action_type=log.action_type,
            entity_name=log.entity_name,
            entity_id=log.entity_id,
            old_value=log.old_value,
            new_value=log.new_value,
            ip_address=log.ip_address,
            created_at=log.created_at,
        )
        for log, username in rows
    ]
    return AuditLogListResponse(total=total, limit=limit, offset=offset, items=items)
