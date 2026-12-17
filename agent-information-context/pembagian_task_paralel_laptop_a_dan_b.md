# Panduan & Daftar Task Paralel Ekosistem SiagaDAS (Laptop A & Laptop B)

Dokumen ini membagi seluruh sisa pekerjaan di 3 repositori (**SiagaDAS**, **Sensor-SiagaDAS**, dan **Sirine-SiagaDAS**) agar dapat dikerjakan secara **paralel di 2 laptop** dengan meminimalkan konflik Git serta menjaga kontrak integrasi tetap sinkron.

> **ATURAN WAJIB SEBELUM MENGERJAKAN SETIAP ISSUE:**
> 1. Jalankan **`git pull origin main`** pada seluruh repositori terkait sebelum memulai *issue* baru (sesuai `aturan_kerja_agent_siagadas.md` dan `AGENTS.md`).
> 2. Dilarang membuat keputusan atau fitur berbasis asumsi. Pastikan mengacu ke PRD, `kontrak_integrasi_api_websocket_siagadas.md`, `skema_database_3_sistem_siagadas.md`, dan folder `ui-reference/`.
> 3. Setiap selesai 1 *issue* dan seluruh *Acceptance Criteria* lolos uji, langsung `git commit` dan `git push` agar laptop lain dapat segera mengambil pembaruan terbaru.

---

## 1. Status Baseline Saat Ini (Sudah Selesai & Push ke `main`)

| Repositori | Task Selesai | Keterangan |
| :--- | :--- | :--- |
| **SiagaDAS** | `BE-01`, `BE-02`, `BE-03`, `BE-04`, `BE-05`, `BE-06`, `BE-08`, `FE-01`, `FE-02` | Fondasi DB 26 tabel + seed 3 DAS/18 nagari/42 titik/18 sirene, Auth & RBAC A1–A7, ingest tunggal & batch (`LOCAL_EDGE`), health/maintenance monitor, mesin validasi silang 90 detik, layout shell & Pemantauan Sensor sudah aktif. |
| **Sensor-SiagaDAS** | `SNS-01`, `SNS-02`, `SNS-03`, `SNS-04`, `SNS-05`, `SNS-06`, `SNS-07`, `SNS-08` | Tinggal `SNS-09` (Live Feed 50 log & JSON Inspector). |
| **Sirine-SiagaDAS** | *(Belum dimulai)* | Tersedia `product_requirements_document_prd_web_sirene_virtual.md`, `reference-ui.html`, dan `AGENTS.md`. |

---

## 2. Setup Awal Wajib di Laptop B (Setelah Clone 3 Repositori)

File `.env`, `.venv`, dan `node_modules` tidak ikut GitHub. Lakukan langkah berikut sekali di Laptop B:

1. **Clone ketiga repo dalam satu folder kerja yang sama:**
   - `SiagaDAS` (`https://github.com/krisnanugrah002/SiagaDAS.git`)
   - `Sensor-SiagaDAS` (`https://github.com/krisnanugrah002/Sensor-SiagaDAS.git`)
   - `Sirine-SiagaDAS` (`https://github.com/krisnanugrah002/Sirine-SiagaDAS.git`)
2. **PostgreSQL Lokal & Backend `SiagaDAS`:**
   - Buat database PostgreSQL `siagadas` tanpa Docker (sesuaikan kredensial di `SiagaDAS/backend/.env` berdasarkan `.env.example`).
   - Buat `.venv`, install `requirements.txt`, jalankan `alembic upgrade head`, lalu jalankan skrip `seed.py` agar 42 titik, 18 sirene, dan akun demo A1–A7 identik dengan Laptop A.
   - *Catatan Windows:* saat menjalankan `pytest` backend dari agen AI, jalankan di luar sandbox (`BypassSandbox: true`) karena `asyncio` loopback `socketpair` Python Windows terblokir oleh sandbox.
3. **Frontend & Simulator:**
   - Buat `.env` dari `.env.example` dan jalankan `npm install` di `SiagaDAS/frontend`, `Sensor-SiagaDAS`, serta nanti pada `Sirine-SiagaDAS`.

---

## 3. Arti Label Ketergantungan Task

| Label | Makna Operasional |
| :--- | :--- |
| **`[PARALEL MANDIRI]`** | Dapat langsung dikerjakan sekarang tanpa menunggu laptop sebelah selesai. |
| **`[PARALEL BERCABANG]`** | Dapat dikerjakan paralel di repo `SiagaDAS` selama memakai **branch terpisah** dan modul/file berbeda (perhatikan titik merge di Bagian 6). |
| **`[MENUNGGU <ID>]`** | Wajib menunggu `<ID>` selesai di-`push` ke `main` dan di-`git pull` terlebih dahulu sebelum dikerjakan/diintegrasikan. |
| **`[INTEGRASI AKHIR]`** | Uji gabungan seluruh ekosistem setelah semua task Laptop A dan Laptop B masuk `main`. |

---

## 4. Pembagian Task — Laptop A (Fokus Utama: Core `SiagaDAS`)

Laptop A bertanggung jawab memajukan backend dan dashboard utama **SiagaDAS** terutama jalur kritis validasi & WebSocket Sirine (`BE-07` s.d. `BE-11`) agar Laptop B segera dapat menyambungkan Web Sirene Virtual.

### Gelombang A1 — Alur Validasi Hulu, Fail-Safe 90 Detik & Sirine Hub (Prioritas Tertinggi)

| Status | ID Issue | Ringkasan Task | Label | Ketergantungan & Sinkronisasi |
| :---: | :--- | :--- | :--- | :--- |
| - [ ] | **`BE-07`** | API Laporan Kondisi Hulu (`t_upstream_report` idempoten `client_report_id` + verifikasi Pusdalops A1) | **`[PARALEL MANDIRI]`** | Tidak memblokir Laptop B (`SNS-09` & `SRN-01,02,05,06`), tetapi dibutuhkan oleh `FE-03` dan pengujian hulu `BE-08`. |
| - [ ] | **`BE-09`** | *Background worker* Auto *Fail-Safe* 90 Detik + endpoint `confirm`, `reject`, `manual`, `cancel-false-alarm` + `cap_xml_payload` + `t_audit_log` | **`[PARALEL MANDIRI]`** | Mengunci status `CONFIRMED`, `FAILSAFE_SENT`, dan `CANCELLED_FALSE_ALARM` yang dipakai `BE-10` dan `FE-03`/`FE-04`. |
| - [ ] | **`BE-10`** | WebSocket Hub Sirine (`/ws/v1/sirens/das/{das_id}`) + REST `GET /das/{das_id}/sirens`, `active-alerts`, `heartbeat`, `ACK` | **`[MENUNGGU BE-09]`** *(bisa mulai paralel pada endpoint read/heartbeat sambil menunggu hook event `BE-09`)* | **GERBANG KRITIS UNTUK LAPTOP B:** Setelah `BE-10` selesai & di-`push`, kabari Laptop B untuk `git pull` dan masuk ke `SRN-03, SRN-04, SRN-07, SRN-08, SRN-09, SRN-10`. |
| - [ ] | **`BE-11`** | Adaptor `NotificationChannel` (`WhatsAppChannel` demo/Meta, `SirenChannel`, `WebNotificationChannel`), `t_message_template`, `t_alert_delivery` | **`[MENUNGGU BE-09 & BE-10]`** | Terhubung ke event pengiriman alert & status retry `FAILED`. |

### Gelombang A2 — Antarmuka Operasional Validasi & Peringatan (`SiagaDAS/frontend`)

| Status | ID Issue | Ringkasan Task | Label | Ketergantungan & Sinkronisasi |
| :---: | :--- | :--- | :--- | :--- |
| - [ ] | **`FE-03`** | Halaman **Antrean Validasi** (countdown 90s, bukti `t_alert_station`, laporan hulu, checklist titik kumpul, Konfirmasi/Tolak) | **`[MENUNGGU BE-07 & BE-09]`** | Referensi UI: `ui-reference/reference-antrean-validasi.html`. |
| - [ ] | **`FE-04`** | Halaman **Peringatan & Pengiriman** (progress bar pengiriman, modal CAP/XML, Tandai Alarm Palsu, Templat Pesan, modal Pemicu Manual) | **`[MENUNGGU BE-09, BE-10 & BE-11]`** | Referensi UI: `ui-reference/reference-peringatan-pengiriman.html`. |

### Gelombang A3 — Warga, Evakuasi, Publik & Latihan (`SiagaDAS`)

> Catatan: Seluruh Gelombang A3 dapat didelegasikan ke Laptop B sebagai **`[PARALEL BERCABANG]`** (di branch `feat/evakuasi-latihan`) apabila Laptop B sudah menyelesaikan `SRN-10` lebih cepat!

| Status | ID Issue | Ringkasan Task | Label | Ketergantungan & Sinkronisasi |
| :---: | :--- | :--- | :--- | :--- |
| - [ ] | **`BE-12`** | CRUD `t_resident`, `t_critical_asset`, `t_volunteer_assignment` (filter komunikasi/kerentanan + ekspor/impor CSV) | **`[PARALEL BERCABANG]`** | Tidak bergantung pada `BE-09`–`BE-11`. |
| - [ ] | **`BE-13`** | CRUD `t_assembly_point`, `t_evacuation_route` (GeoJSON + `condition_status`) & endpoint publik `/public/nagari/{nagari_slug}` | **`[PARALEL BERCABANG]`** | Tidak bergantung pada `BE-09`–`BE-11`. |
| - [ ] | **`BE-14`** | API `t_drill_schedule`, `t_drill_attendance` (`travel_minutes` & `is_on_time`), dan `t_readiness_report` | **`[PARALEL BERCABANG]`** | Tidak bergantung pada `BE-09`–`BE-11`. |
| - [ ] | **`FE-05`** | Halaman **Inventaris & Rentan** (tabel warga, tab Relawan & Aset Kritis) | **`[MENUNGGU BE-12]`** | Referensi UI: `ui-reference/reference-inventaris-rentan.html`. |
| - [ ] | **`FE-06`** | Halaman **Peta & Jalur Evakuasi** (Leaflet editor pin & polyline GeoJSON, ekspor PDF/GeoJSON) | **`[MENUNGGU BE-13]`** | Referensi UI: `ui-reference/reference-peta-jalur.html`. |
| - [ ] | **`FE-07`** | Halaman **Publik Warga Tanpa Login** (`/publik/:nagariSlug`) | **`[MENUNGGU BE-13]`** | Responsif mobile/desktop, akses tanpa JWT. |
| - [ ] | **`FE-08`** | Halaman **Latihan & Laporan Nagari** (check-in cepat `Catat Tiba`, grafik & laporan bulanan) | **`[MENUNGGU BE-14]`** | Referensi UI: `ui-reference/reference-latihan-laporan.html`. |

### Gelombang A4 — Dashboard Risiko, Administrasi & Interoperabilitas (`SiagaDAS`)

| Status | ID Issue | Ringkasan Task | Label | Ketergantungan & Sinkronisasi |
| :---: | :--- | :--- | :--- | :--- |
| - [ ] | **`BE-15`** | API agregasi **Dashboard Risiko** (KPI 3 DAS, 42 titik, 18 sirene, rata-rata waktu sebar, false alarm ratio, keaktifan nagari) | **`[MENUNGGU BE-09, BE-10, BE-11, BE-14]`** | Mengagregasi data dari seluruh modul transaksi agar metrik aktual terhitung benar. |
| - [ ] | **`BE-16`** | API **Administrasi** (`t_user`, `t_role`, `t_das`, `t_nagari`, `t_station`, `t_siren`, `t_device_token`, `t_threshold_version`, `t_emergency_contact`) | **`[PARALEL BERCABANG]`** | Dapat dikerjakan paralel setelah Gelombang A1 stabil. |
| - [ ] | **`BE-17`** | API `t_audit_log` (*read-only*, pagination) & ekspor standar **CAP XML/JSON & GeoJSON** untuk A6 (BMKG/DPU) | **`[MENUNGGU BE-09 & BE-13]`** | Memanfaatkan payload CAP (`BE-09`) dan GeoJSON rute (`BE-13`). |
| - [ ] | **`FE-09`** | Halaman **Dashboard Risiko** (banner 90s, 5 KPI, peta 3 DAS, tren & stacked bar pengiriman) | **`[MENUNGGU BE-15]`** | Referensi UI: `ui-reference/reference-dashboard.html`. |
| - [ ] | **`FE-10`** | Halaman **Manajemen Akun & RBAC** | **`[MENUNGGU BE-16]`** | Referensi UI: `ui-reference/reference-manajemen-akun-rbac.html`. |
| - [ ] | **`FE-11`** | Halaman **Data Master & Ambang** + **Audit Log & API CAP** | **`[MENUNGGU BE-16 & BE-17]`** | Referensi UI: `ui-reference/reference-data-ambang.html`. |

---

## 5. Pembagian Task — Laptop B (Fokus Utama: `Sensor-SiagaDAS` & `Sirine-SiagaDAS`)

Laptop B bekerja pada **2 repositori terpisah** sehingga hampir bebas konflik merge dengan Laptop A.

### Gelombang B1 — Penuntasan `Sensor-SiagaDAS` (`[PARALEL MANDIRI]`)

| Status | ID Issue | Ringkasan Task | Label | Ketergantungan & Sinkronisasi |
| :---: | :--- | :--- | :--- | :--- |
| - [ ] | **`SNS-09`** | **Live Feed Log Terbatas (Maks 50 Baris) & Inspector JSON** (filter `station_code`, HTTP status, tombol `Pause/Resume`, modal payload JSON) | **`[PARALEL MANDIRI]`** | Store `sent_logs` & `getLatestSentLogs` di `Sensor-SiagaDAS/src/db/sensorDb.js` sudah siap dipakai. Setelah selesai, commit & push -> `Sensor-SiagaDAS` **100% selesai**. |

### Gelombang B2 — Fondasi Offline/UI/Audio `Sirine-SiagaDAS` (`[PARALEL MANDIRI]`)

Seluruh task pada gelombang ini dapat diselesaikan **tanpa menunggu `BE-10` selesai** di Laptop A:

| Status | ID Issue | Ringkasan Task | Label | Ketergantungan & Sinkronisasi |
| :---: | :--- | :--- | :--- | :--- |
| - [ ] | **`SRN-01`** | Setup Vite React, Tailwind (*flat solid*), Routing (`/`, `/das1`, `/das2`, `/das3`, `/siren/:sirenId`) & `.env.example` | **`[PARALEL MANDIRI]`** | Pastikan `.env.example` memuat `VITE_API_BASE_URL`, `VITE_WS_BASE_URL`, `VITE_SIREN_HUB_TOKEN`. |
| - [ ] | **`SRN-02`** | Setup IndexedDB (`siagadas_siren_sim`: store `siren_tiles` & `pending_acks`) + persistensi `is_online` saat refresh | **`[PARALEL MANDIRI]`** | Skema lokal sudah ditetapkan pada `skema_database_3_sistem_siagadas.md`. |
| - [ ] | **`SRN-05`** | Audio Controller Terpusat (Web Audio API + TTS `id-ID`, tombol *"Aktifkan Sirene"*, pola `SIAGA` vs `AWAS`, prioritas `AWAS > SIAGA`, *no overlap*) | **`[PARALEL MANDIRI]`** | Modul audio terisolasi; dapat diuji langsung dengan trigger state lokal sebelum WebSocket terhubung. |
| - [ ] | **`SRN-06`** | UI Grid Ala Zoom/Google Meet & Tile States (`STANDBY`, `SIAGA`, `AWAS`, `OFFLINE` sesuai `reference-ui.html`, tanpa glow/pulse/shadow) | **`[PARALEL MANDIRI]`** | Wajib cek `Sirine-SiagaDAS/reference-ui.html`. |

### Gelombang B3 — Integrasi Live API & WebSocket `Sirine-SiagaDAS` (`[MENUNGGU BE-10]`)

> **Syarat sebelum mulai Gelombang B3:** Laptop A sudah menyelesaikan dan men-*push* **`BE-10`** (dan **`BE-09`** untuk uji event pembatalan & fail-safe). Jalankan `git pull` pada `SiagaDAS`, aktifkan backend lokal di Laptop B, lalu kerjakan berurutan:

| Status | ID Issue | Ringkasan Task | Label | Ketergantungan & Sinkronisasi |
| :---: | :--- | :--- | :--- | :--- |
| - [ ] | **`SRN-03`** | API Client & Inisialisasi Grid (`GET /api/v1/das/{das_id}/sirens`, halaman launcher `/` 3 DAS, halaman `/das1`–`/das3`) | **`[MENUNGGU BE-10]`** | Mengganti data *stub*/sementara dengan respons live `GET /das/{das_id}/sirens`. |
| - [ ] | **`SRN-04`** | WebSocket Manager (`/ws/v1/sirens/das/{das_id}?token=...`) + Auto-Reconnect + Fallback Polling `/active-alerts` tiap 10 detik | **`[MENUNGGU BE-10]`** | Indikator koneksi `Terhubung (WS)` / `Terputus / Polling`. |
| - [ ] | **`SRN-07`** | Handler Event WebSocket `ALERT` & `ALERT_CANCELLED` (hanya *tile* di `siren_ids[]` menyala, abaikan `WASPADA`, hentikan suara & banner batal saat `ALERT_CANCELLED`) | **`[MENUNGGU BE-09 & BE-10]`** | Menghubungkan event WebSocket `SRN-04` ke state tile `SRN-06` & audio `SRN-05`. |
| - [ ] | **`SRN-08`** | Heartbeat Berkala tiap 30 detik (array `siren_ids` yang `is_online = true`) + cadangan REST `POST /sirens/{siren_id}/heartbeat` | **`[MENUNGGU BE-10]`** | Terhubung ke toggle Online/Offline per tile (`SRN-02`). |
| - [ ] | **`SRN-09`** | Tombol *"Diterima/Matikan"* (`ACK`) & Antrean `pending_acks` + fallback REST `POST /sirens/{siren_id}/ack` | **`[MENUNGGU BE-10]`** | Audio baru berhenti jika seluruh tile aktif pada halaman sudah di-ACK. |
| - [ ] | **`SRN-10`** | Wake Lock API + Mode Layar Penuh `/siren/:sirenId` + Uji Integrasi Sirine End-to-End | **`[MENUNGGU BE-09 & BE-10]`** | Lulus seluruh skenario uji di PRD `SRN-10`. |

---

## 6. Protokol Anti-Konflik Jika Laptop B Ikut Masuk ke Repo `SiagaDAS`

Apabila Laptop B selesai lebih awal pada `SNS-09` dan `SRN-01`–`SRN-10` lalu mengambil **Gelombang A3 (`BE-12`, `BE-13`, `BE-14`, `FE-05`–`FE-08`)**:
1. **Wajib buat branch terpisah:** `git checkout -b feat/track-evakuasi` dari `main` terbaru (`git pull origin main`).
2. **Jangan ubah file milik track Laptop A** (`alerts.py`, `sirens.py`, `validation_engine.py`, halaman `AntreanValidasi`, `PeringatanPengiriman`).
3. **Titik temu yang perlu hati-hati saat merge ke `main`:**
   - `SiagaDAS/backend/app/api/v1/__init__.py` (penambahan `include_router(...)`)
   - `SiagaDAS/frontend/src/App.jsx` (penambahan `<Route ... />`)
   - Gunakan penambahan baris per router/route secara rapi agar resolusi konflik merge tinggal menerima kedua blok (*accept both*).

---

## 7. Fase Integrasi Akhir Bersama (`Laptop A + Laptop B`)

Dikerjakan setelah seluruh task Laptop A (`BE-07`–`BE-17`, `FE-03`–`FE-11`) dan Laptop B (`SNS-09`, `SRN-01`–`SRN-10`) sudah ter-merge dan di-`push` ke `main` di ketiga repo:

| Status | ID Issue | Ringkasan Task | Label | Pelaksana |
| :---: | :--- | :--- | :--- | :--- |
| - [ ] | **`QA-01`** | Uji E2E: `NORMAL`, anomali 1 sensor (`is_anomaly_flag=true`), `FLATLINE`, & `WASPADA` (sirine diam) | **`[INTEGRASI AKHIR]`** | Bersama / Salah satu laptop setelah semua repo `git pull` |
| - [ ] | **`QA-02`** | Uji E2E: `SIAGA`/`AWAS` (`CONFIRMED`, `FAILSAFE_SENT` 90s, `CANCELLED_FALSE_ALARM`, `ACK` dari `/das1`–`/das3`) | **`[INTEGRASI AKHIR]`** | Bersama / Salah satu laptop setelah semua repo `git pull` |
| - [ ] | **`QA-03`** | Uji E2E: *Offline batch sync* (`POST /telemetry/batch`), deduplikasi idempoten 2x kirim, & kejadian `LOCAL_EDGE` | **`[INTEGRASI AKHIR]`** | Bersama / Salah satu laptop setelah semua repo `git pull` |
