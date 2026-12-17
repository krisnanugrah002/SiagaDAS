from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CriticalAsset(Base):
    """Aset kritis di nagari (sekolah, puskesmas, rumah ibadah, jembatan, dll.)."""

    __tablename__ = "t_critical_asset"
    __table_args__ = (
        PrimaryKeyConstraint("asset_id", name="pk_t_critical_asset"),
        CheckConstraint(
            "asset_category IN ('SEKOLAH', 'PUSKESMAS', 'RUMAH_IBADAH', 'JEMBATAN', 'KANTOR_NAGARI', 'LAINNYA')",
            name="ck_t_critical_asset_cat",
        ),
        CheckConstraint("capacity >= 0", name="ck_t_critical_asset_cap"),
    )

    asset_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    nagari_id: Mapped[str] = mapped_column(
        String(10), ForeignKey("t_nagari.nagari_id", name="fk_t_critical_asset_nagari"), nullable=False
    )
    asset_name: Mapped[str] = mapped_column(String(120), nullable=False)
    asset_category: Mapped[str] = mapped_column(String(24), nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class AssemblyPoint(Base):
    """Titik kumpul aman evakuasi warga per nagari."""

    __tablename__ = "t_assembly_point"
    __table_args__ = (
        PrimaryKeyConstraint("assembly_point_id", name="pk_t_assembly_point"),
        CheckConstraint("capacity >= 0", name="ck_t_assembly_point_cap"),
    )

    assembly_point_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    nagari_id: Mapped[str] = mapped_column(
        String(10), ForeignKey("t_nagari.nagari_id", name="fk_t_assembly_point_nagari"), nullable=False
    )
    point_name: Mapped[str] = mapped_column(String(120), nullable=False)
    address_desc: Mapped[str | None] = mapped_column(Text, nullable=True)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class EvacuationRoute(Base):
    """Jalur evakuasi resmi berformat GeoJSON menuju titik kumpul."""

    __tablename__ = "t_evacuation_route"
    __table_args__ = (
        PrimaryKeyConstraint("route_id", name="pk_t_evacuation_route"),
        CheckConstraint("length_meters >= 0", name="ck_t_evac_route_length"),
        CheckConstraint(
            "condition_status IN ('LAYAK', 'PERLU_PERBAIKAN', 'TERPUTUS')",
            name="ck_t_evac_route_condition",
        ),
    )

    route_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    nagari_id: Mapped[str] = mapped_column(
        String(10), ForeignKey("t_nagari.nagari_id", name="fk_t_evac_route_nagari"), nullable=False
    )
    assembly_point_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("t_assembly_point.assembly_point_id", name="fk_t_evac_route_assembly"),
        nullable=False,
    )
    route_name: Mapped[str] = mapped_column(String(120), nullable=False)
    geojson_geom: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    length_meters: Mapped[Decimal | None] = mapped_column(Numeric(9, 2), nullable=True)
    estimated_minutes: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    condition_status: Mapped[str] = mapped_column(
        String(24), nullable=False, server_default=text("'LAYAK'")
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    updated_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_evac_route_updated_by"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class EmergencyContact(Base):
    """Kontak hotline darurat resmi untuk halaman publik tanpa login."""

    __tablename__ = "t_emergency_contact"
    __table_args__ = (
        PrimaryKeyConstraint("contact_id", name="pk_t_emergency_contact"),
        CheckConstraint(
            "category IN ('BPBD', 'PUSKESMAS', 'WALI_NAGARI', 'SAR', 'POLSEK', 'LAINNYA')",
            name="ck_t_emg_contact_cat",
        ),
    )

    contact_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    das_id: Mapped[str | None] = mapped_column(
        String(8), ForeignKey("t_das.das_id", name="fk_t_emg_contact_das"), nullable=True
    )
    nagari_id: Mapped[str | None] = mapped_column(
        String(10), ForeignKey("t_nagari.nagari_id", name="fk_t_emg_contact_nagari"), nullable=True
    )
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(30), nullable=False)
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    display_order: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("1"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    updated_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_emg_contact_user"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class DrillSchedule(Base):
    """Jadwal latihan evakuasi nagari beserta batas golden time."""

    __tablename__ = "t_drill_schedule"
    __table_args__ = (
        PrimaryKeyConstraint("drill_id", name="pk_t_drill_schedule"),
        CheckConstraint("golden_time_minutes > 0", name="ck_t_drill_sched_golden"),
        CheckConstraint("target_participants >= 0", name="ck_t_drill_sched_target"),
        CheckConstraint(
            "drill_status IN ('PLANNED', 'ONGOING', 'COMPLETED', 'CANCELLED')",
            name="ck_t_drill_sched_status",
        ),
    )

    drill_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    nagari_id: Mapped[str] = mapped_column(
        String(10), ForeignKey("t_nagari.nagari_id", name="fk_t_drill_sched_nagari"), nullable=False
    )
    coordinator_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_drill_sched_coord"), nullable=False
    )
    assembly_point_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("t_assembly_point.assembly_point_id", name="fk_t_drill_sched_assembly"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    golden_time_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    target_participants: Mapped[int | None] = mapped_column(Integer, nullable=True)
    drill_status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'PLANNED'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class DrillAttendance(Base):
    """Pencatatan kehadiran dan waktu tiba peserta latihan evakuasi."""

    __tablename__ = "t_drill_attendance"
    __table_args__ = (PrimaryKeyConstraint("attendance_id", name="pk_t_drill_attendance"),)

    attendance_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    drill_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("t_drill_schedule.drill_id", name="fk_t_drill_att_drill"), nullable=False
    )
    resident_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("t_resident.resident_id", name="fk_t_drill_att_resident"), nullable=True
    )
    participant_name: Mapped[str] = mapped_column(String(120), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    arrived_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    travel_minutes: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    is_on_time: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    recorded_by: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_drill_att_recorded_by"), nullable=False
    )


class ReadinessReport(Base):
    """Laporan kesiapsiagaan bulanan nagari."""

    __tablename__ = "t_readiness_report"
    __table_args__ = (
        PrimaryKeyConstraint("readiness_report_id", name="pk_t_readiness_report"),
        CheckConstraint("period_year >= 2026", name="ck_t_readiness_year"),
        CheckConstraint("period_month BETWEEN 1 AND 12", name="ck_t_readiness_month"),
        CheckConstraint(
            "route_check_status IN ('SIAP', 'PERLU_PERBAIKAN', 'TERHAMBAT')",
            name="ck_t_readiness_route",
        ),
        CheckConstraint(
            "siren_check_status IN ('NORMAL', 'TERGANGGU', 'BELUM_TERPASANG')",
            name="ck_t_readiness_siren",
        ),
        CheckConstraint("volunteer_ready_count >= 0", name="ck_t_readiness_vol_count"),
    )

    readiness_report_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    nagari_id: Mapped[str] = mapped_column(
        String(10), ForeignKey("t_nagari.nagari_id", name="fk_t_readiness_nagari"), nullable=False
    )
    submitted_by: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_readiness_submitted_by"), nullable=False
    )
    period_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    period_month: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    route_check_status: Mapped[str] = mapped_column(String(24), nullable=False)
    siren_check_status: Mapped[str] = mapped_column(String(24), nullable=False)
    volunteer_ready_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    summary_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
