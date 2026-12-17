from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

AlertLevel = Literal["WASPADA", "SIAGA", "AWAS"]
AlertSourceType = Literal["AUTO_WASPADA", "MULTI_SENSOR", "FAILSAFE", "LOCAL_EDGE", "MANUAL"]
AlertConfirmationStatus = Literal[
    "AUTO_SENT",
    "PENDING",
    "CONFIRMED",
    "REJECTED",
    "FAILSAFE_SENT",
    "CANCELLED_FALSE_ALARM",
]


class AlertConfirmRequest(BaseModel):
    """Payload opsional saat Operator Pusdalops (A1) mengonfirmasi peringatan."""

    notes: str | None = Field(default=None, max_length=1000)
    checked_assembly_point_ids: list[int] | None = None

    @field_validator("notes")
    @classmethod
    def normalize_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class AlertRejectRequest(BaseModel):
    """Payload opsional saat Operator Pusdalops (A1) menolak peringatan."""

    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class AlertManualCreateRequest(BaseModel):
    """Payload pemicu peringatan manual oleh Operator Pusdalops (A1)."""

    das_id: str = Field(..., min_length=1, max_length=8)
    nagari_id: str | None = Field(default=None, max_length=10)
    alert_level: AlertLevel
    reason: str = Field(..., min_length=1, max_length=1000)
    message: str | None = Field(default=None, max_length=2000)

    @field_validator("das_id", "reason")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field tidak boleh kosong.")
        return cleaned

    @field_validator("nagari_id", "message")
    @classmethod
    def normalize_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class AlertCancelFalseAlarmRequest(BaseModel):
    """Payload penandaan alarm palsu oleh Operator Pusdalops (A1)."""

    reason: str = Field(..., min_length=1, max_length=1000)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Alasan pembatalan alarm palsu wajib diisi.")
        return cleaned


class AlertStationEvidenceOut(BaseModel):
    """Bukti stasiun sensor pemicu pada t_alert_station."""

    alert_station_id: int
    station_code: str
    station_name: str
    telemetry_id: int
    rainfall_mm: float
    water_level_cm: float
    recorded_at: datetime
    threshold_version_id: int
    threshold_version_no: int
    exceeded_metric: str


class AlertAssemblyPointOut(BaseModel):
    """Ringkasan titik kumpul dan status jalur evakuasi untuk checklist konfirmasi."""

    assembly_point_id: int
    nagari_id: str
    point_name: str
    capacity: int | None = None
    has_active_route: bool
    all_routes_cut: bool


class AlertOut(BaseModel):
    """Representasi lengkap peringatan dini (t_alert) beserta bukti stasiun & CAP XML."""

    alert_id: int
    das_id: str
    das_name: str
    nagari_id: str | None = None
    nagari_name: str | None = None
    alert_level: AlertLevel
    source_type: AlertSourceType
    confirmation_status: AlertConfirmationStatus
    validation_summary: dict[str, Any]
    confirmation_deadline_at: datetime | None = None
    confirmed_by: int | None = None
    confirmed_by_name: str | None = None
    confirmed_at: datetime | None = None
    cap_identifier: str
    cap_xml_payload: str | None = None
    is_false_alarm: bool
    clarification_deadline_at: datetime | None = None
    clarification_sent_at: datetime | None = None
    triggered_at: datetime
    resolved_at: datetime | None = None
    stations: list[AlertStationEvidenceOut] = []
    assembly_points: list[AlertAssemblyPointOut] = []


class AlertListResponse(BaseModel):
    """Respons daftar peringatan dengan total baris."""

    total: int
    items: list[AlertOut]
