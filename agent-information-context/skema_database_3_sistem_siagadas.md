# Skema Database — Ekosistem 3 Sistem SiagaDAS

Dokumen ini memisahkan rancangan skema penyimpanan data untuk masing-masing repositori agar batas tanggung jawab (*bounded context*) jelas dan tidak terjadi ketergantungan basis data langsung antar-aplikasi:

1. **SiagaDAS (Core System)** — **PostgreSQL** (Single Source of Truth seluruh data master, telemetri, peringatan, pengguna, dan publik). Mengacu pada `siagadas_pdm.sql` dengan tambahan tabel `t_emergency_contact` (untuk hotline halaman publik warga) serta kolom token autentikasi minimal pada `t_siren`.
2. **Web Simulator Sensor** — **Client-Side Storage (IndexedDB / LocalStorage)** di browser (tidak wajib memakai server DB terpisah), untuk menampung *cache* ambang batas aktif, token perangkat per titik, dan antrean telemetri *offline* (`buffered = true`).
3. **Web Sirene Virtual** — **Client-Side Storage (LocalStorage / IndexedDB)** di browser per route (`/das1`, `/das2`, `/das3`), untuk menyimpan state *toggle* Online/Offline tiap *tile*, riwayat *alert* aktif lokal, dan status audio.

---

## 1. Skema Database: SiagaDAS (Core — PostgreSQL)

### 1.1 Kelompok Data Master, Peran, dan Perangkat

```sql
CREATE TABLE t_das (
    das_id VARCHAR(8) NOT NULL,
    das_name VARCHAR(100) NOT NULL,
    url_slug VARCHAR(32) NOT NULL, -- contoh: 'das1', 'das2', 'das3' (untuk routing Web Sirene)
    description TEXT,
    boundary_geojson JSONB,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_das PRIMARY KEY (das_id),
    CONSTRAINT uq_t_das_name UNIQUE (das_name),
    CONSTRAINT uq_t_das_url_slug UNIQUE (url_slug)
);

CREATE TABLE t_role (
    role_id SMALLINT NOT NULL,
    role_code VARCHAR(32) NOT NULL,
    role_name VARCHAR(80) NOT NULL,
    permissions_json JSONB NOT NULL DEFAULT '[]',
    description TEXT,
    CONSTRAINT pk_t_role PRIMARY KEY (role_id),
    CONSTRAINT uq_t_role_code UNIQUE (role_code)
);

CREATE TABLE t_nagari (
    nagari_id VARCHAR(10) NOT NULL,
    das_id VARCHAR(8) NOT NULL,
    nagari_name VARCHAR(100) NOT NULL,
    slug VARCHAR(80) NOT NULL,
    district_name VARCHAR(100) NOT NULL,
    pilot_cluster SMALLINT,
    center_lat NUMERIC(9,6),
    center_lng NUMERIC(9,6),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_nagari PRIMARY KEY (nagari_id),
    CONSTRAINT uq_t_nagari_slug UNIQUE (slug),
    CONSTRAINT fk_t_nagari_das FOREIGN KEY (das_id) REFERENCES t_das (das_id),
    CONSTRAINT ck_t_nagari_pilot_cluster CHECK (pilot_cluster IN (1, 2, 3))
);

CREATE TABLE t_user (
    user_id BIGSERIAL NOT NULL,
    role_id SMALLINT NOT NULL,
    nagari_id VARCHAR(10),
    das_id VARCHAR(8),
    username VARCHAR(60) NOT NULL,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(120),
    phone_number VARCHAR(20),
    password_hash VARCHAR(255) NOT NULL,
    agency_name VARCHAR(100),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_user PRIMARY KEY (user_id),
    CONSTRAINT uq_t_user_username UNIQUE (username),
    CONSTRAINT uq_t_user_email UNIQUE (email),
    CONSTRAINT fk_t_user_role FOREIGN KEY (role_id) REFERENCES t_role (role_id),
    CONSTRAINT fk_t_user_nagari FOREIGN KEY (nagari_id) REFERENCES t_nagari (nagari_id),
    CONSTRAINT fk_t_user_das FOREIGN KEY (das_id) REFERENCES t_das (das_id)
);

CREATE TABLE t_station (
    station_code VARCHAR(16) NOT NULL,
    das_id VARCHAR(8) NOT NULL,
    nagari_id VARCHAR(10) NOT NULL,
    station_name VARCHAR(120) NOT NULL,
    position_zone VARCHAR(16) NOT NULL,
    pilot_cluster SMALLINT NOT NULL,
    latitude NUMERIC(9,6) NOT NULL,
    longitude NUMERIC(9,6) NOT NULL,
    health_status VARCHAR(16) NOT NULL DEFAULT 'OFFLINE',
    battery_pct SMALLINT,
    last_seen_at TIMESTAMP WITH TIME ZONE,
    installed_at DATE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT pk_t_station PRIMARY KEY (station_code),
    CONSTRAINT fk_t_station_das FOREIGN KEY (das_id) REFERENCES t_das (das_id),
    CONSTRAINT fk_t_station_nagari FOREIGN KEY (nagari_id) REFERENCES t_nagari (nagari_id),
    CONSTRAINT ck_t_station_position_zone CHECK (position_zone IN ('HULU', 'TENGAH', 'HILIR')),
    CONSTRAINT ck_t_station_pilot_cluster CHECK (pilot_cluster IN (1, 2, 3)),
    CONSTRAINT ck_t_station_health_status CHECK (health_status IN ('ONLINE', 'OFFLINE', 'FLATLINE', 'MAINTENANCE')),
    CONSTRAINT ck_t_station_battery_pct CHECK (battery_pct BETWEEN 0 AND 100)
);

CREATE TABLE t_device_token (
    token_id BIGSERIAL NOT NULL,
    station_code VARCHAR(16) NOT NULL,
    token_hash VARCHAR(255) NOT NULL,
    token_label VARCHAR(60),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    issued_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    revoked_at TIMESTAMP WITH TIME ZONE,
    created_by BIGINT,
    CONSTRAINT pk_t_device_token PRIMARY KEY (token_id),
    CONSTRAINT uq_t_device_token_hash UNIQUE (token_hash),
    CONSTRAINT fk_t_device_token_station FOREIGN KEY (station_code) REFERENCES t_station (station_code),
    CONSTRAINT fk_t_device_token_user FOREIGN KEY (created_by) REFERENCES t_user (user_id)
);

CREATE TABLE t_station_maintenance (
    maintenance_id BIGSERIAL NOT NULL,
    station_code VARCHAR(16) NOT NULL,
    technician_id BIGINT NOT NULL,
    activity_type VARCHAR(24) NOT NULL,
    calibration_diff_pct NUMERIC(5,2),
    notes TEXT NOT NULL,
    performed_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_station_maintenance PRIMARY KEY (maintenance_id),
    CONSTRAINT fk_t_station_maint_station FOREIGN KEY (station_code) REFERENCES t_station (station_code),
    CONSTRAINT fk_t_station_maint_tech FOREIGN KEY (technician_id) REFERENCES t_user (user_id),
    CONSTRAINT ck_t_station_maint_activity CHECK (activity_type IN ('KALIBRASI', 'PERAWATAN_DAYA', 'PERBAIKAN', 'PENGGANTIAN'))
);

CREATE TABLE t_siren (
    siren_id VARCHAR(10) NOT NULL,
    nagari_id VARCHAR(10) NOT NULL,
    siren_name VARCHAR(120) NOT NULL,
    siren_type VARCHAR(24) NOT NULL,
    latitude NUMERIC(9,6) NOT NULL,
    longitude NUMERIC(9,6) NOT NULL,
    online_status VARCHAR(16) NOT NULL DEFAULT 'OFFLINE',
    power_source VARCHAR(32),
    siren_token_hash VARCHAR(255), -- Tambahan: auth minimal heartbeat & ACK (ADR-04)
    last_heartbeat_at TIMESTAMP WITH TIME ZONE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT pk_t_siren PRIMARY KEY (siren_id),
    CONSTRAINT fk_t_siren_nagari FOREIGN KEY (nagari_id) REFERENCES t_nagari (nagari_id),
    CONSTRAINT ck_t_siren_type CHECK (siren_type IN ('SIRENE_FISIK', 'PENGERAS_SUARA')),
    CONSTRAINT ck_t_siren_online_status CHECK (online_status IN ('ONLINE', 'OFFLINE', 'MAINTENANCE'))
);
```

### 1.2 Kelompok Telemetri, Sinkronisasi, Ambang Batas, dan Audit

```sql
CREATE TABLE t_sync_batch (
    sync_batch_id BIGSERIAL NOT NULL,
    station_code VARCHAR(16) NOT NULL,
    total_records INT NOT NULL DEFAULT 0,
    inserted_count INT NOT NULL DEFAULT 0,
    duplicate_count INT NOT NULL DEFAULT 0,
    sync_status VARCHAR(16) NOT NULL DEFAULT 'RECEIVED',
    oldest_record_at TIMESTAMP WITH TIME ZONE,
    newest_record_at TIMESTAMP WITH TIME ZONE,
    received_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_sync_batch PRIMARY KEY (sync_batch_id),
    CONSTRAINT fk_t_sync_batch_station FOREIGN KEY (station_code) REFERENCES t_station (station_code),
    CONSTRAINT ck_t_sync_batch_total CHECK (total_records >= 0),
    CONSTRAINT ck_t_sync_batch_inserted CHECK (inserted_count >= 0),
    CONSTRAINT ck_t_sync_batch_duplicate CHECK (duplicate_count >= 0),
    CONSTRAINT ck_t_sync_batch_status CHECK (sync_status IN ('RECEIVED', 'COMPLETED', 'PARTIAL', 'FAILED'))
);

CREATE TABLE t_telemetry (
    telemetry_id BIGSERIAL NOT NULL,
    station_code VARCHAR(16) NOT NULL,
    sync_batch_id BIGINT,
    recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
    rainfall_mm NUMERIC(7,2) NOT NULL,
    water_level_cm NUMERIC(8,2) NOT NULL,
    battery_pct SMALLINT,
    buffered BOOLEAN NOT NULL DEFAULT FALSE,
    local_alarm_triggered BOOLEAN NOT NULL DEFAULT FALSE,
    is_anomaly_flag BOOLEAN NOT NULL DEFAULT FALSE,
    ingested_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_telemetry PRIMARY KEY (telemetry_id),
    CONSTRAINT uq_t_telemetry_station_time UNIQUE (station_code, recorded_at),
    CONSTRAINT fk_t_telemetry_station FOREIGN KEY (station_code) REFERENCES t_station (station_code),
    CONSTRAINT fk_t_telemetry_sync_batch FOREIGN KEY (sync_batch_id) REFERENCES t_sync_batch (sync_batch_id),
    CONSTRAINT ck_t_telemetry_rainfall CHECK (rainfall_mm >= 0),
    CONSTRAINT ck_t_telemetry_water_level CHECK (water_level_cm >= 0),
    CONSTRAINT ck_t_telemetry_battery_pct CHECK (battery_pct BETWEEN 0 AND 100)
);

CREATE TABLE t_threshold_version (
    threshold_version_id BIGSERIAL NOT NULL,
    station_code VARCHAR(16) NOT NULL,
    version_no INT NOT NULL,
    waspada_rain_mm NUMERIC(7,2) NOT NULL,
    siaga_rain_mm NUMERIC(7,2) NOT NULL,
    awas_rain_mm NUMERIC(7,2) NOT NULL,
    waspada_water_cm NUMERIC(8,2) NOT NULL,
    siaga_water_cm NUMERIC(8,2) NOT NULL,
    awas_water_cm NUMERIC(8,2) NOT NULL,
    approval_status VARCHAR(16) NOT NULL DEFAULT 'DRAFT',
    bpbd_approved_by BIGINT,
    dpu_approval_ref VARCHAR(100),
    bmkg_approval_ref VARCHAR(100),
    effective_from TIMESTAMP WITH TIME ZONE,
    effective_to TIMESTAMP WITH TIME ZONE,
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    change_reason TEXT,
    created_by BIGINT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_threshold_version PRIMARY KEY (threshold_version_id),
    CONSTRAINT uq_t_threshold_station_ver UNIQUE (station_code, version_no),
    CONSTRAINT fk_t_threshold_station FOREIGN KEY (station_code) REFERENCES t_station (station_code),
    CONSTRAINT fk_t_threshold_bpbd_user FOREIGN KEY (bpbd_approved_by) REFERENCES t_user (user_id),
    CONSTRAINT fk_t_threshold_created_by FOREIGN KEY (created_by) REFERENCES t_user (user_id),
    CONSTRAINT ck_t_threshold_w_rain CHECK (waspada_rain_mm >= 0),
    CONSTRAINT ck_t_threshold_s_rain CHECK (siaga_rain_mm >= waspada_rain_mm),
    CONSTRAINT ck_t_threshold_a_rain CHECK (awas_rain_mm >= siaga_rain_mm),
    CONSTRAINT ck_t_threshold_w_water CHECK (waspada_water_cm >= 0),
    CONSTRAINT ck_t_threshold_s_water CHECK (siaga_water_cm >= waspada_water_cm),
    CONSTRAINT ck_t_threshold_a_water CHECK (awas_water_cm >= siaga_water_cm),
    CONSTRAINT ck_t_threshold_approval CHECK (approval_status IN ('DRAFT', 'APPROVED', 'SUPERSEDED', 'REJECTED'))
);

CREATE TABLE t_audit_log (
    audit_id BIGSERIAL NOT NULL,
    user_id BIGINT,
    actor_label VARCHAR(100) NOT NULL,
    action_type VARCHAR(48) NOT NULL,
    entity_name VARCHAR(60) NOT NULL,
    entity_id VARCHAR(64) NOT NULL,
    old_value JSONB,
    new_value JSONB,
    ip_address VARCHAR(45),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_audit_log PRIMARY KEY (audit_id),
    CONSTRAINT fk_t_audit_log_user FOREIGN KEY (user_id) REFERENCES t_user (user_id)
);
```

### 1.3 Kelompok Laporan Hulu, Peringatan Dini, dan Distribusi Multikanal

```sql
CREATE TABLE t_upstream_report (
    upstream_report_id BIGSERIAL NOT NULL,
    client_report_id VARCHAR(64) NOT NULL,
    nagari_id VARCHAR(10) NOT NULL,
    reporter_id BIGINT NOT NULL,
    category VARCHAR(32) NOT NULL,
    description TEXT,
    photo_path VARCHAR(255),
    latitude NUMERIC(9,6),
    longitude NUMERIC(9,6),
    validation_status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    verified_by BIGINT,
    reported_at TIMESTAMP WITH TIME ZONE NOT NULL,
    synced_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_upstream_report PRIMARY KEY (upstream_report_id),
    CONSTRAINT uq_t_upstream_client_id UNIQUE (client_report_id),
    CONSTRAINT fk_t_upstream_nagari FOREIGN KEY (nagari_id) REFERENCES t_nagari (nagari_id),
    CONSTRAINT fk_t_upstream_reporter FOREIGN KEY (reporter_id) REFERENCES t_user (user_id),
    CONSTRAINT fk_t_upstream_verifier FOREIGN KEY (verified_by) REFERENCES t_user (user_id),
    CONSTRAINT ck_t_upstream_category CHECK (category IN ('HUJAN_LEBAT', 'DEBIT_NAIK', 'MATERIAL_LONGSOR', 'AIR_KERUH', 'AMAN')),
    CONSTRAINT ck_t_upstream_val_status CHECK (validation_status IN ('PENDING', 'VERIFIED', 'REJECTED'))
);

CREATE TABLE t_alert (
    alert_id BIGSERIAL NOT NULL,
    das_id VARCHAR(8) NOT NULL,
    nagari_id VARCHAR(10),
    alert_level VARCHAR(16) NOT NULL,
    source_type VARCHAR(24) NOT NULL,
    confirmation_status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
    validation_summary JSONB NOT NULL DEFAULT '{}',
    confirmation_deadline_at TIMESTAMP WITH TIME ZONE, -- triggered_at + 90 detik
    confirmed_by BIGINT,
    confirmed_at TIMESTAMP WITH TIME ZONE,
    cap_identifier VARCHAR(80) NOT NULL,
    cap_xml_payload TEXT,
    is_false_alarm BOOLEAN NOT NULL DEFAULT FALSE,
    clarification_deadline_at TIMESTAMP WITH TIME ZONE, -- maksimal + 48 jam
    clarification_sent_at TIMESTAMP WITH TIME ZONE,
    triggered_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT pk_t_alert PRIMARY KEY (alert_id),
    CONSTRAINT uq_t_alert_cap_identifier UNIQUE (cap_identifier),
    CONSTRAINT fk_t_alert_das FOREIGN KEY (das_id) REFERENCES t_das (das_id),
    CONSTRAINT fk_t_alert_nagari FOREIGN KEY (nagari_id) REFERENCES t_nagari (nagari_id),
    CONSTRAINT fk_t_alert_confirmed_by FOREIGN KEY (confirmed_by) REFERENCES t_user (user_id),
    CONSTRAINT ck_t_alert_level CHECK (alert_level IN ('WASPADA', 'SIAGA', 'AWAS')),
    CONSTRAINT ck_t_alert_source_type CHECK (source_type IN ('AUTO_WASPADA', 'MULTI_SENSOR', 'FAILSAFE', 'LOCAL_EDGE', 'MANUAL')),
    CONSTRAINT ck_t_alert_conf_status CHECK (confirmation_status IN ('AUTO_SENT', 'PENDING', 'CONFIRMED', 'REJECTED', 'FAILSAFE_SENT', 'CANCELLED_FALSE_ALARM'))
);

CREATE TABLE t_alert_station (
    alert_station_id BIGSERIAL NOT NULL,
    alert_id BIGINT NOT NULL,
    station_code VARCHAR(16) NOT NULL,
    telemetry_id BIGINT NOT NULL,
    threshold_version_id BIGINT NOT NULL,
    exceeded_metric VARCHAR(24) NOT NULL,
    CONSTRAINT pk_t_alert_station PRIMARY KEY (alert_station_id),
    CONSTRAINT fk_t_alert_station_alert FOREIGN KEY (alert_id) REFERENCES t_alert (alert_id),
    CONSTRAINT fk_t_alert_station_station FOREIGN KEY (station_code) REFERENCES t_station (station_code),
    CONSTRAINT fk_t_alert_station_telemetry FOREIGN KEY (telemetry_id) REFERENCES t_telemetry (telemetry_id),
    CONSTRAINT fk_t_alert_station_threshold FOREIGN KEY (threshold_version_id) REFERENCES t_threshold_version (threshold_version_id),
    CONSTRAINT ck_t_alert_station_metric CHECK (exceeded_metric IN ('RAINFALL', 'WATER_LEVEL', 'BOTH'))
);

CREATE TABLE t_message_template (
    template_id BIGSERIAL NOT NULL,
    template_code VARCHAR(40) NOT NULL,
    channel VARCHAR(24) NOT NULL,
    alert_level VARCHAR(32) NOT NULL,
    wa_template_name VARCHAR(100),
    wa_approval_status VARCHAR(24),
    body_text TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    updated_by BIGINT,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_message_template PRIMARY KEY (template_id),
    CONSTRAINT uq_t_msg_template_code UNIQUE (template_code),
    CONSTRAINT fk_t_msg_template_user FOREIGN KEY (updated_by) REFERENCES t_user (user_id),
    CONSTRAINT ck_t_msg_template_channel CHECK (channel IN ('WHATSAPP', 'SMS', 'SIREN_TTS', 'WEB')),
    CONSTRAINT ck_t_msg_template_level CHECK (alert_level IN ('WASPADA', 'SIAGA', 'AWAS', 'FALSE_ALARM_CLARIFICATION', 'OPT_IN')),
    CONSTRAINT ck_t_msg_template_wa_status CHECK (wa_approval_status IN ('DRAFT', 'PENDING', 'APPROVED', 'REJECTED'))
);

CREATE TABLE t_resident (
    resident_id BIGSERIAL NOT NULL,
    nagari_id VARCHAR(10) NOT NULL,
    dusun_name VARCHAR(100) NOT NULL,
    full_name VARCHAR(120) NOT NULL,
    comm_category VARCHAR(16) NOT NULL,
    phone_number VARCHAR(20),
    wa_opt_in_status VARCHAR(20) NOT NULL DEFAULT 'NOT_APPLICABLE',
    wa_last_verified_at TIMESTAMP WITH TIME ZONE,
    is_vulnerable BOOLEAN NOT NULL DEFAULT FALSE,
    vulnerability_type VARCHAR(32),
    notes TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    updated_by BIGINT,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_resident PRIMARY KEY (resident_id),
    CONSTRAINT fk_t_resident_nagari FOREIGN KEY (nagari_id) REFERENCES t_nagari (nagari_id),
    CONSTRAINT fk_t_resident_updated_by FOREIGN KEY (updated_by) REFERENCES t_user (user_id),
    CONSTRAINT ck_t_resident_comm_cat CHECK (comm_category IN ('WHATSAPP', 'SMS_ONLY', 'NO_PHONE')),
    CONSTRAINT ck_t_resident_wa_opt_in CHECK (wa_opt_in_status IN ('PENDING', 'OPTED_IN', 'OPTED_OUT', 'NOT_APPLICABLE')),
    CONSTRAINT ck_t_resident_vuln_type CHECK (vulnerability_type IN ('LANSIA', 'DISABILITAS', 'BALITA_IBU_HAMIL', 'TANPA_PONSEL'))
);

CREATE TABLE t_alert_delivery (
    delivery_id BIGSERIAL NOT NULL,
    alert_id BIGINT NOT NULL,
    template_id BIGINT,
    channel VARCHAR(24) NOT NULL,
    recipient_type VARCHAR(16) NOT NULL,
    resident_id BIGINT,
    user_id BIGINT,
    siren_id VARCHAR(10),
    fallback_from_delivery_id BIGINT,
    provider_message_id VARCHAR(120),
    delivery_status VARCHAR(20) NOT NULL DEFAULT 'QUEUED',
    failure_reason VARCHAR(255),
    queued_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    sent_at TIMESTAMP WITH TIME ZONE,
    delivered_or_acked_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT pk_t_alert_delivery PRIMARY KEY (delivery_id),
    CONSTRAINT fk_t_alert_delivery_alert FOREIGN KEY (alert_id) REFERENCES t_alert (alert_id),
    CONSTRAINT fk_t_alert_delivery_template FOREIGN KEY (template_id) REFERENCES t_message_template (template_id),
    CONSTRAINT fk_t_alert_delivery_resident FOREIGN KEY (resident_id) REFERENCES t_resident (resident_id),
    CONSTRAINT fk_t_alert_delivery_user FOREIGN KEY (user_id) REFERENCES t_user (user_id),
    CONSTRAINT fk_t_alert_delivery_siren FOREIGN KEY (siren_id) REFERENCES t_siren (siren_id),
    CONSTRAINT ck_t_alert_delivery_channel CHECK (channel IN ('WHATSAPP', 'SMS_DIRECT', 'SMS_FALLBACK', 'SIREN', 'WEB')),
    CONSTRAINT ck_t_alert_delivery_rcpt_type CHECK (recipient_type IN ('RESIDENT', 'VOLUNTEER', 'SIREN')),
    CONSTRAINT ck_t_alert_delivery_status CHECK (delivery_status IN ('QUEUED', 'SENT', 'DELIVERED', 'FAILED', 'ACKED'))
);

ALTER TABLE t_alert_delivery
    ADD CONSTRAINT fk_t_alert_delivery_fallback
    FOREIGN KEY (fallback_from_delivery_id) REFERENCES t_alert_delivery (delivery_id);

CREATE TABLE t_volunteer_assignment (
    assignment_id BIGSERIAL NOT NULL,
    nagari_id VARCHAR(10) NOT NULL,
    volunteer_user_id BIGINT NOT NULL,
    resident_id BIGINT NOT NULL,
    priority_level SMALLINT NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    notes TEXT,
    assigned_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_volunteer_assignment PRIMARY KEY (assignment_id),
    CONSTRAINT fk_t_vol_assign_nagari FOREIGN KEY (nagari_id) REFERENCES t_nagari (nagari_id),
    CONSTRAINT fk_t_vol_assign_volunteer FOREIGN KEY (volunteer_user_id) REFERENCES t_user (user_id),
    CONSTRAINT fk_t_vol_assign_resident FOREIGN KEY (resident_id) REFERENCES t_resident (resident_id),
    CONSTRAINT ck_t_vol_assign_priority CHECK (priority_level IN (1, 2, 3))
);
```

### 1.4 Kelompok Evakuasi, Halaman Publik Warga, dan Latihan

```sql
CREATE TABLE t_critical_asset (
    asset_id BIGSERIAL NOT NULL,
    nagari_id VARCHAR(10) NOT NULL,
    asset_name VARCHAR(120) NOT NULL,
    asset_category VARCHAR(24) NOT NULL,
    latitude NUMERIC(9,6) NOT NULL,
    longitude NUMERIC(9,6) NOT NULL,
    capacity INT,
    notes TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT pk_t_critical_asset PRIMARY KEY (asset_id),
    CONSTRAINT fk_t_critical_asset_nagari FOREIGN KEY (nagari_id) REFERENCES t_nagari (nagari_id),
    CONSTRAINT ck_t_critical_asset_cat CHECK (asset_category IN ('SEKOLAH', 'PUSKESMAS', 'RUMAH_IBADAH', 'JEMBATAN', 'KANTOR_NAGARI', 'LAINNYA')),
    CONSTRAINT ck_t_critical_asset_cap CHECK (capacity >= 0)
);

CREATE TABLE t_assembly_point (
    assembly_point_id BIGSERIAL NOT NULL,
    nagari_id VARCHAR(10) NOT NULL,
    point_name VARCHAR(120) NOT NULL,
    address_desc TEXT,
    latitude NUMERIC(9,6) NOT NULL,
    longitude NUMERIC(9,6) NOT NULL,
    capacity INT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_assembly_point PRIMARY KEY (assembly_point_id),
    CONSTRAINT fk_t_assembly_point_nagari FOREIGN KEY (nagari_id) REFERENCES t_nagari (nagari_id),
    CONSTRAINT ck_t_assembly_point_cap CHECK (capacity >= 0)
);

CREATE TABLE t_evacuation_route (
    route_id BIGSERIAL NOT NULL,
    nagari_id VARCHAR(10) NOT NULL,
    assembly_point_id BIGINT NOT NULL,
    route_name VARCHAR(120) NOT NULL,
    geojson_geom JSONB NOT NULL,
    length_meters NUMERIC(9,2),
    estimated_minutes SMALLINT,
    condition_status VARCHAR(24) NOT NULL DEFAULT 'LAYAK',
    version_no INT NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    updated_by BIGINT,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_evacuation_route PRIMARY KEY (route_id),
    CONSTRAINT fk_t_evac_route_nagari FOREIGN KEY (nagari_id) REFERENCES t_nagari (nagari_id),
    CONSTRAINT fk_t_evac_route_assembly FOREIGN KEY (assembly_point_id) REFERENCES t_assembly_point (assembly_point_id),
    CONSTRAINT fk_t_evac_route_updated_by FOREIGN KEY (updated_by) REFERENCES t_user (user_id),
    CONSTRAINT ck_t_evac_route_length CHECK (length_meters >= 0),
    CONSTRAINT ck_t_evac_route_condition CHECK (condition_status IN ('LAYAK', 'PERLU_PERBAIKAN', 'TERPUTUS'))
);

-- Tabel tambahan untuk halaman publik tanpa login (/publik/{nagari_slug})
CREATE TABLE t_emergency_contact (
    contact_id BIGSERIAL NOT NULL,
    das_id VARCHAR(8),
    nagari_id VARCHAR(10),
    label VARCHAR(120) NOT NULL,
    phone_number VARCHAR(30) NOT NULL,
    category VARCHAR(24) NOT NULL,
    display_order SMALLINT NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    updated_by BIGINT,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_emergency_contact PRIMARY KEY (contact_id),
    CONSTRAINT fk_t_emg_contact_das FOREIGN KEY (das_id) REFERENCES t_das (das_id),
    CONSTRAINT fk_t_emg_contact_nagari FOREIGN KEY (nagari_id) REFERENCES t_nagari (nagari_id),
    CONSTRAINT fk_t_emg_contact_user FOREIGN KEY (updated_by) REFERENCES t_user (user_id),
    CONSTRAINT ck_t_emg_contact_cat CHECK (category IN ('BPBD', 'PUSKESMAS', 'WALI_NAGARI', 'SAR', 'POLSEK', 'LAINNYA'))
);

CREATE TABLE t_drill_schedule (
    drill_id BIGSERIAL NOT NULL,
    nagari_id VARCHAR(10) NOT NULL,
    coordinator_id BIGINT NOT NULL,
    assembly_point_id BIGINT NOT NULL,
    title VARCHAR(150) NOT NULL,
    scheduled_at TIMESTAMP WITH TIME ZONE NOT NULL,
    golden_time_minutes SMALLINT NOT NULL,
    target_participants INT,
    drill_status VARCHAR(16) NOT NULL DEFAULT 'PLANNED',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_drill_schedule PRIMARY KEY (drill_id),
    CONSTRAINT fk_t_drill_sched_nagari FOREIGN KEY (nagari_id) REFERENCES t_nagari (nagari_id),
    CONSTRAINT fk_t_drill_sched_coord FOREIGN KEY (coordinator_id) REFERENCES t_user (user_id),
    CONSTRAINT fk_t_drill_sched_assembly FOREIGN KEY (assembly_point_id) REFERENCES t_assembly_point (assembly_point_id),
    CONSTRAINT ck_t_drill_sched_golden CHECK (golden_time_minutes > 0),
    CONSTRAINT ck_t_drill_sched_target CHECK (target_participants >= 0),
    CONSTRAINT ck_t_drill_sched_status CHECK (drill_status IN ('PLANNED', 'ONGOING', 'COMPLETED', 'CANCELLED'))
);

CREATE TABLE t_drill_attendance (
    attendance_id BIGSERIAL NOT NULL,
    drill_id BIGINT NOT NULL,
    resident_id BIGINT,
    participant_name VARCHAR(120) NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE,
    arrived_at TIMESTAMP WITH TIME ZONE NOT NULL,
    travel_minutes NUMERIC(6,2),
    is_on_time BOOLEAN NOT NULL DEFAULT FALSE,
    recorded_by BIGINT NOT NULL,
    CONSTRAINT pk_t_drill_attendance PRIMARY KEY (attendance_id),
    CONSTRAINT fk_t_drill_att_drill FOREIGN KEY (drill_id) REFERENCES t_drill_schedule (drill_id),
    CONSTRAINT fk_t_drill_att_resident FOREIGN KEY (resident_id) REFERENCES t_resident (resident_id),
    CONSTRAINT fk_t_drill_att_recorded_by FOREIGN KEY (recorded_by) REFERENCES t_user (user_id)
);

CREATE TABLE t_readiness_report (
    readiness_report_id BIGSERIAL NOT NULL,
    nagari_id VARCHAR(10) NOT NULL,
    submitted_by BIGINT NOT NULL,
    period_year SMALLINT NOT NULL,
    period_month SMALLINT NOT NULL,
    route_check_status VARCHAR(24) NOT NULL,
    siren_check_status VARCHAR(24) NOT NULL,
    volunteer_ready_count INT NOT NULL DEFAULT 0,
    summary_notes TEXT,
    submitted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_t_readiness_report PRIMARY KEY (readiness_report_id),
    CONSTRAINT fk_t_readiness_nagari FOREIGN KEY (nagari_id) REFERENCES t_nagari (nagari_id),
    CONSTRAINT fk_t_readiness_submitted_by FOREIGN KEY (submitted_by) REFERENCES t_user (user_id),
    CONSTRAINT ck_t_readiness_year CHECK (period_year >= 2026),
    CONSTRAINT ck_t_readiness_month CHECK (period_month BETWEEN 1 AND 12),
    CONSTRAINT ck_t_readiness_route CHECK (route_check_status IN ('SIAP', 'PERLU_PERBAIKAN', 'TERHAMBAT')),
    CONSTRAINT ck_t_readiness_siren CHECK (siren_check_status IN ('NORMAL', 'TERGANGGU', 'BELUM_TERPASANG')),
    CONSTRAINT ck_t_readiness_vol_count CHECK (volunteer_ready_count >= 0)
);
```

### 1.5 Indeks Kinerja

```sql
CREATE INDEX idx_t_telemetry_station_time ON t_telemetry (station_code, recorded_at);
CREATE INDEX idx_t_station_health ON t_station (health_status, last_seen_at);
CREATE INDEX idx_t_sync_batch_station ON t_sync_batch (station_code, received_at);
CREATE INDEX idx_t_upstream_report_nagari ON t_upstream_report (nagari_id, validation_status, reported_at);
CREATE INDEX idx_t_alert_das_status ON t_alert (das_id, confirmation_status);
CREATE INDEX idx_t_alert_delivery_alert_ch ON t_alert_delivery (alert_id, channel, delivery_status);
CREATE INDEX idx_t_resident_nagari_cat ON t_resident (nagari_id, comm_category, is_vulnerable);
CREATE INDEX idx_t_audit_log_entity ON t_audit_log (entity_name, entity_id, created_at);
```

---

## 2. Skema Penyimpanan: Web Simulator Sensor (IndexedDB / LocalStorage)

Aplikasi ini meniru perangkat keras *edge* sehingga **tidak** memiliki akses langsung ke PostgreSQL SiagaDAS. Seluruh state lokal disimpan di browser menggunakan **IndexedDB** (nama DB: `siagadas_sensor_sim`).

### 2.1 Store: `station_configs` (Cache Titik & Ambang Aktif)

* **Primary Key:** `station_code`

| Field | Tipe | Keterangan |
| :--- | :--- | :--- |
| `station_code` | `string` | Contoh: `"DAS1-T01"` |
| `device_token` | `string` | Bearer token untuk `POST /telemetry` & `/batch` |
| `das_id` | `string` | Contoh: `"DAS-01"` |
| `nagari_id` | `string` | Contoh: `"NGR-01"` |
| `latitude` | `number` | Koordinat peta OSM |
| `longitude` | `number` | Koordinat peta OSM |
| `is_online` | `boolean` | Toggle Online (`true`) / Offline (`false`) |
| `auto_mode` | `boolean` | Toggle kirim otomatis berkala |
| `interval_seconds` | `number` | Default `10` detik |
| `battery_pct` | `number` | Level baterai virtual (`0–100`) |
| `threshold_cache` | `object` | `{ waspada_rain_mm, siaga_rain_mm, awas_rain_mm, waspada_water_cm, siaga_water_cm, awas_water_cm }` |
| `last_synced_at` | `string` | ISO-8601 terakhir kali sinkron konfigurasi |

### 2.2 Store: `offline_queue` (Antrean Telemetri Tertunda)

* **Primary Key:** `local_id` (auto-increment)
* **Index:** `by_station` (`station_code`), `by_sync_status` (`sync_status`)

| Field | Tipe | Keterangan |
| :--- | :--- | :--- |
| `local_id` | `number` | ID lokal antrean |
| `station_code` | `string` | Titik pengirim |
| `recorded_at` | `string` | ISO-8601 waktu kejadian asli (idempoten di server) |
| `rainfall_mm` | `number` | Nilai curah hujan simulasi |
| `water_level_cm` | `number` | Nilai tinggi muka air simulasi |
| `battery_pct` | `number` | Baterai saat rekaman dibuat |
| `buffered` | `boolean` | Selalu `true` saat berasal dari antrean *offline* |
| `local_alarm_triggered` | `boolean` | `true` jika melewati `awas_*` saat *offline* |
| `sync_status` | `string` | `'PENDING'` \| `'SYNCED'` \| `'FAILED'` |

### 2.3 Store: `scenario_presets` (Skenario Uji Multi-Sensor)

* **Primary Key:** `preset_id`

| Field | Tipe | Keterangan |
| :--- | :--- | :--- |
| `preset_id` | `string` | Contoh: `"SCN-AWAS-DAS1"` |
| `preset_name` | `string` | Nama skenario demo |
| `description` | `string` | Keterangan singkat |
| `triggers` | `array` | Daftar `{ station_code, rainfall_mm, water_level_cm, delay_ms }` |

---

## 3. Skema Penyimpanan: Web Sirene Virtual (IndexedDB / LocalStorage)

Aplikasi grid `/das1`, `/das2`, `/das3` ini hanya menyimpan *state* operasional lokal di browser (nama DB: `siagadas_siren_sim`).

### 3.1 Store: `siren_tiles` (State Independen per Tile Nagari)

* **Primary Key:** `siren_id`
* **Index:** `by_das` (`das_id`)

| Field | Tipe | Keterangan |
| :--- | :--- | :--- |
| `siren_id` | `string` | Contoh: `"SRN-01"` |
| `das_id` | `string` | Contoh: `"DAS-01"` |
| `nagari_id` | `string` | Contoh: `"NGR-01"` |
| `nagari_name` | `string` | Ditampilkan di kartu *tile* |
| `siren_name` | `string` | Nama tiang sirine |
| `is_online` | `boolean` | Toggle simulasi Online/Offline per *tile* (mengatur isi `siren_ids` pada `HEARTBEAT`) |
| `audio_state` | `string` | `'STANDBY'` \| `'SIAGA'` \| `'AWAS'` \| `'CANCELLED'` |
| `active_alert_id` | `number \| null` | ID peringatan aktif saat ini |
| `active_message` | `string \| null` | Teks status bencana |
| `assembly_points` | `array` | Daftar titik kumpul nagari terkait |
| `acked_locally` | `boolean` | `true` setelah tombol **"Diterima/Matikan"** ditekan |
| `last_heartbeat_sent_at` | `string \| null` | ISO-8601 *heartbeat* terakhir |

### 3.2 Store: `pending_acks` (Antrean ACK bila WebSocket / Jaringan Sempat Putus)

* **Primary Key:** `ack_id` (auto-increment)

| Field | Tipe | Keterangan |
| :--- | :--- | :--- |
| `ack_id` | `number` | ID lokal |
| `alert_id` | `number` | ID peringatan |
| `siren_id` | `string` | Sirine yang menekan **"Diterima/Matikan"** |
| `acked_by` | `string` | Nama petugas |
| `acked_at` | `string` | ISO-8601 waktu penekanan |
| `sent` | `boolean` | Status kirim ulang ke `POST /sirens/{siren_id}/ack` |