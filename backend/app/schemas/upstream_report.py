from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

UpstreamCategory = Literal[
    "HUJAN_LEBAT",
    "DEBIT_NAIK",
    "MATERIAL_LONGSOR",
    "AIR_KERUH",
    "AMAN",
]
UpstreamValidationStatus = Literal["PENDING", "VERIFIED", "REJECTED"]


class UpstreamReportCreateRequest(BaseModel):
    """Payload pengiriman laporan kondisi hulu dari relawan (mendukung simpan luring)."""

    client_report_id: str = Field(..., min_length=1, max_length=64)
    nagari_id: str = Field(..., min_length=1, max_length=10)
    category: UpstreamCategory
    description: str | None = Field(default=None, max_length=2000)
    photo_path: str | None = Field(default=None, max_length=255)
    latitude: Decimal | None = Field(default=None, ge=Decimal("-90"), le=Decimal("90"))
    longitude: Decimal | None = Field(default=None, ge=Decimal("-180"), le=Decimal("180"))
    reported_at: datetime

    @field_validator("client_report_id", "nagari_id")
    @classmethod
    def strip_required_strings(cls, value: str) -> str:
        """Memastikan identifier wajib tidak hanya berisi spasi."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field tidak boleh kosong.")
        return cleaned

    @field_validator("description", "photo_path")
    @classmethod
    def normalize_optional_strings(cls, value: str | None) -> str | None:
        """Membersihkan string opsional menjadi None jika kosong."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("reported_at")
    @classmethod
    def ensure_reported_at_tz(cls, value: datetime) -> datetime:
        """Memastikan reported_at menyertakan zona waktu ISO-8601."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("reported_at wajib menyertakan zona waktu (ISO-8601, misal +07:00 atau Z).")
        return value


class UpstreamReportDecisionRequest(BaseModel):
    """Payload opsional saat Operator Pusdalops (A1) memverifikasi atau menolak laporan hulu."""

    reason: str | None = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        """Membersihkan catatan keputusan operator."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class UpstreamReportOut(BaseModel):
    """Representasi respons laporan kondisi wilayah hulu."""

    upstream_report_id: int
    client_report_id: str
    nagari_id: str
    nagari_name: str
    das_id: str
    reporter_id: int
    reporter_name: str
    category: UpstreamCategory
    description: str | None = None
    photo_path: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    validation_status: UpstreamValidationStatus
    verified_by: int | None = None
    verifier_name: str | None = None
    reported_at: datetime
    synced_at: datetime
    is_duplicate: bool = False


class UpstreamReportListResponse(BaseModel):
    """Respons daftar laporan kondisi hulu dengan total baris."""

    total: int
    items: list[UpstreamReportOut]
