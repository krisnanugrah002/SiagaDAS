from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SirenAssemblyPointSummary(BaseModel):
    """Ringkasan titik kumpul pada respons inisialisasi grid sirine."""

    assembly_point_id: int
    point_name: str
    latitude: float
    longitude: float


class SirenAlertAssemblyPointOut(BaseModel):
    """Titik kumpul dengan URL navigasi Google Maps pada payload ALERT sirine."""

    assembly_point_id: int
    point_name: str
    gmaps_dir_url: str


class SirenAlertPayloadOut(BaseModel):
    """Payload event ALERT untuk WebSocket dan fallback polling active-alerts."""

    type: Literal["ALERT"] = "ALERT"
    alert_id: int
    das_id: str
    nagari_id: str | None = None
    nagari_name: str
    siren_ids: list[str]
    level: Literal["SIAGA", "AWAS"]
    source_type: str
    confirmation_status: str
    message: str
    assembly_points: list[SirenAlertAssemblyPointOut]
    public_info_url: str
    triggered_at: datetime


class SirenGridItemOut(BaseModel):
    """Item satu tiang sirine nagari pada GET /api/v1/das/{das_id}/sirens."""

    siren_id: str
    nagari_id: str
    nagari_slug: str
    nagari_name: str
    siren_name: str
    siren_type: str
    online_status: str
    power_source: str | None = None
    last_heartbeat_at: datetime | None = None
    active_alert: SirenAlertPayloadOut | None = None
    assembly_points: list[SirenAssemblyPointSummary]


class DasSirensListResponse(BaseModel):
    """Respons inisialisasi grid sirine per DAS."""

    das_id: str
    das_name: str
    sirens: list[SirenGridItemOut]


class DasActiveAlertsResponse(BaseModel):
    """Respons fallback polling GET /api/v1/das/{das_id}/sirens/active-alerts."""

    das_id: str
    das_name: str
    alerts: list[SirenAlertPayloadOut]


class SirenHeartbeatRequest(BaseModel):
    """Payload opsional cadangan REST POST /api/v1/sirens/{siren_id}/heartbeat."""

    sent_at: datetime | None = None


class SirenHeartbeatResponse(BaseModel):
    """Respons pembaruan heartbeat sirine."""

    status: Literal["OK"] = "OK"
    siren_id: str
    online_status: str
    last_heartbeat_at: datetime


class SirenAckRequest(BaseModel):
    """Payload ACK ('Diterima/Matikan') via REST maupun WebSocket."""

    alert_id: int = Field(..., ge=1)
    acked_by: str = Field(..., min_length=1, max_length=120)
    acked_at: datetime | None = None

    @field_validator("acked_by")
    @classmethod
    def strip_acked_by(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("acked_by wajib diisi.")
        return cleaned


class SirenAckResponse(BaseModel):
    """Respons konfirmasi ACK sirine."""

    status: Literal["ACKED"] = "ACKED"
    alert_id: int
    siren_id: str
    delivery_status: Literal["ACKED"] = "ACKED"
    acked_by: str
    delivered_or_acked_at: datetime
