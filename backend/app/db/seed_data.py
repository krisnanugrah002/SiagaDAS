"""Data master resmi SiagaDAS (3 DAS, 18 Nagari, 18 Sirene, 42 Sensor, Ambang, Templat, Pilot Cluster)."""

from decimal import Decimal

DAS_DATA = [
    {
        "das_id": "DAS1",
        "das_name": "DAS Batang Arau",
        "url_slug": "das1",
        "description": "Klaster 1 — Kota Padang (Lubuk Kilangan, Lubuk Begalung, Padang Selatan)",
    },
    {
        "das_id": "DAS2",
        "das_name": "DAS Batang Kuranji",
        "url_slug": "das2",
        "description": "Klaster 2 — Kota Padang (Pauh, Kuranji, Nanggalo, Padang Utara)",
    },
    {
        "das_id": "DAS3",
        "das_name": "DAS Batang Anai",
        "url_slug": "das3",
        "description": "Klaster 3 — Kota Padang Panjang, Kab. Tanah Datar, Kab. Padang Pariaman",
    },
]

ROLE_DATA = [
    {
        "role_id": 1,
        "role_code": "A1",
        "role_name": "Operator Pusdalops BPBD",
        "permissions_json": [
            "telemetry:read",
            "sync_batch:read",
            "maintenance:read",
            "upstream_report:read",
            "upstream_report:verify",
            "alert:read",
            "alert:confirm",
            "alert:reject",
            "alert:manual",
            "alert:cancel_false_alarm",
            "delivery:read",
            "resident:read",
            "volunteer_assignment:read",
            "evacuation:read",
            "drill:read",
            "readiness:read",
            "dashboard:read",
            "master:read",
            "threshold:read",
            "template:read",
        ],
        "description": "Memantau telemetri, memvalidasi laporan hulu, konfirmasi/tolak peringatan (90 detik), pemicu manual, dan tandai alarm palsu.",
    },
    {
        "role_id": 2,
        "role_code": "A2",
        "role_name": "Pengelola Sensor",
        "permissions_json": [
            "telemetry:read",
            "sync_batch:read",
            "maintenance:create",
            "maintenance:read",
            "maintenance:update",
            "upstream_report:read",
            "alert:read",
            "dashboard:read",
            "master:read",
            "threshold:read",
        ],
        "description": "Memantau kesehatan 42 titik pantau, meninjau riwayat sinkronisasi batch, dan mencatat kalibrasi/perawatan.",
    },
    {
        "role_id": 3,
        "role_code": "A3",
        "role_name": "Perangkat Nagari",
        "permissions_json": [
            "telemetry:read_nagari",
            "upstream_report:read_nagari",
            "alert:read_nagari",
            "delivery:read_nagari",
            "resident:crud_nagari",
            "volunteer_assignment:crud_nagari",
            "evacuation:crud_nagari",
            "drill:read_nagari",
            "readiness:create_nagari",
            "readiness:read_nagari",
            "readiness:update_nagari",
            "dashboard:read_nagari",
        ],
        "description": "Mengelola inventaris warga & kelompok rentan, aset kritis, titik kumpul, jalur evakuasi GeoJSON, dan laporan kesiapsiagaan nagari.",
    },
    {
        "role_id": 4,
        "role_code": "A4",
        "role_name": "Relawan",
        "permissions_json": [
            "telemetry:read_das",
            "upstream_report:create",
            "upstream_report:read_own",
            "alert:read_waspada_plus",
            "resident:read_assigned",
            "volunteer_assignment:read_own",
            "evacuation:read",
            "drill:read",
        ],
        "description": "Mengirim laporan kondisi hulu (mendukung luring), menerima status WASPADA+, dan melihat daftar pendampingan warga rentan.",
    },
    {
        "role_id": 5,
        "role_code": "A4_KOORD",
        "role_name": "Koordinator Relawan",
        "permissions_json": [
            "telemetry:read_das",
            "upstream_report:create",
            "upstream_report:read",
            "alert:read_waspada_plus",
            "resident:read_nagari",
            "volunteer_assignment:create",
            "volunteer_assignment:read",
            "volunteer_assignment:update",
            "evacuation:read",
            "drill:create",
            "drill:read",
            "drill:update",
            "drill:attendance",
            "readiness:read_nagari",
        ],
        "description": "Hak relawan ditambah pengelolaan jadwal latihan evakuasi dan pencatatan kehadiran peserta.",
    },
    {
        "role_id": 6,
        "role_code": "A6",
        "role_name": "Pimpinan & Mitra Instansi",
        "permissions_json": [
            "telemetry:read",
            "sync_batch:read",
            "maintenance:read",
            "upstream_report:read",
            "alert:read",
            "delivery:read",
            "resident:read_aggregate",
            "volunteer_assignment:read",
            "evacuation:read",
            "drill:read",
            "readiness:read",
            "dashboard:read",
            "threshold:read",
            "interop:cap_geojson_read",
        ],
        "description": "Akses read-only untuk pimpinan BPBD, Dinas PU, dan BMKG termasuk endpoint standar CAP dan GeoJSON.",
    },
    {
        "role_id": 7,
        "role_code": "A7",
        "role_name": "Administrator Sistem",
        "permissions_json": [
            "telemetry:read",
            "sync_batch:read",
            "maintenance:create",
            "maintenance:read",
            "maintenance:update",
            "upstream_report:read",
            "alert:read",
            "delivery:read",
            "resident:crud",
            "volunteer_assignment:crud",
            "evacuation:crud",
            "drill:read",
            "readiness:read",
            "dashboard:read",
            "master:crud",
            "threshold:create",
            "threshold:read",
            "threshold:update",
            "threshold:activate",
            "template:crud",
            "audit_log:read",
            "user:crud",
        ],
        "description": "Mengelola akun & RBAC, data master, token perangkat, ambang batas berversi, templat pesan, dan melihat audit log.",
    },
]

NAGARI_DATA = [
    # DAS1 - Batang Arau
    {"nagari_id": "NGR-01", "das_id": "DAS1", "nagari_name": "Nagari Indarung", "district_name": "Lubuk Kilangan", "slug": "indarung", "pilot_cluster": 1, "siren_id": "SRN-01"},
    {"nagari_id": "NGR-02", "das_id": "DAS1", "nagari_name": "Nagari Banda Buat", "district_name": "Lubuk Kilangan", "slug": "banda-buat", "pilot_cluster": 1, "siren_id": "SRN-02"},
    {"nagari_id": "NGR-03", "das_id": "DAS1", "nagari_name": "Nagari Lubuk Begalung Nan XX", "district_name": "Lubuk Begalung", "slug": "lubuk-begalung-nan-xx", "pilot_cluster": 1, "siren_id": "SRN-03"},
    {"nagari_id": "NGR-04", "das_id": "DAS1", "nagari_name": "Nagari Mata Air", "district_name": "Padang Selatan", "slug": "mata-air", "pilot_cluster": 1, "siren_id": "SRN-04"},
    {"nagari_id": "NGR-05", "das_id": "DAS1", "nagari_name": "Nagari Seberang Palinggam", "district_name": "Padang Selatan", "slug": "seberang-palinggam", "pilot_cluster": 1, "siren_id": "SRN-05"},
    {"nagari_id": "NGR-06", "das_id": "DAS1", "nagari_name": "Nagari Batang Arau", "district_name": "Padang Selatan", "slug": "batang-arau", "pilot_cluster": 1, "siren_id": "SRN-06"},
    # DAS2 - Batang Kuranji
    {"nagari_id": "NGR-07", "das_id": "DAS2", "nagari_name": "Nagari Lambung Bukit", "district_name": "Pauh", "slug": "lambung-bukit", "pilot_cluster": 2, "siren_id": "SRN-07"},
    {"nagari_id": "NGR-08", "das_id": "DAS2", "nagari_name": "Nagari Limau Manis", "district_name": "Pauh", "slug": "limau-manis", "pilot_cluster": 2, "siren_id": "SRN-08"},
    {"nagari_id": "NGR-09", "das_id": "DAS2", "nagari_name": "Nagari Gunung Sarik", "district_name": "Kuranji", "slug": "gunung-sarik", "pilot_cluster": 2, "siren_id": "SRN-09"},
    {"nagari_id": "NGR-10", "das_id": "DAS2", "nagari_name": "Nagari Kuranji", "district_name": "Kuranji", "slug": "kuranji", "pilot_cluster": 2, "siren_id": "SRN-10"},
    {"nagari_id": "NGR-11", "das_id": "DAS2", "nagari_name": "Nagari Surau Gadang", "district_name": "Nanggalo", "slug": "surau-gadang", "pilot_cluster": 2, "siren_id": "SRN-11"},
    {"nagari_id": "NGR-12", "das_id": "DAS2", "nagari_name": "Nagari Ulak Karang Selatan", "district_name": "Padang Utara", "slug": "ulak-karang-selatan", "pilot_cluster": 2, "siren_id": "SRN-12"},
    # DAS3 - Batang Anai
    {"nagari_id": "NGR-13", "das_id": "DAS3", "nagari_name": "Nagari Silaiang Bawah", "district_name": "Padang Panjang Barat", "slug": "silaiang-bawah", "pilot_cluster": 3, "siren_id": "SRN-13"},
    {"nagari_id": "NGR-14", "das_id": "DAS3", "nagari_name": "Nagari Singgalang", "district_name": "X Koto", "slug": "singgalang", "pilot_cluster": 3, "siren_id": "SRN-14"},
    {"nagari_id": "NGR-15", "das_id": "DAS3", "nagari_name": "Nagari Guguak", "district_name": "2x11 Kayu Tanam", "slug": "guguak", "pilot_cluster": 3, "siren_id": "SRN-15"},
    {"nagari_id": "NGR-16", "das_id": "DAS3", "nagari_name": "Nagari Kayu Tanam", "district_name": "2x11 Kayu Tanam", "slug": "kayu-tanam", "pilot_cluster": 3, "siren_id": "SRN-16"},
    {"nagari_id": "NGR-17", "das_id": "DAS3", "nagari_name": "Nagari Lubuk Alung", "district_name": "Lubuk Alung", "slug": "lubuk-alung", "pilot_cluster": 3, "siren_id": "SRN-17"},
    {"nagari_id": "NGR-18", "das_id": "DAS3", "nagari_name": "Nagari Kataping", "district_name": "Batang Anai", "slug": "kataping", "pilot_cluster": 3, "siren_id": "SRN-18"},
]

STATION_DATA = [
    # DAS1 - Batang Arau (14 Sensor)
    {"station_code": "DAS1-T01", "das_id": "DAS1", "nagari_id": "NGR-01", "station_name": "Hulu Indarung Lereng Timur", "position_zone": "HULU", "pilot_cluster": 1, "latitude": "-0.952500", "longitude": "100.474000"},
    {"station_code": "DAS1-T02", "das_id": "DAS1", "nagari_id": "NGR-01", "station_name": "Aliran Bukit Punggung Lading", "position_zone": "HULU", "pilot_cluster": 1, "latitude": "-0.954800", "longitude": "100.466500"},
    {"station_code": "DAS1-T03", "das_id": "DAS1", "nagari_id": "NGR-01", "station_name": "Jembatan Utama Indarung", "position_zone": "HULU", "pilot_cluster": 1, "latitude": "-0.956200", "longitude": "100.459000"},
    {"station_code": "DAS1-T04", "das_id": "DAS1", "nagari_id": "NGR-02", "station_name": "Percabangan Anak Sungai Banda Buat", "position_zone": "HULU", "pilot_cluster": 1, "latitude": "-0.953500", "longitude": "100.443000"},
    {"station_code": "DAS1-T05", "das_id": "DAS1", "nagari_id": "NGR-02", "station_name": "Bendung Kecil Banda Buat", "position_zone": "HULU", "pilot_cluster": 1, "latitude": "-0.955000", "longitude": "100.436000"},
    {"station_code": "DAS1-T06", "das_id": "DAS1", "nagari_id": "NGR-02", "station_name": "Simpang Hilir Banda Buat", "position_zone": "HULU", "pilot_cluster": 1, "latitude": "-0.957800", "longitude": "100.427500"},
    {"station_code": "DAS1-T07", "das_id": "DAS1", "nagari_id": "NGR-03", "station_name": "Koridor Lubuk Begalung Timur", "position_zone": "TENGAH", "pilot_cluster": 1, "latitude": "-0.959800", "longitude": "100.411000"},
    {"station_code": "DAS1-T08", "das_id": "DAS1", "nagari_id": "NGR-03", "station_name": "Jembatan Lubuk Begalung Nan XX", "position_zone": "TENGAH", "pilot_cluster": 1, "latitude": "-0.961500", "longitude": "100.401500"},
    {"station_code": "DAS1-T09", "das_id": "DAS1", "nagari_id": "NGR-04", "station_name": "Alur Anak Sungai Mata Air", "position_zone": "TENGAH", "pilot_cluster": 1, "latitude": "-0.973500", "longitude": "100.382000"},
    {"station_code": "DAS1-T10", "das_id": "DAS1", "nagari_id": "NGR-04", "station_name": "Jembatan Akses Mata Air", "position_zone": "TENGAH", "pilot_cluster": 1, "latitude": "-0.970200", "longitude": "100.375500"},
    {"station_code": "DAS1-T11", "das_id": "DAS1", "nagari_id": "NGR-05", "station_name": "Muara Sungai Lubuk Tarok (Bukit Lantiak)", "position_zone": "HILIR", "pilot_cluster": 1, "latitude": "-0.964500", "longitude": "100.370200"},
    {"station_code": "DAS1-T12", "das_id": "DAS1", "nagari_id": "NGR-05", "station_name": "Tepi Utara Seberang Palinggam", "position_zone": "HILIR", "pilot_cluster": 1, "latitude": "-0.963200", "longitude": "100.365500"},
    {"station_code": "DAS1-T13", "das_id": "DAS1", "nagari_id": "NGR-06", "station_name": "Pantauan Sedimentasi Batang Arau", "position_zone": "HILIR", "pilot_cluster": 1, "latitude": "-0.963800", "longitude": "100.360800"},
    {"station_code": "DAS1-T14", "das_id": "DAS1", "nagari_id": "NGR-06", "station_name": "Muara Padang / Kota Lama", "position_zone": "HILIR", "pilot_cluster": 1, "latitude": "-0.964600", "longitude": "100.354500"},
    # DAS2 - Batang Kuranji (14 Sensor)
    {"station_code": "DAS2-T01", "das_id": "DAS2", "nagari_id": "NGR-07", "station_name": "Hulu Batu Busuk Atas", "position_zone": "HULU", "pilot_cluster": 2, "latitude": "-0.896500", "longitude": "100.468500"},
    {"station_code": "DAS2-T02", "das_id": "DAS2", "nagari_id": "NGR-07", "station_name": "Checkdam Batu Busuk", "position_zone": "HULU", "pilot_cluster": 2, "latitude": "-0.902200", "longitude": "100.460200"},
    {"station_code": "DAS2-T03", "das_id": "DAS2", "nagari_id": "NGR-07", "station_name": "Jembatan Lambung Bukit", "position_zone": "HULU", "pilot_cluster": 2, "latitude": "-0.906000", "longitude": "100.451000"},
    {"station_code": "DAS2-T04", "das_id": "DAS2", "nagari_id": "NGR-08", "station_name": "Hulu Sungai Limau Manis", "position_zone": "HULU", "pilot_cluster": 2, "latitude": "-0.916500", "longitude": "100.464000"},
    {"station_code": "DAS2-T05", "das_id": "DAS2", "nagari_id": "NGR-08", "station_name": "Bendung Kampus Limau Manis", "position_zone": "HULU", "pilot_cluster": 2, "latitude": "-0.919500", "longitude": "100.454500"},
    {"station_code": "DAS2-T06", "das_id": "DAS2", "nagari_id": "NGR-08", "station_name": "Pertemuan Aliran Pauh", "position_zone": "HULU", "pilot_cluster": 2, "latitude": "-0.914000", "longitude": "100.442000"},
    {"station_code": "DAS2-T07", "das_id": "DAS2", "nagari_id": "NGR-09", "station_name": "Tepian Gunung Sarik Timur", "position_zone": "TENGAH", "pilot_cluster": 2, "latitude": "-0.899200", "longitude": "100.422000"},
    {"station_code": "DAS2-T08", "das_id": "DAS2", "nagari_id": "NGR-09", "station_name": "Jembatan Gunung Sarik", "position_zone": "TENGAH", "pilot_cluster": 2, "latitude": "-0.901500", "longitude": "100.412500"},
    {"station_code": "DAS2-T09", "das_id": "DAS2", "nagari_id": "NGR-10", "station_name": "Pos Pantau Kuranji Tengah", "position_zone": "TENGAH", "pilot_cluster": 2, "latitude": "-0.911000", "longitude": "100.402500"},
    {"station_code": "DAS2-T10", "das_id": "DAS2", "nagari_id": "NGR-10", "station_name": "Jembatan Utama Kuranji", "position_zone": "TENGAH", "pilot_cluster": 2, "latitude": "-0.913500", "longitude": "100.394000"},
    {"station_code": "DAS2-T11", "das_id": "DAS2", "nagari_id": "NGR-11", "station_name": "Tanggul Siteba / Surau Gadang", "position_zone": "HILIR", "pilot_cluster": 2, "latitude": "-0.896000", "longitude": "100.376000"},
    {"station_code": "DAS2-T12", "das_id": "DAS2", "nagari_id": "NGR-11", "station_name": "Percabangan Kanal Surau Gadang", "position_zone": "HILIR", "pilot_cluster": 2, "latitude": "-0.898500", "longitude": "100.368500"},
    {"station_code": "DAS2-T13", "das_id": "DAS2", "nagari_id": "NGR-12", "station_name": "Jembatan Ulak Karang Timur", "position_zone": "HILIR", "pilot_cluster": 2, "latitude": "-0.909500", "longitude": "100.357500"},
    {"station_code": "DAS2-T14", "das_id": "DAS2", "nagari_id": "NGR-12", "station_name": "Muara Ulak Karang Selatan", "position_zone": "HILIR", "pilot_cluster": 2, "latitude": "-0.912000", "longitude": "100.350200"},
    # DAS3 - Batang Anai (14 Sensor)
    {"station_code": "DAS3-T01", "das_id": "DAS3", "nagari_id": "NGR-13", "station_name": "Hulu Silaiang Bawah Atas", "position_zone": "HULU", "pilot_cluster": 3, "latitude": "-0.464500", "longitude": "100.391000"},
    {"station_code": "DAS3-T02", "das_id": "DAS3", "nagari_id": "NGR-13", "station_name": "Koridor Gerbang Padang Panjang", "position_zone": "HULU", "pilot_cluster": 3, "latitude": "-0.468500", "longitude": "100.386000"},
    {"station_code": "DAS3-T03", "das_id": "DAS3", "nagari_id": "NGR-13", "station_name": "Ngarai Masuk Lembah Anai", "position_zone": "HULU", "pilot_cluster": 3, "latitude": "-0.476500", "longitude": "100.370500"},
    {"station_code": "DAS3-T04", "das_id": "DAS3", "nagari_id": "NGR-14", "station_name": "Lereng Singgalang Utara", "position_zone": "HULU", "pilot_cluster": 3, "latitude": "-0.439500", "longitude": "100.356000"},
    {"station_code": "DAS3-T05", "das_id": "DAS3", "nagari_id": "NGR-14", "station_name": "Aliran Anak Sungai Singgalang", "position_zone": "HULU", "pilot_cluster": 3, "latitude": "-0.451000", "longitude": "100.351500"},
    {"station_code": "DAS3-T06", "das_id": "DAS3", "nagari_id": "NGR-14", "station_name": "Pertemuan Lembah Singgalang", "position_zone": "HULU", "pilot_cluster": 3, "latitude": "-0.463000", "longitude": "100.348000"},
    {"station_code": "DAS3-T07", "das_id": "DAS3", "nagari_id": "NGR-15", "station_name": "Pintu Keluar Lembah Anai (Guguak)", "position_zone": "TENGAH", "pilot_cluster": 3, "latitude": "-0.491000", "longitude": "100.338500"},
    {"station_code": "DAS3-T08", "das_id": "DAS3", "nagari_id": "NGR-15", "station_name": "Jembatan Lintas Guguak", "position_zone": "TENGAH", "pilot_cluster": 3, "latitude": "-0.503000", "longitude": "100.330500"},
    {"station_code": "DAS3-T09", "das_id": "DAS3", "nagari_id": "NGR-16", "station_name": "Pos Pantau Kayu Tanam", "position_zone": "TENGAH", "pilot_cluster": 3, "latitude": "-0.537000", "longitude": "100.317000"},
    {"station_code": "DAS3-T10", "das_id": "DAS3", "nagari_id": "NGR-16", "station_name": "Tepian Hilir Kayu Tanam", "position_zone": "TENGAH", "pilot_cluster": 3, "latitude": "-0.553500", "longitude": "100.311000"},
    {"station_code": "DAS3-T11", "das_id": "DAS3", "nagari_id": "NGR-17", "station_name": "Jembatan Utama Lubuk Alung", "position_zone": "HILIR", "pilot_cluster": 3, "latitude": "-0.674000", "longitude": "100.289000"},
    {"station_code": "DAS3-T12", "das_id": "DAS3", "nagari_id": "NGR-17", "station_name": "Tepian Barat Lubuk Alung", "position_zone": "HILIR", "pilot_cluster": 3, "latitude": "-0.692500", "longitude": "100.284500"},
    {"station_code": "DAS3-T13", "das_id": "DAS3", "nagari_id": "NGR-18", "station_name": "Pos Pantau Kasang–Kataping", "position_zone": "HILIR", "pilot_cluster": 3, "latitude": "-0.774000", "longitude": "100.278500"},
    {"station_code": "DAS3-T14", "das_id": "DAS3", "nagari_id": "NGR-18", "station_name": "Muara Kataping (Pesisir BIM)", "position_zone": "HILIR", "pilot_cluster": 3, "latitude": "-0.790500", "longitude": "100.271500"},
]

ZONE_THRESHOLDS = {
    "HULU": {
        "waspada_rain_mm": Decimal("25.00"),
        "siaga_rain_mm": Decimal("40.00"),
        "awas_rain_mm": Decimal("55.00"),
        "waspada_water_cm": Decimal("130.00"),
        "siaga_water_cm": Decimal("190.00"),
        "awas_water_cm": Decimal("250.00"),
    },
    "TENGAH": {
        "waspada_rain_mm": Decimal("25.00"),
        "siaga_rain_mm": Decimal("40.00"),
        "awas_rain_mm": Decimal("55.00"),
        "waspada_water_cm": Decimal("150.00"),
        "siaga_water_cm": Decimal("210.00"),
        "awas_water_cm": Decimal("280.00"),
    },
    "HILIR": {
        "waspada_rain_mm": Decimal("25.00"),
        "siaga_rain_mm": Decimal("40.00"),
        "awas_rain_mm": Decimal("55.00"),
        "waspada_water_cm": Decimal("170.00"),
        "siaga_water_cm": Decimal("230.00"),
        "awas_water_cm": Decimal("300.00"),
    },
}

USER_ACCOUNTS = [
    {
        "role_code": "A1",
        "username": "pusdalops",
        "full_name": "Rahmad Hidayat",
        "email": "pusdalops@bpbd.sumbarprov.go.id",
        "phone_number": "08116601001",
        "agency_name": "BPBD Prov. Sumatera Barat",
        "das_id": None,
        "nagari_id": None,
    },
    {
        "role_code": "A2",
        "username": "sensor_mgr",
        "full_name": "Budi Santoso",
        "email": "sensor@siagadas.id",
        "phone_number": "08116601002",
        "agency_name": "Tim Instrumentasi Sensor DAS",
        "das_id": None,
        "nagari_id": None,
    },
    {
        "role_code": "A3",
        "username": "nagari_indarung",
        "full_name": "Siti Aminah",
        "email": "wali.indarung@padang.go.id",
        "phone_number": "08116601003",
        "agency_name": "Kantor Wali Nagari Indarung",
        "das_id": "DAS1",
        "nagari_id": "NGR-01",
    },
    {
        "role_code": "A4",
        "username": "relawan_indarung",
        "full_name": "Dedi Kurniawan",
        "email": "relawan.indarung@siagadas.id",
        "phone_number": "08116601004",
        "agency_name": "Relawan Siaga Bencana Indarung",
        "das_id": "DAS1",
        "nagari_id": "NGR-01",
    },
    {
        "role_code": "A4_KOORD",
        "username": "koord_relawan",
        "full_name": "Rizki Pratama",
        "email": "koord.das1@siagadas.id",
        "phone_number": "08116601005",
        "agency_name": "Koordinator Relawan Klaster 1",
        "das_id": "DAS1",
        "nagari_id": "NGR-01",
    },
    {
        "role_code": "A6",
        "username": "pimpinan_mitra",
        "full_name": "Ir. Hendra Wijaya",
        "email": "pimpinan@bpbd.sumbarprov.go.id",
        "phone_number": "08116601006",
        "agency_name": "Pimpinan BPBD / Dinas PU / BMKG",
        "das_id": None,
        "nagari_id": None,
    },
    {
        "role_code": "A7",
        "username": "admin_siagadas",
        "full_name": "Administrator SiagaDAS",
        "email": "admin@siagadas.id",
        "phone_number": "08116601007",
        "agency_name": "Administrator Sistem SiagaDAS",
        "das_id": None,
        "nagari_id": None,
    },
]

MESSAGE_TEMPLATES = [
    {
        "template_code": "WA_WASPADA_INTERNAL",
        "channel": "WHATSAPP",
        "alert_level": "WASPADA",
        "wa_template_name": "siagadas_waspada_internal",
        "wa_approval_status": "APPROVED",
        "body_text": (
            "⚠️ STATUS WASPADA – {{nagari_name}} ({{das_name}})\n"
            "Terjadi peningkatan curah hujan/tinggi muka air di wilayah hulu. "
            "Relawan dan perangkat nagari harap memantau kondisi sungai dan kesiapan titik kumpul.\n"
            "🗺️ Info wilayah: {{public_info_url}}"
        ),
    },
    {
        "template_code": "WA_SIAGA_WARGA",
        "channel": "WHATSAPP",
        "alert_level": "SIAGA",
        "wa_template_name": "siagadas_siaga_warga",
        "wa_approval_status": "APPROVED",
        "body_text": (
            "⚠️ STATUS SIAGA – {{nagari_name}}\n"
            "Tinggi air {{das_name}} naik signifikan. Segera bersiap evakuasi.\n"
            "Titik kumpul: {{assembly_point_name}}\n"
            "📍 Navigasi: {{gmaps_dir_url}}\n"
            "🗺️ Status, jalur resmi & hotline: {{public_info_url}}"
        ),
    },
    {
        "template_code": "WA_AWAS_EVAKUASI",
        "channel": "WHATSAPP",
        "alert_level": "AWAS",
        "wa_template_name": "siagadas_awas_evakuasi",
        "wa_approval_status": "APPROVED",
        "body_text": (
            "🚨 STATUS AWAS – {{nagari_name}}\n"
            "Tinggi air {{das_name}} kritis! Segera evakuasi sekarang ke tempat aman.\n"
            "Titik kumpul: {{assembly_point_name}}\n"
            "📍 Navigasi: {{gmaps_dir_url}}\n"
            "🗺️ Status, jalur resmi & hotline: {{public_info_url}}"
        ),
    },
    {
        "template_code": "WA_FALSE_ALARM_CLARIFICATION",
        "channel": "WHATSAPP",
        "alert_level": "FALSE_ALARM_CLARIFICATION",
        "wa_template_name": "siagadas_klarifikasi_palsu",
        "wa_approval_status": "APPROVED",
        "body_text": (
            "ℹ️ KLARIFIKASI RESMI – {{nagari_name}}\n"
            "Peringatan sebelumnya untuk {{das_name}} dinyatakan BATAL (alarm palsu). "
            "Kondisi sungai terpantau aman. Warga dapat beraktivitas dengan tetap waspada.\n"
            "🗺️ Info resmi: {{public_info_url}}"
        ),
    },
    {
        "template_code": "WA_OPT_IN_WARGA",
        "channel": "WHATSAPP",
        "alert_level": "OPT_IN",
        "wa_template_name": "siagadas_opt_in_warga",
        "wa_approval_status": "APPROVED",
        "body_text": (
            "Halo {{resident_name}}, nomor Anda terdaftar pada layanan peringatan dini banjir bandang "
            "SiagaDAS untuk {{nagari_name}}. Balas YA untuk mengaktifkan notifikasi resmi BPBD."
        ),
    },
]

EMERGENCY_CONTACTS = [
    {"das_id": None, "nagari_id": None, "label": "Posko Pusdalops BPBD Sumbar", "phone_number": "0751-890123", "category": "BPBD", "display_order": 1},
    {"das_id": None, "nagari_id": None, "label": "Basarnas Kota Padang", "phone_number": "115", "category": "SAR", "display_order": 2},
    {"das_id": "DAS1", "nagari_id": "NGR-01", "label": "Posko Siaga Nagari Indarung", "phone_number": "0751-202101", "category": "WALI_NAGARI", "display_order": 3},
    {"das_id": "DAS1", "nagari_id": "NGR-01", "label": "Puskesmas Lubuk Kilangan", "phone_number": "0751-202202", "category": "PUSKESMAS", "display_order": 4},
    {"das_id": "DAS1", "nagari_id": "NGR-01", "label": "Polsek Lubuk Kilangan", "phone_number": "0751-202303", "category": "POLSEK", "display_order": 5},
    {"das_id": "DAS1", "nagari_id": "NGR-02", "label": "Posko Siaga Nagari Banda Buat", "phone_number": "0751-202404", "category": "WALI_NAGARI", "display_order": 6},
]

PILOT_RESIDENTS = [
    {
        "nagari_id": "NGR-01",
        "dusun_name": "Dusun Koto Indarung",
        "full_name": "Ahmad Fauzi",
        "comm_category": "WHATSAPP",
        "phone_number": "6281270001001",
        "wa_opt_in_status": "OPTED_IN",
        "is_vulnerable": False,
        "vulnerability_type": None,
        "notes": "Kepala keluarga tepi jembatan utama Indarung.",
    },
    {
        "nagari_id": "NGR-01",
        "dusun_name": "Dusun Koto Indarung",
        "full_name": "Hj. Nurhayati",
        "comm_category": "WHATSAPP",
        "phone_number": "6281270001002",
        "wa_opt_in_status": "OPTED_IN",
        "is_vulnerable": True,
        "vulnerability_type": "LANSIA",
        "notes": "Lansia (74 tahun), rumah dekat bantaran sungai.",
    },
    {
        "nagari_id": "NGR-01",
        "dusun_name": "Dusun Punggung Lading",
        "full_name": "M. Yunus",
        "comm_category": "SMS_ONLY",
        "phone_number": "6281270001003",
        "wa_opt_in_status": "NOT_APPLICABLE",
        "is_vulnerable": True,
        "vulnerability_type": "DISABILITAS",
        "notes": "Pengguna ponsel fitur, memerlukan kursi roda saat evakuasi.",
    },
    {
        "nagari_id": "NGR-01",
        "dusun_name": "Dusun Punggung Lading",
        "full_name": "Ratna Sari",
        "comm_category": "SMS_ONLY",
        "phone_number": "6281270001004",
        "wa_opt_in_status": "NOT_APPLICABLE",
        "is_vulnerable": True,
        "vulnerability_type": "BALITA_IBU_HAMIL",
        "notes": "Ibu dengan balita di zona rawan lereng timur.",
    },
    {
        "nagari_id": "NGR-01",
        "dusun_name": "Dusun Lereng Timur",
        "full_name": "Darwis Dt. Rajo",
        "comm_category": "NO_PHONE",
        "phone_number": None,
        "wa_opt_in_status": "NOT_APPLICABLE",
        "is_vulnerable": True,
        "vulnerability_type": "TANPA_PONSEL",
        "notes": "Warga tanpa ponsel; prioritas pendampingan pintu ke pintu.",
    },
    {
        "nagari_id": "NGR-01",
        "dusun_name": "Dusun Lereng Timur",
        "full_name": "Nenek Rosma",
        "comm_category": "NO_PHONE",
        "phone_number": None,
        "wa_opt_in_status": "NOT_APPLICABLE",
        "is_vulnerable": True,
        "vulnerability_type": "LANSIA",
        "notes": "Lansia tinggal sendiri tanpa perangkat seluler.",
    },
]

PILOT_CRITICAL_ASSETS = [
    {
        "nagari_id": "NGR-01",
        "asset_name": "SDN 01 Indarung",
        "asset_category": "SEKOLAH",
        "latitude": Decimal("-0.955400"),
        "longitude": Decimal("100.462800"),
        "capacity": 280,
        "notes": "Sekolah dasar di koridor tengah Indarung.",
    },
    {
        "nagari_id": "NGR-01",
        "asset_name": "Puskesmas Pembantu Indarung",
        "asset_category": "PUSKESMAS",
        "latitude": Decimal("-0.954100"),
        "longitude": Decimal("100.465200"),
        "capacity": 60,
        "notes": "Pos layanan medis darurat klaster 1.",
    },
    {
        "nagari_id": "NGR-01",
        "asset_name": "Masjid Raya Indarung",
        "asset_category": "RUMAH_IBADAH",
        "latitude": Decimal("-0.953200"),
        "longitude": Decimal("100.461500"),
        "capacity": 400,
        "notes": "Berfungsi juga sebagai titik kumpul utama dataran tinggi.",
    },
    {
        "nagari_id": "NGR-01",
        "asset_name": "Kantor Wali Nagari Indarung",
        "asset_category": "KANTOR_NAGARI",
        "latitude": Decimal("-0.955900"),
        "longitude": Decimal("100.459800"),
        "capacity": 100,
        "notes": "Lokasi sirine virtual SRN-01 dan posko koordinasi.",
    },
]

PILOT_ASSEMBLY_POINTS = [
    {
        "nagari_id": "NGR-01",
        "point_name": "Masjid Raya Indarung",
        "address_desc": "Jl. Raya Indarung Km 14, Zona Aman Dataran Tinggi",
        "latitude": Decimal("-0.953200"),
        "longitude": Decimal("100.461500"),
        "capacity": 400,
    },
    {
        "nagari_id": "NGR-01",
        "point_name": "Lapangan Bukit Indarung",
        "address_desc": "Kompleks Lapangan Tinggi Indarung Utara",
        "latitude": Decimal("-0.951200"),
        "longitude": Decimal("100.468000"),
        "capacity": 600,
    },
    {
        "nagari_id": "NGR-02",
        "point_name": "Masjid Al-Muhajirin Banda Buat",
        "address_desc": "Jl. Banda Buat No. 25, Lubuk Kilangan",
        "latitude": Decimal("-0.952200"),
        "longitude": Decimal("100.435200"),
        "capacity": 350,
    },
]

PILOT_EVACUATION_ROUTES = [
    {
        "nagari_id": "NGR-01",
        "assembly_point_name": "Masjid Raya Indarung",
        "route_name": "Jalur Evakuasi Dusun Koto ke Masjid Raya Indarung",
        "condition_status": "LAYAK",
        "length_meters": Decimal("620.00"),
        "estimated_minutes": 8,
        "geojson_geom": {
            "type": "LineString",
            "coordinates": [
                [100.4590, -0.9562],
                [100.4602, -0.9548],
                [100.4615, -0.9532],
            ],
        },
    },
    {
        "nagari_id": "NGR-01",
        "assembly_point_name": "Lapangan Bukit Indarung",
        "route_name": "Jalur Evakuasi Lereng Timur ke Lapangan Bukit",
        "condition_status": "PERLU_PERBAIKAN",
        "length_meters": Decimal("850.00"),
        "estimated_minutes": 12,
        "geojson_geom": {
            "type": "LineString",
            "coordinates": [
                [100.4740, -0.9525],
                [100.4712, -0.9519],
                [100.4680, -0.9512],
            ],
        },
    },
    {
        "nagari_id": "NGR-02",
        "assembly_point_name": "Masjid Al-Muhajirin Banda Buat",
        "route_name": "Jalur Evakuasi Jembatan Banda Buat ke Masjid Al-Muhajirin",
        "condition_status": "LAYAK",
        "length_meters": Decimal("510.00"),
        "estimated_minutes": 7,
        "geojson_geom": {
            "type": "LineString",
            "coordinates": [
                [100.4360, -0.9550],
                [100.4357, -0.9536],
                [100.4352, -0.9522],
            ],
        },
    },
]
