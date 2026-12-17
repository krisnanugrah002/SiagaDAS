from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Konfigurasi utama aplikasi SiagaDAS Core Backend."""

    APP_NAME: str = "SiagaDAS Core API"
    APP_VERSION: str = "1.2.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "postgresql+asyncpg://siagadas:siagadas_dev_pass@localhost:5432/siagadas"

    JWT_SECRET_KEY: str = "dev-siagadas-jwt-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480

    OFFLINE_TIMEOUT_MINUTES: int = 15
    FLATLINE_CONSECUTIVE_COUNT: int = 5
    HEALTH_CHECK_INTERVAL_SECONDS: int = 30
    CROSS_VALIDATION_WINDOW_MINUTES: int = 15
    CONFIRMATION_DEADLINE_SECONDS: int = 90
    FAILSAFE_CHECK_INTERVAL_SECONDS: int = 5
    FALSE_ALARM_CLARIFICATION_HOURS: int = 48
    SIREN_HUB_TOKEN: str = "siagadas-dev-siren-hub"
    PUBLIC_BASE_URL: str = "http://localhost:5173"
    NOTIFICATION_WA_MODE: str = "mock"
    WHATSAPP_CLOUD_API_URL: str = "https://graph.facebook.com/v21.0"
    WHATSAPP_PHONE_NUMBER_ID: str | None = None
    WHATSAPP_ACCESS_TOKEN: str | None = None

    CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",  # FE SiagaDAS
        "http://localhost:5174",  # Web Simulator Sensor
        "http://localhost:5175",  # Web Sirene Virtual
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
        "http://127.0.0.1:5175",
    ]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Parse comma-separated or list CORS origins into cleaned URLs."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                import json

                return [str(item).strip() for item in json.loads(stripped) if str(item).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return [str(origin).strip() for origin in value if str(origin).strip()]


@lru_cache
def get_settings() -> Settings:
    """Mengembalikan instance Settings yang di-cache."""
    return Settings()


settings = get_settings()
