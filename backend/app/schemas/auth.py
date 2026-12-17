from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """Payload permintaan login aktor A1-A7."""

    username: str = Field(..., min_length=1, max_length=60)
    password: str = Field(..., min_length=1, max_length=128)


class UserProfile(BaseModel):
    """Profil pengguna terautentikasi beserta cakupan wilayah dan peran."""

    user_id: int
    username: str
    full_name: str
    role_code: str
    role_name: str
    das_id: str | None = None
    nagari_id: str | None = None
    permissions: list[str] = Field(default_factory=list)


class TokenResponse(BaseModel):
    """Respons sukses autentikasi JWT."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserProfile
