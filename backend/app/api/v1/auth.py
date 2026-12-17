from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import AuthenticatedUser, get_current_user
from app.core.exceptions import SiagaDASException
from app.core.security import create_access_token, verify_password
from app.db.session import get_db
from app.models import Role, User
from app.schemas.auth import LoginRequest, TokenResponse, UserProfile

router = APIRouter(prefix="/auth", tags=["Autentikasi"])


@router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    """Mengautentikasi pengguna A1-A7 dan menerbitkan JWT access token."""
    stmt = (
        select(User, Role)
        .join(Role, User.role_id == Role.role_id)
        .where(User.username == payload.username.strip())
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise SiagaDASException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
            message="Username atau kata sandi salah.",
        )

    user, role = row
    if not verify_password(payload.password, user.password_hash):
        raise SiagaDASException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
            message="Username atau kata sandi salah.",
        )

    if not user.is_active:
        raise SiagaDASException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="FORBIDDEN",
            message="Akun pengguna tidak aktif.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()

    access_token = create_access_token(
        user_id=user.user_id,
        role_code=role.role_code,
        das_id=user.das_id,
        nagari_id=user.nagari_id,
        username=user.username,
    )
    permissions = role.permissions_json if isinstance(role.permissions_json, list) else []

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.JWT_EXPIRE_MINUTES * 60,
        user=UserProfile(
            user_id=user.user_id,
            username=user.username,
            full_name=user.full_name,
            role_code=role.role_code,
            role_name=role.role_name,
            das_id=user.das_id,
            nagari_id=user.nagari_id,
            permissions=[str(p) for p in permissions],
        ),
    )


@router.get("/me", response_model=UserProfile, status_code=status.HTTP_200_OK)
async def get_me(current_user: AuthenticatedUser = Depends(get_current_user)) -> UserProfile:
    """Mengembalikan profil dan hak akses pengguna yang sedang login."""
    return UserProfile(
        user_id=current_user.user_id,
        username=current_user.username,
        full_name=current_user.full_name,
        role_code=current_user.role_code,
        role_name=current_user.role_name,
        das_id=current_user.das_id,
        nagari_id=current_user.nagari_id,
        permissions=current_user.permissions,
    )
