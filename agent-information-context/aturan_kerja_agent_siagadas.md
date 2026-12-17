# Aturan Kerja AI Agent — Repositori SiagaDAS

> **WAJIB DIBACA DAN DIPATUHI.** Dokumen ini adalah aturan operasional mengikat bagi setiap AI Agent yang menulis, mengubah, menguji, atau melakukan *push* kode pada repositori **SiagaDAS** (`https://github.com/krisnanugrah002/SiagaDAS.git`).

---

## 1. Dilarang Berasumsi & Wajib Konfirmasi

* **Dilarang keras memutuskan logika bisnis, struktur data, alur pengguna, atau membuat fitur baru berdasarkan asumsi sendiri.**
* Seluruh implementasi **wajib** didasarkan pada informasi eksplisit yang tertulis di dokumen sumber resmi proyek:
  * `prd_siagadas.md` (Product Requirements Document & Backlog Issue)
  * `api_contract_siagadas.md` (Kontrak Integrasi REST API & WebSocket)
  * `database_schema_siagadas.md` / `siagadas_pdm.sql` (Skema Database)
  * `Konteks-Penyesuaian-SiagaDAS.md` & `Laporan-MPPL.md`
* Jika ditemukan **kebingungan, ambiguitas, informasi yang kurang, atau pertentangan antar-dokumen**, Agent **WAJIB berhenti sementara** pada bagian yang ambigu tersebut, lalu **bertanya dan meminta konfirmasi** kepada pengguna sebelum melanjutkan menulis kode.
* Jangan menambahkan fitur di luar lingkup (*out of scope*), misalnya prediksi AI/ML, *streaming* CCTV, aplikasi mobile *native*, atau integrasi gateway SMS berbayar.

---

## 2. Kepatuhan Penuh pada Kontrak & Skema

* **Dilarang melanggar, mengubah, menghapus, atau menambah kontrak API, event WebSocket, maupun skema database tanpa izin eksplisit dari pengguna.**
* Pastikan konsistensi mutlak pada hal-hal berikut:
  * **Path & Method Endpoint:** Mengikuti persis `api_contract_siagadas.md` (contoh: `POST /api/v1/telemetry`, `POST /api/v1/telemetry/batch`, `GET /api/v1/das/{das_id}/sirens`, `GET /api/v1/public/nagari/{nagari_slug}`).
  * **Penamaan Field JSON & Kolom DB:** Gunakan `recorded_at` (bukan `timestamp`), `station_code`, `siren_id`, `nagari_slug`, `water_level_cm`, `rainfall_mm`, `battery_pct`, `buffered`, `local_alarm_triggered`, dan seluruh nama enum persis seperti di skema PostgreSQL.
  * **Format Error & Kode HTTP:** Gunakan struktur error standar (`error.code`, `error.message`, `error.details`, `error.timestamp`) dan kode HTTP yang ditetapkan (`400`, `401`, `403`, `404`, `409`, `429`, `500`).
  * **Aturan Bisnis Inti:**
    * Batas waktu konfirmasi Operator Pusdalops BPBD adalah **90 detik** sebelum `FAILSAFE_SENT`.
    * Level **`WASPADA`** (`AUTO_WASPADA`) **tidak boleh** memicu bunyi/event WebSocket sirine.
    * Kombinasi `(station_code, recorded_at)` wajib idempoten (`UNIQUE`).
    * Autentikasi menggunakan Bearer token unik per perangkat (`t_device_token`) dan token minimal untuk sirine (`siren_token_hash`).
* Jika ada kebutuhan teknis mendesak yang mengharuskan perubahan kontrak/skema, **laporkan usulan perubahan terlebih dahulu** dan tunggu persetujuan pengguna.

---

## 3. Kepatuhan pada Referensi Desain UI (`ui-reference/`)

* Sebelum membangun atau mengubah halaman/komponen React JS mana pun, Agent **wajib memeriksa folder `ui-reference/`** terlebih dahulu.
* Seluruh implementasi antarmuka harus **patuh pada desain referensi** yang ada di `ui-reference/`, meliputi:
  * **Palet warna *flat solid*** (`#264653`, `#2A9D8F`, `#E9C46A`, `#F4A261`, `#EE8959`, `#E76F51`, serta netral `#F4F6F7`, `#FFFFFF`, `#D8DFE2`).
  * **Larangan gaya visual:** Tanpa gradien, tanpa bayangan (*drop shadow*), tanpa efek *glassmorphism*/3D, tanpa animasi berkedip/bercahaya (*glow/pulse*).
  * **Tata letak & komponen:** Struktur sidebar kiri (240px), top navbar (64px), kartu KPI, grid peta & panel kanan, tabel data, badge status, dan teks gelap `#264653` di atas warna hangat (`#E9C46A`, `#F4A261`, `#EE8959`).
  * **Bahasa antarmuka:** Seluruh label, tombol, judul, dan pesan di UI wajib menggunakan **Bahasa Indonesia** sesuai referensi.
* Jika ada halaman yang belum memiliki file referensi di `ui-reference/`, konfirmasikan ke pengguna apakah boleh mengikuti pola desain halaman lain yang sudah ada di folder tersebut.

---

## 4. Alur Penyelesaian Issue, Verifikasi, Commit & Push

Setiap kali Agent mengerjakan satu *issue* dari backlog di `prd_siagadas.md`:

0. **Wajib Sinkronisasi Awal (`git pull`):**
   * **Sebelum membaca detail implementasi lama atau menulis satu baris kode pun untuk *issue* baru, Agent WAJIB menjalankan `git pull` terlebih dahulu** (misalnya `git pull origin main` pada branch aktif, atau `git pull` pada seluruh repositori terkait `SiagaDAS`, `Sensor-SiagaDAS`, dan `Sirine-SiagaDAS`) agar selalu bekerja di atas *commit* terbaru dari Laptop A maupun Laptop B.
   * Jika ditemukan konflik atau perubahan baru pada kontrak/skema/API setelah `git pull`, baca perubahan tersebut lebih dulu sebelum melanjutkan.
1. **Kerjakan sesuai cakupan *issue*:** Fokus hanya pada *issue* yang sedang ditugaskan. Jangan mengubah file yang tidak terkait tanpa alasan yang jelas.
2. **Verifikasi seluruh *Acceptance Criteria*:**
   * Periksa satu per satu seluruh poin *Acceptance Criteria* pada *issue* tersebut.
   * Pastikan kode berjalan tanpa error (*build* React sukses / *server* & *lint/test* FastAPI lulus).
   * Pastikan tidak ada pelanggaran kontrak API maupun desain `ui-reference/`.
3. **Commit dan Push langsung ke GitHub:**
   * Setelah seluruh *Acceptance Criteria* terpenuhi dan terverifikasi, **langsung lakukan `git add`, `git commit`, dan `git push` ke repositori GitHub**.
   * Gunakan pesan commit yang jelas dan mencantumkan ID *issue*, misalnya:
     * `feat(BE-03): implementasi endpoint ingest telemetri tunggal dan validasi token`
     * `feat(FE-03): bangun halaman pemantauan sensor sesuai ui-reference`
   * Jangan pernah melakukan `git commit --amend` atau `git push --force` tanpa izin pengguna.
   * **Laporkan hasil:** Sertakan ringkasan file yang diubah, bukti bahwa seluruh *Acceptance Criteria* sudah dicek, dan hash/pesan commit yang telah di-*push*.

---

## 5. Checklist Cepat Sebelum Commit & Push

- [ ] Sudah menjalankan `git pull` terbaru pada repositori terkait sebelum mulai mengerjakan *issue*.
- [ ] Tidak ada fitur atau keputusan berbasis asumsi tanpa konfirmasi pengguna.
- [ ] Kontrak REST API, WebSocket, dan skema DB 100% sesuai dokumen resmi.
- [ ] Tampilan UI sesuai dengan referensi di `ui-reference/` (jika tugas *frontend*).
- [ ] Seluruh *Acceptance Criteria* pada *issue* telah diuji dan terpenuhi.
- [ ] Tidak ada *secret*, token asli, atau file `.env` yang ikut ter-*commit*.
- [ ] Perubahan sudah di-*commit* dan di-*push* ke GitHub dengan pesan commit yang jelas.