# Product Requirements Document (PRD) — SiagaDAS

| Atribut Dokumen | Keterangan | 
| :--- | :--- | 
| **Nama Produk** | SiagaDAS (Sistem Mitigasi Risiko Banjir Bandang Terpadu) | 
| **Repositori Utama** | `https://github.com/krisnanugrah002/SiagaDAS.git` | 
| **Tech Stack Utama** | **Backend:** FastAPI (Python) · **Frontend:** React JS (Vite) · **DB:** PostgreSQL | 
| **Versi / Konteks** | v1.2 — Proyek Mata Kuliah (Simulasi Perangkat IoT & Sirine Virtual) | 
| **Cakupan Geografis** | 3 Daerah Aliran Sungai (DAS), 18 Nagari, 42 Titik Pantau | 
| **Referensi Desain UI** | Folder lokal **`ui-reference/`** di dalam repositori (hasil ekspor/desain Stitch) | 
| **Dokumen Terkait** | `Laporan-MPPL.md`, `Konteks-Penyesuaian-SiagaDAS.md`, `siagadas_pdm.sql`, `api_contract_siagadas.md`, `database_schema_siagadas.md` | 

## 1. Ringkasan Produk & Latar Belakang

**SiagaDAS** adalah platform perangkat lunak pendukung keputusan dan kesiapsiagaan banjir bandang yang dikembangkan untuk memantau curah hujan serta tinggi muka air sungai secara *near real-time*, memvalidasi ancaman secara silang untuk menekan alarm palsu, menyebarkan peringatan dini berjenjang multikanal, serta mendigitalisasi inventaris warga terpapar, peta evakuasi, dan latihan kesiapsiagaan.

Karena dikerjakan sebagai proyek mata kuliah tanpa perangkat keras fisik, ekosistem dipecah menjadi **tiga aplikasi web independen** yang hanya berkomunikasi melalui REST API dan WebSocket (bebas *vendor lock-in*, sejalan dengan ADR-05):

1. **SiagaDAS (Repositori ini — Core System):** Backend **FastAPI** (API Ingest Telemetri, Mesin Validasi Multi-Sensor, Peringatan Berjenjang, WebSocket Hub Sirine, Adaptor Kanal Pesan) dan Frontend **React JS** (Dashboard Aktor RBAC & Halaman Publik Warga tanpa login).
2. **Web Simulator Sensor (Repositori terpisah — React JS):** Menggantikan 42 node sensor fisik dengan peta OSM, trigger manual/skenario multi-sensor, mode otomatis, toggle Online/Offline + antrean lokal (`buffered = true`), serta injeksi anomali (*flatline* / lonjakan tunggal).
3. **Web Sirene Virtual (Repositori terpisah — React JS):** Menggantikan sirine fisik dengan antarmuka grid bergaya Zoom/Google Meet per DAS (`/das1`, `/das2`, `/das3`), di mana setiap *tile* terikat ke satu `siren_id` / `nagari_id` nyata, memiliki toggle Online/Offline independen, pemutar audio terpusat, dan tombol ACK **"Diterima/Matikan"**.

## 2. Tujuan & Sasaran Terukur (MOV)

Meskipun tidak diukur di lapangan nyata pada proyek kuliah, SiagaDAS wajib menyediakan mekanisme pencatatan dan perhitungan indikator berikut menggunakan data simulasi:

| No. | Indikator Kinerja | Baseline Awal | Target MOV | Mekanisme Pengukuran di Sistem | 
| :--- | :--- | :--- | :--- | :--- | 
| 1 | Warga terpapar yang menerima peringatan | 45% | $\ge 85\%$ | Rasio log pengiriman (`t_alert_delivery`) dibandingkan total `t_resident` terpapar | 
| 2 | Waktu rata-rata sebar peringatan | 18 menit | $\le 5$ menit | Selisih `triggered_at` hingga pesan terkirim; rasio *false alarm* $< 10\%$ | 
| 3 | Peserta latihan tiba di titik aman tepat waktu | 50% | $\ge 80\%$ | Rekap `t_drill_attendance.is_on_time` terhadap `golden_time_minutes` | 
| 4 | Ketersediaan data sensor valid | 72% | $\ge 92\%$ | Rasio *uptime* & kelengkapan paket data harian (real-time + *batch sync*) 42 titik | 
| 5 | Nagari aktif | 33% | $\ge 80\%$ | Persentase dari 18 nagari yang aktif mengirim laporan (`t_readiness_report`) & latihan | 

## 3. Arsitektur Sistem & Tech Stack

SiagaDAS dibangun di atas pola arsitektur **Hybrid Edge-First** (ADR-01) yang memisahkan layanan inti dari simulasi perangkat lapangan dan layanan eksternal:

* **Backend Core — FastAPI (Python 3.11+):**
  * **ORM & Migrasi:** `SQLAlchemy 2.0` (async) + `Alembic` untuk skema PostgreSQL.
  * **Validasi Data:** `Pydantic v2` (otomatis menghasilkan dokumentasi OpenAPI/Swagger di `/docs` sebagai rujukan kontrak untuk repo Sensor & Sirine).
  * **Real-time & CORS:** Native FastAPI **WebSocket** (`wss://.../ws/v1/sirens/das/{das_id}`) + `CORSMiddleware` untuk mengizinkan origin Web Sensor dan Web Sirene.
  * **Background Worker:** `APScheduler` / asyncio task untuk: (a) deteksi titik pantau *offline* ($> 15$ menit tanpa data), (b) deteksi *flatline*, dan (c) **auto *fail-safe* 90 detik** bagi peringatan `PENDING` yang tidak direspons Operator Pusdalops.
  * **Adaptor Kanal:** Antarmuka `NotificationChannel` dengan implementasi `WhatsAppChannel` (via `httpx` ke WhatsApp Cloud API Meta), `SirenChannel` (WebSocket Hub), dan `WebNotificationChannel`.
  * **Keamanan:** `python-jose` / JWT untuk autentikasi aktor A1–A7, `passlib` (`bcrypt`) untuk `password_hash`, serta verifikasi Bearer token untuk perangkat (`t_device_token`) dan sirine (`siren_token_hash`).
* **Basis Data — PostgreSQL:** Menyimpan seluruh skema dari `database_schema_siagadas.md` (`siagadas_pdm.sql` + `t_emergency_contact` + `t_siren.siren_token_hash` + `t_das.url_slug`).
* **Frontend Web SiagaDAS — React JS (Vite):**
  * **Routing & State:** `React Router v6` (proteksi route berbasis RBAC + route publik `/publik/:nagariSlug`) dan `TanStack Query` / `Zustand` untuk manajemen state & *auto-refetch*.
  * **Styling & UI:** `Tailwind CSS` dengan antarmuka ringan dan responsif (maks. 3 klik untuk aksi kritis Pusdalops). **Wajib mengacu pada folder `ui-reference/`** dan palet warna *flat solid* tanpa gradien/bayangan.
  * **Peta Spasial & Grafik:** `Leaflet` + `react-leaflet` (OpenStreetMap & GeoJSON) dan `Recharts` untuk grafik tren telemetri.
  * **Ekspor & Offline:** `jsPDF` / `html2canvas` untuk cetak peta evakuasi PDF; `IndexedDB` (`idb` / `localforage`) pada simulator & cache peta.
* **Layanan Eksternal:**
  * **WhatsApp Cloud API (Meta):** Pengiriman pesan templat resmi ke warga (`OPTED_IN`) dan relawan.
  * **OpenStreetMap (Tile Server):** Peta seluruh antarmuka web.
  * **Google Maps (URL Link Only):** Hanya tautan arah jalan kaki ke titik kumpul tanpa API key.

## 4. Aktor Pengguna & Sistem

| Kode | Aktor | Deskripsi & Tanggung Jawab Utama | 
| :--- | :--- | :--- | 
| **A1** | Operator Pusdalops BPBD | Memantau telemetri, memvalidasi laporan hulu, mengonfirmasi/menolak peringatan `SIAGA`/`AWAS` (batas **90 detik**), memicu peringatan manual, dan menandai alarm palsu. | 
| **A2** | Pengelola Sensor | Memantau kesehatan 42 titik pantau (`ONLINE`/`OFFLINE`/`FLATLINE`/baterai), meninjau riwayat sinkronisasi *batch*, dan mencatat kalibrasi/perawatan. | 
| **A3** | Perangkat Nagari | Mengelola data warga terpapar & kelompok rentan, aset kritis, titik kumpul, jalur evakuasi GeoJSON, serta laporan kesiapsiagaan bulanan. | 
| **A4** | Relawan / Koordinator Relawan | **Relawan:** mengirim laporan kondisi hulu (bisa *offline*), menerima status `WASPADA`, melihat daftar pendampingan warga rentan. **Koordinator:** menambah hak kelola jadwal & pencatatan latihan evakuasi. | 
| **A5** | Warga Nagari *(Tanpa Login)* | Menerima pesan WhatsApp, mendengar sirine virtual, membuka halaman publik `/publik/{nagari_slug}`, dan mengikuti tautan Google Maps ke titik kumpul. | 
| **A6** | Pimpinan & Mitra Instansi | *(Read-only)* BPBD, Dinas PU, dan BMKG: memantau dashboard risiko 3 DAS serta mengambil data berstandar terbuka CAP/GeoJSON melalui API. | 
| **A7** | Administrator Sistem | Mengelola akun & RBAC, data master (DAS, nagari, titik pantau, sirene, token perangkat, kontak hotline), ambang batas berversi, templat pesan, dan *audit log* permanen. | 
| **Sys** | Sistem Eksternal / Perangkat | Web Simulator Sensor, Web Sirene Virtual, WhatsApp Cloud API. | 

## 5. Matriks RBAC (Role-Based Access Control)

Keterangan hak akses: **C** = Create, **R** = Read, **U** = Update, **D** = Delete, **E** = Execute (aksi khusus), **—** = Tidak ada akses.

| Modul / Sumber Daya | A1 Pusdalops | A2 Sensor | A3 Nagari | A4 Relawan | A4 Koord. Relawan | A5 Warga | A6 Pimpinan / Mitra | A7 Admin | 
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | 
| **Telemetri & Kesehatan Titik** | R | R | R (nagari) | R (DAS) | R (DAS) | — | R | R | 
| **Log Sinkronisasi Batch** | R | R | — | — | — | — | R | R | 
| **Perawatan / Kalibrasi Titik** | R | C, R, U | — | — | — | — | R | C, R, U | 
| **Laporan Kondisi Hulu** | R, E (verifikasi) | R | R (nagari) | C, R (milik sendiri) | C, R | — | R | R | 
| **Peringatan (`t_alert`)** | R, E (konfirmasi/tolak/manual/batal) | R | R (nagari) | R (Waspada+) | R (Waspada+) | R (publik) | R | R | 
| **Log Pengiriman (`t_alert_delivery`)** | R | — | R (nagari) | — | — | — | R | R | 
| **Inventaris Warga & Kelompok Rentan** | R | — | C, R, U, D (nagari) | R (terbatas daftar dampingan) | R (nagari) | — | R (agregat) | C, R, U, D | 
| **Penugasan Relawan** | R | — | C, R, U, D (nagari) | R (milik sendiri) | C, R, U | — | R | C, R, U, D | 
| **Aset Kritis, Titik Kumpul & Jalur Evakuasi** | R | — | C, R, U, D (nagari) | R | R | R (publik) | R | C, R, U, D | 
| **Jadwal & Kehadiran Latihan** | R | — | R (nagari) | R | C, R, U, E (rekap) | — | R | R | 
| **Laporan Kesiapsiagaan Nagari** | R | — | C, R, U (nagari) | — | R (nagari) | — | R | R | 
| **Dashboard Risiko 3 DAS** | R | R | R (nagari) | — | — | — | R | R | 
| **Data Master, Token & Hotline** | R | R | — | — | — | R (hotline) | — | C, R, U, D | 
| **Ambang Batas Berversi** | R | R | — | — | — | — | R | C, R, U, E (aktifkan) | 
| **Templat Pesan & Audit Log** | R (templat) | — | — | — | — | — | — | C, R, U (templat), R (audit) | 

## 6. Spesifikasi Fitur & Sub-Fitur (F1 – F9)

### F1 — Pemantauan Hujan & Sungai (`EP-01`, Prioritas: *Must*)
* **F1.1 API Ingest Telemetri:** Endpoint `POST /api/v1/telemetry` dengan verifikasi token per stasiun (`t_device_token`), validasi kecocokan `station_code`, dan penyimpanan `recorded_at`.
* **F1.2 Validasi Format Data:** Menolak nilai negatif (`rainfall_mm`, `water_level_cm`) dan baterai di luar `0–100`.
* **F1.3 Nilai Terkini per Titik:** Menampilkan bacaan hujan, tinggi muka air (mendukung toggle tampilan UI `cm | m`), dan status kesehatan terakhir untuk seluruh 42 titik di peta OSM maupun tabel (*update in-place*, bukan *append* baris).
* **F1.4 Grafik Tren:** Visualisasi riwayat waktu curah hujan dan tinggi muka air per stasiun untuk memudahkan inspeksi lonjakan atau *flatline*.
* **F1.5 Kesehatan Titik Pantau:** Klasifikasi otomatis `ONLINE`, `OFFLINE` (tidak mengirim $> 15$ menit), `FLATLINE` (nilai identik berulang melewati ambang deteksi), `MAINTENANCE`, serta pemantauan `battery_pct`.

### F2 — Offline Log & Sinkronisasi (`EP-02`, Prioritas: *Must*)
* **F2.1 Penerimaan Data Batch Tertunda:** Endpoint `POST /api/v1/telemetry/batch` untuk menerima antrean rekaman *buffered* saat titik kembali online.
* **F2.2 Deduplikasi Idempoten:** Menerapkan *constraint* `UNIQUE (station_code, recorded_at)` agar pengiriman ulang tidak menggandakan data.
* **F2.3 Pencatatan Alarm Lokal *Edge*:** Untuk setiap record dengan `local_alarm_triggered = true`, sistem otomatis mencatat kejadian di `t_alert` dengan `source_type = 'LOCAL_EDGE'`.
* **F2.4 Riwayat Sinkronisasi:** Menampilkan catatan *event-driven* `t_sync_batch` (`total_records`, `inserted_count`, `duplicate_count`, `sync_status`, rentang waktu data).

### F3 — Validasi Laporan & Multi-Sensor (`EP-03`, Prioritas: *Must*)
* **F3.1 Form Laporan Kondisi Hulu:** Relawan (A4) mengirim kategori (`HUJAN_LEBAT`, `DEBIT_NAIK`, `MATERIAL_LONGSOR`, `AIR_KERUH`, `AMAN`), foto, dan koordinat dengan `client_report_id` unik agar mendukung simpan luring. Operator Pusdalops (A1) memverifikasi (`VERIFIED` / `REJECTED`).
* **F3.2 Aturan Validasi Silang:** Membandingkan bacaan terhadap `t_threshold_version` aktif. Lonjakan pada **1 sensor saja** tanpa dukungan sensor lain atau laporan hulu terverifikasi ditandai `is_anomaly_flag = true` dan alarm massal ditahan.
* **F3.3 Antrean Konfirmasi + Hitung Mundur 90 Detik:** Peringatan `SIAGA`/`AWAS` (`MULTI_SENSOR`) masuk antrean `PENDING` dengan `confirmation_deadline_at = triggered_at + 90 detik`, menampilkan bukti sensor (`t_alert_station`), dan tombol Konfirmasi/Tolak (maks. 3 klik).
* **F3.4 *Fail-Safe* Otomatis:** Jika 90 detik terlewati tanpa respons Operator Pusdalops, *background worker* otomatis mengubah status menjadi `FAILSAFE` / `FAILSAFE_SENT` dan mengeksekusi distribusi penuh.
* **F3.5 Penandaan Alarm Palsu:** Operator Pusdalops (A1) dapat membatalkan peringatan aktif menjadi `CANCELLED_FALSE_ALARM` dengan alasan tercatat di `t_audit_log`.

### F4 — Peringatan Dini Multikanal Berjenjang (`EP-04`, Prioritas: *Must*)
* **F4.1 Status Berjenjang (`WASPADA` – `SIAGA` – `AWAS`):**
  * `WASPADA` (`AUTO_WASPADA`): Hanya internal BPBD dan relawan (`AUTO_SENT`). **Sirine tidak berbunyi.**
  * `SIAGA` & `AWAS` (`CONFIRMED` / `FAILSAFE_SENT` / `MANUAL`): Sirine berbunyi, WhatsApp warga + tautan publik terkirim, dan daftar pendampingan relawan aktif.
* **F4.2 Pengiriman Multikanal (Adaptor `NotificationChannel`):** Mengirim pesan ke **WhatsApp Cloud API**, event WebSocket `ALERT`/`ALERT_CANCELLED` ke **Web Sirene Virtual** sesuai `siren_ids` nagari terdampak, dan notifikasi web.
* **F4.3 Templat Pesan:** Pengelolaan templat `t_message_template` per status (`WASPADA`, `SIAGA`, `AWAS`, `FALSE_ALARM_CLARIFICATION`, `OPT_IN`). Isi pesan darurat wajib memuat status, nagari/sungai, titik kumpul utama, tautan Google Maps jalan kaki, dan tautan halaman publik warga.
* **F4.4 Format CAP:** Menghasilkan `cap_identifier` unik dan `cap_xml_payload` sesuai standar *Common Alerting Protocol*.
* **F4.5 Log Pengiriman & Waktu Sebar:** Mencatat status per penerima (`QUEUED`, `SENT`, `DELIVERED`, `FAILED`, `ACKED`) dan timestamp `sent_at` / `delivered_or_acked_at`.
* **F4.6 Pencabutan & Klarifikasi Alarm Palsu ($\le 48$ jam):** Mendorong `ALERT_CANCELLED` ke Web Sirene dan mengirim templat `FALSE_ALARM_CLARIFICATION` ke warga dalam batas 48 jam.

### F5 — Inventaris Paparan & Kelompok Rentan (`EP-05`, Prioritas: *Must*)
* **F5.1 Penduduk Terpapar:** CRUD data `t_resident` per nagari dan dusun.
* **F5.2 Kelompok Rentan:** Penandaan `is_vulnerable` dan `vulnerability_type` (`LANSIA`, `DISABILITAS`, `BALITA_IBU_HAMIL`, `TANPA_PONSEL`).
* **F5.3 Aset Kritis:** Pendataan sekolah, puskesmas, rumah ibadah, jembatan, dan kantor nagari (`t_critical_asset`).
* **F5.4 Daftar Pendampingan Relawan:** Pemetaan `t_volunteer_assignment` agar warga `NO_PHONE` atau rentan tampil di daftar tugas pintu ke pintu relawan saat `SIAGA`/`AWAS`.
* **F5.5 Daftar Nomor WhatsApp Penerima:** Pengelolaan `comm_category` (`WHATSAPP`, `SMS_ONLY`, `NO_PHONE`) dan status persetujuan `wa_opt_in_status`.

### F6 — Peta Jalur Evakuasi & Halaman Publik Warga (`EP-06`, Prioritas: *Should*)
* **F6.1 Kelola Titik Kumpul & Jalur Evakuasi:** Perangkat Nagari menaruh pin `t_assembly_point` dan menggambar polyline GeoJSON `t_evacuation_route` (`LAYAK`/`PERLU_PERBAIKAN`/`TERPUTUS`) di peta OSM/Leaflet.
* **F6.2 Akses Luring (Cache):** Menyimpan aset peta dan data jalur agar tetap dapat dibuka saat koneksi buruk.
* **F6.3 Ekspor Peta Cetak (PDF):** Menghasilkan PDF peta evakuasi nagari untuk ditempel di posko/kantor nagari.
* **F6.4 Halaman Publik Warga Tanpa Login (`/publik/{nagari_slug}`):** Menampilkan status bencana terkini, daftar titik kumpul, peta jalur evakuasi resmi OSM, dan kontak hotline darurat (`t_emergency_contact`).
* **F6.5 Generator Tautan Google Maps:** Mengonversi `(latitude, longitude)` titik kumpul menjadi URL lokasi dan navigasi jalan kaki (`travelmode=walking`) tanpa API key.

### F7 — Latihan & Pelaporan Kesiapsiagaan Nagari (`EP-07`, Prioritas: *Should*)
* **F7.1 Jadwal Latihan:** Pembuatan `t_drill_schedule` dengan penetapan titik kumpul dan batas *golden time* (menit).
* **F7.2 Pencatatan Kehadiran & Waktu Tiba:** Pencatatan `t_drill_attendance` beserta perhitungan `travel_minutes` dan `is_on_time`.
* **F7.3 Rekap Latihan:** Persentase peserta yang tiba tepat waktu per latihan dan per nagari.
* **F7.4 Laporan Kesiapsiagaan Rutin:** Form bulanan `t_readiness_report` (cek jalur, cek sirine, jumlah relawan siap).

### F8 — Dashboard Risiko Lintas Instansi (`EP-08`, Prioritas: *Should — versi dasar*)
* **F8.1 Peta Status 3 DAS:** Ringkasan warna status risiko 3 DAS dan 18 nagari dalam satu tampilan.
* **F8.2 Ketersediaan 42 Titik Pantau:** Persentase `ONLINE`, `OFFLINE`, `FLATLINE`, dan `MAINTENANCE`.
* **F8.3 Keaktifan 18 Nagari:** Daftar nagari aktif vs. belum aktif berdasarkan laporan rutin dan latihan.
* **F8.4 Waktu Sebar & Rasio Alarm Palsu:** Rata-rata latensi distribusi dan persentase `is_false_alarm`.
* **F8.5 Status Online Sirine Virtual:** Pemantauan `t_siren.online_status` dan `last_heartbeat_at`.

### F9 — Administrasi, Keamanan & Interoperabilitas (`NFR-04`, `NFR-05`, Prioritas: *Must*)
* **F9.1 Akun & RBAC:** Autentikasi aman (`password_hash`), manajemen pengguna (`t_user`), dan penugasan peran (`t_role`).
* **F9.2 Data Master:** Pengelolaan `t_das` (termasuk `url_slug`), `t_nagari`, `t_station`, `t_siren` (termasuk token minimal), `t_device_token` (terbitkan & *revoke*), dan `t_emergency_contact` (hotline publik).
* **F9.3 Konfigurasi Ambang Berversi:** Pembaruan nilai ambang hujan & tinggi air per stasiun di `t_threshold_version` tanpa menghapus riwayat lama (untuk keperluan demo, cukup diaktifkan Admin tanpa mewajibkan `dpu_approval_ref` / `bmkg_approval_ref`).
* **F9.4 Audit Log Immutable:** Pencatatan `t_audit_log` (*append-only*) untuk setiap perubahan ambang batas, pemicuan manual, konfirmasi/penolakan peringatan, dan pembatalan alarm palsu.
* **F9.5 API Pertukaran Data Standar:** Endpoint *read-only* berformat CAP (XML/JSON) dan GeoJSON untuk mitra BMKG/Dinas PU (A6).

## 7. Kebutuhan Nonfungsional (NFR)

| Kode | Kategori | Spesifikasi | 
| :--- | :--- | :--- | 
| **NFR-01** | *Offline-First* | Antrean lokal & alarm lokal *edge* saat koneksi putus di simulator dengan kehilangan data sinkronisasi `0%`. | 
| **NFR-02** | Latensi | Pemrosesan sejak ambang kritis tervalidasi hingga perintah peringatan terkirim ke seluruh kanal $\le 5$ menit. | 
| **NFR-03** | Usabilitas & Inklusif | Aksi utama operator maksimal 3 klik; pesan ringan dan dilengkapi sirine virtual + pendampingan relawan bagi warga tanpa ponsel. | 
| **NFR-04** | Interoperabilitas | Standar terbuka REST API, CAP (peringatan), dan GeoJSON (spasial). | 
| **NFR-05** | Keamanan & Audit | RBAC, HTTPS/WSS, token perangkat unik (`t_device_token`), token sirine (`siren_token_hash`), dan *immutable audit trail*. | 

## 8. Batasan & Di Luar Lingkup (*Out of Scope*)

1. Tidak menggunakan perangkat keras IoT, panel surya, aki, maupun sirine fisik sungguhan.
2. Tidak mencakup prediksi banjir berbasis *Machine Learning*/AI dan *streaming* CCTV (sesuai MoSCoW & penolakan CR-01 di MPPL).
3. Tidak mencakup pembangunan aplikasi mobile *native* khusus warga (akses warga melalui WhatsApp dan halaman publik web responsif).
4. Tidak menggunakan gateway SMS berbayar secara langsung (diganti WhatsApp Cloud API resmi Meta; enum `SMS_ONLY` / `SMS_DIRECT` tetap dipertahankan di PDM sebagai catatan/mock log).
5. Tautan Google Maps hanya mengarahkan ke titik kumpul (`t_assembly_point`), sedangkan jalur evakuasi resmi hanya ditampilkan pada peta OSM SiagaDAS.

## 9. Panduan Tugas Agent (Backlog Issue S/M & Acceptance Criteria)

### 9.1 Panduan Referensi UI (`ui-reference/`)

Sebelum mengerjakan *issue* **Frontend (`FE-*`)**, Agent **WAJIB** memeriksa dan menyelaraskan komponen visual dengan file desain di folder **`ui-reference/`** pada root repositori:

* **Konsistensi Visual:** Terapkan gaya *flat solid* (tanpa gradien, tanpa bayangan/shadow, tanpa efek *glow*/berkedip, border tipis `1px solid #D8DFE2`, kanvas `#F4F6F7`, permukaan kartu `#FFFFFF`).
* **Palet Warna Wajib:**
  * `#264653` — Latar sidebar kiri, teks judul, tombol primer/toggle aktif, garis batas air.
  * `#2A9D8F` — Status sehat (`ONLINE`, `NORMAL`, `LAYAK`, `ACKED`, `CONFIRMED`, `VERIFIED`, `AKTIF`), tombol konfirmasi/tambah, garis curah hujan.
  * `#E9C46A` — Status `WASPADA`, `MAINTENANCE`, `DRAFT`, `PENDING` (*wajib teks `#264653`*).
  * `#F4A261` — Status `SIAGA`, `FAILSAFE_SENT`, peringatan ringan (*wajib teks `#264653`*).
  * `#EE8959` — Aksen sekunder non-level (`FLATLINE`, `SUPERSEDED`, metrik waktu tempuh) (*wajib teks `#264653`*).
  * `#E76F51` — Status kritis (`AWAS`, `OFFLINE`, `FAILED`, `TERPUTUS`, `CANCELLED_FALSE_ALARM`, `NO_PHONE`), tombol `+ Pemicu Manual` / `Tolak` / `Tandai Alarm Palsu`.
* **Struktur Navigasi:** Ikuti struktur sidebar kiri tetap (`240px`) dan top navbar (`64px`) sesuai file di `ui-reference/`.
* **Satuan Tinggi Muka Air:** Backend dan database **tetap menyimpan `water_level_cm`**, sedangkan UI menyediakan toggle tampilan `cm | m` (konversi `cm / 100`).

---

### 9.2 Fase 1 — Fondasi Proyek, Database & Keamanan

| ID Issue | Judul Tugas (Story) | Ukuran | Layer | Acceptance Criteria (AC) |
| :--- | :--- | :---: | :---: | :--- |
| **`BE-01`** | Setup struktur FastAPI, koneksi PostgreSQL async, Alembic & migrasi skema penuh (`siagadas_pdm.sql` + `t_emergency_contact` + `url_slug` + `siren_token_hash`) | **M** | BE | • Server FastAPI berjalan dan Swagger `/docs` terbuka.<br>• Seluruh tabel, *foreign key*, *check constraint*, dan indeks berhasil dimigrasikan tanpa error.<br>• CORS dikonfigurasi mengizinkan origin Web Sensor, Web Sirene, dan FE SiagaDAS. |
| **`BE-02`** | Buat skrip *seed data* (3 DAS, 18 nagari, 42 stasiun, 18 sirene, token perangkat, ambang aktif, akun A1–A7, templat pesan, dan kontak hotline) | **S** | BE | • Skrip *seed* bersifat idempoten (aman dijalankan ulang tanpa duplikasi).<br>• Minimal 1 *pilot cluster* memiliki data warga (`WHATSAPP`, `SMS_ONLY`, `NO_PHONE`), titik kumpul, jalur GeoJSON, dan relawan. |
| **`BE-03`** | Implementasi Autentikasi JWT, *password hashing* (`bcrypt`), dan middleware RBAC untuk aktor A1–A7 | **M** | BE | • `POST /api/v1/auth/login` mengembalikan JWT berisi `user_id`, `role_code`, `das_id`, dan `nagari_id`.<br>• Endpoint terproteksi mengembalikan `401` tanpa token dan `403` jika role tidak berwenang sesuai matriks RBAC Bagian 5. |
| **`FE-01`** | Setup React JS (Vite + Tailwind + React Router v6 + TanStack Query), *layout shell* (Sidebar & Navbar sesuai **`ui-reference/`**), serta halaman Login & proteksi route RBAC | **M** | FE | • Palet warna *flat solid* dan ukuran Sidebar (`240px`) / Navbar (`64px`) sesuai `ui-reference/`.<br>• Menu sidebar otomatis menyesuaikan hak akses `role_code` pengguna yang login.<br>• Pengguna belum login otomatis diarahkan ke `/login` (kecuali route `/publik/:nagariSlug`). |

---

### 9.3 Fase 2 — Ingest Telemetri, Offline Log & Pemantauan Sensor (F1 & F2)

| ID Issue | Judul Tugas (Story) | Ukuran | Layer | Acceptance Criteria (AC) |
| :--- | :--- | :---: | :---: | :--- |
| **`BE-04`** | Implementasi `GET /api/v1/sensors/{station_code}/config`, `POST /api/v1/telemetry`, dan `GET /api/v1/sensors` dengan validasi `t_device_token` | **M** | BE | • Token tidak valid/dicabut mengembalikan `401`; token tidak cocok dengan `station_code` mengembalikan `403`.<br>• Nilai negatif atau baterai di luar `0–100` ditolak (`400`).<br>• Data masuk tersimpan dengan `recorded_at` asli dan memperbarui `t_station.health_status = 'ONLINE'`. |
| **`BE-05`** | Implementasi `POST /api/v1/telemetry/batch` (deduplikasi idempoten, `t_sync_batch`, dan pencatatan `LOCAL_EDGE`) | **M** | BE | • Duplikasi `(station_code, recorded_at)` tidak melempar crash dan dihitung pada `duplicate_count`.<br>• Setiap rekaman dengan `local_alarm_triggered = true` otomatis membuat catatan `t_alert` (`source_type = 'LOCAL_EDGE'`).<br>• Riwayat sinkronisasi tercatat di `t_sync_batch` dan dapat diambil via API. |
| **`BE-06`** | Implementasi *background job* deteksi kesehatan titik pantau (`OFFLINE > 15 menit` dan anomali `FLATLINE`) serta API `t_station_maintenance` | **S** | BE | • Titik yang tidak mengirim data $> 15$ menit otomatis berubah ke `OFFLINE`.<br>• Nilai identik berulang melewati ambang deteksi menandai `is_anomaly_flag = true` dan `FLATLINE`.<br>• Pengelola Sensor (A2) dapat membuat dan melihat riwayat perawatan titik. |
| **`FE-02`** | Bangun halaman **Pemantauan Sensor** (KPI kesehatan, tabel 42 titik *in-place update*, panel detail + grafik tren Recharts, toggle `cm | m`, tab perawatan & tabel *Offline Log* `t_sync_batch`) | **M** | FE | • Tata letak, warna badge, dan grafik garis datar mengikuti **`ui-reference/`**.<br>• Tabel titik pantau maksimal 42 baris (*update in-place*, tidak *append* setiap 10 detik).<br>• Toggle `cm | m` mengonversi tampilan TMA tanpa mengubah payload API. |

---

### 9.4 Fase 3 — Validasi Multi-Sensor, Fail-Safe 90 Detik & Multikanal (F3 & F4)

| ID Issue | Judul Tugas (Story) | Ukuran | Layer | Acceptance Criteria (AC) |
| :--- | :--- | :---: | :---: | :--- |
| **`BE-07`** | Implementasi API Laporan Kondisi Hulu (`t_upstream_report` idempoten dengan `client_report_id`) dan endpoint verifikasi/tolak Operator Pusdalops | **S** | BE | • Pengiriman ulang dengan `client_report_id` yang sama tidak membuat baris duplikat.<br>• Operator (A1) dapat mengubah status `PENDING` → `VERIFIED` / `REJECTED`. |
| **`BE-08`** | Implementasi Mesin Validasi Silang Multi-Sensor (`AUTO_WASPADA`, penahanan lonjakan 1 sensor, dan pembuatan antrean `PENDING` + `confirmation_deadline_at = +90 detik`) | **M** | BE | • Lonjakan 1 sensor saja tanpa dukungan sensor lain/laporan hulu ditandai `is_anomaly_flag = true` dan tidak memicu sirene.<br>• Ambang `WASPADA` otomatis membuat `AUTO_WASPADA` / `AUTO_SENT` (sirene tetap diam).<br>• Beberapa sensor kritis membuat `MULTI_SENSOR` / `PENDING` dengan deadline tepat 90 detik. |
| **`BE-09`** | Implementasi *background worker* **Auto *Fail-Safe* 90 Detik** serta endpoint `confirm`, `reject`, `manual`, dan `cancel-false-alarm` (termasuk pembuatan `cap_xml_payload` & `t_audit_log`) | **M** | BE | • Jika 90 detik terlewati saat status masih `PENDING`, worker otomatis mengubah ke `FAILSAFE` / `FAILSAFE_SENT`.<br>• Konfirmasi/penolakan/manual/pembatalan tercatat permanen di `t_audit_log`.<br>• `cancel-false-alarm` menyetel `clarification_deadline_at = +48 jam`. |
| **`BE-10`** | Implementasi WebSocket Hub Sirine (`wss://.../ws/v1/sirens/das/{das_id}`) beserta endpoint REST *heartbeat*, `active-alerts`, dan `ACK` (`t_alert_delivery`) | **M** | BE | • Pesan `ALERT` hanya dikirim untuk `CONFIRMED` / `FAILSAFE_SENT` / `MANUAL` level `SIAGA`/`AWAS` (tidak pernah untuk `WASPADA`).<br>• Pesan `ALERT_CANCELLED` dikirim saat `CANCELLED_FALSE_ALARM`.<br>• `HEARTBEAT` memperbarui `t_siren.online_status` dan `ACK` memperbarui `t_alert_delivery.delivery_status = 'ACKED'`. |
| **`BE-11`** | Implementasi adaptor `NotificationChannel` (`WhatsAppChannel` via Meta Cloud API / *mock mode* demo, `SirenChannel`, `WebNotificationChannel`), CRUD `t_message_template`, dan log `t_alert_delivery` | **M** | BE | • Pesan `SIAGA`/`AWAS` memuat status, nama nagari/sungai, titik kumpul utama, URL Google Maps jalan kaki, dan URL `/publik/{nagari_slug}`.<br>• Pengiriman gagal tercatat `FAILED` dan bisa dipicu ulang.<br>• Warga `NO_PHONE` tidak dikirim WA dan otomatis masuk daftar pendampingan relawan. |
| **`FE-03`** | Bangun halaman **Antrean Validasi** (countdown 90 detik, tabel validasi silang `t_alert_station`, laporan hulu terkait, checklist titik kumpul otomatis tercentang, tombol Konfirmasi/Tolak) | **M** | FE | • Tata letak sesuai **`ui-reference/`**.<br>• Operator dapat mengonfirmasi atau menolak dalam $\le 3$ klik.<br>• Peringatan visual muncul pada titik kumpul yang seluruh rutenya berstatus `TERPUTUS`. |
| **`FE-04`** | Bangun halaman **Peringatan & Pengiriman** (riwayat `t_alert`, bar progres per kanal `t_alert_delivery`, modal `Lihat CAP/XML`, `Tandai Alarm Palsu`, tab Templat Pesan & Klarifikasi ≤ 48 jam) | **M** | FE | • Tata letak dan *stacked bar* solid mengikuti **`ui-reference/`**.<br>• Tombol `Kirim Ulang Gagal` dan `Ekspor CSV` berfungsi.<br>• Modal `Pemicu Manual` dapat diakses dari tombol `+ Pemicu Manual` di top navbar. |

---

### 9.5 Fase 4 — Inventaris, Peta Evakuasi, Halaman Publik & Latihan (F5 – F7)

| ID Issue | Judul Tugas (Story) | Ukuran | Layer | Acceptance Criteria (AC) |
| :--- | :--- | :---: | :---: | :--- |
| **`BE-12`** | Implementasi API CRUD `t_resident`, `t_critical_asset`, dan `t_volunteer_assignment` (lengkap dengan filter komunikasi & kelompok rentan + ekspor/impor CSV) | **M** | BE | • Mendukung filter `comm_category`, `vulnerability_type`, dan `nagari_id`.<br>• Akses data warga dibatasi sesuai `nagari_id` untuk Perangkat Nagari (A3). |
| **`BE-13`** | Implementasi API CRUD `t_assembly_point`, `t_evacuation_route` (GeoJSON + `condition_status`), dan endpoint publik tanpa login `GET /api/v1/public/nagari/{nagari_slug}` | **M** | BE | • Endpoint publik dapat diakses tanpa JWT dan hanya mengembalikan data non-pribadi (status alert, titik kumpul + link Google Maps, jalur GeoJSON, hotline dari `t_emergency_contact`).<br>• Nomor pribadi di `t_user` tidak pernah bocor ke respons publik. |
| **`BE-14`** | Implementasi API `t_drill_schedule`, `t_drill_attendance` (kalkulasi otomatis `travel_minutes` & `is_on_time`), dan `t_readiness_report` | **S** | BE | • `is_on_time` otomatis bernilai `true` jika `travel_minutes <= golden_time_minutes`.<br>• Rekap persentase tepat waktu dan keaktifan nagari dihitung akurat. |
| **`FE-05`** | Bangun halaman **Inventaris & Rentan** (KPI paparan, tabel warga + filter komunikasi/kerentanan, tab Pendampingan Relawan, tab Aset Kritis) | **M** | FE | • Tampilan, badge komunikasi (`WHATSAPP`/`SMS_ONLY`/`NO_PHONE`), dan kerentanan mengikuti **`ui-reference/`**.<br>• Modal tambah/edit warga dan penugasan relawan berjalan lancar. |
| **`FE-06`** | Bangun halaman **Peta & Jalur Evakuasi** (Leaflet + OSM editor pin titik kumpul & polyline GeoJSON, salin link Google Maps, ekspor PDF & GeoJSON) | **M** | FE | • Tata letak split peta & panel kanan sesuai **`ui-reference/`**.<br>• Warna garis rute sesuai `condition_status` (`LAYAK` `#2A9D8F`, `PERLU_PERBAIKAN` `#E9C46A`, `TERPUTUS` dashed `#E76F51`).<br>• Ekspor PDF peta cetak dan GeoJSON berhasil diunduh. |
| **`FE-07`** | Bangun halaman **Publik Warga Tanpa Login** (`/publik/:nagariSlug`) responsif mobile/desktop | **S** | FE | • Dapat dibuka langsung tanpa login.<br>• Menampilkan status bencana terkini, peta OSM jalur evakuasi resmi, tombol navigasi Google Maps per titik kumpul, dan daftar hotline darurat. |
| **`FE-08`** | Bangun halaman **Latihan & Laporan Nagari** (daftar jadwal latihan, form cepat *check-in* kedatangan peserta, grafik rekap tepat waktu, dan form laporan bulanan) | **M** | FE | • Tata letak dan form *inline* pencatatan tiba mengikuti **`ui-reference/`**.<br>• Status `TEPAT WAKTU` / `TERLAMBAT` langsung muncul setelah `Catat Tiba`. |

---

### 9.6 Fase 5 — Dashboard Risiko, Administrasi & Interoperabilitas (F8 & F9)

| ID Issue | Judul Tugas (Story) | Ukuran | Layer | Acceptance Criteria (AC) |
| :--- | :--- | :---: | :---: | :--- |
| **`BE-15`** | Implementasi API agregasi **Dashboard Risiko** (status 3 DAS, ketersediaan 42 titik, status online 18 sirene, rata-rata waktu sebar, rasio alarm palsu, keaktifan nagari) | **S** | BE | • Seluruh metrik KPI terhitung langsung dari tabel aktual PostgreSQL dengan dukungan filter `das_id` dan rentang waktu. |
| **`BE-16`** | Implementasi API **Administrasi** (CRUD `t_user` & `t_role`, `t_das`, `t_nagari`, `t_station`, `t_siren`, terbitkan/cabut `t_device_token`, aktivasi versi `t_threshold_version`, `t_emergency_contact`) | **M** | BE | • Mengaktifkan versi ambang baru otomatis menandai versi sebelumnya `SUPERSEDED` tanpa menghapus histori.<br>• Kolom `dpu_approval_ref` dan `bmkg_approval_ref` bersifat opsional.<br>• Semua perubahan ditulis ke `t_audit_log`. |
| **`BE-17`** | Implementasi API `t_audit_log` (*read-only*, *pagination*) dan endpoint pertukaran data standar **CAP XML/JSON & GeoJSON** untuk mitra BMKG/DPU (A6) | **S** | BE | • Endpoint audit log tidak menyediakan operasi `UPDATE`/`DELETE`.<br>• Format ekspor CAP dan GeoJSON lolos validasi struktur standar. |
| **`FE-09`** | Bangun halaman **Dashboard Risiko** (banner konfirmasi 90 detik, 5 KPI, peta 3 DAS, panel antrean & laporan hulu, grafik tren, *stacked bar* pengiriman, dan tabel ringkas) | **M** | FE | • Tampilan *pixel-aligned* dengan referensi utama Dashboard Risiko di **`ui-reference/`**.<br>• Banner konfirmasi hanya tampil jika terdapat alert `PENDING`. |
| **`FE-10`** | Bangun halaman **Manajemen Akun & RBAC** (KPI akun, tabel pengguna, modal tambah/edit/reset sandi, tab matriks hak akses `t_role`) | **S** | FE | • Tata letak sesuai **`ui-reference/`**.<br>• Admin dapat menonaktifkan/mengaktifkan akun dan mengubah role pengguna. |
| **`FE-11`** | Bangun halaman **Data Master & Ambang** (tab ambang berversi + histori, DAS & Nagari, Titik Pantau, Sirene, Token Perangkat) dan **Audit Log & API CAP** | **M** | FE | • Tata letak sesuai **`ui-reference/`**.<br>• Token perangkat baru ditampilkan sekali saat diterbitkan dan tombol `Cabut Token` berfungsi. |

---

### 9.7 Fase 6 — Pengujian Integrasi End-to-End 3 Repositori

| ID Issue | Judul Tugas (Story) | Ukuran | Layer | Acceptance Criteria (AC) |
| :--- | :--- | :---: | :---: | :--- |
| **`QA-01`** | Uji *end-to-end* skenario `NORMAL`, anomali 1 sensor, `FLATLINE`, dan `WASPADA` otomatis dari Web Sensor ke SiagaDAS | **S** | QA | • Lonjakan 1 sensor tidak memicu sirine di Web Sirene.<br>• `WASPADA` tidak membunyikan sirine dan hanya mengirim notifikasi internal BPBD/relawan. |
| **`QA-02`** | Uji *end-to-end* skenario `SIAGA`/`AWAS` (`CONFIRMED`, `FAILSAFE_SENT` 90 detik, dan `CANCELLED_FALSE_ALARM`) antara Web Sensor → SiagaDAS → Web Sirene (`/das1`–`/das3`) | **M** | QA | • Hanya *tile* `siren_id` nagari terdampak yang menyala solid dan berbunyi.<br>• Menekan tombol **"Diterima/Matikan"** di Web Sirene mengubah `t_alert_delivery` menjadi `ACKED`.<br>• Pembatalan alarm palsu otomatis mematikan bunyi di Web Sirene. |
| **`QA-03`** | Uji *offline batch sync* (`POST /api/v1/telemetry/batch`), deduplikasi idempoten, dan pencatatan `LOCAL_EDGE` | **S** | QA | • Mengirim batch yang sama 2 kali menghasilkan `duplicate_count` akurat tanpa baris ganda di `t_telemetry`.<br>• Data `local_alarm_triggered = true` muncul sebagai kejadian `LOCAL_EDGE` di SiagaDAS. |