from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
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


class Das(Base):
    """Master Daerah Aliran Sungai (DAS)."""

    __tablename__ = "t_das"
    __table_args__ = (
        PrimaryKeyConstraint("das_id", name="pk_t_das"),
        UniqueConstraint("das_name", name="uq_t_das_name"),
        UniqueConstraint("url_slug", name="uq_t_das_url_slug"),
    )

    das_id: Mapped[str] = mapped_column(String(8), nullable=False)
    das_name: Mapped[str] = mapped_column(String(100), nullable=False)
    url_slug: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    boundary_geojson: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class Role(Base):
    """Master peran pengguna RBAC (A1-A7)."""

    __tablename__ = "t_role"
    __table_args__ = (
        PrimaryKeyConstraint("role_id", name="pk_t_role"),
        UniqueConstraint("role_code", name="uq_t_role_code"),
    )

    role_id: Mapped[int] = mapped_column(SmallInteger, nullable=False, autoincrement=False)
    role_code: Mapped[str] = mapped_column(String(32), nullable=False)
    role_name: Mapped[str] = mapped_column(String(80), nullable=False)
    permissions_json: Mapped[list[Any] | dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class Nagari(Base):
    """Master nagari dalam wilayah DAS."""

    __tablename__ = "t_nagari"
    __table_args__ = (
        PrimaryKeyConstraint("nagari_id", name="pk_t_nagari"),
        UniqueConstraint("slug", name="uq_t_nagari_slug"),
        ForeignKeyConstraint_ := None,
        CheckConstraint("pilot_cluster IN (1, 2, 3)", name="ck_t_nagari_pilot_cluster"),
    )

    nagari_id: Mapped[str] = mapped_column(String(10), nullable=False)
    das_id: Mapped[str] = mapped_column(
        String(8), ForeignKey("t_das.das_id", name="fk_t_nagari_das"), nullable=False
    )
    nagari_name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    district_name: Mapped[str] = mapped_column(String(100), nullable=False)
    pilot_cluster: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    center_lat: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    center_lng: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


# Fix tuple without dummy None in Nagari.__table_args__
Nagari.__table_args__ = (
    PrimaryKeyConstraint("nagari_id", name="pk_t_nagari"),
    UniqueConstraint("slug", name="uq_t_nagari_slug"),
    CheckConstraint("pilot_cluster IN (1, 2, 3)", name="ck_t_nagari_pilot_cluster"),
)


class User(Base):
    """Akun pengguna sistem (aktor A1-A7)."""

    __tablename__ = "t_user"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", name="pk_t_user"),
        UniqueConstraint("username", name="uq_t_user_username"),
        UniqueConstraint("email", name="uq_t_user_email"),
    )

    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    role_id: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("t_role.role_id", name="fk_t_user_role"), nullable=False
    )
    nagari_id: Mapped[str | None] = mapped_column(
        String(10), ForeignKey("t_nagari.nagari_id", name="fk_t_user_nagari"), nullable=True
    )
    das_id: Mapped[str | None] = mapped_column(
        String(8), ForeignKey("t_das.das_id", name="fk_t_user_das"), nullable=True
    )
    username: Mapped[str] = mapped_column(String(60), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    agency_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class Station(Base):
    """Master 42 titik pantau hujan & tinggi muka air."""

    __tablename__ = "t_station"
    __table_args__ = (
        PrimaryKeyConstraint("station_code", name="pk_t_station"),
        CheckConstraint("position_zone IN ('HULU', 'TENGAH', 'HILIR')", name="ck_t_station_position_zone"),
        CheckConstraint("pilot_cluster IN (1, 2, 3)", name="ck_t_station_pilot_cluster"),
        CheckConstraint(
            "health_status IN ('ONLINE', 'OFFLINE', 'FLATLINE', 'MAINTENANCE')",
            name="ck_t_station_health_status",
        ),
        CheckConstraint("battery_pct BETWEEN 0 AND 100", name="ck_t_station_battery_pct"),
        Index("idx_t_station_health", "health_status", "last_seen_at"),
    )

    station_code: Mapped[str] = mapped_column(String(16), nullable=False)
    das_id: Mapped[str] = mapped_column(
        String(8), ForeignKey("t_das.das_id", name="fk_t_station_das"), nullable=False
    )
    nagari_id: Mapped[str] = mapped_column(
        String(10), ForeignKey("t_nagari.nagari_id", name="fk_t_station_nagari"), nullable=False
    )
    station_name: Mapped[str] = mapped_column(String(120), nullable=False)
    position_zone: Mapped[str] = mapped_column(String(16), nullable=False)
    pilot_cluster: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    health_status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'OFFLINE'")
    )
    battery_pct: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    installed_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class DeviceToken(Base):
    """Bearer token unik per perangkat/stasiun sensor."""

    __tablename__ = "t_device_token"
    __table_args__ = (
        PrimaryKeyConstraint("token_id", name="pk_t_device_token"),
        UniqueConstraint("token_hash", name="uq_t_device_token_hash"),
    )

    token_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    station_code: Mapped[str] = mapped_column(
        String(16), ForeignKey("t_station.station_code", name="fk_t_device_token_station"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    token_label: Mapped[str | None] = mapped_column(String(60), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_device_token_user"), nullable=True
    )


class StationMaintenance(Base):
    """Riwayat kalibrasi dan perawatan titik pantau."""

    __tablename__ = "t_station_maintenance"
    __table_args__ = (
        PrimaryKeyConstraint("maintenance_id", name="pk_t_station_maintenance"),
        CheckConstraint(
            "activity_type IN ('KALIBRASI', 'PERAWATAN_DAYA', 'PERBAIKAN', 'PENGGANTIAN')",
            name="ck_t_station_maint_activity",
        ),
    )

    maintenance_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    station_code: Mapped[str] = mapped_column(
        String(16), ForeignKey("t_station.station_code", name="fk_t_station_maint_station"), nullable=False
    )
    technician_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_station_maint_tech"), nullable=False
    )
    activity_type: Mapped[str] = mapped_column(String(24), nullable=False)
    calibration_diff_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class Siren(Base):
    """Master unit sirine peringatan dini per nagari."""

    __tablename__ = "t_siren"
    __table_args__ = (
        PrimaryKeyConstraint("siren_id", name="pk_t_siren"),
        CheckConstraint("siren_type IN ('SIRENE_FISIK', 'PENGERAS_SUARA')", name="ck_t_siren_type"),
        CheckConstraint(
            "online_status IN ('ONLINE', 'OFFLINE', 'MAINTENANCE')",
            name="ck_t_siren_online_status",
        ),
    )

    siren_id: Mapped[str] = mapped_column(String(10), nullable=False)
    nagari_id: Mapped[str] = mapped_column(
        String(10), ForeignKey("t_nagari.nagari_id", name="fk_t_siren_nagari"), nullable=False
    )
    siren_name: Mapped[str] = mapped_column(String(120), nullable=False)
    siren_type: Mapped[str] = mapped_column(String(24), nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    online_status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'OFFLINE'")
    )
    power_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    siren_token_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
