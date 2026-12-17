import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../context/AuthContext';
import {
  cancelFalseAlarmRequest,
  confirmAlertRequest,
  createUpstreamReportRequest,
  fetchAlertDetailRequest,
  fetchAlertsRequest,
  fetchSensorsRequest,
  fetchUpstreamReportsRequest,
  rejectAlertRequest,
  rejectUpstreamReportRequest,
  verifyUpstreamReportRequest,
} from '../lib/api';

const LEVEL_BADGE_CLASS = {
  AWAS: 'bg-awas text-awas-foreground',
  SIAGA: 'bg-siaga text-on-siaga',
  WASPADA: 'bg-waspada text-on-waspada',
};

const DECISION_BADGE_CLASS = {
  CONFIRMED: 'bg-secondary text-on-secondary',
  FAILSAFE_SENT: 'bg-terracotta text-on-terracotta',
  REJECTED: 'bg-canvas border border-border text-primary',
  CANCELLED_FALSE_ALARM: 'bg-waspada text-on-waspada',
  AUTO_SENT: 'bg-waspada text-on-waspada',
  PENDING: 'bg-siaga text-on-siaga',
};

const UPSTREAM_CATEGORY_BADGE = {
  DEBIT_NAIK: 'bg-siaga text-on-siaga',
  HUJAN_LEBAT: 'bg-waspada text-on-waspada',
  MATERIAL_LONGSOR: 'bg-terracotta text-on-terracotta',
  AIR_KERUH: 'bg-terracotta text-on-terracotta',
  AMAN: 'bg-secondary text-awas-foreground',
};

const UPSTREAM_STATUS_BADGE = {
  VERIFIED: 'bg-secondary text-awas-foreground',
  PENDING: 'bg-waspada text-on-waspada',
  REJECTED: 'bg-awas text-awas-foreground',
};

const EXCEEDED_METRIC_LABELS = {
  BOTH: { label: 'Hujan, TMA', cls: 'bg-awas text-awas-foreground' },
  WATER_LEVEL: { label: 'TMA', cls: 'bg-siaga text-on-siaga' },
  RAINFALL: { label: 'Hujan', cls: 'bg-waspada text-on-waspada' },
};

const NAGARI_LABELS = {
  'NGR-01': 'Nagari Indarung',
  'NGR-02': 'Nagari Banda Buat',
  'NGR-03': 'Nagari Lubuk Begalung Nan XX',
  'NGR-04': 'Nagari Mata Air',
  'NGR-05': 'Nagari Seberang Palinggam',
  'NGR-06': 'Nagari Batang Arau',
  'NGR-07': 'Nagari Lambung Bukit',
  'NGR-08': 'Nagari Limau Manis',
  'NGR-09': 'Nagari Gunung Sarik',
  'NGR-10': 'Nagari Kuranji',
  'NGR-11': 'Nagari Surau Gadang',
  'NGR-12': 'Nagari Ulak Karang Selatan',
  'NGR-13': 'Nagari Silaiang Bawah',
  'NGR-14': 'Nagari Singgalang',
  'NGR-15': 'Nagari Guguak',
  'NGR-16': 'Nagari Kayu Tanam',
  'NGR-17': 'Nagari Lubuk Alung',
  'NGR-18': 'Nagari Kataping',
};

function formatCountdown(deadlineIso, nowMs) {
  if (!deadlineIso) {
    return { text: '--:--', remainingSec: null };
  }
  const targetMs = new Date(deadlineIso).getTime();
  if (Number.isNaN(targetMs)) {
    return { text: '--:--', remainingSec: null };
  }
  const diffSec = Math.max(0, Math.floor((targetMs - nowMs) / 1000));
  const mins = String(Math.floor(diffSec / 60)).padStart(2, '0');
  const secs = String(diffSec % 60).padStart(2, '0');
  return { text: `${mins}:${secs}`, remainingSec: diffSec };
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
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: 'Asia/Jakarta',
  }).format(date)} WIB`;
}

function formatDasShort(dasId, dasName) {
  const numMatch = (dasId || '').match(/\d+/);
  const num = numMatch ? numMatch[0] : dasId;
  const suffix = dasName ? ` (${dasName.replace(/^DAS\s+/i, '')})` : '';
  return `DAS ${num}${suffix}`;
}

function formatAreaLabel(alert) {
  const dasPart = formatDasShort(alert.das_id, alert.das_name);
  const nagariPart = alert.nagari_name || alert.nagari_id || 'Seluruh DAS';
  return `${dasPart} · ${nagariPart}`;
}

function summarizeExceededMetrics(stations) {
  const hasRain = stations.some(
    (s) => s.exceeded_metric === 'RAINFALL' || s.exceeded_metric === 'BOTH'
  );
  const hasWater = stations.some(
    (s) => s.exceeded_metric === 'WATER_LEVEL' || s.exceeded_metric === 'BOTH'
  );
  const tags = [];
  if (hasRain) tags.push('Hujan');
  if (hasWater) tags.push('Muka Air');
  return tags;
}

function formatDeliveryChannelSummary(alert) {
  if (alert.confirmation_status === 'REJECTED') {
    return 'Tidak disebar';
  }
  if (alert.confirmation_status === 'CANCELLED_FALSE_ALARM') {
    return alert.clarification_sent_at ? 'Klarifikasi WA terkirim' : 'Dibatalkan';
  }
  if (alert.confirmation_status === 'AUTO_SENT') {
    return 'WA Internal, Web';
  }
  return 'WA, Sirene, Web, SMS';
}

function FalseAlarmModal({ alert, isPending, errorMessage, onClose, onSubmit }) {
  const [reason, setReason] = useState('');

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!reason.trim()) return;
    onSubmit(reason.trim());
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="false-alarm-modal-title"
      className="fixed inset-0 z-50 bg-primary/50 flex items-center justify-center p-gutter-base"
    >
      <div className="w-full max-w-lg bg-surface border border-border rounded-lg overflow-hidden">
        <div className="px-gutter-base py-gutter-md bg-canvas border-b border-border flex items-center justify-between gap-gutter-sm">
          <h3 id="false-alarm-modal-title" className="font-headline text-headline-card text-primary">
            Tandai Alarm Palsu — #{alert.alert_id}
          </h3>
          <button
            type="button"
            onClick={onClose}
            aria-label="Tutup modal"
            className="w-7 h-7 rounded-sm border border-border bg-surface text-primary inline-flex items-center justify-center hover:bg-canvas"
          >
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              close
            </span>
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-gutter-base flex flex-col gap-gutter-md">
          <div className="p-gutter-sm bg-canvas border border-border rounded-sm font-body text-body-sm text-primary">
            Membatalkan peringatan <strong>{alert.alert_level}</strong> untuk{' '}
            <strong>{formatAreaLabel(alert)}</strong> akan menghentikan bunyi Web Sirene Virtual dan
            memicu klarifikasi WhatsApp warga dalam tenggat 48 jam.
          </div>

          <label className="flex flex-col gap-1">
            <span className="font-label text-label-md text-primary">
              Alasan Penandaan Alarm Palsu
            </span>
            <textarea
              required
              rows={3}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Contoh: Anomali pembacaan sensor saat pemeliharaan; relawan mengonfirmasi debit sungai normal."
              className="w-full px-gutter-sm py-2 bg-surface border border-border rounded-sm font-body text-body-md text-primary focus:outline-none focus:border-primary"
            />
          </label>

          {errorMessage && (
            <div className="p-gutter-sm bg-awas text-awas-foreground rounded-sm font-body text-body-sm">
              {errorMessage}
            </div>
          )}

          <div className="flex items-center justify-end gap-gutter-sm">
            <button
              type="button"
              onClick={onClose}
              disabled={isPending}
              className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-md hover:bg-canvas"
            >
              Batal
            </button>
            <button
              type="submit"
              disabled={isPending || !reason.trim()}
              className="h-9 px-gutter-md bg-awas text-awas-foreground rounded-sm font-label text-label-md disabled:opacity-50"
            >
              {isPending ? 'Memproses...' : 'Batalkan & Kirim Klarifikasi'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function CreateUpstreamReportModal({
  nagariOptions,
  defaultNagariId,
  isPending,
  errorMessage,
  onClose,
  onSubmit,
}) {
  const [nagariId, setNagariId] = useState(defaultNagariId || nagariOptions[0]?.nagari_id || '');
  const [category, setCategory] = useState('DEBIT_NAIK');
  const [description, setDescription] = useState('');
  const [photoPath, setPhotoPath] = useState('');

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!nagariId) return;
    onSubmit({
      client_report_id: `rep-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      nagari_id: nagariId,
      category,
      description: description.trim() || null,
      photo_path: photoPath.trim() || null,
      reported_at: new Date().toISOString(),
    });
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="create-upstream-modal-title"
      className="fixed inset-0 z-50 bg-primary/50 flex items-center justify-center p-gutter-base"
    >
      <div className="w-full max-w-lg bg-surface border border-border rounded-lg overflow-hidden">
        <div className="px-gutter-base py-gutter-md bg-canvas border-b border-border flex items-center justify-between gap-gutter-sm">
          <h3
            id="create-upstream-modal-title"
            className="font-headline text-headline-card text-primary"
          >
            Kirim Laporan Kondisi Hulu
          </h3>
          <button
            type="button"
            onClick={onClose}
            aria-label="Tutup modal"
            className="w-7 h-7 rounded-sm border border-border bg-surface text-primary inline-flex items-center justify-center hover:bg-canvas"
          >
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              close
            </span>
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-gutter-base flex flex-col gap-gutter-md">
          <label className="flex flex-col gap-1">
            <span className="font-label text-label-md text-primary">Nagari Wilayah Hulu</span>
            <select
              required
              value={nagariId}
              onChange={(e) => setNagariId(e.target.value)}
              className="w-full h-9 px-gutter-sm bg-surface border border-border rounded-sm font-body text-body-md text-primary focus:outline-none focus:border-primary"
            >
              {nagariOptions.map((item) => (
                <option key={item.nagari_id} value={item.nagari_id}>
                  {item.nagari_id} · {item.nagari_name}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-label text-label-md text-primary">Kategori Kondisi</span>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full h-9 px-gutter-sm bg-surface border border-border rounded-sm font-body text-body-md text-primary focus:outline-none focus:border-primary"
            >
              <option value="DEBIT_NAIK">DEBIT_NAIK — Debit Sungai Naik</option>
              <option value="HUJAN_LEBAT">HUJAN_LEBAT — Hujan Lebat di Hulu</option>
              <option value="MATERIAL_LONGSOR">MATERIAL_LONGSOR — Longsor / Kayu / Batu</option>
              <option value="AIR_KERUH">AIR_KERUH — Air Sungai Keruh Pekat</option>
              <option value="AMAN">AMAN — Kondisi Terpantau Aman</option>
            </select>
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-label text-label-md text-primary">Keterangan Lapangan</span>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Deskripsikan kondisi arus, curah hujan, atau material di lokasi pantau."
              className="w-full px-gutter-sm py-2 bg-surface border border-border rounded-sm font-body text-body-md text-primary focus:outline-none focus:border-primary"
            />
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-label text-label-md text-primary">
              Tautan / Path Foto (Opsional)
            </span>
            <input
              type="text"
              value={photoPath}
              onChange={(e) => setPhotoPath(e.target.value)}
              placeholder="https://... atau /uploads/bukti-hulu.jpg"
              className="w-full h-9 px-gutter-sm bg-surface border border-border rounded-sm font-body text-body-md text-primary focus:outline-none focus:border-primary"
            />
          </label>

          {errorMessage && (
            <div className="p-gutter-sm bg-awas text-awas-foreground rounded-sm font-body text-body-sm">
              {errorMessage}
            </div>
          )}

          <div className="flex items-center justify-end gap-gutter-sm">
            <button
              type="button"
              onClick={onClose}
              disabled={isPending}
              className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-md hover:bg-canvas"
            >
              Batal
            </button>
            <button
              type="submit"
              disabled={isPending}
              className="h-9 px-gutter-md bg-secondary text-awas-foreground rounded-sm font-label text-label-md disabled:opacity-50"
            >
              {isPending ? 'Mengirim...' : 'Kirim Laporan'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function AntreanValidasiPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const isOperatorA1 = user?.role_code === 'A1';
  const canCreateUpstream = user?.role_code === 'A4' || user?.role_code === 'A4_KOORD';

  const [activeTab, setActiveTab] = useState('antrean');
  const [selectedAlertId, setSelectedAlertId] = useState(null);
  const [checkedAssemblyIds, setCheckedAssemblyIds] = useState([]);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [feedbackBanner, setFeedbackBanner] = useState(null);
  const [falseAlarmTarget, setFalseAlarmTarget] = useState(null);
  const [showCreateReportModal, setShowCreateReportModal] = useState(false);

  // Tick 1 detik untuk countdown 90 detik
  useEffect(() => {
    const timer = window.setInterval(() => {
      setNowMs(Date.now());
    }, 1000);
    return () => window.clearInterval(timer);
  }, []);

  const alertsQuery = useQuery({
    queryKey: ['alerts-validation-workspace'],
    queryFn: () => fetchAlertsRequest({ limit: 50 }),
    refetchInterval: 5000,
  });

  const reportsQuery = useQuery({
    queryKey: ['upstream-reports-workspace'],
    queryFn: () => fetchUpstreamReportsRequest({ limit: 50 }),
    refetchInterval: 5000,
  });

  const sensorsQuery = useQuery({
    queryKey: ['sensors-for-nagari-options'],
    queryFn: fetchSensorsRequest,
    enabled: canCreateUpstream,
  });

  const allAlerts = alertsQuery.data?.items || [];
  const pendingAlerts = useMemo(
    () => allAlerts.filter((a) => a.confirmation_status === 'PENDING'),
    [allAlerts]
  );
  const historyAlerts = useMemo(
    () => allAlerts.filter((a) => a.confirmation_status !== 'PENDING'),
    [allAlerts]
  );
  const upstreamReports = reportsQuery.data?.items || [];

  // Pilih otomatis item PENDING pertama jika belum ada pilihan valid
  useEffect(() => {
    if (pendingAlerts.length === 0) {
      setSelectedAlertId(null);
      return;
    }
    const stillPending = pendingAlerts.some((a) => a.alert_id === selectedAlertId);
    if (!stillPending) {
      setSelectedAlertId(pendingAlerts[0].alert_id);
    }
  }, [pendingAlerts, selectedAlertId]);

  const alertDetailQuery = useQuery({
    queryKey: ['alert-detail', selectedAlertId],
    queryFn: () => fetchAlertDetailRequest(selectedAlertId),
    enabled: selectedAlertId !== null,
    refetchInterval: 5000,
  });

  const selectedDetail = alertDetailQuery.data || null;

  // Checklist titik kumpul otomatis tercentang setiap alert terpilih berubah
  useEffect(() => {
    if (!selectedDetail) {
      setCheckedAssemblyIds([]);
      return;
    }
    setCheckedAssemblyIds((selectedDetail.assembly_points || []).map((ap) => ap.assembly_point_id));
  }, [selectedDetail?.alert_id, selectedDetail?.assembly_points?.length]);

  const relatedReports = useMemo(() => {
    if (!selectedDetail) return [];
    const linkedIds = new Set(selectedDetail.validation_summary?.verified_upstream_report_ids || []);
    if (linkedIds.size > 0) {
      return upstreamReports.filter((r) => linkedIds.has(r.upstream_report_id));
    }
    return upstreamReports.filter(
      (r) => r.das_id === selectedDetail.das_id && r.validation_status === 'VERIFIED'
    );
  }, [selectedDetail, upstreamReports]);

  const nagariOptions = useMemo(() => {
    const stations = sensorsQuery.data?.stations || [];
    const filtered = user?.das_id ? stations.filter((s) => s.das_id === user.das_id) : stations;
    const uniqueIds = Array.from(new Set(filtered.map((s) => s.nagari_id))).sort();
    return uniqueIds.map((id) => ({
      nagari_id: id,
      nagari_name: NAGARI_LABELS[id] || id,
    }));
  }, [sensorsQuery.data, user?.das_id]);

  const invalidateWorkspace = () => {
    queryClient.invalidateQueries({ queryKey: ['alerts-validation-workspace'] });
    queryClient.invalidateQueries({ queryKey: ['pending-alerts-badge'] });
    queryClient.invalidateQueries({ queryKey: ['upstream-reports-workspace'] });
    if (selectedAlertId !== null) {
      queryClient.invalidateQueries({ queryKey: ['alert-detail', selectedAlertId] });
    }
  };

  const confirmMutation = useMutation({
    mutationFn: ({ alertId, assemblyPointIds }) =>
      confirmAlertRequest(alertId, { checked_assembly_point_ids: assemblyPointIds }),
    onSuccess: (updated) => {
      setFeedbackBanner({
        tone: 'success',
        text: `Peringatan #${updated.alert_id} (${updated.alert_level}) dikonfirmasi dan disebarkan ke kanal aktif.`,
      });
      invalidateWorkspace();
    },
    onError: (err) => {
      setFeedbackBanner({ tone: 'error', text: err.message });
    },
  });

  const rejectMutation = useMutation({
    mutationFn: (alertId) =>
      rejectAlertRequest(alertId, { reason: 'Ditolak Operator Pusdalops melalui Antrean Validasi.' }),
    onSuccess: (updated) => {
      setFeedbackBanner({
        tone: 'success',
        text: `Peringatan #${updated.alert_id} ditolak. Sirine tidak dibunyikan.`,
      });
      invalidateWorkspace();
    },
    onError: (err) => {
      setFeedbackBanner({ tone: 'error', text: err.message });
    },
  });

  const cancelFalseAlarmMutation = useMutation({
    mutationFn: ({ alertId, reason }) => cancelFalseAlarmRequest(alertId, reason),
    onSuccess: (updated) => {
      setFalseAlarmTarget(null);
      setFeedbackBanner({
        tone: 'success',
        text: `Peringatan #${updated.alert_id} ditandai sebagai alarm palsu. Sirine dihentikan & klarifikasi dijadwalkan.`,
      });
      invalidateWorkspace();
    },
  });

  const verifyReportMutation = useMutation({
    mutationFn: (reportId) => verifyUpstreamReportRequest(reportId),
    onSuccess: (updated) => {
      setFeedbackBanner({
        tone: 'success',
        text: `Laporan hulu #${updated.upstream_report_id} (${updated.category}) terverifikasi.`,
      });
      invalidateWorkspace();
    },
    onError: (err) => {
      setFeedbackBanner({ tone: 'error', text: err.message });
    },
  });

  const rejectReportMutation = useMutation({
    mutationFn: (reportId) => rejectUpstreamReportRequest(reportId),
    onSuccess: (updated) => {
      setFeedbackBanner({
        tone: 'success',
        text: `Laporan hulu #${updated.upstream_report_id} ditolak.`,
      });
      invalidateWorkspace();
    },
    onError: (err) => {
      setFeedbackBanner({ tone: 'error', text: err.message });
    },
  });

  const createReportMutation = useMutation({
    mutationFn: (payload) => createUpstreamReportRequest(payload),
    onSuccess: (created) => {
      setShowCreateReportModal(false);
      setFeedbackBanner({
        tone: 'success',
        text: `Laporan kondisi hulu #${created.upstream_report_id} (${created.category}) berhasil dikirim.`,
      });
      invalidateWorkspace();
    },
  });

  const toggleAssemblyPoint = (apId) => {
    setCheckedAssemblyIds((prev) =>
      prev.includes(apId) ? prev.filter((id) => id !== apId) : [...prev, apId]
    );
  };

  const selectedTimer = selectedDetail
    ? formatCountdown(selectedDetail.confirmation_deadline_at, nowMs)
    : { text: '--:--', remainingSec: null };

  const cutRouteCount = selectedDetail
    ? (selectedDetail.assembly_points || []).filter((ap) => ap.all_routes_cut).length
    : 0;

  return (
    <div className="flex flex-col gap-gutter-base">
      {feedbackBanner && (
        <div
          role="status"
          className={`px-gutter-base py-gutter-sm rounded-sm border flex items-center justify-between gap-gutter-sm ${
            feedbackBanner.tone === 'error'
              ? 'bg-awas text-awas-foreground border-awas-ink'
              : 'bg-surface text-primary border-secondary'
          }`}
        >
          <span className="font-body text-body-md">{feedbackBanner.text}</span>
          <button
            type="button"
            onClick={() => setFeedbackBanner(null)}
            className="font-label text-label-sm underline shrink-0"
          >
            Tutup
          </button>
        </div>
      )}

      {/* WORKSPACE UTAMA (Split 5 Kolom Kiri · 7 Kolom Kanan) */}
      <section
        aria-label="Workspace Validasi Peringatan"
        className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-base items-stretch"
      >
        {/* KIRI (5 cols): Daftar Antrean & Laporan Hulu */}
        <article className="lg:col-span-5 h-full bg-surface border border-border rounded-lg overflow-hidden flex flex-col">
          <div className="px-gutter-base pt-gutter-md border-b border-border">
            <div className="flex items-center justify-between gap-gutter-sm mb-gutter-sm">
              <h2 className="font-headline text-headline-card text-primary">
                Daftar Antrean &amp; Laporan Hulu
              </h2>
              {canCreateUpstream && (
                <button
                  type="button"
                  onClick={() => setShowCreateReportModal(true)}
                  className="h-8 px-gutter-sm bg-secondary text-awas-foreground rounded-sm font-label text-label-sm shrink-0"
                >
                  + Kirim Laporan Hulu
                </button>
              )}
            </div>

            <div className="flex items-center gap-gutter-base" role="tablist">
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === 'antrean'}
                onClick={() => setActiveTab('antrean')}
                className={`pb-gutter-sm border-b-2 transition-colors duration-state-change ease-state-change ${
                  activeTab === 'antrean'
                    ? 'border-primary font-label text-label-md text-primary'
                    : 'border-transparent font-body text-body-md text-muted hover:text-primary'
                }`}
              >
                Antrean Peringatan ({pendingAlerts.length})
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === 'laporan'}
                onClick={() => setActiveTab('laporan')}
                className={`pb-gutter-sm border-b-2 transition-colors duration-state-change ease-state-change ${
                  activeTab === 'laporan'
                    ? 'border-primary font-label text-label-md text-primary'
                    : 'border-transparent font-body text-body-md text-muted hover:text-primary'
                }`}
              >
                Laporan Hulu ({upstreamReports.length})
              </button>
            </div>
          </div>

          {activeTab === 'antrean' ? (
            <div className="p-gutter-base flex flex-col gap-gutter-sm flex-1">
              {alertsQuery.isLoading ? (
                <div className="py-gutter-lg text-center font-body text-body-md text-muted">
                  Memuat antrean peringatan...
                </div>
              ) : pendingAlerts.length === 0 ? (
                <div className="p-gutter-base bg-canvas border border-border rounded text-center font-body text-body-md text-muted">
                  Tidak ada peringatan berstatus PENDING saat ini.
                </div>
              ) : (
                pendingAlerts.map((alert) => {
                  const isSelected = alert.alert_id === selectedAlertId;
                  const timer = formatCountdown(alert.confirmation_deadline_at, nowMs);
                  const metricTags = summarizeExceededMetrics(alert.stations || []);
                  return (
                    <button
                      key={alert.alert_id}
                      type="button"
                      onClick={() => setSelectedAlertId(alert.alert_id)}
                      className={`w-full text-left border border-border rounded p-gutter-md flex flex-col gap-gutter-sm transition-colors duration-state-change ease-state-change ${
                        isSelected
                          ? 'bg-canvas border-l-[3px] border-l-secondary'
                          : 'bg-surface hover:bg-canvas'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-gutter-sm w-full">
                        <div className="flex flex-col gap-1 min-w-0">
                          <div className="flex items-center gap-gutter-xs">
                            <span
                              className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                                LEVEL_BADGE_CLASS[alert.alert_level] || 'bg-siaga text-on-siaga'
                              }`}
                            >
                              {alert.alert_level}
                            </span>
                            <span className="font-mono text-mono-code text-muted">
                              #{alert.alert_id}
                            </span>
                          </div>
                          <div className="font-label text-label-md text-primary truncate">
                            {formatAreaLabel(alert)}
                          </div>
                        </div>

                        <div
                          className={`px-gutter-sm py-1 rounded-sm font-mono text-mono-code tabular-nums shrink-0 ${
                            alert.alert_level === 'AWAS'
                              ? 'bg-awas text-awas-foreground'
                              : 'bg-siaga text-on-siaga'
                          }`}
                        >
                          {timer.text}
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-gutter-xs w-full">
                        {metricTags.map((tag) => (
                          <span
                            key={tag}
                            className="px-1.5 py-0.5 bg-surface border border-border rounded-sm font-label text-label-sm text-primary"
                          >
                            {tag}
                          </span>
                        ))}
                        <span className="font-body text-body-sm text-muted ml-auto tabular-nums">
                          {(alert.stations || []).length} sensor terpantau
                        </span>
                      </div>
                    </button>
                  );
                })
              )}
            </div>
          ) : (
            <div className="p-gutter-base flex flex-col gap-gutter-sm flex-1 max-h-[540px] overflow-y-auto">
              {reportsQuery.isLoading ? (
                <div className="py-gutter-lg text-center font-body text-body-md text-muted">
                  Memuat laporan hulu...
                </div>
              ) : upstreamReports.length === 0 ? (
                <div className="p-gutter-base bg-canvas border border-border rounded text-center font-body text-body-md text-muted">
                  Belum ada laporan kondisi hulu tercatat.
                </div>
              ) : (
                upstreamReports.map((rep) => (
                  <div
                    key={rep.upstream_report_id}
                    className="border border-border rounded p-gutter-md flex items-start justify-between gap-gutter-sm bg-surface"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-gutter-xs mb-1">
                        <span
                          className={`inline-block px-1.5 py-0.5 rounded-sm font-label text-label-sm ${
                            UPSTREAM_CATEGORY_BADGE[rep.category] || 'bg-canvas text-primary'
                          }`}
                        >
                          {rep.category}
                        </span>
                        <span className="font-body text-body-sm text-muted">
                          {rep.nagari_name}
                        </span>
                      </div>
                      <div className="font-label text-label-md text-primary">
                        {rep.reporter_name} · {formatWibDateTime(rep.reported_at)}
                      </div>
                      {rep.description && (
                        <div className="font-body text-body-sm text-muted mt-0.5">
                          {rep.description}
                        </div>
                      )}
                    </div>

                    {rep.validation_status === 'PENDING' && isOperatorA1 ? (
                      <div className="flex flex-col gap-1 shrink-0">
                        <button
                          type="button"
                          disabled={verifyReportMutation.isPending || rejectReportMutation.isPending}
                          onClick={() => verifyReportMutation.mutate(rep.upstream_report_id)}
                          className="px-gutter-sm py-1 bg-secondary text-awas-foreground rounded-sm font-label text-label-sm disabled:opacity-50"
                        >
                          Verifikasi
                        </button>
                        <button
                          type="button"
                          disabled={verifyReportMutation.isPending || rejectReportMutation.isPending}
                          onClick={() => rejectReportMutation.mutate(rep.upstream_report_id)}
                          className="px-gutter-sm py-1 bg-surface text-primary border border-awas rounded-sm font-label text-label-sm hover:bg-canvas disabled:opacity-50"
                        >
                          Tolak
                        </button>
                      </div>
                    ) : (
                      <span
                        className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm shrink-0 ${
                          UPSTREAM_STATUS_BADGE[rep.validation_status] || 'bg-canvas text-primary'
                        }`}
                      >
                        {rep.validation_status}
                      </span>
                    )}
                  </div>
                ))
              )}
            </div>
          )}
        </article>

        {/* KANAN (7 cols): Panel Tinjau Bukti & Keputusan */}
        <article className="lg:col-span-7 h-full bg-surface border border-border rounded-lg flex flex-col justify-between">
          {!selectedDetail ? (
            <div className="p-gutter-xl flex-1 flex flex-col items-center justify-center text-center gap-gutter-sm">
              <span
                className="material-symbols-outlined text-[36px] text-secondary"
                aria-hidden="true"
              >
                verified_user
              </span>
              <h2 className="font-headline text-headline-card text-primary">
                Tidak Ada Peringatan Menunggu Konfirmasi
              </h2>
              <p className="font-body text-body-md text-muted max-w-md">
                Saat sensor mendeteksi ambang SIAGA atau AWAS yang lolos validasi silang, antrean
                konfirmasi 90 detik akan muncul otomatis di panel kiri.
              </p>
            </div>
          ) : (
            <>
              <div className="p-gutter-base flex flex-col gap-gutter-md">
                {/* 1. Ringkasan Alert & Timer 90 Detik */}
                <div className="flex flex-wrap items-center justify-between gap-gutter-sm pb-gutter-md border-b border-border">
                  <div className="flex flex-col gap-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-gutter-xs">
                      <span
                        className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                          LEVEL_BADGE_CLASS[selectedDetail.alert_level] || 'bg-siaga text-on-siaga'
                        }`}
                      >
                        {selectedDetail.alert_level}
                      </span>
                      <h2 className="font-headline text-headline-card text-primary">
                        {formatAreaLabel(selectedDetail)}
                      </h2>
                    </div>
                    <div className="font-body text-body-sm text-muted">
                      {(selectedDetail.stations || []).length} titik pantau melampaui ambang ·{' '}
                      Sumber: {selectedDetail.source_type}
                    </div>
                  </div>

                  <div className="flex flex-col items-end gap-0.5 shrink-0">
                    <div
                      className={`h-9 px-gutter-md rounded-sm inline-flex items-center justify-center ${
                        selectedDetail.alert_level === 'AWAS'
                          ? 'bg-awas text-awas-foreground'
                          : 'bg-siaga text-on-siaga'
                      }`}
                    >
                      <span className="font-mono text-mono-timer tabular-nums">
                        {selectedTimer.text}
                      </span>
                    </div>
                    {selectedTimer.remainingSec === 0 && (
                      <span className="font-label text-label-sm text-awas-ink">
                        Batas 90 detik terlewati — Auto Fail-Safe aktif
                      </span>
                    )}
                  </div>
                </div>

                {/* 2. Tabel Validasi Silang Sensor (t_alert_station) */}
                <div className="flex flex-col gap-gutter-xs">
                  <h3 className="font-label text-label-md text-primary">
                    Bukti Validasi Silang Sensor (t_alert_station)
                  </h3>
                  <div className="w-full border border-border rounded overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                      <thead className="bg-canvas border-b border-border">
                        <tr>
                          <th
                            scope="col"
                            className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary"
                          >
                            Stasiun
                          </th>
                          <th
                            scope="col"
                            className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary"
                          >
                            Hujan
                          </th>
                          <th
                            scope="col"
                            className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary"
                          >
                            TMA (cm / m)
                          </th>
                          <th
                            scope="col"
                            className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary"
                          >
                            Ambang Aktif
                          </th>
                          <th
                            scope="col"
                            className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary"
                          >
                            Metrik Terlampaui
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border-subtle bg-surface">
                        {(selectedDetail.stations || []).length === 0 ? (
                          <tr>
                            <td
                              colSpan={5}
                              className="px-gutter-sm py-gutter-md text-center font-body text-body-sm text-muted"
                            >
                              Tidak ada catatan sensor terkait (pemicu non-multi-sensor).
                            </td>
                          </tr>
                        ) : (
                          selectedDetail.stations.map((st) => {
                            const metricMeta = EXCEEDED_METRIC_LABELS[st.exceeded_metric] || {
                              label: st.exceeded_metric,
                              cls: 'bg-canvas text-primary',
                            };
                            const tmaMeters = (st.water_level_cm / 100)
                              .toFixed(2)
                              .replace('.', ',');
                            return (
                              <tr key={st.alert_station_id}>
                                <td className="px-gutter-sm py-1.5 font-mono text-mono-code text-primary">
                                  {st.station_code}
                                </td>
                                <td className="px-gutter-sm py-1.5 font-body text-body-sm text-primary tabular-nums">
                                  {st.rainfall_mm.toFixed(1).replace('.', ',')} mm
                                </td>
                                <td className="px-gutter-sm py-1.5 font-body text-body-sm text-primary tabular-nums">
                                  {Math.round(st.water_level_cm)} cm ({tmaMeters} m)
                                </td>
                                <td className="px-gutter-sm py-1.5 font-body text-body-sm text-muted tabular-nums">
                                  v{st.threshold_version_no}
                                </td>
                                <td className="px-gutter-sm py-1.5">
                                  <span
                                    className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm ${metricMeta.cls}`}
                                  >
                                    {metricMeta.label}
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

                {/* 3. Laporan Hulu Terkait (t_upstream_report) */}
                <div className="bg-canvas border border-border rounded p-gutter-md flex flex-col gap-gutter-sm">
                  <div className="flex items-center justify-between gap-gutter-sm">
                    <span className="font-label text-label-md text-primary">
                      Laporan Hulu Terkait (t_upstream_report)
                    </span>
                    <span className="font-body text-body-sm text-muted">
                      {relatedReports.length} laporan terverifikasi
                    </span>
                  </div>

                  {relatedReports.length === 0 ? (
                    <p className="font-body text-body-sm text-muted">
                      Belum ada laporan hulu terverifikasi pada jendela validasi untuk alert ini.
                    </p>
                  ) : (
                    relatedReports.map((rep) => (
                      <div
                        key={rep.upstream_report_id}
                        className="bg-surface border border-border rounded p-gutter-sm flex flex-col sm:flex-row items-start gap-gutter-sm"
                      >
                        {rep.photo_path && (
                          <div className="px-gutter-sm py-1 bg-canvas border border-border rounded-sm font-mono text-mono-code text-primary shrink-0">
                            Lampiran: {rep.photo_path}
                          </div>
                        )}
                        <div className="flex flex-col gap-0.5 min-w-0">
                          <div className="flex flex-wrap items-center gap-gutter-xs">
                            <span className="px-1.5 py-0.5 bg-secondary text-awas-foreground rounded-sm font-label text-label-sm uppercase">
                              {rep.validation_status}
                            </span>
                            <span className="px-1.5 py-0.5 bg-siaga text-on-siaga rounded-sm font-label text-label-sm uppercase">
                              {rep.category}
                            </span>
                            <span className="font-label text-label-sm text-primary">
                              {rep.reporter_name} · {formatWibDateTime(rep.reported_at)}
                            </span>
                          </div>
                          <p className="font-body text-body-sm text-muted">
                            {rep.description || 'Tanpa keterangan tambahan.'}
                          </p>
                        </div>
                      </div>
                    ))
                  )}
                </div>

                {/* 4. Checklist Titik Kumpul Aktif (t_assembly_point) */}
                <div className="flex flex-col gap-gutter-xs">
                  <div className="flex flex-wrap items-center justify-between gap-gutter-xs">
                    <h3 className="font-label text-label-md text-primary">
                      Checklist Titik Kumpul Aktif
                    </h3>
                    {cutRouteCount > 0 && (
                      <span className="px-1.5 py-0.5 bg-awas text-awas-foreground rounded-sm font-label text-label-sm">
                        Peringatan: {cutRouteCount} titik kumpul seluruh rutenya TERPUTUS
                      </span>
                    )}
                  </div>

                  <div className="border border-border rounded divide-y divide-border-subtle bg-surface">
                    {(selectedDetail.assembly_points || []).length === 0 ? (
                      <div className="px-gutter-sm py-gutter-sm font-body text-body-sm text-muted">
                        Belum ada titik kumpul aktif terdaftar untuk wilayah ini.
                      </div>
                    ) : (
                      selectedDetail.assembly_points.map((ap) => {
                        const isChecked = checkedAssemblyIds.includes(ap.assembly_point_id);
                        return (
                          <label
                            key={ap.assembly_point_id}
                            className={`px-gutter-sm py-2 flex items-center justify-between gap-gutter-sm cursor-pointer ${
                              ap.all_routes_cut ? 'bg-canvas' : ''
                            }`}
                          >
                            <span className="flex items-center gap-gutter-sm min-w-0">
                              <input
                                type="checkbox"
                                checked={isChecked}
                                onChange={() => toggleAssemblyPoint(ap.assembly_point_id)}
                                className="h-4 w-4 rounded-sm border-border text-secondary focus:ring-secondary"
                              />
                              <span className="min-w-0">
                                <span className="block font-body text-body-sm text-primary">
                                  {ap.point_name}
                                  {ap.capacity !== null ? ` (Kap. ${ap.capacity} jiwa)` : ''}
                                </span>
                                {ap.all_routes_cut && (
                                  <span className="block font-label text-label-sm text-awas-ink">
                                    Peringatan: seluruh jalur evakuasi menuju titik ini berstatus
                                    TERPUTUS.
                                  </span>
                                )}
                              </span>
                            </span>

                            {ap.all_routes_cut ? (
                              <span className="px-1.5 py-0.5 bg-awas text-awas-foreground rounded-sm font-label text-label-sm uppercase shrink-0">
                                JALUR TERPUTUS
                              </span>
                            ) : ap.has_active_route ? (
                              <span className="px-1.5 py-0.5 bg-secondary text-awas-foreground rounded-sm font-label text-label-sm uppercase shrink-0">
                                JALUR AMAN
                              </span>
                            ) : (
                              <span className="px-1.5 py-0.5 bg-waspada text-on-waspada rounded-sm font-label text-label-sm uppercase shrink-0">
                                BELUM ADA RUTE
                              </span>
                            )}
                          </label>
                        );
                      })
                    )}
                  </div>
                </div>
              </div>

              {/* 5. Action Bar Bawah */}
              <div className="px-gutter-base py-gutter-md bg-canvas border-t border-border flex flex-wrap items-center justify-between gap-gutter-sm">
                <span className="font-body text-body-sm text-muted">
                  {isOperatorA1
                    ? 'Menyebarkan ke WhatsApp, Web Sirene Virtual, Web, dan catatan SMS'
                    : 'Mode pantau — hanya Operator Pusdalops (A1) yang berwenang memutuskan'}
                </span>

                {isOperatorA1 && (
                  <div className="flex items-center gap-gutter-sm shrink-0">
                    <button
                      type="button"
                      disabled={confirmMutation.isPending || rejectMutation.isPending}
                      onClick={() => rejectMutation.mutate(selectedDetail.alert_id)}
                      className="h-9 px-gutter-md bg-surface text-primary border border-awas rounded-sm font-label text-label-md hover:bg-surface disabled:opacity-50"
                    >
                      {rejectMutation.isPending ? 'Menolak...' : 'Tolak Peringatan'}
                    </button>
                    <button
                      type="button"
                      disabled={confirmMutation.isPending || rejectMutation.isPending}
                      onClick={() =>
                        confirmMutation.mutate({
                          alertId: selectedDetail.alert_id,
                          assemblyPointIds: checkedAssemblyIds,
                        })
                      }
                      className="h-9 px-gutter-md bg-secondary text-awas-foreground rounded-sm font-label text-label-md disabled:opacity-50"
                    >
                      {confirmMutation.isPending ? 'Menyebar...' : 'Konfirmasi & Sebar'}
                    </button>
                  </div>
                )}
              </div>
            </>
          )}
        </article>
      </section>

      {/* BAGIAN BAWAH (Full Width) — Riwayat Keputusan Validasi Terbaru */}
      <section
        aria-label="Riwayat Keputusan Validasi Terbaru"
        className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md"
      >
        <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
          <div className="flex flex-col gap-0.5 min-w-0">
            <h2 className="font-headline text-headline-card text-primary">
              Riwayat Keputusan Validasi Terbaru
            </h2>
            <p className="font-body text-body-sm text-muted">
              Peringatan aktif yang telah terkirim dapat ditandai sebagai alarm palsu untuk memicu
              klarifikasi WhatsApp ≤ 48 jam
            </p>
          </div>
        </div>

        <div className="w-full border border-border rounded overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead className="bg-canvas border-b border-border">
              <tr>
                <th
                  scope="col"
                  className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary"
                >
                  ID Alert
                </th>
                <th
                  scope="col"
                  className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary"
                >
                  DAS / Nagari
                </th>
                <th
                  scope="col"
                  className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary"
                >
                  Level
                </th>
                <th
                  scope="col"
                  className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary"
                >
                  Status Keputusan
                </th>
                <th
                  scope="col"
                  className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary"
                >
                  Operator / Waktu
                </th>
                <th
                  scope="col"
                  className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary"
                >
                  Saluran Sebar
                </th>
                <th
                  scope="col"
                  className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary text-right"
                >
                  Aksi
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle bg-surface">
              {historyAlerts.length === 0 ? (
                <tr>
                  <td
                    colSpan={7}
                    className="px-gutter-md py-gutter-lg text-center font-body text-body-md text-muted"
                  >
                    Belum ada riwayat keputusan validasi.
                  </td>
                </tr>
              ) : (
                historyAlerts.map((item) => {
                  const canMarkFalseAlarm =
                    isOperatorA1 &&
                    (item.confirmation_status === 'CONFIRMED' ||
                      item.confirmation_status === 'FAILSAFE_SENT');
                  const actorText =
                    item.confirmation_status === 'FAILSAFE_SENT'
                      ? `Otomatis 90 dtk · ${formatWibDateTime(item.confirmed_at || item.triggered_at)}`
                      : `${item.confirmed_by_name || 'Sistem'} · ${formatWibDateTime(
                          item.resolved_at || item.confirmed_at || item.triggered_at
                        )}`;

                  return (
                    <tr key={item.alert_id}>
                      <td className="px-gutter-md py-gutter-sm font-mono text-mono-code text-primary">
                        #{item.alert_id}
                      </td>
                      <td className="px-gutter-md py-gutter-sm font-body text-body-md text-on-surface">
                        {formatAreaLabel(item)}
                      </td>
                      <td className="px-gutter-md py-gutter-sm">
                        <span
                          className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                            LEVEL_BADGE_CLASS[item.alert_level] || 'bg-waspada text-on-waspada'
                          }`}
                        >
                          {item.alert_level}
                        </span>
                      </td>
                      <td className="px-gutter-md py-gutter-sm">
                        <span
                          className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                            DECISION_BADGE_CLASS[item.confirmation_status] ||
                            'bg-canvas text-primary'
                          }`}
                        >
                          {item.confirmation_status}
                        </span>
                      </td>
                      <td className="px-gutter-md py-gutter-sm font-body text-body-sm text-muted tabular-nums">
                        {actorText}
                      </td>
                      <td className="px-gutter-md py-gutter-sm font-body text-body-sm text-primary">
                        {formatDeliveryChannelSummary(item)}
                      </td>
                      <td className="px-gutter-md py-gutter-sm text-right">
                        {canMarkFalseAlarm ? (
                          <button
                            type="button"
                            onClick={() => setFalseAlarmTarget(item)}
                            className="px-gutter-sm py-1 bg-surface text-primary border border-awas rounded-sm font-label text-label-sm hover:bg-canvas"
                          >
                            Tandai Alarm Palsu
                          </button>
                        ) : (
                          <span className="font-body text-body-sm text-muted">
                            {item.confirmation_status === 'CANCELLED_FALSE_ALARM'
                              ? 'Diklarifikasi'
                              : 'Selesai'}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>

      {falseAlarmTarget && (
        <FalseAlarmModal
          alert={falseAlarmTarget}
          isPending={cancelFalseAlarmMutation.isPending}
          errorMessage={cancelFalseAlarmMutation.error?.message || ''}
          onClose={() => {
            cancelFalseAlarmMutation.reset();
            setFalseAlarmTarget(null);
          }}
          onSubmit={(reason) =>
            cancelFalseAlarmMutation.mutate({
              alertId: falseAlarmTarget.alert_id,
              reason,
            })
          }
        />
      )}

      {showCreateReportModal && (
        <CreateUpstreamReportModal
          nagariOptions={nagariOptions}
          defaultNagariId={user?.nagari_id}
          isPending={createReportMutation.isPending}
          errorMessage={createReportMutation.error?.message || ''}
          onClose={() => {
            createReportMutation.reset();
            setShowCreateReportModal(false);
          }}
          onSubmit={(payload) => createReportMutation.mutate(payload)}
        />
      )}
    </div>
  );
}
