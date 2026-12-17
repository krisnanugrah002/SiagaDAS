import { Fragment, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { SensorMap } from '../components/SensorMap';
import { useAuth } from '../context/AuthContext';
import { fetchSensorsRequest, fetchStationMaintenanceRequest } from '../lib/api';

const HEALTH_BADGE_STYLES = {
  ONLINE: 'bg-surface border border-secondary text-secondary-ink',
  MAINTENANCE: 'bg-surface border border-siaga text-siaga-ink',
  FLATLINE: 'bg-surface border border-terracotta text-on-terracotta',
  OFFLINE: 'bg-surface border border-awas text-awas-ink',
};

const LEVEL_BADGE_STYLES = {
  NORMAL: 'bg-secondary text-on-secondary',
  WASPADA: 'bg-waspada text-on-waspada',
  SIAGA: 'bg-siaga text-on-siaga',
  AWAS: 'bg-awas text-awas-foreground',
};

const MAINTENANCE_READ_ROLES = new Set(['A1', 'A2', 'A6', 'A7']);

export function formatWaterLevel(valueCm, unit) {
  if (valueCm === null || valueCm === undefined) {
    return '—';
  }
  const num = Number(valueCm);
  if (Number.isNaN(num)) {
    return '—';
  }
  if (unit === 'm') {
    return `${(num / 100).toFixed(2).replace('.', ',')} m`;
  }
  return `${Math.round(num)} cm`;
}

function formatWibDateTime(isoString) {
  if (!isoString) {
    return '—';
  }
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return '—';
  }
  return `${new Intl.DateTimeFormat('id-ID', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: 'Asia/Jakarta',
  }).format(date)} WIB`;
}

function formatDasShortLabel(dasId, dasName) {
  const numMatch = dasId.match(/\d+/);
  const num = numMatch ? numMatch[0] : dasId;
  const cleanName = dasName.replace(/^DAS\s+/i, '');
  return `DAS ${num} · ${cleanName}`;
}

function StationLogDropdown({ station, canReadMaintenance, unit }) {
  const [dayFilter, setDayFilter] = useState('semua');

  const maintenanceQuery = useQuery({
    queryKey: ['station-maintenance', station.station_code],
    queryFn: () => fetchStationMaintenanceRequest(station.station_code),
    enabled: canReadMaintenance,
  });

  const logs = useMemo(() => {
    const items = maintenanceQuery.data?.items || [];
    if (dayFilter === 'semua') {
      return items;
    }
    const todayWib = new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Asia/Jakarta',
    }).format(new Date());
    return items.filter((item) => {
      const itemDay = new Intl.DateTimeFormat('en-CA', {
        timeZone: 'Asia/Jakarta',
      }).format(new Date(item.performed_at));
      return dayFilter === 'hari-ini' ? itemDay === todayWib : itemDay !== todayWib;
    });
  }, [maintenanceQuery.data, dayFilter]);

  const handleDownloadCsv = () => {
    const header = [
      'station_code',
      'station_name',
      'position_zone',
      'health_status',
      'battery_pct',
      'latitude',
      'longitude',
      'water_level_unit',
    ];
    const row = [
      station.station_code,
      `"${station.station_name.replace(/"/g, '""')}"`,
      station.position_zone,
      station.health_status,
      station.battery_pct ?? '',
      station.latitude,
      station.longitude,
      unit,
    ];
    const csvLines = [header.join(','), row.join(',')];

    if (logs.length > 0) {
      csvLines.push('');
      csvLines.push('performed_at,activity_type,calibration_diff_pct,technician_name,notes');
      logs.forEach((item) => {
        csvLines.push(
          [
            item.performed_at,
            item.activity_type,
            item.calibration_diff_pct ?? '',
            `"${item.technician_name.replace(/"/g, '""')}"`,
            `"${item.notes.replace(/"/g, '""')}"`,
          ].join(',')
        );
      });
    }

    const blob = new Blob([csvLines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `log-${station.station_code.toLowerCase()}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <tr className="bg-canvas">
      <td colSpan={9} className="p-gutter-md">
        <div className="bg-surface border border-border rounded p-gutter-md flex flex-col gap-gutter-sm">
          <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
            <div className="flex items-center gap-gutter-sm min-w-0">
              <span className="material-symbols-outlined text-[18px] text-primary" aria-hidden="true">
                history
              </span>
              <span className="font-label text-label-md text-primary truncate">
                Riwayat Log Sensor · {station.station_code} ({station.station_name})
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-gutter-xs shrink-0">
              <select
                value={dayFilter}
                onChange={(e) => setDayFilter(e.target.value)}
                aria-label="Filter log berdasarkan hari"
                className="h-8 pl-gutter-sm pr-7 bg-canvas border border-border rounded-sm font-label text-label-sm text-primary focus:outline-none focus:border-primary"
              >
                <option value="semua">Semua Hari</option>
                <option value="hari-ini">Hari Ini</option>
                <option value="sebelumnya">Hari Sebelumnya</option>
              </select>

              <button
                type="button"
                onClick={handleDownloadCsv}
                className="h-8 px-gutter-sm bg-primary text-on-primary rounded-sm font-label text-label-sm inline-flex items-center gap-1 hover:bg-secondary hover:text-on-secondary transition-colors duration-state-change ease-state-change"
              >
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                  download
                </span>
                <span>Download CSV</span>
              </button>
            </div>
          </div>

          <div className="px-gutter-sm py-gutter-xs bg-canvas border border-border-subtle rounded-sm font-body text-body-sm text-muted">
            Koordinat: <span className="font-mono text-mono-code text-primary">{station.latitude}, {station.longitude}</span> · Zona:{' '}
            <span className="font-label text-primary">{station.position_zone}</span> · Catatan: riwayat bacaan telemetri rinci per titik belum disediakan oleh backend saat ini.
          </div>

          {canReadMaintenance && (
            <div className="w-full border border-border rounded overflow-hidden">
              <table className="w-full text-left border-collapse">
                <thead className="bg-canvas border-b border-border">
                  <tr>
                    <th scope="col" className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary">
                      Waktu Perawatan
                    </th>
                    <th scope="col" className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary">
                      Aktivitas
                    </th>
                    <th scope="col" className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary">
                      Teknisi
                    </th>
                    <th scope="col" className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary">
                      Selisih Kalibrasi
                    </th>
                    <th scope="col" className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary">
                      Catatan
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle bg-surface">
                  {maintenanceQuery.isLoading ? (
                    <tr>
                      <td colSpan={5} className="px-gutter-sm py-2 font-body text-body-sm text-muted">
                        Memuat riwayat perawatan titik...
                      </td>
                    </tr>
                  ) : logs.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="px-gutter-sm py-2 font-body text-body-sm text-muted">
                        Belum ada catatan perawatan atau kalibrasi untuk titik ini.
                      </td>
                    </tr>
                  ) : (
                    logs.map((item) => (
                      <tr key={item.maintenance_id}>
                        <td className="px-gutter-sm py-1.5 font-body text-body-sm text-primary tabular-nums whitespace-nowrap">
                          {formatWibDateTime(item.performed_at)}
                        </td>
                        <td className="px-gutter-sm py-1.5">
                          <span className="inline-flex items-center px-1.5 py-0.5 bg-surface border border-siaga text-siaga-ink rounded-sm font-label text-label-sm uppercase">
                            {item.activity_type}
                          </span>
                        </td>
                        <td className="px-gutter-sm py-1.5 font-body text-body-sm text-primary">
                          {item.technician_name}
                        </td>
                        <td className="px-gutter-sm py-1.5 font-body text-body-sm text-primary tabular-nums">
                          {item.calibration_diff_pct !== null && item.calibration_diff_pct !== undefined
                            ? `${item.calibration_diff_pct}%`
                            : '—'}
                        </td>
                        <td className="px-gutter-sm py-1.5 font-body text-body-sm text-muted">
                          {item.notes}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </td>
    </tr>
  );
}

export function PemantauanSensorPage() {
  const { user } = useAuth();
  const [selectedDasId, setSelectedDasId] = useState('DAS1');
  const [expandedStationCode, setExpandedStationCode] = useState(null);
  const [waterUnit, setWaterUnit] = useState('cm');

  const sensorsQuery = useQuery({
    queryKey: ['sensors', 'list'],
    queryFn: fetchSensorsRequest,
    refetchInterval: 10_000,
  });

  const dasList = sensorsQuery.data?.das_list || [
    { das_id: 'DAS1', das_name: 'DAS Batang Arau' },
    { das_id: 'DAS2', das_name: 'DAS Batang Kuranji' },
    { das_id: 'DAS3', das_name: 'DAS Batang Anai' },
  ];

  const activeDas = useMemo(
    () => dasList.find((d) => d.das_id === selectedDasId) || dasList[0],
    [dasList, selectedDasId]
  );

  const filteredStations = useMemo(() => {
    const allStations = sensorsQuery.data?.stations || [];
    return allStations.filter((st) => st.das_id === activeDas?.das_id);
  }, [sensorsQuery.data, activeDas]);

  const activeDasLabel = activeDas
    ? formatDasShortLabel(activeDas.das_id, activeDas.das_name)
    : 'DAS 1 · Batang Arau';

  const lastFetchedWib = useMemo(() => {
    if (!sensorsQuery.dataUpdatedAt) {
      return '—';
    }
    return `${new Intl.DateTimeFormat('id-ID', {
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
      timeZone: 'Asia/Jakarta',
    }).format(new Date(sensorsQuery.dataUpdatedAt))} WIB`;
  }, [sensorsQuery.dataUpdatedAt]);

  const canReadMaintenance = Boolean(user && MAINTENANCE_READ_ROLES.has(user.role_code));

  const handleSelectDas = (dasId) => {
    setSelectedDasId(dasId);
    setExpandedStationCode(null);
  };

  const handleToggleExpand = (stationCode) => {
    setExpandedStationCode((prev) => (prev === stationCode ? null : stationCode));
  };

  return (
    <div className="flex flex-col gap-gutter-base">
      {/* SECTION A: Top DAS Filter Card (DAS 1, DAS 2, DAS 3) */}
      <section
        aria-label="Pemilihan Daerah Aliran Sungai"
        className="bg-surface border border-border rounded-lg p-gutter-base flex flex-wrap items-center justify-between gap-gutter-sm"
      >
        <div className="flex flex-col gap-0.5 min-w-0">
          <h2 className="font-headline text-headline-card text-primary">
            Wilayah Daerah Aliran Sungai
          </h2>
          <p className="font-body text-body-sm text-muted">
            {activeDasLabel} — {filteredStations.length} Titik Sensor
          </p>
        </div>

        <div className="flex items-center gap-gutter-sm shrink-0" role="group" aria-label="Pilih DAS">
          {dasList.map((das, idx) => {
            const isActive = das.das_id === activeDas?.das_id;
            const shortBtnLabel = `DAS ${idx + 1}`;
            return (
              <button
                key={das.das_id}
                type="button"
                onClick={() => handleSelectDas(das.das_id)}
                className={`h-9 px-gutter-md rounded-sm border font-label text-label-md transition-colors duration-state-change ease-state-change ${
                  isActive
                    ? 'bg-primary text-on-primary border-primary'
                    : 'bg-surface text-primary border-border hover:bg-canvas'
                }`}
              >
                {shortBtnLabel}
              </button>
            );
          })}
        </div>
      </section>

      {/* SECTION B: Sensor Dots Map Card (Leaflet + OpenStreetMap) */}
      <section
        aria-label="Peta Sebaran Titik Sensor"
        className="bg-surface border border-border rounded-lg overflow-hidden flex flex-col"
      >
        <div className="px-gutter-base py-gutter-md border-b border-border flex flex-wrap items-center justify-between gap-gutter-sm">
          <h2 className="font-headline text-headline-card text-primary">
            Peta Sebaran Titik Sensor
          </h2>
          <span className="px-gutter-sm py-1 bg-canvas border border-border rounded-sm font-label text-label-sm text-primary">
            {activeDasLabel}
          </span>
        </div>

        <div className="relative min-h-[320px] bg-canvas overflow-hidden">
          <SensorMap
            stations={filteredStations}
            selectedStationCode={expandedStationCode}
            onSelectStation={handleToggleExpand}
          />
        </div>

        {/* Legend Strip */}
        <div className="px-gutter-base py-gutter-sm border-t border-border bg-surface flex flex-wrap items-center gap-gutter-base">
          <span className="inline-flex items-center gap-1.5 font-body text-body-sm text-on-surface">
            <span className="w-2.5 h-2.5 rounded-full bg-secondary inline-block" />
            Normal / Online
          </span>
          <span className="inline-flex items-center gap-1.5 font-body text-body-sm text-on-surface">
            <span className="w-2.5 h-2.5 rounded-full bg-waspada inline-block" />
            Waspada / Maintenance
          </span>
          <span className="inline-flex items-center gap-1.5 font-body text-body-sm text-on-surface">
            <span className="w-2.5 h-2.5 rounded-full bg-terracotta inline-block" />
            Siaga / Flatline
          </span>
          <span className="inline-flex items-center gap-1.5 font-body text-body-sm text-on-surface">
            <span className="w-2.5 h-2.5 rounded-full bg-awas inline-block" />
            Awas / Offline
          </span>
        </div>
      </section>

      {/* SECTION C: Sensor Telemetry Table Card */}
      <section
        aria-label="Tabel Informasi Sensor"
        className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md"
      >
        {/* Table Header + Unit Toggle + Perbarui Data Button */}
        <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
          <div className="flex flex-col gap-0.5 min-w-0">
            <h2 className="font-headline text-headline-card text-primary">
              Daftar Telemetri Sensor
            </h2>
            <p className="font-body text-body-sm text-muted">
              Menampilkan {filteredStations.length} sensor pada {activeDasLabel}
            </p>
          </div>

          <div className="flex items-center gap-gutter-sm shrink-0">
            <div
              role="group"
              aria-label="Satuan tinggi muka air"
              className="inline-flex border border-border rounded-sm overflow-hidden bg-surface"
            >
              <button
                type="button"
                onClick={() => setWaterUnit('cm')}
                className={`h-9 px-gutter-sm font-label text-label-sm transition-colors duration-state-change ease-state-change ${
                  waterUnit === 'cm'
                    ? 'bg-primary text-on-primary'
                    : 'bg-surface text-primary hover:bg-canvas'
                }`}
              >
                cm
              </button>
              <button
                type="button"
                onClick={() => setWaterUnit('m')}
                className={`h-9 px-gutter-sm font-label text-label-sm border-l border-border transition-colors duration-state-change ease-state-change ${
                  waterUnit === 'm'
                    ? 'bg-primary text-on-primary'
                    : 'bg-surface text-primary hover:bg-canvas'
                }`}
              >
                m
              </button>
            </div>

            <button
              type="button"
              onClick={() => sensorsQuery.refetch()}
              disabled={sensorsQuery.isFetching}
              className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md inline-flex items-center gap-gutter-xs shrink-0 hover:bg-secondary hover:text-on-secondary disabled:opacity-60 transition-colors duration-state-change ease-state-change"
            >
              <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                refresh
              </span>
              <span>{sensorsQuery.isFetching ? 'Memperbarui...' : 'Perbarui Data'}</span>
            </button>
          </div>
        </div>

        {sensorsQuery.isError && (
          <div
            role="alert"
            className="px-gutter-md py-gutter-sm rounded-sm border border-awas bg-canvas text-awas-ink font-body text-body-sm"
          >
            Gagal memuat daftar sensor: {sensorsQuery.error?.message || 'Terjadi kesalahan.'}
          </div>
        )}

        {/* Table Container (Update In-Place) */}
        <div className="w-full border border-border rounded overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead className="bg-canvas border-b border-border">
              <tr>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                  Sensor
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                  Lokasi
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                  Status
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                  Level
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                  Tinggi Air ({waterUnit})
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                  Curah Hujan
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                  Baterai
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                  Last Update
                </th>
                <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary text-right">
                  Aksi
                </th>
              </tr>
            </thead>

            <tbody className="divide-y divide-border-subtle bg-surface">
              {sensorsQuery.isLoading ? (
                <tr>
                  <td colSpan={9} className="px-gutter-md py-gutter-lg font-body text-body-md text-muted text-center">
                    Memuat data titik pantau sensor...
                  </td>
                </tr>
              ) : filteredStations.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-gutter-md py-gutter-lg font-body text-body-md text-muted text-center">
                    Tidak ada titik sensor pada wilayah ini.
                  </td>
                </tr>
              ) : (
                filteredStations.map((station) => {
                  const isExpanded = expandedStationCode === station.station_code;
                  const healthBadgeStyle =
                    HEALTH_BADGE_STYLES[station.health_status] ||
                    'bg-canvas border border-border text-muted';
                  const levelStyle = station.evaluated_level
                    ? LEVEL_BADGE_STYLES[station.evaluated_level]
                    : 'bg-canvas border border-border text-muted';

                  return (
                    <Fragment key={station.station_code}>
                      <tr className="hover:bg-canvas transition-colors duration-state-change ease-state-change">
                        <td className="px-gutter-md py-gutter-sm font-mono text-mono-code text-primary whitespace-nowrap">
                          {station.station_code}
                        </td>
                        <td className="px-gutter-md py-gutter-sm font-body text-body-md text-on-surface">
                          <div>{station.station_name}</div>
                          <div className="font-body text-body-sm text-muted">
                            {station.nagari_id} · {station.position_zone}
                          </div>
                        </td>
                        <td className="px-gutter-md py-gutter-sm">
                          <span
                            className={`inline-flex items-center px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${healthBadgeStyle}`}
                          >
                            {station.health_status}
                          </span>
                        </td>
                        <td className="px-gutter-md py-gutter-sm">
                          <span
                            className={`inline-flex items-center px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${levelStyle}`}
                          >
                            {station.evaluated_level || '—'}
                          </span>
                        </td>
                        <td className="px-gutter-md py-gutter-sm font-body text-body-md text-primary tabular-nums">
                          {formatWaterLevel(station.latest_water_level_cm, waterUnit)}
                        </td>
                        <td className="px-gutter-md py-gutter-sm font-body text-body-md text-primary tabular-nums">
                          {station.latest_rainfall_mm !== null &&
                          station.latest_rainfall_mm !== undefined
                            ? `${Number(station.latest_rainfall_mm).toFixed(1).replace('.', ',')} mm`
                            : '—'}
                        </td>
                        <td className="px-gutter-md py-gutter-sm font-body text-body-md text-primary tabular-nums">
                          {station.battery_pct !== null && station.battery_pct !== undefined
                            ? `${station.battery_pct}%`
                            : '—'}
                        </td>
                        <td className="px-gutter-md py-gutter-sm font-body text-body-sm text-muted tabular-nums whitespace-nowrap">
                          {lastFetchedWib}
                        </td>
                        <td className="px-gutter-md py-gutter-sm text-right">
                          <div className="inline-flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => handleToggleExpand(station.station_code)}
                              aria-expanded={isExpanded}
                              aria-label={`Lihat detail log sensor ${station.station_code}`}
                              className={`h-8 w-8 rounded-sm border inline-flex items-center justify-center transition-colors duration-state-change ease-state-change ${
                                isExpanded
                                  ? 'bg-primary text-on-primary border-primary'
                                  : 'bg-surface text-primary border-border hover:bg-canvas'
                              }`}
                            >
                              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                                info
                              </span>
                            </button>
                            <button
                              type="button"
                              onClick={() => sensorsQuery.refetch()}
                              aria-label={`Segarkan sensor ${station.station_code}`}
                              className="h-8 w-8 bg-surface text-primary border border-border rounded-sm inline-flex items-center justify-center hover:bg-canvas transition-colors duration-state-change ease-state-change"
                            >
                              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                                refresh
                              </span>
                            </button>
                          </div>
                        </td>
                      </tr>

                      {isExpanded && (
                        <StationLogDropdown
                          station={station}
                          canReadMaintenance={canReadMaintenance}
                          unit={waterUnit}
                        />
                      )}
                    </Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
