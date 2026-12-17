import secrets
import string
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_permission
from app.core.exceptions import SiagaDASException
from app.core.security import hash_password
from app.db.session import get_db
from app.models import Role, User
from app.schemas.admin import (
    RoleListResponse,
    RoleOut,
    RoleUpdateRequest,
    UserCreateRequest,
    UserListResponse,
    UserOut,
    UserResetPasswordRequest,
    UserResetPasswordResponse,
    UserUpdateRequest,
)
from app.services.admin_audit import ensure_das_and_nagari_scope, record_admin_audit

roles_router = APIRouter(prefix="/roles", tags=["Administrasi Peran & RBAC"])
users_router = APIRouter(prefix="/users", tags=["Administrasi Pengguna"])


def _to_role_out(role: Role) -> RoleOut:
    return RoleOut(
        role_id=role.role_id,
        role_code=role.role_code,
        role_name=role.role_name,
        permissions_json=role.permissions_json,
        description=role.description,
    )


def _snapshot_role(role: Role) -> dict[str, Any]:
    return {
        "role_id": role.role_id,
        "role_code": role.role_code,
        "role_name": role.role_name,
        "permissions_json": role.permissions_json,
        "description": role.description,
    }


def _to_user_out(user: User, role: Role) -> UserOut:
    return UserOut(
        user_id=user.user_id,
        role_id=user.role_id,
        role_code=role.role_code,
        role_name=role.role_name,
        das_id=user.das_id,
        nagari_id=user.nagari_id,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        phone_number=user.phone_number,
        agency_name=user.agency_name,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def _snapshot_user(user: User) -> dict[str, Any]:
    return {
        "user_id": user.user_id,
        "role_id": user.role_id,
        "das_id": user.das_id,
        "nagari_id": user.nagari_id,
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "phone_number": user.phone_number,
        "agency_name": user.agency_name,
        "is_active": user.is_active,
    }


def _generate_temporary_password(length: int = 14) -> str:
    alphabet = string.ascii_letters + string.digits + "!@#$%"
    return "".join(secrets.choice(alphabet) for _ in range(length))


async def _get_role_or_404(db: AsyncSession, role_id: int) -> Role:
    role = await db.get(Role, role_id)
    if role is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Peran dengan ID {role_id} tidak ditemukan.",
        )
    return role


async def _get_user_with_role_or_404(db: AsyncSession, user_id: int) -> tuple[User, Role]:
    row = (
        await db.execute(
            select(User, Role).join(Role, User.role_id == Role.role_id).where(User.user_id == user_id)
        )
    ).first()
    if row is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Pengguna dengan ID {user_id} tidak ditemukan.",
        )
    return row[0], row[1]


async def _ensure_unique_user_fields(
    db: AsyncSession,
    *,
    username: str | None = None,
    email: str | None = None,
    exclude_user_id: int | None = None,
) -> None:
    if username is not None:
        stmt = select(User.user_id).where(User.username == username)
        if exclude_user_id is not None:
            stmt = stmt.where(User.user_id != exclude_user_id)
        if (await db.execute(stmt)).scalar_one_or_none() is not None:
            raise SiagaDASException(
                status_code=status.HTTP_409_CONFLICT,
                code="CONFLICT",
                message=f"Username '{username}' sudah terdaftar.",
            )

    if email is not None:
        stmt = select(User.user_id).where(User.email == email)
        if exclude_user_id is not None:
            stmt = stmt.where(User.user_id != exclude_user_id)
        if (await db.execute(stmt)).scalar_one_or_none() is not None:
            raise SiagaDASException(
                status_code=status.HTTP_409_CONFLICT,
                code="CONFLICT",
                message=f"Email '{email}' sudah terdaftar.",
            )


# ---------------------------------------------------------------------------
# Role Endpoints (/roles)
# ---------------------------------------------------------------------------


@roles_router.get("", response_model=RoleListResponse, status_code=status.HTTP_200_OK)
async def list_roles(
    _user: AuthenticatedUser = Depends(require_permission("user_management", "R")),
    db: AsyncSession = Depends(get_db),
) -> RoleListResponse:
    """Mengambil daftar peran dan matriks hak akses RBAC."""
    roles = (await db.execute(select(Role).order_by(Role.role_id.asc()))).scalars().all()
    items = [_to_role_out(role) for role in roles]
    return RoleListResponse(total=len(items), items=items)


@roles_router.get("/{role_id}", response_model=RoleOut, status_code=status.HTTP_200_OK)
async def get_role_detail(
    role_id: int,
    _user: AuthenticatedUser = Depends(require_permission("user_management", "R")),
    db: AsyncSession = Depends(get_db),
) -> RoleOut:
    """Mengambil detail peran berdasarkan role_id."""
    role = await _get_role_or_404(db, role_id)
    return _to_role_out(role)


@roles_router.patch("/{role_id}", response_model=RoleOut, status_code=status.HTTP_200_OK)
async def update_role(
    role_id: int,
    payload: RoleUpdateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("user_management", "U")),
    db: AsyncSession = Depends(get_db),
) -> RoleOut:
    """Memperbarui metadata dan matriks izin peran lalu mencatat ke t_audit_log."""
    role = await _get_role_or_404(db, role_id)
    old_value = _snapshot_role(role)

    if payload.role_name is not None:
        role.role_name = payload.role_name
    if payload.permissions_json is not None:
        role.permissions_json = payload.permissions_json
    if "description" in payload.model_fields_set:
        role.description = payload.description.strip() if payload.description else None

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="ROLE_UPDATED",
        entity_name="t_role",
        entity_id=str(role.role_id),
        old_value=old_value,
        new_value=_snapshot_role(role),
        request=request,
    )
    await db.commit()
    await db.refresh(role)
    return _to_role_out(role)


# ---------------------------------------------------------------------------
# User Endpoints (/users)
# ---------------------------------------------------------------------------


@users_router.get("", response_model=UserListResponse, status_code=status.HTTP_200_OK)
async def list_users(
    role_code: str | None = Query(default=None),
    das_id: str | None = Query(default=None),
    nagari_id: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _user: AuthenticatedUser = Depends(require_permission("user_management", "R")),
    db: AsyncSession = Depends(get_db),
) -> UserListResponse:
    """Mengambil daftar akun pengguna beserta peran RBAC-nya."""
    stmt = select(User, Role).join(Role, User.role_id == Role.role_id)
    count_stmt = select(func.count(User.user_id)).join(Role, User.role_id == Role.role_id)

    filters: list[Any] = []
    if role_code:
        filters.append(Role.role_code == role_code.strip())
    if das_id:
        filters.append(User.das_id == das_id.strip())
    if nagari_id:
        filters.append(User.nagari_id == nagari_id.strip())
    if is_active is not None:
        filters.append(User.is_active.is_(is_active))
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                User.full_name.ilike(pattern),
                User.username.ilike(pattern),
                User.email.ilike(pattern),
                User.agency_name.ilike(pattern),
            )
        )

    for condition in filters:
        stmt = stmt.where(condition)
        count_stmt = count_stmt.where(condition)

    total = int((await db.execute(count_stmt)).scalar_one() or 0)
    rows = (await db.execute(stmt.order_by(User.user_id.asc()).limit(limit).offset(offset))).all()
    items = [_to_user_out(user, role) for user, role in rows]
    return UserListResponse(total=total, items=items)


@users_router.get("/{user_id}", response_model=UserOut, status_code=status.HTTP_200_OK)
async def get_user_detail(
    user_id: int,
    _user: AuthenticatedUser = Depends(require_permission("user_management", "R")),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    """Mengambil detail satu akun pengguna."""
    user, role = await _get_user_with_role_or_404(db, user_id)
    return _to_user_out(user, role)


@users_router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("user_management", "C")),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    """Membuat akun pengguna baru dan mencatat audit log."""
    role = await _get_role_or_404(db, payload.role_id)
    await _ensure_unique_user_fields(db, username=payload.username, email=payload.email)
    _, nagari = await ensure_das_and_nagari_scope(
        db,
        das_id=payload.das_id,
        nagari_id=payload.nagari_id,
    )
    resolved_das_id = payload.das_id if payload.das_id is not None else (nagari.das_id if nagari else None)

    user = User(
        role_id=role.role_id,
        das_id=resolved_das_id,
        nagari_id=payload.nagari_id,
        username=payload.username,
        full_name=payload.full_name,
        email=payload.email,
        phone_number=payload.phone_number,
        password_hash=hash_password(payload.password),
        agency_name=payload.agency_name,
        is_active=payload.is_active,
    )
    db.add(user)
    await db.flush()

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="USER_CREATED",
        entity_name="t_user",
        entity_id=str(user.user_id),
        old_value=None,
        new_value=_snapshot_user(user),
        request=request,
    )
    await db.commit()
    await db.refresh(user)
    return _to_user_out(user, role)


@users_router.patch("/{user_id}", response_model=UserOut, status_code=status.HTTP_200_OK)
async def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("user_management", "U")),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    """Memperbarui profil, peran, cakupan wilayah, atau status aktif pengguna."""
    user, role = await _get_user_with_role_or_404(db, user_id)
    old_value = _snapshot_user(user)

    if payload.role_id is not None and payload.role_id != user.role_id:
        role = await _get_role_or_404(db, payload.role_id)
        user.role_id = role.role_id

    await _ensure_unique_user_fields(
        db,
        username=payload.username if payload.username != user.username else None,
        email=payload.email if ("email" in payload.model_fields_set and payload.email != user.email) else None,
        exclude_user_id=user.user_id,
    )

    next_das = payload.das_id if "das_id" in payload.model_fields_set else user.das_id
    next_nagari = payload.nagari_id if "nagari_id" in payload.model_fields_set else user.nagari_id
    _, nagari = await ensure_das_and_nagari_scope(db, das_id=next_das, nagari_id=next_nagari)
    if next_das is None and nagari is not None:
        next_das = nagari.das_id

    user.das_id = next_das
    user.nagari_id = next_nagari

    if payload.username is not None:
        user.username = payload.username
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if "email" in payload.model_fields_set:
        user.email = payload.email
    if "phone_number" in payload.model_fields_set:
        user.phone_number = payload.phone_number
    if "agency_name" in payload.model_fields_set:
        user.agency_name = payload.agency_name
    if payload.is_active is not None:
        user.is_active = payload.is_active

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="USER_UPDATED",
        entity_name="t_user",
        entity_id=str(user.user_id),
        old_value=old_value,
        new_value=_snapshot_user(user),
        request=request,
    )
    await db.commit()
    await db.refresh(user)
    return _to_user_out(user, role)


@users_router.delete("/{user_id}", response_model=UserOut, status_code=status.HTTP_200_OK)
async def deactivate_user(
    user_id: int,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("user_management", "D")),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    """Menonaktifkan akun pengguna (soft-deactivate) agar integritas histori audit terjaga."""
    if user_id == current_user.user_id:
        raise SiagaDASException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="SELF_DEACTIVATE_FORBIDDEN",
            message="Administrator tidak dapat menonaktifkan akunnya sendiri.",
        )

    user, role = await _get_user_with_role_or_404(db, user_id)
    old_value = _snapshot_user(user)
    user.is_active = False

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="USER_DEACTIVATED",
        entity_name="t_user",
        entity_id=str(user.user_id),
        old_value=old_value,
        new_value=_snapshot_user(user),
        request=request,
    )
    await db.commit()
    await db.refresh(user)
    return _to_user_out(user, role)


@users_router.post(
    "/{user_id}/reset-password",
    response_model=UserResetPasswordResponse,
    status_code=status.HTTP_200_OK,
)
async def reset_user_password(
    user_id: int,
    request: Request,
    payload: UserResetPasswordRequest | None = None,
    current_user: AuthenticatedUser = Depends(require_permission("user_management", "U")),
    db: AsyncSession = Depends(get_db),
) -> UserResetPasswordResponse:
    """Mereset kata sandi pengguna (menerima new_password opsional atau generate otomatis)."""
    user, _role = await _get_user_with_role_or_404(db, user_id)
    supplied_password = payload.new_password if payload is not None else None
    generated = supplied_password is None
    raw_password = supplied_password if supplied_password is not None else _generate_temporary_password()

    user.password_hash = hash_password(raw_password)

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="USER_PASSWORD_RESET",
        entity_name="t_user",
        entity_id=str(user.user_id),
        old_value=None,
        new_value={
            "user_id": user.user_id,
            "username": user.username,
            "password_generated": generated,
        },
        request=request,
    )
    await db.commit()

    return UserResetPasswordResponse(
        user_id=user.user_id,
        username=user.username,
        generated=generated,
        temporary_password=raw_password if generated else None,
        message="Kata sandi pengguna berhasil direset.",
    )
