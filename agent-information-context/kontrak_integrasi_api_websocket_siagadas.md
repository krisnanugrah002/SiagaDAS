# Kontrak Integrasi API & WebSocket — SiagaDAS (Versi 3 Aplikasi)

Dokumen ini adalah **kontrak resmi bersama (*single source of truth*)** untuk integrasi tiga repositori/aplikasi independen:

1. **SiagaDAS (Core System)** — API Ingest Telemetri, Mesin Validasi Multi-Sensor, Peringatan Berjenjang (`90 detik` batas konfirmasi), WebSocket Hub, Adaptor Kanal Pesan (WhatsApp Cloud API), Dashboard Aktor, dan Halaman Publik Warga tanpa login.
2. **Web Simulator Sensor** — Meniru 42 titik pantau fisik (node *edge* hulu/tengah/hilir) di 3 DAS.
3. **Web Sirene Virtual** — Antarmuka grid ala Zoom/Google Meet per DAS (`/das1`, `/das2`, `/das3`) di mana setiap *tile* terikat ke satu `siren_id` / `nagari_id` nyata.

> **Catatan Konsistensi Skema:**  
> - Pada kontrak ini digunakan nama field **`recorded_at`** agar selaras 1:1 dengan kolom `t_telemetry.recorded_at` di `siagadas_pdm.sql` (menggantikan contoh `timestamp` di dokumen penyesuaian).  
> - Batas konfirmasi Operator Pusdalops BPBD dikunci pada **90 detik** (sesuai revisi Bab 5 MPPL & dokumen penyesuaian).  
> - Seluruh waktu menggunakan format **ISO-8601 dengan timezone** (disarankan `+07:00` WIB atau `Z` UTC).

---

## 1. Konvensi Umum & Keamanan

### 1.1 Base URL & Protokol
| Layanan | Protokol | Base URL (Placeholder) |
| :--- | :--- | :--- |
| SiagaDAS REST API | HTTPS | `https://<domain-siagadas>/api/v1` |
| SiagaDAS WebSocket | WSS | `wss://<domain-siagadas>/ws/v1` |
| Web Simulator Sensor | HTTPS | `https://<domain-sensor>` |
| Web Sirene Virtual | HTTPS | `https://<domain-sirine>` (`/das1`, `/das2`, `/das3`) |

### 1.2 Header Standar
- **Request JSON:** `Content-Type: application/json`
- **Accept:** `Accept: application/json`
- **Autentikasi Perangkat Sensor:** `Authorization: Bearer <device_token>` (token unik per `station_code` dari tabel `t_device_token`; *revoked* jika `revoked_at IS NOT NULL` atau `is_active = false`).
- **Autentikasi Sirene:** Query param atau header WebSocket `token=<siren_token>` serta header `Authorization: Bearer <siren_token>` untuk endpoint REST *heartbeat* & ACK (sesuai prinsip ADR-04 agar tidak sembarang sesi dapat mematikan sirine resmi).
- **CORS:** SiagaDAS wajib mengizinkan origin `<domain-sensor>` dan `<domain-sirine>`.

### 1.3 Format Respons Error Standar
Seluruh endpoint REST mengembalikan struktur error yang seragam:
```json
{
  "error": {
    "code": "INVALID_DEVICE_TOKEN",
    "message": "Token perangkat tidak valid atau sudah dicabut.",
    "details": {},
    "timestamp": "2027-01-10T08:00:05+07:00"
  }
}
```

| HTTP Status | `error.code` | Penjelasan |
| :--- | :--- | :--- |
| `400` | `VALIDATION_ERROR` | Format JSON tidak valid atau nilai negatif / di luar rentang |
| `401` | `UNAUTHORIZED` / `INVALID_DEVICE_TOKEN` | Token tidak ada, salah, atau sudah di-*revoke* |
| `403` | `STATION_TOKEN_MISMATCH` | Token valid tetapi dipakai untuk mengirim `station_code` lain |
| `404` | `NOT_FOUND` | `station_code`, `siren_id`, atau `alert_id` tidak ditemukan |
| `409` | `DUPLICATE_RECORD` | Rekaman idempoten sudah tersimpan (`station_code + recorded_at`) |
| `429` | `RATE_LIMITED` | Terlalu banyak request dari satu perangkat |
| `500` | `INTERNAL_ERROR` | Kesalahan internal server SiagaDAS |

---

## 2. Kontrak Integrasi: Web Simulator Sensor ↔ SiagaDAS

### 2.1 Ambil Konfigurasi Titik & Ambang Aktif (Cache Lokal)
Dipanggil Web Simulator Sensor saat pertama kali dibuka atau saat kembali *Online*, agar nilai tombol skenario (`NORMAL`/`WASPADA`/`SIAGA`/`AWAS`) dan logika *local edge alarm* tidak di-*hardcode*.

**Endpoint:** `GET /api/v1/sensors/{station_code}/config`  
**Auth:** `Authorization: Bearer <device_token>`

**Response `200 OK`:**
```json
{
  "station_code": "DAS1-T01",
  "das_id": "DAS-01",
  "nagari_id": "NGR-01",
  "nagari_name": "Nagari Koto Baru",
  "position_zone": "HULU",
  "latitude": -0.812345,
  "longitude": 100.345678,
  "health_status": "ONLINE",
  "threshold": {
    "threshold_version_id": 12,
    "version_no": 2,
    "waspada_rain_mm": 20.0,
    "siaga_rain_mm": 50.0,
    "awas_rain_mm": 80.0,
    "waspada_water_cm": 150.0,
    "siaga_water_cm": 220.0,
    "awas_water_cm": 300.0,
    "effective_from": "2027-01-01T00:00:00+07:00"
  },
  "offline_timeout_minutes": 15,
  "recommended_interval_seconds": 10
}
```

---

### 2.2 Ingest Telemetri Tunggal (Online / Real-time)
**Endpoint:** `POST /api/v1/telemetry`  
**Auth:** `Authorization: Bearer <device_token>`

**Request Body:**
```json
{
  "station_code": "DAS1-T01",
  "recorded_at": "2027-01-10T08:00:00+07:00",
  "rainfall_mm": 35.2,
  "water_level_cm": 240.0,
  "battery_pct": 78,
  "buffered": false,
  "local_alarm_triggered": false
}
```

**Aturan Validasi:**
- `rainfall_mm` $\ge 0$ (`NUMERIC(7,2)`)
- `water_level_cm` $\ge 0$ (`NUMERIC(8,2)`)
- `battery_pct` integer antara `0` sampai `100` (opsional / *nullable*)
- `station_code` wajib cocok dengan pemilik `<device_token>`
- Kombinasi `(station_code, recorded_at)` bersifat **unik (idempoten)**

**Response `201 Created`:**
```json
{
  "status": "ACCEPTED",
  "telemetry_id": 88421,
  "station_code": "DAS1-T01",
  "recorded_at": "2027-01-10T08:00:00+07:00",
  "is_anomaly_flag": false,
  "evaluated_level": "SIAGA",
  "alert_id": 1021,
  "ingested_at": "2027-01-10T08:00:01+07:00"
}
```
*(Jika `evaluated_level` masih `"NORMAL"` atau ditahan karena anomali 1 sensor, `alert_id` bernilai `null`).*

---

### 2.3 Sinkronisasi Batch Telemetri (Pasca-Offline)
Dipanggil Web Simulator Sensor ketika toggle berubah dari **Offline → Online**. Server membuat 1 baris catatan di `t_sync_batch` dan melakukan deduplikasi berdasarkan `UNIQUE (station_code, recorded_at)`.

**Endpoint:** `POST /api/v1/telemetry/batch`  
**Auth:** `Authorization: Bearer <device_token>`

**Request Body:**
```json
{
  "station_code": "DAS1-T01",
  "records": [
    {
      "recorded_at": "2027-01-10T07:50:00+07:00",
      "rainfall_mm": 62.0,
      "water_level_cm": 285.0,
      "battery_pct": 74,
      "buffered": true,
      "local_alarm_triggered": false
    },
    {
      "recorded_at": "2027-01-10T07:55:00+07:00",
      "rainfall_mm": 88.5,
      "water_level_cm": 315.0,
      "battery_pct": 73,
      "buffered": true,
      "local_alarm_triggered": true
    }
  ]
}
```

**Response `200 OK`:**
```json
{
  "sync_batch_id": 45,
  "station_code": "DAS1-T01",
  "sync_status": "COMPLETED",
  "total_records": 2,
  "inserted_count": 2,
  "duplicate_count": 0,
  "local_edge_alerts_created": [1022],
  "received_at": "2027-01-10T08:01:00+07:00"
}
```
**Aturan Khusus `LOCAL_EDGE`:**  
Untuk setiap record tersinkron yang memiliki `local_alarm_triggered: true`, SiagaDAS wajib membuat catatan kejadian di `t_alert` dengan `source_type = 'LOCAL_EDGE'` agar jejak insiden darurat tetap terekam di dashboard dan laporan.

---

### 2.4 Ambil Daftar Semua Titik Pantau (Untuk Peta OSM Web Sensor)
**Endpoint:** `GET /api/v1/sensors`  
**Auth:** Opsional untuk mode demo internal / `Authorization: Bearer <operator_or_sim_token>`

**Response `200 OK`:**
```json
{
  "das_list": [
    { "das_id": "DAS-01", "das_name": "DAS Batang Anai" }
  ],
  "stations": [
    {
      "station_code": "DAS1-T01",
      "das_id": "DAS-01",
      "nagari_id": "NGR-01",
      "station_name": "Pos Hulu Malalak",
      "position_zone": "HULU",
      "latitude": -0.812345,
      "longitude": 100.345678,
      "health_status": "ONLINE",
      "battery_pct": 78
    }
  ]
}
```

---

## 3. Kontrak Integrasi: Web Sirene Virtual (`/das1`–`/das3`) ↔ SiagaDAS

Karena halaman `/das1` menampilkan **grid ala Zoom/Google Meet** berisi banyak *tile* sirine nagari sekaligus dalam satu layar, setiap pesan dan *heartbeat* **wajib membawa `siren_id` secara eksplisit**.

### 3.1 Ambil Daftar Sirine per DAS (Inisialisasi Grid `/das1`, `/das2`, `/das3`)
**Endpoint:** `GET /api/v1/das/{das_id}/sirens`  
*(Mendukung slug ramah URL, misal mapping `/das1` → `DAS-01`, `/das2` → `DAS-02`, `/das3` → `DAS-03`.)*

**Response `200 OK`:**
```json
{
  "das_id": "DAS-01",
  "das_name": "DAS Batang Anai",
  "sirens": [
    {
      "siren_id": "SRN-01",
      "nagari_id": "NGR-01",
      "nagari_slug": "koto-baru",
      "nagari_name": "Nagari Koto Baru",
      "siren_name": "Sirine Kantor Wali Nagari Koto Baru",
      "siren_type": "SIRENE_FISIK",
      "online_status": "ONLINE",
      "power_source": "PLN + Aki",
      "last_heartbeat_at": "2027-01-10T07:59:50+07:00",
      "active_alert": null,
      "assembly_points": [
        {
          "assembly_point_id": 101,
          "point_name": "Masjid Raya Koto Baru",
          "latitude": -0.947100,
          "longitude": 100.417200
        }
      ]
    }
  ]
}
```

---

### 3.2 Koneksi WebSocket Real-time (Per DAS)
**URL:** `wss://<domain-siagadas>/ws/v1/sirens/das/{das_id}?token=<siren_hub_token>`

#### A. Pesan dari SiagaDAS → Web Sirene: `ALERT` (Pemicu `SIAGA` / `AWAS`)
> **Aturan Bisnis (ADR-03):** Server **TIDAK BOLEH** mengirim event bunyi sirine untuk level `WASPADA`. Event `ALERT` hanya dikirim jika `confirmation_status` bernilai `'CONFIRMED'` atau `'FAILSAFE_SENT'`.

```json
{
  "type": "ALERT",
  "alert_id": 1021,
  "das_id": "DAS-01",
  "nagari_id": "NGR-01",
  "nagari_name": "Nagari Koto Baru",
  "siren_ids": ["SRN-01", "SRN-02"],
  "level": "AWAS",
  "source_type": "MULTI_SENSOR",
  "confirmation_status": "CONFIRMED",
  "message": "Tinggi air Sungai Batang Anai kritis. Segera evakuasi ke titik kumpul aman.",
  "assembly_points": [
    {
      "assembly_point_id": 101,
      "point_name": "Masjid Raya Koto Baru",
      "gmaps_dir_url": "https://www.google.com/maps/dir/?api=1&destination=-0.947100,100.417200&travelmode=walking"
    }
  ],
  "public_info_url": "https://<domain-siagadas>/publik/koto-baru",
  "triggered_at": "2027-01-10T08:00:00+07:00"
}
```
**Perilaku UI di Grid `/das1`:**
- Hanya *tile* yang `siren_id`-nya ada di array `siren_ids` yang berubah warna solid (**kuning** untuk `SIAGA`, **merah** untuk `AWAS`).
- Satu *audio controller* terpusat memprioritaskan suara **`AWAS` (panjang terus-menerus)** di atas **`SIAGA` (putus-putus)** agar audio tidak bertumpuk.

#### B. Pesan dari SiagaDAS → Web Sirene: `ALERT_CANCELLED` (Alarm Palsu / Selesai)
```json
{
  "type": "ALERT_CANCELLED",
  "alert_id": 1021,
  "das_id": "DAS-01",
  "nagari_id": "NGR-01",
  "siren_ids": ["SRN-01", "SRN-02"],
  "confirmation_status": "CANCELLED_FALSE_ALARM",
  "is_false_alarm": true,
  "message": "Peringatan dibatalkan (alarm palsu). Kondisi sungai kembali normal.",
  "resolved_at": "2027-01-10T08:12:00+07:00"
}
```
**Perilaku UI di Grid `/das1`:** *Tile* terkait berhenti berbunyi, warna kembali netral/hijau `STANDBY`, dan menampilkan banner singkat pembatalan.

#### C. Pesan dari Web Sirene → SiagaDAS: `HEARTBEAT` (Tiap 30 Detik)
Hanya menyertakan `siren_id` yang toggle-nya sedang **Online** di grid `/das1` (agar penguji dapat mematikan 1 *tile* untuk simulasi sirine rusak/offline).

```json
{
  "type": "HEARTBEAT",
  "das_id": "DAS-01",
  "siren_ids": ["SRN-01", "SRN-03"],
  "sent_at": "2027-01-10T08:00:30+07:00"
}
```

#### D. Pesan dari Web Sirene → SiagaDAS: `ACK` (Tombol "Diterima/Matikan")
```json
{
  "type": "ACK",
  "alert_id": 1021,
  "siren_id": "SRN-01",
  "acked_by": "Petugas Nagari Koto Baru",
  "acked_at": "2027-01-10T08:01:15+07:00"
}
```

---

### 3.3 Endpoint REST Cadangan (Polling & ACK bila WebSocket Putus)
- **`GET /api/v1/das/{das_id}/sirens/active-alerts`** — Mengembalikan daftar `ALERT` aktif yang belum `ACKED` atau belum `resolved_at` (digunakan Web Sirene sebagai *fallback polling* tiap 10 detik saat WebSocket terputus).
- **`POST /api/v1/sirens/{siren_id}/heartbeat`** — Cadangan REST untuk memperbarui `t_siren.online_status = 'ONLINE'` & `last_heartbeat_at`.
- **`POST /api/v1/sirens/{siren_id}/ack`** — Cadangan REST untuk memperbarui `t_alert_delivery.delivery_status = 'ACKED'` & `delivered_or_acked_at`.

**Request Body `POST /api/v1/sirens/{siren_id}/ack`:**
```json
{
  "alert_id": 1021,
  "acked_by": "Petugas Nagari Koto Baru",
  "acked_at": "2027-01-10T08:01:15+07:00"
}
```

---

## 4. Kontrak Halaman Publik Warga (Tanpa Login)

Tautan yang disertakan pada pesan *broadcast* WhatsApp warga mengarah ke halaman publik `/publik/{nagari_slug}` yang mengonsumsi endpoint berikut:

**Endpoint:** `GET /api/v1/public/nagari/{nagari_slug}`  
**Auth:** Tidak ada (Publik / *Read-only*)

**Response `200 OK`:**
```json
{
  "nagari_id": "NGR-01",
  "nagari_name": "Nagari Koto Baru",
  "das_name": "DAS Batang Anai",
  "current_status": "AWAS",
  "active_alert": {
    "alert_id": 1021,
    "alert_level": "AWAS",
    "is_false_alarm": false,
    "message": "Tinggi air Sungai Batang Anai kritis. Segera evakuasi.",
    "triggered_at": "2027-01-10T08:00:00+07:00"
  },
  "assembly_points": [
    {
      "assembly_point_id": 101,
      "point_name": "Masjid Raya Koto Baru",
      "address_desc": "Jl. Raya Koto Baru No. 12",
      "latitude": -0.947100,
      "longitude": 100.417200,
      "capacity": 350,
      "gmaps_search_url": "https://www.google.com/maps/search/?api=1&query=-0.947100,100.417200",
      "gmaps_dir_url": "https://www.google.com/maps/dir/?api=1&destination=-0.947100,100.417200&travelmode=walking"
    }
  ],
  "evacuation_routes": [
    {
      "route_id": 12,
      "route_name": "Jalur Evakuasi Dusun 1 ke Masjid Raya",
      "condition_status": "LAYAK",
      "estimated_minutes": 10,
      "geojson_geom": { "type": "LineString", "coordinates": [] }
    }
  ],
  "hotlines": [
    {
      "label": "Posko Pusdalops BPBD Sumbar",
      "phone_number": "0751-890123",
      "category": "BPBD"
    }
  ],
  "updated_at": "2027-01-10T08:00:05+07:00"
}
```
> **Catatan PDM:** Array `hotlines` membutuhkan tabel tambahan `t_emergency_contact` di basis data agar nomor pribadi petugas dari tabel `t_user` tidak diekspos ke halaman publik.

---

## 5. Kontrak Integrasi Internal & Layanan Eksternal

### 5.1 Alur Konfirmasi Operator Pusdalops (A1) & Fail-Safe 90 Detik
- **`POST /api/v1/alerts/{alert_id}/confirm`** — Mengubah `PENDING` → `CONFIRMED`, membuat `cap_xml_payload`, memicu WebSocket `ALERT` ke Web Sirene, memicu `WhatsAppChannel`, dan mencatat ke `t_audit_log`.
- **`POST /api/v1/alerts/{alert_id}/reject`** — Mengubah `PENDING` → `REJECTED`, tidak membunyikan sirine.
- **`POST /api/v1/alerts/{alert_id}/cancel-false-alarm`** — Mengubah `CONFIRMED` / `FAILSAFE_SENT` → `CANCELLED_FALSE_ALARM`, menyetel `clarification_deadline_at = now + 48 jam`, memicu WebSocket `ALERT_CANCELLED` ke Web Sirene, dan mengirim templat `FALSE_ALARM_CLARIFICATION` ke warga.
- **Trigger Otomatis *Fail-Safe*:** Jika `now > confirmation_deadline_at` (90 detik) dan status masih `PENDING`, *background worker* otomatis mengubah `source_type = 'FAILSAFE'` dan `confirmation_status = 'FAILSAFE_SENT'`, lalu menjalankan distribusi penuh.

### 5.2 Format Pesan WhatsApp Cloud API (Pengganti SMS)
Dikirim melalui antarmuka adaptor `NotificationChannel` → `WhatsAppChannel`:
```text
⚠️ STATUS SIAGA – Nagari Koto Baru
Tinggi air Sungai Batang Anai naik. Segera bersiap evakuasi.
Titik kumpul: Masjid Raya Koto Baru
📍 Navigasi: https://www.google.com/maps/dir/?api=1&destination=-0.947100,100.417200&travelmode=walking
🗺️ Status, jalur resmi & hotline: https://<domain-siagadas>/publik/koto-baru
```

### 5.3 Ringkasan Checklist Sinkronisasi 3 Repo
1. Gunakan `recorded_at` di seluruh payload telemetri Web Sensor & SiagaDAS.
2. Terapkan deduplikasi `UNIQUE (station_code, recorded_at)` di endpoint `/telemetry` & `/telemetry/batch`.
3. Pastikan Web Sirene hanya menyala pada `SIAGA`/`AWAS` (`CONFIRMED` atau `FAILSAFE_SENT`) dan wajib memiliki tombol awal **"Aktifkan Sirene"**.
4. Pastikan setiap *tile* pada `/das1`, `/das2`, `/das3` memiliki toggle Online/Offline independen dan tombol **"Diterima/Matikan" (`ACK`)**.