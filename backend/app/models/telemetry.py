from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SyncBatch(Base):
    """Catatan sinkronisasi batch telemetri pasca-offline."""

    __tablename__ = "t_sync_batch"
    __table_args__ = (
        PrimaryKeyConstraint("sync_batch_id", name="pk_t_sync_batch"),
        CheckConstraint("total_records >= 0", name="ck_t_sync_batch_total"),
        CheckConstraint("inserted_count >= 0", name="ck_t_sync_batch_inserted"),
        CheckConstraint("duplicate_count >= 0", name="ck_t_sync_batch_duplicate"),
        CheckConstraint(
            "sync_status IN ('RECEIVED', 'COMPLETED', 'PARTIAL', 'FAILED')",
            name="ck_t_sync_batch_status",
        ),
        Index("idx_t_sync_batch_station", "station_code", "received_at"),
    )

    sync_batch_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    station_code: Mapped[str] = mapped_column(
        String(16), ForeignKey("t_station.station_code", name="fk_t_sync_batch_station"), nullable=False
    )
    total_records: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    inserted_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    sync_status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'RECEIVED'")
    )
    oldest_record_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    newest_record_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class Telemetry(Base):
    """Rekaman data telemetri curah hujan dan tinggi muka air."""

    __tablename__ = "t_telemetry"
    __table_args__ = (
        PrimaryKeyConstraint("telemetry_id", name="pk_t_telemetry"),
        UniqueConstraint("station_code", "recorded_at", name="uq_t_telemetry_station_time"),
        CheckConstraint("rainfall_mm >= 0", name="ck_t_telemetry_rainfall"),
        CheckConstraint("water_level_cm >= 0", name="ck_t_telemetry_water_level"),
        CheckConstraint("battery_pct BETWEEN 0 AND 100", name="ck_t_telemetry_battery_pct"),
        Index("idx_t_telemetry_station_time", "station_code", "recorded_at"),
    )

    telemetry_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    station_code: Mapped[str] = mapped_column(
        String(16), ForeignKey("t_station.station_code", name="fk_t_telemetry_station"), nullable=False
    )
    sync_batch_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("t_sync_batch.sync_batch_id", name="fk_t_telemetry_sync_batch"), nullable=True
    )
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    rainfall_mm: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    water_level_cm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    battery_pct: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    buffered: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    local_alarm_triggered: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    is_anomaly_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class ThresholdVersion(Base):
    """Konfigurasi ambang batas berversi per stasiun."""

    __tablename__ = "t_threshold_version"
    __table_args__ = (
        PrimaryKeyConstraint("threshold_version_id", name="pk_t_threshold_version"),
        UniqueConstraint("station_code", "version_no", name="uq_t_threshold_station_ver"),
        CheckConstraint("waspada_rain_mm >= 0", name="ck_t_threshold_w_rain"),
        CheckConstraint("siaga_rain_mm >= waspada_rain_mm", name="ck_t_threshold_s_rain"),
        CheckConstraint("awas_rain_mm >= siaga_rain_mm", name="ck_t_threshold_a_rain"),
        CheckConstraint("waspada_water_cm >= 0", name="ck_t_threshold_w_water"),
        CheckConstraint("siaga_water_cm >= waspada_water_cm", name="ck_t_threshold_s_water"),
        CheckConstraint("awas_water_cm >= siaga_water_cm", name="ck_t_threshold_a_water"),
        CheckConstraint(
            "approval_status IN ('DRAFT', 'APPROVED', 'SUPERSEDED', 'REJECTED')",
            name="ck_t_threshold_approval",
        ),
    )

    threshold_version_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    station_code: Mapped[str] = mapped_column(
        String(16), ForeignKey("t_station.station_code", name="fk_t_threshold_station"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    waspada_rain_mm: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    siaga_rain_mm: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    awas_rain_mm: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    waspada_water_cm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    siaga_water_cm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    awas_water_cm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    approval_status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'DRAFT'")
    )
    bpbd_approved_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_threshold_bpbd_user"), nullable=True
    )
    dpu_approval_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bmkg_approval_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    effective_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_threshold_created_by"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class AuditLog(Base):
    """Jejak audit immutable (append-only) aksi kritis sistem."""

    __tablename__ = "t_audit_log"
    __table_args__ = (
        PrimaryKeyConstraint("audit_id", name="pk_t_audit_log"),
        Index("idx_t_audit_log_entity", "entity_name", "entity_id", "created_at"),
    )

    audit_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_audit_log_user"), nullable=True
    )
    actor_label: Mapped[str] = mapped_column(String(100), nullable=False)
    action_type: Mapped[str] = mapped_column(String(48), nullable=False)
    entity_name: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    old_value: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB, nullable=True)
    new_value: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
