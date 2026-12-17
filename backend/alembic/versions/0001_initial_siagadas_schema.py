"""Initial SiagaDAS full PostgreSQL schema

Revision ID: 0001_initial_siagadas
Revises:
Create Date: 2026-12-17 17:10:00.000000

"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_initial_siagadas"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Membuat seluruh 26 tabel, constraint, dan indeks skema SiagaDAS Core."""
    # 1.1 Kelompok Data Master, Peran, dan Perangkat
    op.create_table(
        "t_das",
        sa.Column("das_id", sa.String(length=8), nullable=False),
        sa.Column("das_name", sa.String(length=100), nullable=False),
        sa.Column("url_slug", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("boundary_geojson", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("das_id", name="pk_t_das"),
        sa.UniqueConstraint("das_name", name="uq_t_das_name"),
        sa.UniqueConstraint("url_slug", name="uq_t_das_url_slug"),
    )

    op.create_table(
        "t_role",
        sa.Column("role_id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("role_code", sa.String(length=32), nullable=False),
        sa.Column("role_name", sa.String(length=80), nullable=False),
        sa.Column(
            "permissions_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("role_id", name="pk_t_role"),
        sa.UniqueConstraint("role_code", name="uq_t_role_code"),
    )

    op.create_table(
        "t_nagari",
        sa.Column("nagari_id", sa.String(length=10), nullable=False),
        sa.Column("das_id", sa.String(length=8), nullable=False),
        sa.Column("nagari_name", sa.String(length=100), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("district_name", sa.String(length=100), nullable=False),
        sa.Column("pilot_cluster", sa.SmallInteger(), nullable=True),
        sa.Column("center_lat", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("center_lng", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("pilot_cluster IN (1, 2, 3)", name="ck_t_nagari_pilot_cluster"),
        sa.ForeignKeyConstraint(["das_id"], ["t_das.das_id"], name="fk_t_nagari_das"),
        sa.PrimaryKeyConstraint("nagari_id", name="pk_t_nagari"),
        sa.UniqueConstraint("slug", name="uq_t_nagari_slug"),
    )

    op.create_table(
        "t_user",
        sa.Column("user_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("role_id", sa.SmallInteger(), nullable=False),
        sa.Column("nagari_id", sa.String(length=10), nullable=True),
        sa.Column("das_id", sa.String(length=8), nullable=True),
        sa.Column("username", sa.String(length=60), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=120), nullable=True),
        sa.Column("phone_number", sa.String(length=20), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("agency_name", sa.String(length=100), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["das_id"], ["t_das.das_id"], name="fk_t_user_das"),
        sa.ForeignKeyConstraint(["nagari_id"], ["t_nagari.nagari_id"], name="fk_t_user_nagari"),
        sa.ForeignKeyConstraint(["role_id"], ["t_role.role_id"], name="fk_t_user_role"),
        sa.PrimaryKeyConstraint("user_id", name="pk_t_user"),
        sa.UniqueConstraint("email", name="uq_t_user_email"),
        sa.UniqueConstraint("username", name="uq_t_user_username"),
    )

    op.create_table(
        "t_station",
        sa.Column("station_code", sa.String(length=16), nullable=False),
        sa.Column("das_id", sa.String(length=8), nullable=False),
        sa.Column("nagari_id", sa.String(length=10), nullable=False),
        sa.Column("station_name", sa.String(length=120), nullable=False),
        sa.Column("position_zone", sa.String(length=16), nullable=False),
        sa.Column("pilot_cluster", sa.SmallInteger(), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column(
            "health_status",
            sa.String(length=16),
            server_default=sa.text("'OFFLINE'"),
            nullable=False,
        ),
        sa.Column("battery_pct", sa.SmallInteger(), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("installed_at", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint("battery_pct BETWEEN 0 AND 100", name="ck_t_station_battery_pct"),
        sa.CheckConstraint(
            "health_status IN ('ONLINE', 'OFFLINE', 'FLATLINE', 'MAINTENANCE')",
            name="ck_t_station_health_status",
        ),
        sa.CheckConstraint("pilot_cluster IN (1, 2, 3)", name="ck_t_station_pilot_cluster"),
        sa.CheckConstraint(
            "position_zone IN ('HULU', 'TENGAH', 'HILIR')",
            name="ck_t_station_position_zone",
        ),
        sa.ForeignKeyConstraint(["das_id"], ["t_das.das_id"], name="fk_t_station_das"),
        sa.ForeignKeyConstraint(["nagari_id"], ["t_nagari.nagari_id"], name="fk_t_station_nagari"),
        sa.PrimaryKeyConstraint("station_code", name="pk_t_station"),
    )
    op.create_index("idx_t_station_health", "t_station", ["health_status", "last_seen_at"])

    op.create_table(
        "t_device_token",
        sa.Column("token_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("station_code", sa.String(length=16), nullable=False),
        sa.Column("token_hash", sa.String(length=255), nullable=False),
        sa.Column("token_label", sa.String(length=60), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "issued_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["t_user.user_id"], name="fk_t_device_token_user"),
        sa.ForeignKeyConstraint(
            ["station_code"], ["t_station.station_code"], name="fk_t_device_token_station"
        ),
        sa.PrimaryKeyConstraint("token_id", name="pk_t_device_token"),
        sa.UniqueConstraint("token_hash", name="uq_t_device_token_hash"),
    )

    op.create_table(
        "t_station_maintenance",
        sa.Column("maintenance_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("station_code", sa.String(length=16), nullable=False),
        sa.Column("technician_id", sa.BigInteger(), nullable=False),
        sa.Column("activity_type", sa.String(length=24), nullable=False),
        sa.Column("calibration_diff_pct", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("performed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "activity_type IN ('KALIBRASI', 'PERAWATAN_DAYA', 'PERBAIKAN', 'PENGGANTIAN')",
            name="ck_t_station_maint_activity",
        ),
        sa.ForeignKeyConstraint(
            ["station_code"], ["t_station.station_code"], name="fk_t_station_maint_station"
        ),
        sa.ForeignKeyConstraint(["technician_id"], ["t_user.user_id"], name="fk_t_station_maint_tech"),
        sa.PrimaryKeyConstraint("maintenance_id", name="pk_t_station_maintenance"),
    )

    op.create_table(
        "t_siren",
        sa.Column("siren_id", sa.String(length=10), nullable=False),
        sa.Column("nagari_id", sa.String(length=10), nullable=False),
        sa.Column("siren_name", sa.String(length=120), nullable=False),
        sa.Column("siren_type", sa.String(length=24), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column(
            "online_status",
            sa.String(length=16),
            server_default=sa.text("'OFFLINE'"),
            nullable=False,
        ),
        sa.Column("power_source", sa.String(length=32), nullable=True),
        sa.Column("siren_token_hash", sa.String(length=255), nullable=True),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint(
            "online_status IN ('ONLINE', 'OFFLINE', 'MAINTENANCE')",
            name="ck_t_siren_online_status",
        ),
        sa.CheckConstraint(
            "siren_type IN ('SIRENE_FISIK', 'PENGERAS_SUARA')",
            name="ck_t_siren_type",
        ),
        sa.ForeignKeyConstraint(["nagari_id"], ["t_nagari.nagari_id"], name="fk_t_siren_nagari"),
        sa.PrimaryKeyConstraint("siren_id", name="pk_t_siren"),
    )

    # 1.2 Kelompok Telemetri, Sinkronisasi, Ambang Batas, dan Audit
    op.create_table(
        "t_sync_batch",
        sa.Column("sync_batch_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("station_code", sa.String(length=16), nullable=False),
        sa.Column("total_records", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("inserted_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("duplicate_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "sync_status",
            sa.String(length=16),
            server_default=sa.text("'RECEIVED'"),
            nullable=False,
        ),
        sa.Column("oldest_record_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("newest_record_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("duplicate_count >= 0", name="ck_t_sync_batch_duplicate"),
        sa.CheckConstraint("inserted_count >= 0", name="ck_t_sync_batch_inserted"),
        sa.CheckConstraint(
            "sync_status IN ('RECEIVED', 'COMPLETED', 'PARTIAL', 'FAILED')",
            name="ck_t_sync_batch_status",
        ),
        sa.CheckConstraint("total_records >= 0", name="ck_t_sync_batch_total"),
        sa.ForeignKeyConstraint(
            ["station_code"], ["t_station.station_code"], name="fk_t_sync_batch_station"
        ),
        sa.PrimaryKeyConstraint("sync_batch_id", name="pk_t_sync_batch"),
    )
    op.create_index("idx_t_sync_batch_station", "t_sync_batch", ["station_code", "received_at"])

    op.create_table(
        "t_telemetry",
        sa.Column("telemetry_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("station_code", sa.String(length=16), nullable=False),
        sa.Column("sync_batch_id", sa.BigInteger(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rainfall_mm", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column("water_level_cm", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("battery_pct", sa.SmallInteger(), nullable=True),
        sa.Column("buffered", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "local_alarm_triggered",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("is_anomaly_flag", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("battery_pct BETWEEN 0 AND 100", name="ck_t_telemetry_battery_pct"),
        sa.CheckConstraint("rainfall_mm >= 0", name="ck_t_telemetry_rainfall"),
        sa.CheckConstraint("water_level_cm >= 0", name="ck_t_telemetry_water_level"),
        sa.ForeignKeyConstraint(
            ["station_code"], ["t_station.station_code"], name="fk_t_telemetry_station"
        ),
        sa.ForeignKeyConstraint(
            ["sync_batch_id"], ["t_sync_batch.sync_batch_id"], name="fk_t_telemetry_sync_batch"
        ),
        sa.PrimaryKeyConstraint("telemetry_id", name="pk_t_telemetry"),
        sa.UniqueConstraint("station_code", "recorded_at", name="uq_t_telemetry_station_time"),
    )
    op.create_index("idx_t_telemetry_station_time", "t_telemetry", ["station_code", "recorded_at"])

    op.create_table(
        "t_threshold_version",
        sa.Column("threshold_version_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("station_code", sa.String(length=16), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("waspada_rain_mm", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column("siaga_rain_mm", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column("awas_rain_mm", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column("waspada_water_cm", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("siaga_water_cm", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("awas_water_cm", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column(
            "approval_status",
            sa.String(length=16),
            server_default=sa.text("'DRAFT'"),
            nullable=False,
        ),
        sa.Column("bpbd_approved_by", sa.BigInteger(), nullable=True),
        sa.Column("dpu_approval_ref", sa.String(length=100), nullable=True),
        sa.Column("bmkg_approval_ref", sa.String(length=100), nullable=True),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("change_reason", sa.Text(), nullable=True),
        sa.Column("created_by", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("awas_rain_mm >= siaga_rain_mm", name="ck_t_threshold_a_rain"),
        sa.CheckConstraint("awas_water_cm >= siaga_water_cm", name="ck_t_threshold_a_water"),
        sa.CheckConstraint(
            "approval_status IN ('DRAFT', 'APPROVED', 'SUPERSEDED', 'REJECTED')",
            name="ck_t_threshold_approval",
        ),
        sa.CheckConstraint("siaga_rain_mm >= waspada_rain_mm", name="ck_t_threshold_s_rain"),
        sa.CheckConstraint("siaga_water_cm >= waspada_water_cm", name="ck_t_threshold_s_water"),
        sa.CheckConstraint("waspada_rain_mm >= 0", name="ck_t_threshold_w_rain"),
        sa.CheckConstraint("waspada_water_cm >= 0", name="ck_t_threshold_w_water"),
        sa.ForeignKeyConstraint(
            ["bpbd_approved_by"], ["t_user.user_id"], name="fk_t_threshold_bpbd_user"
        ),
        sa.ForeignKeyConstraint(["created_by"], ["t_user.user_id"], name="fk_t_threshold_created_by"),
        sa.ForeignKeyConstraint(
            ["station_code"], ["t_station.station_code"], name="fk_t_threshold_station"
        ),
        sa.PrimaryKeyConstraint("threshold_version_id", name="pk_t_threshold_version"),
        sa.UniqueConstraint("station_code", "version_no", name="uq_t_threshold_station_ver"),
    )

    op.create_table(
        "t_audit_log",
        sa.Column("audit_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("actor_label", sa.String(length=100), nullable=False),
        sa.Column("action_type", sa.String(length=48), nullable=False),
        sa.Column("entity_name", sa.String(length=60), nullable=False),
        sa.Column("entity_id", sa.String(length=64), nullable=False),
        sa.Column("old_value", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("new_value", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["t_user.user_id"], name="fk_t_audit_log_user"),
        sa.PrimaryKeyConstraint("audit_id", name="pk_t_audit_log"),
    )
    op.create_index("idx_t_audit_log_entity", "t_audit_log", ["entity_name", "entity_id", "created_at"])

    # 1.3 Kelompok Laporan Hulu, Peringatan Dini, dan Distribusi Multikanal
    op.create_table(
        "t_upstream_report",
        sa.Column("upstream_report_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("client_report_id", sa.String(length=64), nullable=False),
        sa.Column("nagari_id", sa.String(length=10), nullable=False),
        sa.Column("reporter_id", sa.BigInteger(), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("photo_path", sa.String(length=255), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column(
            "validation_status",
            sa.String(length=16),
            server_default=sa.text("'PENDING'"),
            nullable=False,
        ),
        sa.Column("verified_by", sa.BigInteger(), nullable=True),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "synced_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "category IN ('HUJAN_LEBAT', 'DEBIT_NAIK', 'MATERIAL_LONGSOR', 'AIR_KERUH', 'AMAN')",
            name="ck_t_upstream_category",
        ),
        sa.CheckConstraint(
            "validation_status IN ('PENDING', 'VERIFIED', 'REJECTED')",
            name="ck_t_upstream_val_status",
        ),
        sa.ForeignKeyConstraint(["nagari_id"], ["t_nagari.nagari_id"], name="fk_t_upstream_nagari"),
        sa.ForeignKeyConstraint(["reporter_id"], ["t_user.user_id"], name="fk_t_upstream_reporter"),
        sa.ForeignKeyConstraint(["verified_by"], ["t_user.user_id"], name="fk_t_upstream_verifier"),
        sa.PrimaryKeyConstraint("upstream_report_id", name="pk_t_upstream_report"),
        sa.UniqueConstraint("client_report_id", name="uq_t_upstream_client_id"),
    )
    op.create_index(
        "idx_t_upstream_report_nagari",
        "t_upstream_report",
        ["nagari_id", "validation_status", "reported_at"],
    )

    op.create_table(
        "t_alert",
        sa.Column("alert_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("das_id", sa.String(length=8), nullable=False),
        sa.Column("nagari_id", sa.String(length=10), nullable=True),
        sa.Column("alert_level", sa.String(length=16), nullable=False),
        sa.Column("source_type", sa.String(length=24), nullable=False),
        sa.Column(
            "confirmation_status",
            sa.String(length=24),
            server_default=sa.text("'PENDING'"),
            nullable=False,
        ),
        sa.Column(
            "validation_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("confirmation_deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_by", sa.BigInteger(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cap_identifier", sa.String(length=80), nullable=False),
        sa.Column("cap_xml_payload", sa.Text(), nullable=True),
        sa.Column("is_false_alarm", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("clarification_deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("clarification_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "triggered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "confirmation_status IN ('AUTO_SENT', 'PENDING', 'CONFIRMED', 'REJECTED', 'FAILSAFE_SENT', 'CANCELLED_FALSE_ALARM')",
            name="ck_t_alert_conf_status",
        ),
        sa.CheckConstraint("alert_level IN ('WASPADA', 'SIAGA', 'AWAS')", name="ck_t_alert_level"),
        sa.CheckConstraint(
            "source_type IN ('AUTO_WASPADA', 'MULTI_SENSOR', 'FAILSAFE', 'LOCAL_EDGE', 'MANUAL')",
            name="ck_t_alert_source_type",
        ),
        sa.ForeignKeyConstraint(["confirmed_by"], ["t_user.user_id"], name="fk_t_alert_confirmed_by"),
        sa.ForeignKeyConstraint(["das_id"], ["t_das.das_id"], name="fk_t_alert_das"),
        sa.ForeignKeyConstraint(["nagari_id"], ["t_nagari.nagari_id"], name="fk_t_alert_nagari"),
        sa.PrimaryKeyConstraint("alert_id", name="pk_t_alert"),
        sa.UniqueConstraint("cap_identifier", name="uq_t_alert_cap_identifier"),
    )
    op.create_index("idx_t_alert_das_status", "t_alert", ["das_id", "confirmation_status"])

    op.create_table(
        "t_alert_station",
        sa.Column("alert_station_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("alert_id", sa.BigInteger(), nullable=False),
        sa.Column("station_code", sa.String(length=16), nullable=False),
        sa.Column("telemetry_id", sa.BigInteger(), nullable=False),
        sa.Column("threshold_version_id", sa.BigInteger(), nullable=False),
        sa.Column("exceeded_metric", sa.String(length=24), nullable=False),
        sa.CheckConstraint(
            "exceeded_metric IN ('RAINFALL', 'WATER_LEVEL', 'BOTH')",
            name="ck_t_alert_station_metric",
        ),
        sa.ForeignKeyConstraint(["alert_id"], ["t_alert.alert_id"], name="fk_t_alert_station_alert"),
        sa.ForeignKeyConstraint(
            ["station_code"], ["t_station.station_code"], name="fk_t_alert_station_station"
        ),
        sa.ForeignKeyConstraint(
            ["telemetry_id"], ["t_telemetry.telemetry_id"], name="fk_t_alert_station_telemetry"
        ),
        sa.ForeignKeyConstraint(
            ["threshold_version_id"],
            ["t_threshold_version.threshold_version_id"],
            name="fk_t_alert_station_threshold",
        ),
        sa.PrimaryKeyConstraint("alert_station_id", name="pk_t_alert_station"),
    )

    op.create_table(
        "t_message_template",
        sa.Column("template_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("template_code", sa.String(length=40), nullable=False),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("alert_level", sa.String(length=32), nullable=False),
        sa.Column("wa_template_name", sa.String(length=100), nullable=True),
        sa.Column("wa_approval_status", sa.String(length=24), nullable=True),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "channel IN ('WHATSAPP', 'SMS', 'SIREN_TTS', 'WEB')",
            name="ck_t_msg_template_channel",
        ),
        sa.CheckConstraint(
            "alert_level IN ('WASPADA', 'SIAGA', 'AWAS', 'FALSE_ALARM_CLARIFICATION', 'OPT_IN')",
            name="ck_t_msg_template_level",
        ),
        sa.CheckConstraint(
            "wa_approval_status IN ('DRAFT', 'PENDING', 'APPROVED', 'REJECTED')",
            name="ck_t_msg_template_wa_status",
        ),
        sa.ForeignKeyConstraint(["updated_by"], ["t_user.user_id"], name="fk_t_msg_template_user"),
        sa.PrimaryKeyConstraint("template_id", name="pk_t_message_template"),
        sa.UniqueConstraint("template_code", name="uq_t_msg_template_code"),
    )

    op.create_table(
        "t_resident",
        sa.Column("resident_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("nagari_id", sa.String(length=10), nullable=False),
        sa.Column("dusun_name", sa.String(length=100), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("comm_category", sa.String(length=16), nullable=False),
        sa.Column("phone_number", sa.String(length=20), nullable=True),
        sa.Column(
            "wa_opt_in_status",
            sa.String(length=20),
            server_default=sa.text("'NOT_APPLICABLE'"),
            nullable=False,
        ),
        sa.Column("wa_last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_vulnerable", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("vulnerability_type", sa.String(length=32), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "comm_category IN ('WHATSAPP', 'SMS_ONLY', 'NO_PHONE')",
            name="ck_t_resident_comm_cat",
        ),
        sa.CheckConstraint(
            "vulnerability_type IN ('LANSIA', 'DISABILITAS', 'BALITA_IBU_HAMIL', 'TANPA_PONSEL')",
            name="ck_t_resident_vuln_type",
        ),
        sa.CheckConstraint(
            "wa_opt_in_status IN ('PENDING', 'OPTED_IN', 'OPTED_OUT', 'NOT_APPLICABLE')",
            name="ck_t_resident_wa_opt_in",
        ),
        sa.ForeignKeyConstraint(["nagari_id"], ["t_nagari.nagari_id"], name="fk_t_resident_nagari"),
        sa.ForeignKeyConstraint(["updated_by"], ["t_user.user_id"], name="fk_t_resident_updated_by"),
        sa.PrimaryKeyConstraint("resident_id", name="pk_t_resident"),
    )
    op.create_index(
        "idx_t_resident_nagari_cat",
        "t_resident",
        ["nagari_id", "comm_category", "is_vulnerable"],
    )

    op.create_table(
        "t_alert_delivery",
        sa.Column("delivery_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("alert_id", sa.BigInteger(), nullable=False),
        sa.Column("template_id", sa.BigInteger(), nullable=True),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("recipient_type", sa.String(length=16), nullable=False),
        sa.Column("resident_id", sa.BigInteger(), nullable=True),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("siren_id", sa.String(length=10), nullable=True),
        sa.Column("fallback_from_delivery_id", sa.BigInteger(), nullable=True),
        sa.Column("provider_message_id", sa.String(length=120), nullable=True),
        sa.Column(
            "delivery_status",
            sa.String(length=20),
            server_default=sa.text("'QUEUED'"),
            nullable=False,
        ),
        sa.Column("failure_reason", sa.String(length=255), nullable=True),
        sa.Column(
            "queued_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_or_acked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "channel IN ('WHATSAPP', 'SMS_DIRECT', 'SMS_FALLBACK', 'SIREN', 'WEB')",
            name="ck_t_alert_delivery_channel",
        ),
        sa.CheckConstraint(
            "recipient_type IN ('RESIDENT', 'VOLUNTEER', 'SIREN')",
            name="ck_t_alert_delivery_rcpt_type",
        ),
        sa.CheckConstraint(
            "delivery_status IN ('QUEUED', 'SENT', 'DELIVERED', 'FAILED', 'ACKED')",
            name="ck_t_alert_delivery_status",
        ),
        sa.ForeignKeyConstraint(["alert_id"], ["t_alert.alert_id"], name="fk_t_alert_delivery_alert"),
        sa.ForeignKeyConstraint(
            ["fallback_from_delivery_id"],
            ["t_alert_delivery.delivery_id"],
            name="fk_t_alert_delivery_fallback",
        ),
        sa.ForeignKeyConstraint(
            ["resident_id"], ["t_resident.resident_id"], name="fk_t_alert_delivery_resident"
        ),
        sa.ForeignKeyConstraint(["siren_id"], ["t_siren.siren_id"], name="fk_t_alert_delivery_siren"),
        sa.ForeignKeyConstraint(
            ["template_id"], ["t_message_template.template_id"], name="fk_t_alert_delivery_template"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["t_user.user_id"], name="fk_t_alert_delivery_user"),
        sa.PrimaryKeyConstraint("delivery_id", name="pk_t_alert_delivery"),
    )
    op.create_index(
        "idx_t_alert_delivery_alert_ch",
        "t_alert_delivery",
        ["alert_id", "channel", "delivery_status"],
    )

    op.create_table(
        "t_volunteer_assignment",
        sa.Column("assignment_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("nagari_id", sa.String(length=10), nullable=False),
        sa.Column("volunteer_user_id", sa.BigInteger(), nullable=False),
        sa.Column("resident_id", sa.BigInteger(), nullable=False),
        sa.Column("priority_level", sa.SmallInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("priority_level IN (1, 2, 3)", name="ck_t_vol_assign_priority"),
        sa.ForeignKeyConstraint(["nagari_id"], ["t_nagari.nagari_id"], name="fk_t_vol_assign_nagari"),
        sa.ForeignKeyConstraint(
            ["resident_id"], ["t_resident.resident_id"], name="fk_t_vol_assign_resident"
        ),
        sa.ForeignKeyConstraint(
            ["volunteer_user_id"], ["t_user.user_id"], name="fk_t_vol_assign_volunteer"
        ),
        sa.PrimaryKeyConstraint("assignment_id", name="pk_t_volunteer_assignment"),
    )

    # 1.4 Kelompok Evakuasi, Halaman Publik Warga, dan Latihan
    op.create_table(
        "t_critical_asset",
        sa.Column("asset_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("nagari_id", sa.String(length=10), nullable=False),
        sa.Column("asset_name", sa.String(length=120), nullable=False),
        sa.Column("asset_category", sa.String(length=24), nullable=False),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint("capacity >= 0", name="ck_t_critical_asset_cap"),
        sa.CheckConstraint(
            "asset_category IN ('SEKOLAH', 'PUSKESMAS', 'RUMAH_IBADAH', 'JEMBATAN', 'KANTOR_NAGARI', 'LAINNYA')",
            name="ck_t_critical_asset_cat",
        ),
        sa.ForeignKeyConstraint(
            ["nagari_id"], ["t_nagari.nagari_id"], name="fk_t_critical_asset_nagari"
        ),
        sa.PrimaryKeyConstraint("asset_id", name="pk_t_critical_asset"),
    )

    op.create_table(
        "t_assembly_point",
        sa.Column("assembly_point_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("nagari_id", sa.String(length=10), nullable=False),
        sa.Column("point_name", sa.String(length=120), nullable=False),
        sa.Column("address_desc", sa.Text(), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("capacity >= 0", name="ck_t_assembly_point_cap"),
        sa.ForeignKeyConstraint(
            ["nagari_id"], ["t_nagari.nagari_id"], name="fk_t_assembly_point_nagari"
        ),
        sa.PrimaryKeyConstraint("assembly_point_id", name="pk_t_assembly_point"),
    )

    op.create_table(
        "t_evacuation_route",
        sa.Column("route_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("nagari_id", sa.String(length=10), nullable=False),
        sa.Column("assembly_point_id", sa.BigInteger(), nullable=False),
        sa.Column("route_name", sa.String(length=120), nullable=False),
        sa.Column("geojson_geom", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("length_meters", sa.Numeric(precision=9, scale=2), nullable=True),
        sa.Column("estimated_minutes", sa.SmallInteger(), nullable=True),
        sa.Column(
            "condition_status",
            sa.String(length=24),
            server_default=sa.text("'LAYAK'"),
            nullable=False,
        ),
        sa.Column("version_no", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "condition_status IN ('LAYAK', 'PERLU_PERBAIKAN', 'TERPUTUS')",
            name="ck_t_evac_route_condition",
        ),
        sa.CheckConstraint("length_meters >= 0", name="ck_t_evac_route_length"),
        sa.ForeignKeyConstraint(
            ["assembly_point_id"],
            ["t_assembly_point.assembly_point_id"],
            name="fk_t_evac_route_assembly",
        ),
        sa.ForeignKeyConstraint(["nagari_id"], ["t_nagari.nagari_id"], name="fk_t_evac_route_nagari"),
        sa.ForeignKeyConstraint(["updated_by"], ["t_user.user_id"], name="fk_t_evac_route_updated_by"),
        sa.PrimaryKeyConstraint("route_id", name="pk_t_evacuation_route"),
    )

    op.create_table(
        "t_emergency_contact",
        sa.Column("contact_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("das_id", sa.String(length=8), nullable=True),
        sa.Column("nagari_id", sa.String(length=10), nullable=True),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("phone_number", sa.String(length=30), nullable=False),
        sa.Column("category", sa.String(length=24), nullable=False),
        sa.Column("display_order", sa.SmallInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("updated_by", sa.BigInteger(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "category IN ('BPBD', 'PUSKESMAS', 'WALI_NAGARI', 'SAR', 'POLSEK', 'LAINNYA')",
            name="ck_t_emg_contact_cat",
        ),
        sa.ForeignKeyConstraint(["das_id"], ["t_das.das_id"], name="fk_t_emg_contact_das"),
        sa.ForeignKeyConstraint(["nagari_id"], ["t_nagari.nagari_id"], name="fk_t_emg_contact_nagari"),
        sa.ForeignKeyConstraint(["updated_by"], ["t_user.user_id"], name="fk_t_emg_contact_user"),
        sa.PrimaryKeyConstraint("contact_id", name="pk_t_emergency_contact"),
    )

    op.create_table(
        "t_drill_schedule",
        sa.Column("drill_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("nagari_id", sa.String(length=10), nullable=False),
        sa.Column("coordinator_id", sa.BigInteger(), nullable=False),
        sa.Column("assembly_point_id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("golden_time_minutes", sa.SmallInteger(), nullable=False),
        sa.Column("target_participants", sa.Integer(), nullable=True),
        sa.Column(
            "drill_status",
            sa.String(length=16),
            server_default=sa.text("'PLANNED'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("golden_time_minutes > 0", name="ck_t_drill_sched_golden"),
        sa.CheckConstraint(
            "drill_status IN ('PLANNED', 'ONGOING', 'COMPLETED', 'CANCELLED')",
            name="ck_t_drill_sched_status",
        ),
        sa.CheckConstraint("target_participants >= 0", name="ck_t_drill_sched_target"),
        sa.ForeignKeyConstraint(
            ["assembly_point_id"],
            ["t_assembly_point.assembly_point_id"],
            name="fk_t_drill_sched_assembly",
        ),
        sa.ForeignKeyConstraint(["coordinator_id"], ["t_user.user_id"], name="fk_t_drill_sched_coord"),
        sa.ForeignKeyConstraint(["nagari_id"], ["t_nagari.nagari_id"], name="fk_t_drill_sched_nagari"),
        sa.PrimaryKeyConstraint("drill_id", name="pk_t_drill_schedule"),
    )

    op.create_table(
        "t_drill_attendance",
        sa.Column("attendance_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("drill_id", sa.BigInteger(), nullable=False),
        sa.Column("resident_id", sa.BigInteger(), nullable=True),
        sa.Column("participant_name", sa.String(length=120), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("arrived_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("travel_minutes", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("is_on_time", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("recorded_by", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["drill_id"], ["t_drill_schedule.drill_id"], name="fk_t_drill_att_drill"),
        sa.ForeignKeyConstraint(
            ["recorded_by"], ["t_user.user_id"], name="fk_t_drill_att_recorded_by"
        ),
        sa.ForeignKeyConstraint(
            ["resident_id"], ["t_resident.resident_id"], name="fk_t_drill_att_resident"
        ),
        sa.PrimaryKeyConstraint("attendance_id", name="pk_t_drill_attendance"),
    )

    op.create_table(
        "t_readiness_report",
        sa.Column("readiness_report_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("nagari_id", sa.String(length=10), nullable=False),
        sa.Column("submitted_by", sa.BigInteger(), nullable=False),
        sa.Column("period_year", sa.SmallInteger(), nullable=False),
        sa.Column("period_month", sa.SmallInteger(), nullable=False),
        sa.Column("route_check_status", sa.String(length=24), nullable=False),
        sa.Column("siren_check_status", sa.String(length=24), nullable=False),
        sa.Column("volunteer_ready_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("summary_notes", sa.Text(), nullable=True),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("period_month BETWEEN 1 AND 12", name="ck_t_readiness_month"),
        sa.CheckConstraint(
            "route_check_status IN ('SIAP', 'PERLU_PERBAIKAN', 'TERHAMBAT')",
            name="ck_t_readiness_route",
        ),
        sa.CheckConstraint(
            "siren_check_status IN ('NORMAL', 'TERGANGGU', 'BELUM_TERPASANG')",
            name="ck_t_readiness_siren",
        ),
        sa.CheckConstraint("volunteer_ready_count >= 0", name="ck_t_readiness_vol_count"),
        sa.CheckConstraint("period_year >= 2026", name="ck_t_readiness_year"),
        sa.ForeignKeyConstraint(["nagari_id"], ["t_nagari.nagari_id"], name="fk_t_readiness_nagari"),
        sa.ForeignKeyConstraint(
            ["submitted_by"], ["t_user.user_id"], name="fk_t_readiness_submitted_by"
        ),
        sa.PrimaryKeyConstraint("readiness_report_id", name="pk_t_readiness_report"),
    )


def downgrade() -> None:
    """Menghapus seluruh tabel skema SiagaDAS Core secara terbalik."""
    op.drop_table("t_readiness_report")
    op.drop_table("t_drill_attendance")
    op.drop_table("t_drill_schedule")
    op.drop_table("t_emergency_contact")
    op.drop_table("t_evacuation_route")
    op.drop_table("t_assembly_point")
    op.drop_table("t_critical_asset")
    op.drop_table("t_volunteer_assignment")
    op.drop_index("idx_t_alert_delivery_alert_ch", table_name="t_alert_delivery")
    op.drop_table("t_alert_delivery")
    op.drop_index("idx_t_resident_nagari_cat", table_name="t_resident")
    op.drop_table("t_resident")
    op.drop_table("t_message_template")
    op.drop_table("t_alert_station")
    op.drop_index("idx_t_alert_das_status", table_name="t_alert")
    op.drop_table("t_alert")
    op.drop_index("idx_t_upstream_report_nagari", table_name="t_upstream_report")
    op.drop_table("t_upstream_report")
    op.drop_index("idx_t_audit_log_entity", table_name="t_audit_log")
    op.drop_table("t_audit_log")
    op.drop_table("t_threshold_version")
    op.drop_index("idx_t_telemetry_station_time", table_name="t_telemetry")
    op.drop_table("t_telemetry")
    op.drop_index("idx_t_sync_batch_station", table_name="t_sync_batch")
    op.drop_table("t_sync_batch")
    op.drop_table("t_siren")
    op.drop_table("t_station_maintenance")
    op.drop_table("t_device_token")
    op.drop_index("idx_t_station_health", table_name="t_station")
    op.drop_table("t_station")
    op.drop_table("t_user")
    op.drop_table("t_nagari")
    op.drop_table("t_role")
    op.drop_table("t_das")
