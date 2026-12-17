from datetime import date, datetime
from decimal import Decimal
from typing import Any

from fastapi import Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser
from app.core.exceptions import SiagaDASException
from app.models import AuditLog, Das, Nagari


def serialize_audit_value(value: Any) -> Any:
    """Mengonversi tipe Python/SQLAlchemy ke bentuk JSON-serializable untuk kolom JSONB t_audit_log."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): serialize_audit_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize_audit_value(item) for item in value]
    return str(value)


def get_client_ip(request: Request | None) -> str | None:
    """Mengekstrak alamat IP klien dari Request jika tersedia."""
    if request is None:
        return None
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()[:45]
    return request.client.host[:45] if request.client else None


def record_admin_audit(
    db: AsyncSession,
    *,
    current_user: AuthenticatedUser,
    action_type: str,
    entity_name: str,
    entity_id: str,
    old_value: dict[str, Any] | None = None,
    new_value: dict[str, Any] | None = None,
    request: Request | None = None,
) -> None:
    """Menambahkan entri audit perubahan administrasi ke t_audit_log pada transaksi berjalan."""
    db.add(
        AuditLog(
            user_id=current_user.user_id,
            actor_label=f"{current_user.role_code}:{current_user.username}",
            action_type=action_type,
            entity_name=entity_name,
            entity_id=entity_id,
            old_value=serialize_audit_value(old_value) if old_value is not None else None,
            new_value=serialize_audit_value(new_value) if new_value is not None else None,
            ip_address=get_client_ip(request),
        )
    )


async def ensure_das_and_nagari_scope(
    db: AsyncSession,
    *,
    das_id: str | None,
    nagari_id: str | None,
) -> tuple[Das | None, Nagari | None]:
    """Memvalidasi keberadaan DAS/Nagari serta kesesuaian relasi nagari -> DAS bila keduanya diisi."""
    das_obj: Das | None = None
    nagari_obj: Nagari | None = None

    if das_id is not None:
        das_obj = await db.get(Das, das_id)
        if das_obj is None:
            raise SiagaDASException(
                status_code=status.HTTP_404_NOT_FOUND,
                code="NOT_FOUND",
                message=f"DAS '{das_id}' tidak ditemukan.",
            )

    if nagari_id is not None:
        nagari_obj = await db.get(Nagari, nagari_id)
        if nagari_obj is None:
            raise SiagaDASException(
                status_code=status.HTTP_404_NOT_FOUND,
                code="NOT_FOUND",
                message=f"Nagari '{nagari_id}' tidak ditemukan.",
            )
        if das_id is not None and nagari_obj.das_id != das_id:
            raise SiagaDASException(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="VALIDATION_ERROR",
                message=(
                    f"Nagari '{nagari_id}' berada di '{nagari_obj.das_id}', "
                    f"bukan '{das_id}'."
                ),
            )

    return das_obj, nagari_obj
