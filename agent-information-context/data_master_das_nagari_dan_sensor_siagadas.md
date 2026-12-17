# Data Master 3 DAS, 18 Nagari, 18 Sirene & 42 Sensor — SiagaDAS

> **Catatan Asumsi Desain:** Dalam sistem SiagaDAS, istilah `Nagari` (`t_nagari`) digunakan secara seragam untuk mewakili seluruh 18 unit administrasi setingkat desa/kelurahan di wilayah pilot. Secara administratif riil, 13 wilayah di Kota Padang dan Kota Padang Panjang berstatus kelurahan, sedangkan 5 wilayah di Kabupaten Tanah Datar dan Padang Pariaman berstatus nagari.
>
> **Catatan Akurasi Data:** Seluruh koordinat (`latitude`, `longitude`), penamaan mikro-titik pantau, dan ambang batas default di bawah merupakan **data simulasi/estimasi representatif** untuk kebutuhan *seeding* awal SiagaDAS. Sebelum demo peta Leaflet/OpenStreetMap, geser pin ke alur sungai dan bangunan asli agar posisinya presisi. Pemetaan pos resmi SIH3 (`HGT608`, `HGT609`, `HGT244`, dan `PDA Batang Kuranji`) bersifat **referensi konseptual**—posisi koordinat fisik pos SIH3 di lapangan bisa berbeda dari perkiraan tabel.

---

## 1. Data 3 Daerah Aliran Sungai (`t_das`)

| `das_code` | Nama DAS | `pilot_cluster` | Cakupan Wilayah Administratif | Jumlah Nagari | Jumlah Sensor | Referensi Pos SIH3 yang Diketahui |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| `DAS1` | Batang Arau | `KLASTER-1` | Kota Padang (Lubuk Kilangan, Lubuk Begalung, Padang Selatan) | 6 | 14 | `PCH DAS Arau` (`HGT608`), `PDA DAS Arau` (`HGT609`) |
| `DAS2` | Batang Kuranji | `KLASTER-2` | Kota Padang (Pauh, Kuranji, Nanggalo, Padang Utara) | 6 | 14 | `PDA Batang Kuranji` |
| `DAS3` | Batang Anai | `KLASTER-3` | Kota Padang Panjang, Kab. Tanah Datar, Kab. Padang Pariaman | 6 | 14 | `PCH DAS Anai`, `PDA Batang Anai` (`HGT244`) |

---

## 2. Data 18 Nagari & Sirene (`t_nagari` & `t_siren`)

Distribusi sensor per DAS memakai pola **3 + 3 + 2 + 2 + 2 + 2 = 14 sensor**, dengan kepadatan lebih tinggi di hulu untuk mempercepat deteksi dini dan validasi silang multi-sensor. Setiap nagari memiliki **1 sirene virtual** (`SRN-01`–`SRN-18`).

| `nagari_code` | `das_code` | Nama Nagari | Kecamatan (`district_name`) | Kab./Kota | `slug` (Peta Publik) | `siren_code` | Zona Dominan | Jumlah Sensor |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| `NGR-01` | `DAS1` | Nagari Indarung | Lubuk Kilangan | Kota Padang | `indarung` | `SRN-01` | `HULU` | 3 |
| `NGR-02` | `DAS1` | Nagari Banda Buat | Lubuk Kilangan | Kota Padang | `banda-buat` | `SRN-02` | `HULU` | 3 |
| `NGR-03` | `DAS1` | Nagari Lubuk Begalung Nan XX | Lubuk Begalung | Kota Padang | `lubuk-begalung-nan-xx` | `SRN-03` | `TENGAH` | 2 |
| `NGR-04` | `DAS1` | Nagari Mata Air | Padang Selatan | Kota Padang | `mata-air` | `SRN-04` | `TENGAH` | 2 |
| `NGR-05` | `DAS1` | Nagari Seberang Palinggam | Padang Selatan | Kota Padang | `seberang-palinggam` | `SRN-05` | `HILIR` | 2 |
| `NGR-06` | `DAS1` | Nagari Batang Arau | Padang Selatan | Kota Padang | `batang-arau` | `SRN-06` | `HILIR` | 2 |
| `NGR-07` | `DAS2` | Nagari Lambung Bukit | Pauh | Kota Padang | `lambung-bukit` | `SRN-07` | `HULU` | 3 |
| `NGR-08` | `DAS2` | Nagari Limau Manis | Pauh | Kota Padang | `limau-manis` | `SRN-08` | `HULU` | 3 |
| `NGR-09` | `DAS2` | Nagari Gunung Sarik | Kuranji | Kota Padang | `gunung-sarik` | `SRN-09` | `TENGAH` | 2 |
| `NGR-10` | `DAS2` | Nagari Kuranji | Kuranji | Kota Padang | `kuranji` | `SRN-10` | `TENGAH` | 2 |
| `NGR-11` | `DAS2` | Nagari Surau Gadang | Nanggalo | Kota Padang | `surau-gadang` | `SRN-11` | `HILIR` | 2 |
| `NGR-12` | `DAS2` | Nagari Ulak Karang Selatan | Padang Utara | Kota Padang | `ulak-karang-selatan` | `SRN-12` | `HILIR` | 2 |
| `NGR-13` | `DAS3` | Nagari Silaiang Bawah | Padang Panjang Barat | Kota Padang Panjang | `silaiang-bawah` | `SRN-13` | `HULU` | 3 |
| `NGR-14` | `DAS3` | Nagari Singgalang | X Koto | Kab. Tanah Datar | `singgalang` | `SRN-14` | `HULU` | 3 |
| `NGR-15` | `DAS3` | Nagari Guguak | 2x11 Kayu Tanam | Kab. Padang Pariaman | `guguak` | `SRN-15` | `TENGAH` | 2 |
| `NGR-16` | `DAS3` | Nagari Kayu Tanam | 2x11 Kayu Tanam | Kab. Padang Pariaman | `kayu-tanam` | `SRN-16` | `TENGAH` | 2 |
| `NGR-17` | `DAS3` | Nagari Lubuk Alung | Lubuk Alung | Kab. Padang Pariaman | `lubuk-alung` | `SRN-17` | `HILIR` | 2 |
| `NGR-18` | `DAS3` | Nagari Kataping | Batang Anai | Kab. Padang Pariaman | `kataping` | `SRN-18` | `HILIR` | 2 |

---

## 3. Data 42 Sensor / Titik Pantau (`t_station`)

Semua koordinat merupakan nilai perkiraan (`~` hingga 4 desimal) sepanjang koridor sungai masing-masing dari hulu ke hilir. Komposisi zona per DAS adalah **6 `HULU` + 4 `TENGAH` + 4 `HILIR` = 14 titik**.

### A. `DAS1` — Batang Arau (14 Sensor)

| `station_code` | `nagari_code` | Nama Titik Pantau (Simulasi) | `zone` | Perkiraan `latitude` | Perkiraan `longitude` | `pilot_cluster` | Catatan / Referensi |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- | :--- |
| `DAS1-T01` | `NGR-01` | Hulu Indarung Lereng Timur | `HULU` | `-0.9525` | `100.4740` | `KLASTER-1` | Ref konseptual: `PCH DAS Arau` (`HGT608`)* |
| `DAS1-T02` | `NGR-01` | Aliran Bukit Punggung Lading | `HULU` | `-0.9548` | `100.4665` | `KLASTER-1` | Simulasi titik hulu |
| `DAS1-T03` | `NGR-01` | Jembatan Utama Indarung | `HULU` | `-0.9562` | `100.4590` | `KLASTER-1` | Simulasi titik hulu |
| `DAS1-T04` | `NGR-02` | Percabangan Anak Sungai Banda Buat | `HULU` | `-0.9535` | `100.4430` | `KLASTER-1` | Simulasi titik hulu-transisi |
| `DAS1-T05` | `NGR-02` | Bendung Kecil Banda Buat | `HULU` | `-0.9550` | `100.4360` | `KLASTER-1` | Simulasi titik hulu-transisi |
| `DAS1-T06` | `NGR-02` | Simpang Hilir Banda Buat | `HULU` | `-0.9578` | `100.4275` | `KLASTER-1` | Simulasi titik hulu-transisi |
| `DAS1-T07` | `NGR-03` | Koridor Lubuk Begalung Timur | `TENGAH` | `-0.9598` | `100.4110` | `KLASTER-1` | Simulasi titik tengah |
| `DAS1-T08` | `NGR-03` | Jembatan Lubuk Begalung Nan XX | `TENGAH` | `-0.9615` | `100.4015` | `KLASTER-1` | Simulasi titik tengah |
| `DAS1-T09` | `NGR-04` | Alur Anak Sungai Mata Air | `TENGAH` | `-0.9735` | `100.3820` | `KLASTER-1` | Simulasi zona rawan lereng selatan |
| `DAS1-T10` | `NGR-04` | Jembatan Akses Mata Air | `TENGAH` | `-0.9702` | `100.3755` | `KLASTER-1` | Simulasi titik tengah |
| `DAS1-T11` | `NGR-05` | Muara Sungai Lubuk Tarok (Bukit Lantiak) | `HILIR` | `-0.9645` | `100.3702` | `KLASTER-1` | Area terdampak banjir bandang Des 2026 |
| `DAS1-T12` | `NGR-05` | Tepi Utara Seberang Palinggam | `HILIR` | `-0.9632` | `100.3655` | `KLASTER-1` | Simulasi titik hilir |
| `DAS1-T13` | `NGR-06` | Pantauan Sedimentasi Batang Arau | `HILIR` | `-0.9638` | `100.3608` | `KLASTER-1` | Ref konseptual: `PDA DAS Arau` (`HGT609`)* |
| `DAS1-T14` | `NGR-06` | Muara Padang / Kota Lama | `HILIR` | `-0.9646` | `100.3545` | `KLASTER-1` | Titik ujung hilir & pengaruh pasang |

### B. `DAS2` — Batang Kuranji (14 Sensor)

| `station_code` | `nagari_code` | Nama Titik Pantau (Simulasi) | `zone` | Perkiraan `latitude` | Perkiraan `longitude` | `pilot_cluster` | Catatan / Referensi |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- | :--- |
| `DAS2-T01` | `NGR-07` | Hulu Batu Busuk Atas | `HULU` | `-0.8965` | `100.4685` | `KLASTER-2` | Koridor hulu Lambung Bukit |
| `DAS2-T02` | `NGR-07` | Checkdam Batu Busuk | `HULU` | `-0.9022` | `100.4602` | `KLASTER-2` | Referensi lokasi checkdam historis |
| `DAS2-T03` | `NGR-07` | Jembatan Lambung Bukit | `HULU` | `-0.9060` | `100.4510` | `KLASTER-2` | Simulasi titik hulu |
| `DAS2-T04` | `NGR-08` | Hulu Sungai Limau Manis | `HULU` | `-0.9165` | `100.4640` | `KLASTER-2` | Anak sungai hulu Pauh |
| `DAS2-T05` | `NGR-08` | Bendung Kampus Limau Manis | `HULU` | `-0.9195` | `100.4545` | `KLASTER-2` | Simulasi titik hulu |
| `DAS2-T06` | `NGR-08` | Pertemuan Aliran Pauh | `HULU` | `-0.9140` | `100.4420` | `KLASTER-2` | Simulasi titik hulu-transisi |
| `DAS2-T07` | `NGR-09` | Tepian Gunung Sarik Timur | `TENGAH` | `-0.8992` | `100.4220` | `KLASTER-2` | Simulasi titik tengah |
| `DAS2-T08` | `NGR-09` | Jembatan Gunung Sarik | `TENGAH` | `-0.9015` | `100.4125` | `KLASTER-2` | Simulasi titik tengah |
| `DAS2-T09` | `NGR-10` | Pos Pantau Kuranji Tengah | `TENGAH` | `-0.9110` | `100.4025` | `KLASTER-2` | Ref konseptual: `PDA Batang Kuranji`* |
| `DAS2-T10` | `NGR-10` | Jembatan Utama Kuranji | `TENGAH` | `-0.9135` | `100.3940` | `KLASTER-2` | Simulasi titik tengah |
| `DAS2-T11` | `NGR-11` | Tanggul Siteba / Surau Gadang | `HILIR` | `-0.8960` | `100.3760` | `KLASTER-2` | Simulasi titik hilir |
| `DAS2-T12` | `NGR-11` | Percabangan Kanal Surau Gadang | `HILIR` | `-0.8985` | `100.3685` | `KLASTER-2` | Simulasi titik hilir |
| `DAS2-T13` | `NGR-12` | Jembatan Ulak Karang Timur | `HILIR` | `-0.9095` | `100.3575` | `KLASTER-2` | Simulasi titik hilir |
| `DAS2-T14` | `NGR-12` | Muara Ulak Karang Selatan | `HILIR` | `-0.9120` | `100.3502` | `KLASTER-2` | Titik ujung hilir & pengaruh pasang |

### C. `DAS3` — Batang Anai (14 Sensor)

| `station_code` | `nagari_code` | Nama Titik Pantau (Simulasi) | `zone` | Perkiraan `latitude` | Perkiraan `longitude` | `pilot_cluster` | Catatan / Referensi |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- | :--- |
| `DAS3-T01` | `NGR-13` | Hulu Silaiang Bawah Atas | `HULU` | `-0.4645` | `100.3910` | `KLASTER-3` | Ref konseptual: `PCH DAS Anai`* |
| `DAS3-T02` | `NGR-13` | Koridor Gerbang Padang Panjang | `HULU` | `-0.4685` | `100.3860` | `KLASTER-3` | Area rawan longsor & lahar/galodo |
| `DAS3-T03` | `NGR-13` | Ngarai Masuk Lembah Anai | `HULU` | `-0.4765` | `100.3705` | `KLASTER-3` | Simulasi titik hulu curam |
| `DAS3-T04` | `NGR-14` | Lereng Singgalang Utara | `HULU` | `-0.4395` | `100.3560` | `KLASTER-3` | Simulasi anak sungai lereng Marapi–Singgalang |
| `DAS3-T05` | `NGR-14` | Aliran Anak Sungai Singgalang | `HULU` | `-0.4510` | `100.3515` | `KLASTER-3` | Simulasi titik hulu |
| `DAS3-T06` | `NGR-14` | Pertemuan Lembah Singgalang | `HULU` | `-0.4630` | `100.3480` | `KLASTER-3` | Simulasi titik hulu |
| `DAS3-T07` | `NGR-15` | Pintu Keluar Lembah Anai (Guguak) | `TENGAH` | `-0.4910` | `100.3385` | `KLASTER-3` | Simulasi titik tengah-atas |
| `DAS3-T08` | `NGR-15` | Jembatan Lintas Guguak | `TENGAH` | `-0.5030` | `100.3305` | `KLASTER-3` | Jalur vital Padang–Bukittinggi |
| `DAS3-T09` | `NGR-16` | Pos Pantau Kayu Tanam | `TENGAH` | `-0.5370` | `100.3170` | `KLASTER-3` | Ref konseptual: `PDA Batang Anai` (`HGT244`)* |
| `DAS3-T10` | `NGR-16` | Tepian Hilir Kayu Tanam | `TENGAH` | `-0.5535` | `100.3110` | `KLASTER-3` | Simulasi titik tengah |
| `DAS3-T11` | `NGR-17` | Jembatan Utama Lubuk Alung | `HILIR` | `-0.6740` | `100.2890` | `KLASTER-3` | Simulasi titik hilir padat |
| `DAS3-T12` | `NGR-17` | Tepian Barat Lubuk Alung | `HILIR` | `-0.6925` | `100.2845` | `KLASTER-3` | Simulasi titik hilir |
| `DAS3-T13` | `NGR-18` | Pos Pantau Kasang–Kataping | `HILIR` | `-0.7740` | `100.2785` | `KLASTER-3` | Simulasi koridor hilir Batang Anai |
| `DAS3-T14` | `NGR-18` | Muara Kataping (Pesisir BIM) | `HILIR` | `-0.7905` | `100.2715` | `KLASTER-3` | Titik ujung hilir & pengaruh pasang |

---

## 4. Nilai Ambang Awal Default per Zona (`t_threshold_version`)

Angka awal simulasi (*placeholder* yang dapat diperbarui admin di tab **Data Master & Ambang**). Sesuai kontrak database, tinggi muka air disimpan dalam **`cm`** (`water_level_cm`), sedangkan UI menangani konversi ke **`m`**.

| `zone` | Curah Hujan `WASPADA` (mm) | Curah Hujan `SIAGA` (mm) | Curah Hujan `AWAS` (mm) | TMA `WASPADA` (cm) | TMA `SIAGA` (cm) | TMA `AWAS` (cm) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `HULU` | `25` | `40` | `55` | `130` | `190` | `250` |
| `TENGAH` | `25` | `40` | `55` | `150` | `210` | `280` |
| `HILIR` | `25` | `40` | `55` | `170` | `230` | `300` |