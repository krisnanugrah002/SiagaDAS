from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ThresholdConfigOut(BaseModel):
    """Konfigurasi ambang batas aktif suatu titik pantau."""

    threshold_version_id: int
    version_no: int
    waspada_rain_mm: float
    siaga_rain_mm: float
    awas_rain_mm: float
    waspada_water_cm: float
    siaga_water_cm: float
    awas_water_cm: float
    effective_from: datetime | None = None


class StationConfigResponse(BaseModel):
    """Respons konfigurasi titik pantau dan ambang aktif untuk Web Simulator Sensor."""

    station_code: str
    das_id: str
    nagari_id: str
    nagari_name: str
    position_zone: str
    latitude: float
    longitude: float
    health_status: str
    threshold: ThresholdConfigOut | None = None
    offline_timeout_minutes: int = 15
    recommended_interval_seconds: int = 10


class DasSummaryItem(BaseModel):
    """Ringkasan DAS untuk daftar titik pantau."""

    das_id: str
    das_name: str


class StationListItem(BaseModel):
    """Item titik pantau pada endpoint GET /api/v1/sensors."""

    station_code: str
    das_id: str
    nagari_id: str
    station_name: str
    position_zone: str
    latitude: float
    longitude: float
    health_status: str
    battery_pct: int | None = None


class SensorListResponse(BaseModel):
    """Respons daftar seluruh DAS dan 42 titik pantau."""

    das_list: list[DasSummaryItem]
    stations: list[StationListItem]


class TelemetryCreateRequest(BaseModel):
    """Payload ingest telemetri tunggal dari Web Simulator Sensor."""

    station_code: str = Field(..., min_length=1, max_length=16)
    recorded_at: datetime
    rainfall_mm: Decimal = Field(..., ge=Decimal("0"))
    water_level_cm: Decimal = Field(..., ge=Decimal("0"))
    battery_pct: int | None = Field(default=None, ge=0, le=100)
    buffered: bool = False
    local_alarm_triggered: bool = False

    @field_validator("recorded_at")
    @classmethod
    def ensure_timezone_aware(cls, value: datetime) -> datetime:
        """Memastikan recorded_at berformat ISO-8601 lengkap dengan informasi timezone."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("recorded_at wajib menyertakan zona waktu (ISO-8601, misal +07:00 atau Z).")
        return value


class TelemetryCreateResponse(BaseModel):
    """Respons 201 Created dari POST /api/v1/telemetry."""

    status: Literal["ACCEPTED"] = "ACCEPTED"
    telemetry_id: int
    station_code: str
    recorded_at: datetime
    is_anomaly_flag: bool
    evaluated_level: Literal["NORMAL", "WASPADA", "SIAGA", "AWAS"]
    alert_id: int | None = None
    ingested_at: datetime


class TelemetryBatchRecordIn(BaseModel):
    """Satu rekaman buffered dalam payload POST /api/v1/telemetry/batch."""

    recorded_at: datetime
    rainfall_mm: Decimal = Field(..., ge=Decimal("0"))
    water_level_cm: Decimal = Field(..., ge=Decimal("0"))
    battery_pct: int | None = Field(default=None, ge=0, le=100)
    buffered: bool = True
    local_alarm_triggered: bool = False

    @field_validator("recorded_at")
    @classmethod
    def ensure_timezone_aware(cls, value: datetime) -> datetime:
        """Memastikan recorded_at berformat ISO-8601 lengkap dengan informasi timezone."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("recorded_at wajib menyertakan zona waktu (ISO-8601, misal +07:00 atau Z).")
        return value


class TelemetryBatchRequest(BaseModel):
    """Payload sinkronisasi batch pasca-offline dari Web Simulator Sensor."""

    station_code: str = Field(..., min_length=1, max_length=16)
    records: list[TelemetryBatchRecordIn] = Field(..., min_length=1, max_length=1000)


class TelemetryBatchResponse(BaseModel):
    """Respons 200 OK dari POST /api/v1/telemetry/batch."""

    sync_batch_id: int
    station_code: str
    sync_status: Literal["RECEIVED", "COMPLETED", "PARTIAL", "FAILED"]
    total_records: int
    inserted_count: int
    duplicate_count: int
    local_edge_alerts_created: list[int]
    received_at: datetime


class SyncBatchItemOut(BaseModel):
    """Item riwayat sinkronisasi batch pada t_sync_batch."""

    sync_batch_id: int
    station_code: str
    das_id: str
    station_name: str
    total_records: int
    inserted_count: int
    duplicate_count: int
    sync_status: str
    oldest_record_at: datetime | None = None
    newest_record_at: datetime | None = None
    received_at: datetime


class SyncBatchListResponse(BaseModel):
    """Respons daftar riwayat sinkronisasi offline."""

    total: int
    items: list[SyncBatchItemOut]
