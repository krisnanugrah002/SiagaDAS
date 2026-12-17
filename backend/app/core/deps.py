from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

import jwt
from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import SiagaDASException
from app.core.rbac import has_permission
from app.core.security import decode_access_token, hash_token
from app.db.session import get_db
from app.models import DeviceToken, Role, User

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """Representasi ringkas pengguna terautentikasi dari JWT dan database."""

    user_id: int
    username: str
    full_name: str
    role_id: int
    role_code: str
    role_name: str
    das_id: str | None
    nagari_id: str | None
    permissions: list[str]


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedUser:
    """Memvalidasi Bearer JWT dan mengembalikan pengguna aktif dari database."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise SiagaDASException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
            message="Token autentikasi tidak ditemukan.",
        )

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise SiagaDASException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
            message="Token autentikasi telah kedaluwarsa.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise SiagaDASException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
            message="Token autentikasi tidak valid.",
        ) from exc

    raw_user_id = payload.get("user_id") or payload.get("sub")
    try:
        user_id = int(raw_user_id)
    except (TypeError, ValueError) as exc:
        raise SiagaDASException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
            message="Payload token tidak valid.",
        ) from exc

    stmt = (
        select(User, Role)
        .join(Role, User.role_id == Role.role_id)
        .where(User.user_id == user_id)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise SiagaDASException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
            message="Pengguna pada token tidak ditemukan.",
        )

    user, role = row
    if not user.is_active:
        raise SiagaDASException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="FORBIDDEN",
            message="Akun pengguna telah dinonaktifkan.",
        )

    permissions = role.permissions_json if isinstance(role.permissions_json, list) else []
    return AuthenticatedUser(
        user_id=user.user_id,
        username=user.username,
        full_name=user.full_name,
        role_id=role.role_id,
        role_code=role.role_code,
        role_name=role.role_name,
        das_id=user.das_id,
        nagari_id=user.nagari_id,
        permissions=[str(p) for p in permissions],
    )


def require_roles(
    *allowed_roles: str,
) -> Callable[[AuthenticatedUser], Coroutine[Any, Any, AuthenticatedUser]]:
    """Dependency RBAC untuk membatasi endpoint hanya untuk daftar role_code tertentu."""

    async def _role_checker(
        current_user: AuthenticatedUser = Depends(get_current_user),
    ) -> AuthenticatedUser:
        if current_user.role_code not in allowed_roles:
            raise SiagaDASException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="FORBIDDEN",
                message=f"Peran {current_user.role_code} tidak memiliki izin mengakses resource ini.",
                details={"required_roles": list(allowed_roles)},
            )
        return current_user

    return _role_checker


def require_permission(
    resource: str,
    action: str,
) -> Callable[[AuthenticatedUser], Coroutine[Any, Any, AuthenticatedUser]]:
    """Dependency RBAC berbasis matriks PRD (resource + action C/R/U/D/E)."""

    async def _permission_checker(
        current_user: AuthenticatedUser = Depends(get_current_user),
    ) -> AuthenticatedUser:
        if not has_permission(current_user.role_code, resource, action):
            raise SiagaDASException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="FORBIDDEN",
                message=(
                    f"Peran {current_user.role_code} tidak berwenang melakukan aksi "
                    f"{action.upper()} pada {resource}."
                ),
                details={"resource": resource, "action": action.upper()},
            )
        return current_user

    return _permission_checker


def enforce_nagari_scope(current_user: AuthenticatedUser, target_nagari_id: str) -> None:
    """Memastikan Perangkat Nagari (A3) hanya mengakses data nagari miliknya."""
    if current_user.role_code == "A3" and current_user.nagari_id != target_nagari_id:
        raise SiagaDASException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="FORBIDDEN",
            message="Akses ditolak: pengguna hanya berwenang untuk wilayah nagari miliknya.",
            details={"nagari_id": current_user.nagari_id},
        )


async def get_device_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> DeviceToken:
    """Memvalidasi Bearer device token aktif pada t_device_token."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise SiagaDASException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_DEVICE_TOKEN",
            message="Token perangkat tidak ditemukan.",
        )

    token_hash = hash_token(credentials.credentials)
    stmt = select(DeviceToken).where(DeviceToken.token_hash == token_hash)
    token_row = (await db.execute(stmt)).scalar_one_or_none()
    if token_row is None or not token_row.is_active or token_row.revoked_at is not None:
        raise SiagaDASException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_DEVICE_TOKEN",
            message="Token perangkat tidak valid atau sudah dicabut.",
        )

    return token_row


async def get_optional_sensor_reader(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedUser | DeviceToken | None:
    """Auth opsional untuk GET /sensors: mengizinkan tanpa token, JWT aktor, atau device token."""
    if credentials is None:
        return None
    if credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise SiagaDASException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
            message="Format header Authorization tidak valid.",
        )

    # Coba verifikasi sebagai device token terlebih dahulu, lalu JWT aktor
    token_hash = hash_token(credentials.credentials)
    device_row = (
        await db.execute(select(DeviceToken).where(DeviceToken.token_hash == token_hash))
    ).scalar_one_or_none()
    if device_row is not None:
        if not device_row.is_active or device_row.revoked_at is not None:
            raise SiagaDASException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="INVALID_DEVICE_TOKEN",
                message="Token perangkat tidak valid atau sudah dicabut.",
            )
        return device_row

    return await get_current_user(credentials=credentials, db=db)
