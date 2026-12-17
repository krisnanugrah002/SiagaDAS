import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { DasRiskMap } from '../components/DasRiskMap';
import { DAS_OPTIONS, NAGARI_LABELS } from '../config/masterOptions';
import { useAuth } from '../context/AuthContext';
import {
  confirmAlertRequest,
  fetchAlertDetailRequest,
  fetchAlertsRequest,
  fetchDashboardSummaryRequest,
  fetchDasSirensRequest,
  fetchSensorsRequest,
  fetchUpstreamReportsRequest,
  rejectAlertRequest,
  verifyUpstreamReportRequest,
} from '../lib/api';

const LEVEL_BADGE_CLASS = {
  AWAS: 'bg-awas text-on-secondary',
  SIAGA: 'bg-siaga text-on-siaga',
  WASPADA: 'bg-waspada text-on-waspada',
  NORMAL: 'bg-secondary text-on-secondary',
};

const UPSTREAM_CATEGORY_BADGE = {
  DEBIT_NAIK: 'bg-siaga text-on-siaga',
  HUJAN_LEBAT: 'bg-waspada text-on-waspada',
  MATERIAL_LONGSOR: 'bg-terracotta text-on-terracotta',
  AIR_KERUH: 'bg-terracotta text-on-terracotta',
  AMAN: 'bg-secondary text-on-secondary',
};

const LEVEL_PRIORITY = { AWAS: 3, SIAGA: 2, WASPADA: 1, NORMAL: 0 };

function formatIndonesianDecimal(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return '0';
  }
  return Number(value).toFixed(digits).replace('.', ',');
}

function formatWibTime(isoString) {
  if (!isoString) return '—';
  const dt = new Date(isoString);
  if (Number.isNaN(dt.getTime())) return '—';
  return `${new Intl.DateTimeFormat('id-ID', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: 'Asia/Jakarta',
  }).format(dt)} WIB`;
}

function formatRelativeAge(isoString, nowMs) {
  if (!isoString) return 'baru saja';
  const ts = new Date(isoString).getTime();
  if (Number.isNaN(ts)) return '—';
  const diffMin = Math.max(0, Math.floor((nowMs - ts) / 60000));
  if (diffMin < 1) return 'baru saja';
  if (diffMin < 60) return `${diffMin} mnt lalu`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr} jam lalu`;
  return `${Math.floor(diffHr / 24)} hari lalu`;
}

function formatDasShort(dasId) {
  const numMatch = (dasId || '').match(/\d+/);
  return numMatch ? `DAS ${numMatch[0]}` : dasId || 'DAS';
}

function getTimerCardStyle(remainingSeconds) {
  if (remainingSeconds === null || remainingSeconds === undefined) {
    return { backgroundColor: '#E76F51', borderColor: '#D95B3E', color: '#262626' };
  }
  if (remainingSeconds > 45) {
    return { backgroundColor: '#F3A693', borderColor: '#E76F51', color: '#262626' };
  }
  if (remainingSeconds > 30) {
    return { backgroundColor: '#E76F51', borderColor: '#D95B3E', color: '#262626' };
  }
  if (remainingSeconds > 15) {
    return { backgroundColor: '#C94B32', borderColor: '#A83822', color: '#FFFFFF' };
  }
  return { backgroundColor: '#9B2226', borderColor: '#78171A', color: '#FFFFFF' };
}

function formatCountdown(deadlineIso, nowMs) {
  if (!deadlineIso) return { text: '00:00', remainingSeconds: 0 };
  const target = new Date(deadlineIso).getTime();
  if (Number.isNaN(target)) return { text: '00:00', remainingSeconds: 0 };
  const sec = Math.max(0, Math.floor((target - nowMs) / 1000));
  const mins = String(Math.floor(sec / 60)).padStart(2, '0');
  const secs = String(sec % 60).padStart(2, '0');
  return { text: `${mins}:${secs}`, remainingSeconds: sec };
}

function getRouteStatusBadge(status) {
  if (status === 'TERPUTUS') {
    return { label: 'JALUR TERPUTUS', cls: 'bg-siaga text-on-siaga' };
  }
  if (status === 'PERLU_PERBAIKAN') {
    return { label: 'PERLU PERBAIKAN', cls: 'bg-waspada text-on-waspada' };
  }
  return { label: 'JALUR AMAN', cls: 'bg-secondary text-on-secondary' };
}

function isRenderableImageUrl(path) {
  if (!path) return false;
  return /^https?:\/\//i.test(path) || path.startsWith('data:image/') || path.startsWith('/');
}

export function DashboardRisikoPage() {
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const isA1 = user?.role_code === 'A1';

  const defaultDasTab = user?.role_code === 'A3' && user?.das_id ? user.das_id : 'DAS1';
  const [activeDasTab, setActiveDasTab] = useState(defaultDasTab);
  const [activeQueueTab, setActiveQueueTab] = useState('validasi');
  const [selectedStationCodeByDas, setSelectedStationCodeByDas] = useState({});
  const [isAlertDropdownOpen, setIsAlertDropdownOpen] = useState(true);
  const [isPhotoDropdownOpen, setIsPhotoDropdownOpen] = useState(false);
  const [isFullscreenMap, setIsFullscreenMap] = useState(false);
  const [checkedAssemblyPointIds, setCheckedAssemblyPointIds] = useState([]);
  const [actionNotice, setActionNotice] = useState(null);
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    const id = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    if (user?.role_code === 'A3' && user?.das_id) {
      setActiveDasTab(user.das_id);
    }
  }, [user?.role_code, user?.das_id]);

  const summaryQuery = useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: () => fetchDashboardSummaryRequest(),
    refetchInterval: 5000,
  });

  const sensorsQuery = useQuery({
    queryKey: ['dashboard-sensors'],
    queryFn: () => fetchSensorsRequest(),
    refetchInterval: 5000,
  });

  const alertsQuery = useQuery({
    queryKey: ['dashboard-alerts'],
    queryFn: () => fetchAlertsRequest({ limit: 50 }),
    refetchInterval: 5000,
  });

  const upstreamQuery = useQuery({
    queryKey: ['dashboard-upstream-reports'],
    queryFn: () => fetchUpstreamReportsRequest({ limit: 30 }),
    refetchInterval: 5000,
  });

  const sirensQuery = useQuery({
    queryKey: ['dashboard-das-sirens', activeDasTab],
    queryFn: () => fetchDasSirensRequest(activeDasTab),
    refetchInterval: 5000,
  });

  const alerts = alertsQuery.data?.items || [];
  const sensors = sensorsQuery.data?.items || [];
  const upstreamReports = upstreamQuery.data?.items || [];
  const dasSirens = sirensQuery.data?.items || [];
  const summary = summaryQuery.data;

  const pendingAlerts = useMemo(
    () =>
      alerts
        .filter((a) => a.confirmation_status === 'PENDING')
        .sort((a, b) => (LEVEL_PRIORITY[b.alert_level] || 0) - (LEVEL_PRIORITY[a.alert_level] || 0)),
    [alerts]
  );

  // Banner Konfirmasi 90 detik hanya dilihat & ditangani oleh A1 jika ada alert PENDING
  const activePendingAlert = isA1 ? pendingAlerts[0] || null : null;

  const alertDetailQuery = useQuery({
    queryKey: ['dashboard-alert-detail', activePendingAlert?.alert_id],
    queryFn: () => fetchAlertDetailRequest(activePendingAlert.alert_id),
    enabled: Boolean(isA1 && activePendingAlert?.alert_id),
    refetchInterval: 5000,
  });

  const alertDetail = alertDetailQuery.data || null;

  useEffect(() => {
    if (alertDetail?.assembly_points) {
      setCheckedAssemblyPointIds(
        alertDetail.assembly_points.map((ap) => ap.assembly_point_id)
      );
    } else {
      setCheckedAssemblyPointIds([]);
    }
  }, [alertDetail?.alert_id, alertDetail?.assembly_points]);

  const sensorByCode = useMemo(() => {
    const map = new Map();
    sensors.forEach((s) => map.set(s.station_code, s));
    return map;
  }, [sensors]);

  const dasStations = useMemo(
    () => sensors.filter((s) => s.das_id === activeDasTab),
    [sensors, activeDasTab]
  );

  const selectedDasStation = useMemo(() => {
    const explicitCode = selectedStationCodeByDas[activeDasTab];
    if (explicitCode) {
      const found = dasStations.find((s) => s.station_code === explicitCode);
      if (found) return found;
    }
    const prioritized = [...dasStations].sort((a, b) => {
      const lvlDiff = (LEVEL_PRIORITY[b.latest_level] || 0) - (LEVEL_PRIORITY[a.latest_level] || 0);
      if (lvlDiff !== 0) return lvlDiff;
      if (a.health_status !== 'ONLINE' && b.health_status === 'ONLINE') return -1;
      if (a.health_status === 'ONLINE' && b.health_status !== 'ONLINE') return 1;
      return a.station_code.localeCompare(b.station_code);
    });
    return prioritized[0] || null;
  }, [dasStations, selectedStationCodeByDas, activeDasTab]);

  const queueDisplayAlerts = useMemo(() => {
    if (pendingAlerts.length > 0) return pendingAlerts.slice(0, 6);
    return alerts.filter((a) => !a.is_false_alarm).slice(0, 6);
  }, [pendingAlerts, alerts]);

  const refreshAllDashboardQueries = () => {
    queryClient.invalidateQueries({ queryKey: ['dashboard-summary'] });
    queryClient.invalidateQueries({ queryKey: ['dashboard-alerts'] });
    queryClient.invalidateQueries({ queryKey: ['dashboard-upstream-reports'] });
    queryClient.invalidateQueries({ queryKey: ['dashboard-sensors'] });
    queryClient.invalidateQueries({ queryKey: ['pending-alerts-badge'] });
  };

  const confirmMutation = useMutation({
    mutationFn: ({ alertId, assemblyPointIds }) =>
      confirmAlertRequest(alertId, { assembly_point_ids: assemblyPointIds }),
    onSuccess: (updated) => {
      setActionNotice({
        type: 'success',
        text: `Peringatan #${updated.alert_id} (${updated.alert_level}) dikonfirmasi dan disebarluaskan.`,
      });
      refreshAllDashboardQueries();
    },
    onError: (err) => {
      setActionNotice({
        type: 'error',
        text: err.message || 'Gagal mengonfirmasi peringatan.',
      });
    },
  });

  const rejectMutation = useMutation({
    mutationFn: (alertId) => rejectAlertRequest(alertId, { reason: 'Ditolak dari Dashboard Risiko' }),
    onSuccess: (updated) => {
      setActionNotice({
        type: 'success',
        text: `Peringatan #${updated.alert_id} berhasil ditolak dan dihentikan.`,
      });
      refreshAllDashboardQueries();
    },
    onError: (err) => {
      setActionNotice({
        type: 'error',
        text: err.message || 'Gagal menolak peringatan.',
      });
    },
  });

  const verifyUpstreamMutation = useMutation({
    mutationFn: (reportId) => verifyUpstreamReportRequest(reportId),
    onSuccess: () => {
      setActionNotice({
        type: 'success',
        text: 'Laporan hulu berhasil diverifikasi.',
      });
      refreshAllDashboardQueries();
    },
    onError: (err) => {
      setActionNotice({
        type: 'error',
        text: err.message || 'Gagal memverifikasi laporan hulu.',
      });
    },
  });

  const toggleAssemblyPoint = (id) => {
    setCheckedAssemblyPointIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const kpis = summary?.kpis;
  const stKpi = kpis?.station_availability;
  const srnKpi = kpis?.siren_availability;
  const spreadKpi = kpis?.spread_time;
  const faKpi = kpis?.false_alarm_ratio;
  const nagKpi = kpis?.nagari_activity;

  const countdown = activePendingAlert
    ? formatCountdown(activePendingAlert.confirmation_deadline_at, nowMs)
    : { text: '00:00', remainingSeconds: 0 };

  const primaryReport =
    alertDetail?.upstream_reports?.find((r) => r.validation_status === 'VERIFIED') ||
    alertDetail?.upstream_reports?.[0] ||
    null;

  const verifiedReportCount =
    alertDetail?.upstream_reports?.filter((r) => r.validation_status === 'VERIFIED').length ??
    (activePendingAlert?.validation_summary?.verified_upstream_count || 0);

  const renderCalloutCard = (station) => {
    if (!station) {
      return (
        <div className="bg-surface border border-border rounded p-gutter-sm">
          <div className="font-body text-body-sm text-muted">
            Belum ada titik pantau aktif pada wilayah ini.
          </div>
        </div>
      );
    }

    const displayBadge =
      station.health_status !== 'ONLINE'
        ? station.health_status
        : station.latest_level || 'NORMAL';
    const badgeCls =
      LEVEL_BADGE_CLASS[displayBadge] || 'bg-awas text-on-secondary';

    const rainText =
      station.latest_rainfall_mm != null
        ? `${formatIndonesianDecimal(station.latest_rainfall_mm, 1)} mm`
        : '—';
    const waterText =
      station.latest_water_level_cm != null
        ? `${Math.round(Number(station.latest_water_level_cm))} cm`
        : '—';
    const battText =
      station.battery_pct != null ? `${Math.round(Number(station.battery_pct))}%` : '—';

    return (
      <div className="bg-surface border border-border rounded p-gutter-sm flex flex-col gap-1 max-w-sm">
        <div className="flex items-center justify-between gap-gutter-sm">
          <span className="font-label text-label-md text-primary truncate">
            {station.station_code} · {station.station_name}
          </span>
          <span className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase shrink-0 ${badgeCls}`}>
            {displayBadge}
          </span>
        </div>
        <div className="font-mono text-mono-code text-muted tabular-nums">
          Hujan: {rainText} | TMA: {waterText} | Baterai: {battText}
        </div>
      </div>
    );
  };

  return (
    <div className="flex flex-col gap-gutter-base">
      {actionNotice && (
        <div
          role="status"
          className={`px-gutter-md py-2 rounded-sm border font-body text-body-sm flex items-center justify-between gap-gutter-sm ${
            actionNotice.type === 'error'
              ? 'bg-awas/10 border-awas text-awas-ink'
              : 'bg-surface border-border text-primary'
          }`}
        >
          <span>{actionNotice.text}</span>
          <button
            type="button"
            onClick={() => setActionNotice(null)}
            className="font-label text-label-sm text-muted hover:text-primary"
          >
            Tutup
          </button>
        </div>
      )}

      {/* ================================================================= */}
      {/* SECTION A: Urgent Confirmation Banner (KHUSUS A1 saat ada PENDING) */}
      {/* ================================================================= */}
      {isA1 && activePendingAlert && (
        <section
          aria-label="Konfirmasi Peringatan Kritis"
          className="bg-surface border border-border border-l-4 border-l-awas rounded-lg p-gutter-base flex flex-col"
        >
          <div className="flex flex-wrap lg:flex-nowrap items-center justify-between gap-gutter-base">
            <div className="flex items-start gap-gutter-md min-w-0">
              <span
                className={`shrink-0 px-gutter-sm py-1 rounded-sm font-label text-label-md uppercase ${
                  LEVEL_BADGE_CLASS[activePendingAlert.alert_level] || 'bg-awas text-on-secondary'
                }`}
              >
                {activePendingAlert.alert_level}
              </span>
              <div className="min-w-0">
                <div className="font-headline text-headline-card text-primary">
                  {formatDasShort(activePendingAlert.das_id)} ·{' '}
                  {activePendingAlert.nagari_name ||
                    NAGARI_LABELS[activePendingAlert.nagari_id] ||
                    activePendingAlert.nagari_id ||
                    'Seluruh DAS'}{' '}
                  — Menunggu Konfirmasi Pusdalops
                </div>
                <p className="font-body text-body-md text-muted mt-0.5">
                  {alertDetail?.stations?.length || 0} sensor melewati ambang kritis ·{' '}
                  {verifiedReportCount} laporan hulu terverifikasi
                </p>
              </div>
            </div>

            <div className="flex items-center gap-gutter-sm shrink-0">
              {/* Numbers-only Countdown Card */}
              <div
                className="h-9 px-gutter-md border rounded-sm inline-flex items-center justify-center transition-colors duration-state-change ease-state-change"
                style={getTimerCardStyle(countdown.remainingSeconds)}
              >
                <span className="font-mono text-mono-timer tabular-nums">{countdown.text}</span>
              </div>

              <button
                type="button"
                aria-expanded={isAlertDropdownOpen}
                aria-controls="urgent-alert-dropdown"
                onClick={() => setIsAlertDropdownOpen((prev) => !prev)}
                className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md inline-flex items-center gap-gutter-xs shrink-0 hover:opacity-90 transition-colors duration-state-change ease-state-change"
              >
                <span>Lihat detail</span>
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  {isAlertDropdownOpen ? 'expand_less' : 'expand_more'}
                </span>
              </button>
            </div>
          </div>

          {isAlertDropdownOpen && (
            <div
              id="urgent-alert-dropdown"
              className="mt-gutter-md pt-gutter-md border-t border-border-subtle flex flex-col gap-gutter-md"
            >
              {/* Verification Status Container Card */}
              <div className="bg-canvas border border-border rounded p-gutter-md flex flex-col gap-gutter-sm">
                <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
                  <div className="flex flex-col gap-gutter-xs min-w-0">
                    <div className="flex flex-wrap items-center gap-gutter-sm">
                      <span className="inline-flex items-center px-1.5 py-0.5 bg-secondary text-on-secondary rounded-sm font-label text-label-sm uppercase">
                        {primaryReport ? primaryReport.validation_status : 'VALIDASI SENSOR'}
                      </span>
                      <span className="font-label text-label-md text-primary">
                        {primaryReport
                          ? `Laporan Hulu ${
                              primaryReport.nagari_name ||
                              NAGARI_LABELS[primaryReport.nagari_id] ||
                              primaryReport.nagari_id
                            } · ${primaryReport.category}`
                          : activePendingAlert.validation_summary?.reason ||
                            'Validasi silang multi-sensor otomatis'}
                      </span>
                    </div>
                    <p className="font-body text-body-sm text-muted">
                      {primaryReport
                        ? `Dilaporkan oleh ${primaryReport.reporter_name || 'Relawan'} · ${formatWibTime(
                            primaryReport.reported_at
                          )}`
                        : `Dipicu pada ${formatWibTime(activePendingAlert.triggered_at)}`}
                    </p>
                  </div>

                  {primaryReport?.photo_path && (
                    <button
                      type="button"
                      aria-expanded={isPhotoDropdownOpen}
                      aria-controls="verification-photo-dropdown"
                      onClick={() => setIsPhotoDropdownOpen((prev) => !prev)}
                      className="h-8 px-gutter-sm bg-surface text-primary border border-primary rounded-sm font-label text-label-sm inline-flex items-center gap-1 shrink-0 hover:bg-canvas transition-colors duration-state-change ease-state-change"
                    >
                      <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                        photo_camera
                      </span>
                      <span>Lihat foto</span>
                      <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                        {isPhotoDropdownOpen ? 'expand_less' : 'expand_more'}
                      </span>
                    </button>
                  )}
                </div>

                {primaryReport?.photo_path && isPhotoDropdownOpen && (
                  <div
                    id="verification-photo-dropdown"
                    className="pt-gutter-sm border-t border-border flex flex-col gap-gutter-xs"
                  >
                    {isRenderableImageUrl(primaryReport.photo_path) ? (
                      <img
                        src={primaryReport.photo_path}
                        alt="Foto kondisi lapangan laporan hulu"
                        className="w-full max-w-md h-48 object-cover rounded border border-border"
                      />
                    ) : (
                      <div className="px-gutter-sm py-2 bg-surface border border-border rounded-sm font-mono text-mono-code text-primary">
                        Lampiran foto: {primaryReport.photo_path}
                      </div>
                    )}
                    <span className="font-body text-body-sm text-muted">
                      Bukti Lapangan Relawan · Diunggah {formatWibTime(primaryReport.reported_at)}
                    </span>
                  </div>
                )}
              </div>

              {/* Critical Sensors Table */}
              <div className="w-full border border-border rounded overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead className="bg-canvas border-b border-border">
                    <tr>
                      <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                        Sensor
                      </th>
                      <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                        Status
                      </th>
                      <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                        Label
                      </th>
                      <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                        Ketinggian
                      </th>
                      <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                        Last Update
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle bg-surface">
                    {(alertDetail?.stations || []).length === 0 ? (
                      <tr>
                        <td colSpan={5} className="px-gutter-md py-gutter-sm font-body text-body-sm text-muted">
                          Memuat detail sensor pemicu...
                        </td>
                      </tr>
                    ) : (
                      alertDetail.stations.map((st) => {
                        const liveSensor = sensorByCode.get(st.station_code);
                        const healthStatus = liveSensor?.health_status || 'ONLINE';
                        const label = liveSensor?.latest_level || activePendingAlert.alert_level;
                        const waterCm =
                          st.water_level_cm ?? liveSensor?.latest_water_level_cm;
                        const recordedAt =
                          st.recorded_at || liveSensor?.latest_recorded_at || liveSensor?.last_seen_at;

                        return (
                          <tr key={st.station_code}>
                            <td className="px-gutter-md py-gutter-sm font-mono text-mono-code text-primary">
                              {st.station_code}
                            </td>
                            <td className="px-gutter-md py-gutter-sm">
                              <span className="inline-flex items-center px-1.5 py-0.5 bg-secondary text-on-secondary rounded-sm font-label text-label-sm uppercase">
                                {healthStatus}
                              </span>
                            </td>
                            <td className="px-gutter-md py-gutter-sm">
                              <span
                                className={`inline-flex items-center px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                                  LEVEL_BADGE_CLASS[label] || 'bg-awas text-on-secondary'
                                }`}
                              >
                                {label}
                              </span>
                            </td>
                            <td className="px-gutter-md py-gutter-sm font-body text-body-md text-primary tabular-nums">
                              {waterCm != null ? `${Math.round(Number(waterCm))} cm` : '—'}
                            </td>
                            <td className="px-gutter-md py-gutter-sm font-body text-body-sm text-muted tabular-nums">
                              {formatWibTime(recordedAt)}
                            </td>
                          </tr>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>

              {/* Checklist Titik Kumpul Aktif Table */}
              <div className="flex flex-col gap-gutter-xs">
                <div className="flex items-center justify-between gap-gutter-sm">
                  <h3 className="font-label text-label-md text-primary">Checklist Titik Kumpul Aktif</h3>
                  <span className="font-body text-body-sm text-muted">
                    Tercentang otomatis untuk wilayah terdampak
                  </span>
                </div>
                <div className="w-full border border-border rounded overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead className="bg-canvas border-b border-border">
                      <tr>
                        <th scope="col" className="w-12 px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                          Aktif
                        </th>
                        <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                          Titik Kumpul
                        </th>
                        <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">
                          Kapasitas
                        </th>
                        <th scope="col" className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary text-right">
                          Status Jalur
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle bg-surface">
                      {(alertDetail?.assembly_points || []).length === 0 ? (
                        <tr>
                          <td colSpan={4} className="px-gutter-md py-gutter-sm font-body text-body-sm text-muted">
                            Tidak ada titik kumpul terdaftar pada cakupan peringatan ini.
                          </td>
                        </tr>
                      ) : (
                        alertDetail.assembly_points.map((ap) => {
                          const badge = getRouteStatusBadge(ap.route_condition_status);
                          const isChecked = checkedAssemblyPointIds.includes(ap.assembly_point_id);
                          return (
                            <tr key={ap.assembly_point_id}>
                              <td className="px-gutter-md py-gutter-sm">
                                <input
                                  type="checkbox"
                                  checked={isChecked}
                                  onChange={() => toggleAssemblyPoint(ap.assembly_point_id)}
                                  aria-label={`Pilih ${ap.name}`}
                                  className="h-4 w-4 rounded-sm border-border text-secondary focus:ring-secondary"
                                />
                              </td>
                              <td className="px-gutter-md py-gutter-sm font-body text-body-md text-primary">
                                {ap.name}
                              </td>
                              <td className="px-gutter-md py-gutter-sm font-body text-body-md text-muted tabular-nums">
                                {ap.capacity_people} jiwa
                              </td>
                              <td className="px-gutter-md py-gutter-sm text-right">
                                <span
                                  className={`inline-flex items-center px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${badge.cls}`}
                                >
                                  {badge.label}
                                </span>
                              </td>
                            </tr>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Footer Row: Action Buttons (Tolak & Konfirmasi & Sebar) */}
              <div className="flex items-center justify-end gap-gutter-sm">
                <button
                  type="button"
                  disabled={rejectMutation.isPending || confirmMutation.isPending}
                  onClick={() => rejectMutation.mutate(activePendingAlert.alert_id)}
                  className="h-9 px-gutter-md bg-surface text-primary border border-awas rounded-sm font-label text-label-md hover:bg-canvas transition-colors duration-state-change ease-state-change disabled:opacity-60"
                >
                  {rejectMutation.isPending ? 'Menolak...' : 'Tolak'}
                </button>
                <button
                  type="button"
                  disabled={confirmMutation.isPending || rejectMutation.isPending}
                  onClick={() =>
                    confirmMutation.mutate({
                      alertId: activePendingAlert.alert_id,
                      assemblyPointIds: checkedAssemblyPointIds,
                    })
                  }
                  className="h-9 px-gutter-md bg-secondary text-on-secondary rounded-sm font-label text-label-md hover:opacity-90 transition-colors duration-state-change ease-state-change disabled:opacity-60"
                >
                  {confirmMutation.isPending ? 'Mengonfirmasi...' : 'Konfirmasi & Sebar'}
                </button>
              </div>
            </div>
          )}
        </section>
      )}

      {/* ================================================================= */}
      {/* SECTION B: 5 KPI Summary Cards Row                                */}
      {/* ================================================================= */}
      <section
        aria-label="Ringkasan Indikator Kinerja Utama"
        className="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-5 gap-gutter-base items-stretch"
      >
        {/* KPI Card 1 */}
        <article className="h-full bg-surface border border-border border-t-[3px] border-t-secondary rounded-lg p-gutter-base flex flex-col justify-between gap-gutter-xs">
          <h2 className="font-label text-label-md text-muted">Ketersediaan Titik Pantau</h2>
          <div className="flex items-baseline gap-gutter-sm">
            <span className="font-display text-display-kpi text-primary tabular-nums">
              {stKpi ? `${stKpi.online}/${stKpi.total}` : '—'}
            </span>
            {stKpi && (
              <span className="font-label text-label-sm bg-secondary text-on-secondary px-1.5 py-0.5 rounded-sm tabular-nums">
                {formatIndonesianDecimal(stKpi.availability_pct, 1)}%
              </span>
            )}
          </div>
          <p className="font-body text-body-sm text-muted">
            {stKpi ? `${stKpi.offline} Offline · ${stKpi.flatline} Flatline` : 'Memuat data...'}
          </p>
        </article>

        {/* KPI Card 2 */}
        <article className="h-full bg-surface border border-border border-t-[3px] border-t-secondary rounded-lg p-gutter-base flex flex-col justify-between gap-gutter-xs">
          <h2 className="font-label text-label-md text-muted">Sirene Virtual Online</h2>
          <div className="flex items-baseline gap-gutter-sm">
            <span className="font-display text-display-kpi text-primary tabular-nums">
              {srnKpi ? `${srnKpi.online}/${srnKpi.total}` : '—'}
            </span>
            {srnKpi && (
              <span className="font-label text-label-sm bg-secondary text-on-secondary px-1.5 py-0.5 rounded-sm tabular-nums">
                {formatIndonesianDecimal(srnKpi.online_pct, 1)}%
              </span>
            )}
          </div>
          <p className="font-body text-body-sm text-muted">
            {srnKpi ? `${srnKpi.offline} sirene offline` : 'Memuat data...'}
          </p>
        </article>

        {/* KPI Card 3 */}
        <article className="h-full bg-surface border border-border border-t-[3px] border-t-terracotta rounded-lg p-gutter-base flex flex-col justify-between gap-gutter-xs">
          <h2 className="font-label text-label-md text-muted">Waktu Sebar Rata-rata</h2>
          <div className="flex items-baseline gap-gutter-sm">
            <span className="font-display text-display-kpi text-primary tabular-nums">
              {spreadKpi ? `${formatIndonesianDecimal(spreadKpi.avg_spread_minutes, 1)} mnt` : '—'}
            </span>
          </div>
          <p className="font-body text-body-sm text-muted">Target &le; 5 mnt</p>
        </article>

        {/* KPI Card 4 */}
        <article className="h-full bg-surface border border-border border-t-[3px] border-t-waspada rounded-lg p-gutter-base flex flex-col justify-between gap-gutter-xs">
          <h2 className="font-label text-label-md text-muted">Rasio Alarm Palsu</h2>
          <div className="flex items-baseline gap-gutter-sm">
            <span className="font-display text-display-kpi text-primary tabular-nums">
              {faKpi ? `${formatIndonesianDecimal(faKpi.false_alarm_pct, 1)}%` : '—'}
            </span>
          </div>
          <p className="font-body text-body-sm text-muted">Target &lt; 10%</p>
        </article>

        {/* KPI Card 5 */}
        <article className="h-full bg-surface border border-border border-t-[3px] border-t-siaga rounded-lg p-gutter-base flex flex-col justify-between gap-gutter-xs">
          <h2 className="font-label text-label-md text-muted">Keaktifan Nagari</h2>
          <div className="flex items-baseline gap-gutter-sm">
            <span className="font-display text-display-kpi text-primary tabular-nums">
              {nagKpi ? `${nagKpi.active_nagaris}/${nagKpi.total_nagaris}` : '—'}
            </span>
            {nagKpi && (
              <span className="font-label text-label-sm bg-siaga text-on-siaga px-1.5 py-0.5 rounded-sm tabular-nums">
                {formatIndonesianDecimal(nagKpi.activity_pct, 1)}%
              </span>
            )}
          </div>
          <p className="font-body text-body-sm text-muted">Target &ge; 80%</p>
        </article>
      </section>

      {/* ================================================================= */}
      {/* SECTION C: Map & Operational Queue Row (8 cols + 4 cols)          */}
      {/* ================================================================= */}
      <section
        aria-label="Peta Status DAS dan Antrean Validasi"
        className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-base items-stretch"
      >
        {/* Left Card (8 cols): Peta Status DAS */}
        <article className="lg:col-span-8 h-full bg-surface border border-border rounded-lg overflow-hidden flex flex-col justify-between">
          <div className="px-gutter-base py-gutter-md border-b border-border flex flex-wrap items-center justify-between gap-gutter-sm">
            <h2 className="font-headline text-headline-card text-primary">
              Peta Status DAS (OpenStreetMap / GeoJSON)
            </h2>
            <div className="flex items-center gap-gutter-sm">
              <div className="inline-flex border border-border rounded-sm overflow-hidden" role="group" aria-label="Pilih Wilayah DAS">
                {DAS_OPTIONS.map((das, idx) => {
                  const active = activeDasTab === das.das_id;
                  const disabled =
                    user?.role_code === 'A3' && user?.das_id && user.das_id !== das.das_id;
                  return (
                    <button
                      key={das.das_id}
                      type="button"
                      disabled={Boolean(disabled)}
                      onClick={() => setActiveDasTab(das.das_id)}
                      className={`px-gutter-sm py-1 font-label text-label-sm ${
                        idx > 0 ? 'border-l border-border' : ''
                      } ${
                        active
                          ? 'bg-primary text-on-primary'
                          : 'bg-surface text-primary hover:bg-canvas'
                      } disabled:opacity-40`}
                    >
                      {das.shortLabel}
                    </button>
                  );
                })}
              </div>
              <button
                type="button"
                onClick={() => setIsFullscreenMap(true)}
                className="px-gutter-sm py-1 bg-surface text-primary border border-primary rounded-sm font-label text-label-sm hover:bg-canvas"
              >
                Layar Penuh
              </button>
            </div>
          </div>

          <div className="relative flex-1 min-h-[340px] bg-canvas overflow-hidden">
            <DasRiskMap
              stations={dasStations}
              sirens={dasSirens}
              selectedStationCode={selectedDasStation?.station_code || null}
              onSelectStation={(code) =>
                setSelectedStationCodeByDas((prev) => ({ ...prev, [activeDasTab]: code }))
              }
              heightClass="min-h-[340px]"
              resizeKey={`${activeDasTab}-${isFullscreenMap}`}
            />

            {/* Callout Card Pinned Inside Map */}
            <div className="absolute bottom-3 left-3 z-[400] pointer-events-auto">
              {renderCalloutCard(selectedDasStation)}
            </div>
          </div>

          {/* Bottom Horizontal Flat Legend Strip */}
          <div className="px-gutter-base py-gutter-sm border-t border-border bg-surface flex flex-wrap items-center gap-gutter-base">
            <span className="inline-flex items-center gap-1.5 font-body text-body-sm text-on-surface">
              <span className="w-2.5 h-2.5 rounded-full bg-secondary inline-block" />
              Normal/Online
            </span>
            <span className="inline-flex items-center gap-1.5 font-body text-body-sm text-on-surface">
              <span className="w-2.5 h-2.5 rounded-full bg-waspada inline-block" />
              Waspada
            </span>
            <span className="inline-flex items-center gap-1.5 font-body text-body-sm text-on-surface">
              <span className="w-2.5 h-2.5 rounded-full bg-siaga inline-block" />
              Siaga
            </span>
            <span className="inline-flex items-center gap-1.5 font-body text-body-sm text-on-surface">
              <span className="w-2.5 h-2.5 rounded-full bg-awas inline-block" />
              Awas/Offline
            </span>
            <span className="inline-flex items-center gap-1.5 font-body text-body-sm text-on-surface">
              <span className="w-2.5 h-2.5 bg-primary inline-block" />
              Sirene Nagari
            </span>
            <span className="inline-flex items-center gap-1.5 font-body text-body-sm text-on-surface">
              <span className="w-4 border-t-2 border-dashed border-secondary inline-block" />
              Jalur Evakuasi
            </span>
          </div>
        </article>

        {/* Right Card (4 cols): Antrean Validasi & Laporan Hulu */}
        <article className="lg:col-span-4 h-full bg-surface border border-border rounded-lg overflow-hidden flex flex-col">
          <div className="px-gutter-base pt-gutter-md border-b border-border">
            <h2 className="font-headline text-headline-card text-primary mb-gutter-sm">
              Antrean Validasi &amp; Laporan Hulu
            </h2>
            <div className="flex items-center gap-gutter-base" role="tablist">
              <button
                type="button"
                role="tab"
                aria-selected={activeQueueTab === 'validasi'}
                onClick={() => setActiveQueueTab('validasi')}
                className={`pb-gutter-sm border-b-2 transition-colors duration-state-change ease-state-change ${
                  activeQueueTab === 'validasi'
                    ? 'border-primary font-label text-label-md text-primary'
                    : 'border-transparent font-body text-body-md text-muted hover:text-primary'
                }`}
              >
                Antrean Validasi ({pendingAlerts.length})
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeQueueTab === 'laporan'}
                onClick={() => setActiveQueueTab('laporan')}
                className={`pb-gutter-sm border-b-2 transition-colors duration-state-change ease-state-change ${
                  activeQueueTab === 'laporan'
                    ? 'border-primary font-label text-label-md text-primary'
                    : 'border-transparent font-body text-body-md text-muted hover:text-primary'
                }`}
              >
                Laporan Hulu ({upstreamReports.length})
              </button>
            </div>
          </div>

          {activeQueueTab === 'validasi' ? (
            <div className="p-gutter-base flex flex-col gap-gutter-sm flex-1 overflow-y-auto max-h-[380px]">
              {queueDisplayAlerts.length === 0 ? (
                <div className="border border-border rounded p-gutter-md font-body text-body-sm text-muted text-center">
                  Tidak ada antrean peringatan aktif.
                </div>
              ) : (
                queueDisplayAlerts.map((alert) => {
                  const badgeCls =
                    LEVEL_BADGE_CLASS[alert.alert_level] || 'bg-canvas border border-border text-primary';
                  const stationCode = alert.validation_summary?.station_code;
                  const linkedStation = stationCode ? sensorByCode.get(stationCode) : null;
                  return (
                    <div
                      key={alert.alert_id}
                      className="border border-border rounded p-gutter-md flex flex-col gap-gutter-xs"
                    >
                      <div className="flex items-center justify-between gap-gutter-sm">
                        <span className="font-label text-label-md text-primary truncate">
                          {formatDasShort(alert.das_id)} ·{' '}
                          {alert.nagari_name ||
                            NAGARI_LABELS[alert.nagari_id] ||
                            alert.nagari_id ||
                            'Seluruh DAS'}
                        </span>
                        <span className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm shrink-0 ${badgeCls}`}>
                          {alert.alert_level}
                        </span>
                      </div>
                      <div className="flex items-center justify-between gap-gutter-xs">
                        <span className="font-body text-body-sm text-muted">
                          {alert.confirmation_status === 'PENDING' ? 'Menunggu Konfirmasi' : alert.confirmation_status}
                        </span>
                        <span className="font-mono text-mono-code text-primary tabular-nums">
                          {linkedStation?.latest_water_level_cm != null
                            ? `${Math.round(Number(linkedStation.latest_water_level_cm))} cm`
                            : formatWibTime(alert.triggered_at)}
                        </span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          ) : (
            <div className="p-gutter-base flex flex-col gap-gutter-sm flex-1 overflow-y-auto max-h-[380px]">
              {upstreamReports.length === 0 ? (
                <div className="border border-border rounded p-gutter-md font-body text-body-sm text-muted text-center">
                  Belum ada laporan hulu tercatat.
                </div>
              ) : (
                upstreamReports.slice(0, 8).map((rep) => {
                  const catCls =
                    UPSTREAM_CATEGORY_BADGE[rep.category] ||
                    'bg-canvas border border-border text-primary';
                  const nagLabel =
                    rep.nagari_name || NAGARI_LABELS[rep.nagari_id] || rep.nagari_id;
                  return (
                    <div
                      key={rep.upstream_report_id}
                      className="border border-border rounded p-gutter-md flex items-center justify-between gap-gutter-sm"
                    >
                      <div className="min-w-0">
                        <span
                          className={`inline-block px-1.5 py-0.5 rounded-sm font-label text-label-sm mb-1 ${catCls}`}
                        >
                          {rep.category}
                        </span>
                        <div className="font-label text-label-md text-primary truncate">
                          {rep.reporter_name || 'Relawan'} ({nagLabel}) ·{' '}
                          {formatRelativeAge(rep.reported_at, nowMs)}
                        </div>
                        <div className="font-body text-body-sm text-muted line-clamp-2">
                          {rep.description || 'Laporan kondisi lapangan hulu.'}
                        </div>
                      </div>

                      {rep.validation_status === 'PENDING' && isA1 ? (
                        <button
                          type="button"
                          disabled={verifyUpstreamMutation.isPending}
                          onClick={() => verifyUpstreamMutation.mutate(rep.upstream_report_id)}
                          className="px-gutter-sm py-1 bg-secondary text-on-secondary rounded-sm font-label text-label-sm shrink-0 hover:opacity-90 disabled:opacity-60"
                        >
                          Verifikasi
                        </button>
                      ) : (
                        <span
                          className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm shrink-0 ${
                            rep.validation_status === 'VERIFIED'
                              ? 'bg-secondary text-on-secondary'
                              : rep.validation_status === 'REJECTED'
                              ? 'bg-awas text-on-secondary'
                              : 'bg-waspada text-on-waspada'
                          }`}
                        >
                          {rep.validation_status}
                        </span>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          )}
        </article>
      </section>

      {/* Fullscreen Map Modal */}
      {isFullscreenMap && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Peta Status DAS Layar Penuh"
          className="fixed inset-0 z-50 bg-primary/60 flex items-center justify-center p-gutter-base"
        >
          <div className="w-full h-full max-w-6xl max-h-[88vh] bg-surface border border-border rounded-lg overflow-hidden flex flex-col">
            <div className="px-gutter-base py-gutter-md bg-surface border-b border-border flex items-center justify-between gap-gutter-sm">
              <div className="flex items-center gap-gutter-md">
                <h3 className="font-headline text-headline-card text-primary">
                  Peta Status {formatDasShort(activeDasTab)} (OpenStreetMap)
                </h3>
                <div className="inline-flex border border-border rounded-sm overflow-hidden">
                  {DAS_OPTIONS.map((das, idx) => {
                    const active = activeDasTab === das.das_id;
                    const disabled =
                      user?.role_code === 'A3' && user?.das_id && user.das_id !== das.das_id;
                    return (
                      <button
                        key={das.das_id}
                        type="button"
                        disabled={Boolean(disabled)}
                        onClick={() => setActiveDasTab(das.das_id)}
                        className={`px-gutter-sm py-1 font-label text-label-sm ${
                          idx > 0 ? 'border-l border-border' : ''
                        } ${
                          active
                            ? 'bg-primary text-on-primary'
                            : 'bg-surface text-primary hover:bg-canvas'
                        } disabled:opacity-40`}
                      >
                        {das.shortLabel}
                      </button>
                    );
                  })}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setIsFullscreenMap(false)}
                className="h-8 px-gutter-sm border border-border bg-surface rounded-sm font-label text-label-sm text-primary hover:bg-canvas"
              >
                Tutup
              </button>
            </div>
            <div className="relative flex-1 min-h-0 bg-canvas">
              <DasRiskMap
                stations={dasStations}
                sirens={dasSirens}
                selectedStationCode={selectedDasStation?.station_code || null}
                onSelectStation={(code) =>
                  setSelectedStationCodeByDas((prev) => ({ ...prev, [activeDasTab]: code }))
                }
                heightClass="h-full"
                resizeKey={`fullscreen-${activeDasTab}-${isFullscreenMap}`}
              />
              <div className="absolute bottom-3 left-3 z-[400] pointer-events-auto">
                {renderCalloutCard(selectedDasStation)}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
