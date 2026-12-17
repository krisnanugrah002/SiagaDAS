import hashlib

import bcrypt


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
