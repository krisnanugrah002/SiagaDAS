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


class UpstreamReport(Base):
    """Laporan kondisi wilayah hulu dari relawan (mendukung simpan luring)."""

    __tablename__ = "t_upstream_report"
    __table_args__ = (
        PrimaryKeyConstraint("upstream_report_id", name="pk_t_upstream_report"),
        UniqueConstraint("client_report_id", name="uq_t_upstream_client_id"),
        CheckConstraint(
            "category IN ('HUJAN_LEBAT', 'DEBIT_NAIK', 'MATERIAL_LONGSOR', 'AIR_KERUH', 'AMAN')",
            name="ck_t_upstream_category",
        ),
        CheckConstraint(
            "validation_status IN ('PENDING', 'VERIFIED', 'REJECTED')",
            name="ck_t_upstream_val_status",
        ),
        Index("idx_t_upstream_report_nagari", "nagari_id", "validation_status", "reported_at"),
    )

    upstream_report_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    client_report_id: Mapped[str] = mapped_column(String(64), nullable=False)
    nagari_id: Mapped[str] = mapped_column(
        String(10), ForeignKey("t_nagari.nagari_id", name="fk_t_upstream_nagari"), nullable=False
    )
    reporter_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_upstream_reporter"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    photo_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    validation_status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'PENDING'")
    )
    verified_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_upstream_verifier"), nullable=True
    )
    reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class Alert(Base):
    """Peringatan dini berjenjang (WASPADA/SIAGA/AWAS) beserta status konfirmasi 90 detik."""

    __tablename__ = "t_alert"
    __table_args__ = (
        PrimaryKeyConstraint("alert_id", name="pk_t_alert"),
        UniqueConstraint("cap_identifier", name="uq_t_alert_cap_identifier"),
        CheckConstraint("alert_level IN ('WASPADA', 'SIAGA', 'AWAS')", name="ck_t_alert_level"),
        CheckConstraint(
            "source_type IN ('AUTO_WASPADA', 'MULTI_SENSOR', 'FAILSAFE', 'LOCAL_EDGE', 'MANUAL')",
            name="ck_t_alert_source_type",
        ),
        CheckConstraint(
            "confirmation_status IN ('AUTO_SENT', 'PENDING', 'CONFIRMED', 'REJECTED', 'FAILSAFE_SENT', 'CANCELLED_FALSE_ALARM')",
            name="ck_t_alert_conf_status",
        ),
        Index("idx_t_alert_das_status", "das_id", "confirmation_status"),
    )

    alert_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    das_id: Mapped[str] = mapped_column(
        String(8), ForeignKey("t_das.das_id", name="fk_t_alert_das"), nullable=False
    )
    nagari_id: Mapped[str | None] = mapped_column(
        String(10), ForeignKey("t_nagari.nagari_id", name="fk_t_alert_nagari"), nullable=True
    )
    alert_level: Mapped[str] = mapped_column(String(16), nullable=False)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    confirmation_status: Mapped[str] = mapped_column(
        String(24), nullable=False, server_default=text("'PENDING'")
    )
    validation_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    confirmation_deadline_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    confirmed_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_alert_confirmed_by"), nullable=True
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cap_identifier: Mapped[str] = mapped_column(String(80), nullable=False)
    cap_xml_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_false_alarm: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    clarification_deadline_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    clarification_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AlertStation(Base):
    """Bukti stasiun sensor pemicu sebuah peringatan."""

    __tablename__ = "t_alert_station"
    __table_args__ = (
        PrimaryKeyConstraint("alert_station_id", name="pk_t_alert_station"),
        CheckConstraint(
            "exceeded_metric IN ('RAINFALL', 'WATER_LEVEL', 'BOTH')",
            name="ck_t_alert_station_metric",
        ),
    )

    alert_station_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    alert_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("t_alert.alert_id", name="fk_t_alert_station_alert"), nullable=False
    )
    station_code: Mapped[str] = mapped_column(
        String(16), ForeignKey("t_station.station_code", name="fk_t_alert_station_station"), nullable=False
    )
    telemetry_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("t_telemetry.telemetry_id", name="fk_t_alert_station_telemetry"),
        nullable=False,
    )
    threshold_version_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("t_threshold_version.threshold_version_id", name="fk_t_alert_station_threshold"),
        nullable=False,
    )
    exceeded_metric: Mapped[str] = mapped_column(String(24), nullable=False)


class MessageTemplate(Base):
    """Templat pesan peringatan multikanal (WhatsApp, Web, Sirine)."""

    __tablename__ = "t_message_template"
    __table_args__ = (
        PrimaryKeyConstraint("template_id", name="pk_t_message_template"),
        UniqueConstraint("template_code", name="uq_t_msg_template_code"),
        CheckConstraint(
            "channel IN ('WHATSAPP', 'SMS', 'SIREN_TTS', 'WEB')",
            name="ck_t_msg_template_channel",
        ),
        CheckConstraint(
            "alert_level IN ('WASPADA', 'SIAGA', 'AWAS', 'FALSE_ALARM_CLARIFICATION', 'OPT_IN')",
            name="ck_t_msg_template_level",
        ),
        CheckConstraint(
            "wa_approval_status IN ('DRAFT', 'PENDING', 'APPROVED', 'REJECTED')",
            name="ck_t_msg_template_wa_status",
        ),
    )

    template_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    template_code: Mapped[str] = mapped_column(String(40), nullable=False)
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    alert_level: Mapped[str] = mapped_column(String(32), nullable=False)
    wa_template_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    wa_approval_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    updated_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_msg_template_user"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class Resident(Base):
    """Inventaris penduduk terpapar beserta kategori komunikasi dan kerentanan."""

    __tablename__ = "t_resident"
    __table_args__ = (
        PrimaryKeyConstraint("resident_id", name="pk_t_resident"),
        CheckConstraint(
            "comm_category IN ('WHATSAPP', 'SMS_ONLY', 'NO_PHONE')",
            name="ck_t_resident_comm_cat",
        ),
        CheckConstraint(
            "wa_opt_in_status IN ('PENDING', 'OPTED_IN', 'OPTED_OUT', 'NOT_APPLICABLE')",
            name="ck_t_resident_wa_opt_in",
        ),
        CheckConstraint(
            "vulnerability_type IN ('LANSIA', 'DISABILITAS', 'BALITA_IBU_HAMIL', 'TANPA_PONSEL')",
            name="ck_t_resident_vuln_type",
        ),
        Index("idx_t_resident_nagari_cat", "nagari_id", "comm_category", "is_vulnerable"),
    )

    resident_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    nagari_id: Mapped[str] = mapped_column(
        String(10), ForeignKey("t_nagari.nagari_id", name="fk_t_resident_nagari"), nullable=False
    )
    dusun_name: Mapped[str] = mapped_column(String(100), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    comm_category: Mapped[str] = mapped_column(String(16), nullable=False)
    phone_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    wa_opt_in_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'NOT_APPLICABLE'")
    )
    wa_last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_vulnerable: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    vulnerability_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    updated_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_resident_updated_by"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )


class AlertDelivery(Base):
    """Log pengiriman peringatan multikanal (WhatsApp, Sirine, Web) per penerima."""

    __tablename__ = "t_alert_delivery"
    __table_args__ = (
        PrimaryKeyConstraint("delivery_id", name="pk_t_alert_delivery"),
        CheckConstraint(
            "channel IN ('WHATSAPP', 'SMS_DIRECT', 'SMS_FALLBACK', 'SIREN', 'WEB')",
            name="ck_t_alert_delivery_channel",
        ),
        CheckConstraint(
            "recipient_type IN ('RESIDENT', 'VOLUNTEER', 'SIREN')",
            name="ck_t_alert_delivery_rcpt_type",
        ),
        CheckConstraint(
            "delivery_status IN ('QUEUED', 'SENT', 'DELIVERED', 'FAILED', 'ACKED')",
            name="ck_t_alert_delivery_status",
        ),
        Index("idx_t_alert_delivery_alert_ch", "alert_id", "channel", "delivery_status"),
    )

    delivery_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    alert_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("t_alert.alert_id", name="fk_t_alert_delivery_alert"), nullable=False
    )
    template_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("t_message_template.template_id", name="fk_t_alert_delivery_template"),
        nullable=True,
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    recipient_type: Mapped[str] = mapped_column(String(16), nullable=False)
    resident_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("t_resident.resident_id", name="fk_t_alert_delivery_resident"), nullable=True
    )
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_alert_delivery_user"), nullable=True
    )
    siren_id: Mapped[str | None] = mapped_column(
        String(10), ForeignKey("t_siren.siren_id", name="fk_t_alert_delivery_siren"), nullable=True
    )
    fallback_from_delivery_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("t_alert_delivery.delivery_id", name="fk_t_alert_delivery_fallback"),
        nullable=True,
    )
    provider_message_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    delivery_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'QUEUED'")
    )
    failure_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_or_acked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class VolunteerAssignment(Base):
    """Pemetaan pendampingan relawan terhadap warga rentan/tanpa ponsel."""

    __tablename__ = "t_volunteer_assignment"
    __table_args__ = (
        PrimaryKeyConstraint("assignment_id", name="pk_t_volunteer_assignment"),
        CheckConstraint("priority_level IN (1, 2, 3)", name="ck_t_vol_assign_priority"),
    )

    assignment_id: Mapped[int] = mapped_column(BigInteger, nullable=False, autoincrement=True)
    nagari_id: Mapped[str] = mapped_column(
        String(10), ForeignKey("t_nagari.nagari_id", name="fk_t_vol_assign_nagari"), nullable=False
    )
    volunteer_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("t_user.user_id", name="fk_t_vol_assign_volunteer"), nullable=False
    )
    resident_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("t_resident.resident_id", name="fk_t_vol_assign_resident"), nullable=False
    )
    priority_level: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("1")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
