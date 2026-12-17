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


MaintenanceActivityType = Literal["KALIBRASI", "PERAWATAN_DAYA", "PERBAIKAN", "PENGGANTIAN"]
MaintenanceHealthTarget = Literal["ONLINE", "OFFLINE", "MAINTENANCE"]


class StationMaintenanceCreateRequest(BaseModel):
    """Payload pencatatan riwayat kalibrasi atau perawatan titik pantau."""

    activity_type: MaintenanceActivityType
    calibration_diff_pct: Decimal | None = Field(default=None, ge=Decimal("-100"), le=Decimal("100"))
    notes: str = Field(..., min_length=1, max_length=2000)
    performed_at: datetime
    set_health_status: MaintenanceHealthTarget | None = None

    @field_validator("performed_at")
    @classmethod
    def ensure_performed_at_tz(cls, value: datetime) -> datetime:
        """Memastikan performed_at menyertakan informasi zona waktu ISO-8601."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("performed_at wajib menyertakan zona waktu (ISO-8601).")
        return value


class StationMaintenanceUpdateRequest(BaseModel):
    """Payload pembaruan catatan perawatan titik pantau."""

    activity_type: MaintenanceActivityType | None = None
    calibration_diff_pct: Decimal | None = Field(default=None, ge=Decimal("-100"), le=Decimal("100"))
    notes: str | None = Field(default=None, min_length=1, max_length=2000)
    performed_at: datetime | None = None
    set_health_status: MaintenanceHealthTarget | None = None

    @field_validator("performed_at")
    @classmethod
    def ensure_performed_at_tz(cls, value: datetime | None) -> datetime | None:
        """Memastikan performed_at (jika diisi) menyertakan informasi zona waktu ISO-8601."""
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("performed_at wajib menyertakan zona waktu (ISO-8601).")
        return value


class StationMaintenanceOut(BaseModel):
    """Representasi catatan perawatan/kalibrasi titik pantau."""

    maintenance_id: int
    station_code: str
    station_name: str
    das_id: str
    technician_id: int
    technician_name: str
    activity_type: str
    calibration_diff_pct: float | None = None
    notes: str
    performed_at: datetime
    created_at: datetime
    station_health_status: str


class StationMaintenanceListResponse(BaseModel):
    """Respons daftar riwayat perawatan titik pantau."""

    total: int
    items: list[StationMaintenanceOut]
