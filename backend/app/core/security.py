import hashlib
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt

from app.core.config import settings


def hash_password(plain_password: str) -> str:
    """Menghasilkan hash bcrypt untuk kata sandi pengguna."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Memverifikasi kecocokan kata sandi terhadap hash bcrypt."""
    return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))


def hash_token(raw_token: str) -> str:
    """Menghasilkan hash SHA-256 heksadesimal untuk token perangkat atau sirine."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    user_id: int,
    role_code: str,
    das_id: str | None = None,
    nagari_id: str | None = None,
    username: str | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    """Membuat JWT access token berisi identitas dan cakupan wilayah aktor SiagaDAS."""
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.JWT_EXPIRE_MINUTES))
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "user_id": user_id,
        "role_code": role_code,
        "das_id": das_id,
        "nagari_id": nagari_id,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    if username is not None:
        payload["username"] = username
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Mendekode dan memvalidasi JWT access token."""
    return jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
    )
