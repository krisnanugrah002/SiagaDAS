import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { DrillScheduleModal } from '../components/DrillScheduleModal';
import {
  DAS_OPTIONS,
  extractNagariOptionsFromStations,
} from '../config/masterOptions';
import { useAuth } from '../context/AuthContext';
import {
  createReadinessReportRequest,
  fetchAssemblyPointsRequest,
  fetchDrillAttendancesRequest,
  fetchDrillRecapRequest,
  fetchDrillsRequest,
  fetchReadinessReportsRequest,
  fetchResidentsRequest,
  fetchSensorsRequest,
  recordDrillAttendanceRequest,
  updateReadinessReportRequest,
} from '../lib/api';

const MONTH_NAMES = [
  'Januari',
  'Februari',
  'Maret',
  'April',
  'Mei',
  'Juni',
  'Juli',
  'Agustus',
  'September',
  'Oktober',
  'November',
  'Desember',
];

const DRILL_STATUS_BADGE = {
  ONGOING: 'bg-secondary text-on-secondary',
  PLANNED: 'bg-waspada text-on-waspada',
  COMPLETED: 'bg-canvas border border-border text-primary',
  CANCELLED: 'bg-awas text-awas-foreground',
};

const ROUTE_CHECK_BADGE = {
  SIAP: 'bg-secondary text-on-secondary',
  PERLU_PERBAIKAN: 'bg-waspada text-on-waspada',
  TERHAMBAT: 'bg-awas text-awas-foreground',
};

const SIREN_CHECK_BADGE = {
  NORMAL: 'bg-secondary text-on-secondary',
  TERGANGGU: 'bg-waspada text-on-waspada',
  BELUM_TERPASANG: 'bg-canvas border border-border text-muted',
};

function formatWibDateTime(isoString) {
  if (!isoString) return '-';
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return isoString;
  return `${d.toLocaleString('id-ID', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Asia/Jakarta',
  })} WIB`;
}

function formatWibTimeOnly(isoString) {
  if (!isoString) return '-';
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return '-';
  return `${d.toLocaleTimeString('id-ID', {
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Asia/Jakarta',
  })} WIB`;
}

function computeMinutesBetweenTimes(departStr, arriveStr) {
  if (!departStr || !arriveStr) return null;
  const [dh, dm] = departStr.split(':').map(Number);
  const [ah, am] = arriveStr.split(':').map(Number);
  if ([dh, dm, ah, am].some(Number.isNaN)) return null;
  return ah * 60 + am - (dh * 60 + dm);
}

function buildIsoFromDrillDateAndTime(drillScheduledIso, timeStr) {
  const base = drillScheduledIso ? new Date(drillScheduledIso) : new Date();
  const datePart = base.toLocaleDateString('en-CA', { timeZone: 'Asia/Jakarta' });
  return `${datePart}T${timeStr}:00+07:00`;
}

export function LatihanLaporanPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const roleCode = user?.role_code || '';

  const isNagariScoped = roleCode === 'A3' || (roleCode === 'A4_KOORD' && Boolean(user?.nagari_id));
  const canManageDrills = roleCode === 'A4_KOORD';
  const canSubmitReadiness = roleCode === 'A3';

  // Tab default: 'rekap' sesuai preview reference-latihan-laporan.html
  const [activeTab, setActiveTab] = useState('rekap');
  const [selectedDas, setSelectedDas] = useState(user?.das_id || '');
  const [selectedDrillId, setSelectedDrillId] = useState(null);
  const [drillModalState, setDrillModalState] = useState(null);
  const [feedbackMsg, setFeedbackMsg] = useState(null);

  // Attendance form state
  const [selectedResidentKey, setSelectedResidentKey] = useState('__manual__');
  const [manualParticipantName, setManualParticipantName] = useState('');
  const [departTime, setDepartTime] = useState('14:00');
  const [arriveTime, setArriveTime] = useState('14:14');

  // Readiness report form state
  const nowDate = new Date();
  const [editingReportId, setEditingReportId] = useState(null);
  const [repNagariId, setRepNagariId] = useState(user?.nagari_id || 'NGR-01');
  const [repYear, setRepYear] = useState(Math.max(2026, nowDate.getFullYear()));
  const [repMonth, setRepMonth] = useState(nowDate.getMonth() + 1);
  const [repRouteStatus, setRepRouteStatus] = useState('SIAP');
  const [repSirenStatus, setRepSirenStatus] = useState('NORMAL');
  const [repVolunteers, setRepVolunteers] = useState('12');
  const [repNotes, setRepNotes] = useState('');

  const effectiveNagariId = isNagariScoped ? user?.nagari_id || undefined : undefined;

  const sensorsQuery = useQuery({
    queryKey: ['sensors-drills-lookup'],
    queryFn: fetchSensorsRequest,
  });

  const nagariOptions = useMemo(
    () => extractNagariOptionsFromStations(sensorsQuery.data?.stations || [], selectedDas),
    [sensorsQuery.data, selectedDas]
  );

  const assemblyPointsQuery = useQuery({
    queryKey: ['assembly-points-drills', selectedDas, effectiveNagariId],
    queryFn: () =>
      fetchAssemblyPointsRequest({
        das_id: selectedDas || undefined,
        nagari_id: effectiveNagariId,
        limit: 200,
      }),
  });

  const drillsQuery = useQuery({
    queryKey: ['drills', selectedDas, effectiveNagariId],
    queryFn: () =>
      fetchDrillsRequest({
        das_id: selectedDas || undefined,
        nagari_id: effectiveNagariId,
        limit: 100,
      }),
  });

  const recapQuery = useQuery({
    queryKey: ['drills-recap', selectedDas, effectiveNagariId],
    queryFn: () =>
      fetchDrillRecapRequest({
        das_id: selectedDas || undefined,
        nagari_id: effectiveNagariId,
      }),
  });

  const readinessQuery = useQuery({
    queryKey: ['readiness-reports', selectedDas, effectiveNagariId],
    queryFn: () =>
      fetchReadinessReportsRequest({
        das_id: selectedDas || undefined,
        nagari_id: effectiveNagariId,
        limit: 100,
      }),
  });

  const drills = drillsQuery.data?.items || [];

  useEffect(() => {
    if (drills.length === 0) {
      setSelectedDrillId(null);
      return;
    }
    const stillExists = drills.some((d) => d.drill_id === selectedDrillId);
    if (!stillExists) {
      setSelectedDrillId(drills[0].drill_id);
    }
  }, [drills, selectedDrillId]);

  const selectedDrill = useMemo(
    () => drills.find((d) => d.drill_id === selectedDrillId) || null,
    [drills, selectedDrillId]
  );

  const attendancesQuery = useQuery({
    queryKey: ['drill-attendances', selectedDrillId],
    queryFn: () => fetchDrillAttendancesRequest(selectedDrillId),
    enabled: Boolean(selectedDrillId),
  });

  const residentsForDrillQuery = useQuery({
    queryKey: ['residents-for-drill', selectedDrill?.nagari_id],
    queryFn: () =>
      fetchResidentsRequest({
        nagari_id: selectedDrill?.nagari_id,
        limit: 200,
      }),
    enabled: Boolean(selectedDrill?.nagari_id),
  });

  const recordAttendanceMutation = useMutation({
    mutationFn: ({ drillId, payload }) => recordDrillAttendanceRequest(drillId, payload),
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['drill-attendances', selectedDrillId] });
      queryClient.invalidateQueries({ queryKey: ['drills'] });
      queryClient.invalidateQueries({ queryKey: ['drills-recap'] });
      setManualParticipantName('');
      setFeedbackMsg({
        type: 'success',
        text: `Kehadiran ${created.participant_name} dicatat (${created.travel_minutes} mnt · ${
          created.is_on_time ? 'TEPAT WAKTU' : 'TERLAMBAT'
        }).`,
      });
    },
    onError: (err) => setFeedbackMsg({ type: 'error', text: err.message }),
  });

  const readinessMutation = useMutation({
    mutationFn: ({ reportId, payload }) =>
      reportId
        ? updateReadinessReportRequest(reportId, payload)
        : createReadinessReportRequest(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['readiness-reports'] });
      queryClient.invalidateQueries({ queryKey: ['drills-recap'] });
      setEditingReportId(null);
      setRepNotes('');
      setFeedbackMsg({
        type: 'success',
        text: 'Laporan kesiapsiagaan bulanan berhasil disimpan.',
      });
    },
    onError: (err) => setFeedbackMsg({ type: 'error', text: err.message }),
  });

  const attendances = attendancesQuery.data?.items || [];
  const residentsForDrill = residentsForDrillQuery.data?.items || [];
  const recap = recapQuery.data;
  const readinessReports = readinessQuery.data?.items || [];

  const previewMinutes = computeMinutesBetweenTimes(departTime, arriveTime);
  const previewIsOnTime =
    previewMinutes !== null &&
    previewMinutes >= 0 &&
    selectedDrill &&
    previewMinutes <= selectedDrill.golden_time_minutes;

  const activeDasLabel = useMemo(() => {
    if (!selectedDas) return 'Semua DAS (1, 2, & 3)';
    const found = DAS_OPTIONS.find((d) => d.das_id === selectedDas);
    return found ? `${found.shortLabel} · ${found.das_name}` : selectedDas;
  }, [selectedDas]);

  function handleRecordAttendance(e) {
    e.preventDefault();
    if (!selectedDrill) return;
    setFeedbackMsg(null);

    if (previewMinutes === null || previewMinutes < 0) {
      setFeedbackMsg({
        type: 'error',
        text: 'Jam tiba tidak boleh lebih awal dari jam berangkat.',
      });
      return;
    }

    const isManual = selectedResidentKey === '__manual__';
    if (isManual && !manualParticipantName.trim()) {
      setFeedbackMsg({
        type: 'error',
        text: 'Isi nama peserta atau pilih penduduk dari daftar.',
      });
      return;
    }

    recordAttendanceMutation.mutate({
      drillId: selectedDrill.drill_id,
      payload: {
        resident_id: isManual ? null : Number(selectedResidentKey),
        participant_name: isManual ? manualParticipantName.trim() : null,
        started_at: buildIsoFromDrillDateAndTime(selectedDrill.scheduled_at, departTime),
        arrived_at: buildIsoFromDrillDateAndTime(selectedDrill.scheduled_at, arriveTime),
      },
    });
  }

  function handleSubmitReadiness(e) {
    e.preventDefault();
    setFeedbackMsg(null);
    if (editingReportId) {
      readinessMutation.mutate({
        reportId: editingReportId,
        payload: {
          route_check_status: repRouteStatus,
          siren_check_status: repSirenStatus,
          volunteer_ready_count: Number(repVolunteers),
          summary_notes: repNotes.trim() || null,
        },
      });
    } else {
      readinessMutation.mutate({
        reportId: null,
        payload: {
          nagari_id: user?.nagari_id || repNagariId,
          period_year: Number(repYear),
          period_month: Number(repMonth),
          route_check_status: repRouteStatus,
          siren_check_status: repSirenStatus,
          volunteer_ready_count: Number(repVolunteers),
          summary_notes: repNotes.trim() || null,
        },
      });
    }
  }

  // Dynamic bars for SVG chart (prefer completed/attended drills; fallback to per-nagari recap)
  const chartBars = useMemo(() => {
    const attendedDrills = drills.filter((d) => d.attendance_count > 0).slice(0, 6);
    if (attendedDrills.length > 0) {
      return attendedDrills.map((d) => ({
        key: `drill-${d.drill_id}`,
        label: d.nagari_name || d.nagari_id,
        subLabel: formatWibDateTime(d.scheduled_at).replace(' WIB', ''),
        pct: Math.min(100, Math.max(0, d.on_time_percentage)),
      }));
    }
    const activeNagaris = (recap?.per_nagari || [])
      .filter((n) => n.total_participants > 0 || n.total_drills > 0)
      .slice(0, 6);
    return activeNagaris.map((n) => ({
      key: `nag-${n.nagari_id}`,
      label: n.nagari_name,
      subLabel: `${n.on_time_participants}/${n.total_participants} tepat waktu`,
      pct: Math.min(100, Math.max(0, n.on_time_percentage)),
    }));
  }, [drills, recap]);

  return (
    <div className="flex flex-col gap-gutter-base">
      {/* 1. 3 TAB DATAR NAVIGATION STRIP */}
      <section className="bg-surface border border-border rounded-lg px-gutter-base pt-gutter-md">
        <div className="flex flex-wrap items-center gap-gutter-lg" role="tablist" aria-label="Tab Latihan dan Laporan Nagari">
          {[
            { id: 'jadwal', label: 'Jadwal & Pelaksanaan Latihan' },
            { id: 'rekap', label: 'Rekap Latihan' },
            { id: 'laporan', label: 'Laporan Kesiapsiagaan' },
          ].map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setActiveTab(tab.id)}
                className={`pb-gutter-md border-b-2 transition-colors duration-state-change ease-state-change ${
                  active
                    ? 'border-primary font-label text-label-md text-primary'
                    : 'border-transparent font-body text-body-md text-muted hover:text-primary'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </section>

      {/* 2. Strip Pemilihan DAS */}
      <section className="bg-surface border border-border rounded-lg p-gutter-base flex flex-wrap items-center justify-between gap-gutter-sm">
        <div className="flex flex-col gap-0.5 min-w-0">
          <h2 className="font-headline text-headline-card text-primary">Wilayah Daerah Aliran Sungai</h2>
          <p className="font-body text-body-sm text-muted">
            {activeDasLabel} — {recap?.total_drills ?? drills.length} Pelaksanaan Latihan · Target MOV 80%
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-gutter-sm shrink-0" role="group" aria-label="Pilih DAS">
          <button
            type="button"
            disabled={isNagariScoped}
            onClick={() => setSelectedDas('')}
            className={`h-9 px-gutter-md border rounded-sm font-label text-label-md disabled:opacity-50 ${
              selectedDas === ''
                ? 'bg-primary text-on-primary border-primary'
                : 'bg-surface text-primary border-border hover:bg-canvas'
            }`}
          >
            Semua DAS
          </button>
          {DAS_OPTIONS.map((das) => (
            <button
              key={das.das_id}
              type="button"
              disabled={isNagariScoped && user?.das_id !== das.das_id}
              onClick={() => setSelectedDas(das.das_id)}
              className={`h-9 px-gutter-md border rounded-sm font-label text-label-md disabled:opacity-50 ${
                selectedDas === das.das_id
                  ? 'bg-primary text-on-primary border-primary'
                  : 'bg-surface text-primary border-border hover:bg-canvas'
              }`}
            >
              {das.shortLabel}
            </button>
          ))}
        </div>
      </section>

      {feedbackMsg && (
        <div
          className={`px-gutter-base py-2.5 rounded-sm border font-body text-body-sm flex items-center justify-between ${
            feedbackMsg.type === 'error'
              ? 'bg-awas/10 border-awas text-awas-ink'
              : 'bg-secondary/10 border-secondary text-secondary-ink'
          }`}
        >
          <span>{feedbackMsg.text}</span>
          <button type="button" onClick={() => setFeedbackMsg(null)} className="font-label text-label-sm underline">
            Tutup
          </button>
        </div>
      )}

      {/* TAB 1: JADWAL & PELAKSANAAN LATIHAN (5:7) */}
      {activeTab === 'jadwal' && (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-base items-stretch">
          {/* KIRI (5 Kolom): Daftar Jadwal */}
          <article className="lg:col-span-5 bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between gap-gutter-sm pb-gutter-md border-b border-border">
              <div>
                <h2 className="font-headline text-headline-card text-primary">Jadwal Latihan Evakuasi</h2>
                <p className="font-body text-body-sm text-muted">Pilih jadwal untuk mencatat kehadiran peserta</p>
              </div>
              {canManageDrills && (
                <button
                  type="button"
                  onClick={() => setDrillModalState({ mode: 'create' })}
                  className="h-8 px-gutter-sm bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary shrink-0"
                >
                  + Jadwal
                </button>
              )}
            </div>

            <div className="flex flex-col gap-gutter-sm max-h-[560px] overflow-y-auto">
              {drillsQuery.isLoading ? (
                <div className="py-6 text-center font-body text-body-sm text-muted">Memuat jadwal latihan...</div>
              ) : drills.length === 0 ? (
                <div className="py-6 text-center font-body text-body-sm text-muted">
                  Belum ada jadwal latihan evakuasi terdaftar.
                </div>
              ) : (
                drills.map((d) => {
                  const selected = d.drill_id === selectedDrillId;
                  return (
                    <div
                      key={d.drill_id}
                      onClick={() => setSelectedDrillId(d.drill_id)}
                      className={`rounded p-gutter-md flex flex-col gap-gutter-xs cursor-pointer transition-colors ${
                        selected
                          ? 'border-2 border-primary bg-canvas'
                          : 'border border-border bg-surface hover:bg-canvas'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-gutter-sm">
                        <span className="font-label text-label-md text-primary">{d.title}</span>
                        <span
                          className={`shrink-0 px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                            DRILL_STATUS_BADGE[d.drill_status] || 'bg-canvas text-primary'
                          }`}
                        >
                          {d.drill_status}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-gutter-xs font-body text-body-sm text-muted">
                        <span className="tabular-nums">{formatWibDateTime(d.scheduled_at)}</span>
                        <span>· {d.assembly_point_name}</span>
                        <span>({d.nagari_name || d.nagari_id})</span>
                      </div>
                      <div className="flex items-center justify-between pt-1">
                        <span className="font-body text-body-sm text-muted">
                          Golden Time: <strong className="font-mono text-primary">{d.golden_time_minutes} mnt</strong>
                        </span>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-mono-code text-primary tabular-nums">
                            {d.on_time_count}/{d.attendance_count} tepat
                          </span>
                          {canManageDrills && (
                            <button
                              type="button"
                              aria-label={`Edit jadwal ${d.title}`}
                              onClick={(e) => {
                                e.stopPropagation();
                                setDrillModalState({ mode: 'edit', drill: d });
                              }}
                              className="h-7 px-2 bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
                            >
                              Edit
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </article>

          {/* KANAN (7 Kolom): Form Cepat Catat Tiba & Tabel Kehadiran */}
          <article className="lg:col-span-7 bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            {!selectedDrill ? (
              <div className="py-10 text-center font-body text-body-sm text-muted">
                Pilih salah satu jadwal latihan di panel kiri untuk melihat atau mencatat kehadiran.
              </div>
            ) : (
              <>
                <div className="flex flex-wrap items-center justify-between gap-gutter-sm pb-gutter-md border-b border-border">
                  <div className="min-w-0">
                    <h2 className="font-headline text-headline-card text-primary">
                      Pencatatan Kehadiran — {selectedDrill.title}
                    </h2>
                    <p className="font-body text-body-sm text-muted">
                      Catat waktu berangkat & tiba peserta untuk menghitung durasi golden time
                    </p>
                  </div>
                  <span className="px-gutter-sm py-1 bg-canvas border border-border rounded-sm font-label text-label-sm text-primary tabular-nums shrink-0">
                    Golden Time: {selectedDrill.golden_time_minutes} mnt
                  </span>
                </div>

                {canManageDrills && selectedDrill.drill_status !== 'CANCELLED' && (
                  <form
                    onSubmit={handleRecordAttendance}
                    className="bg-canvas border border-border rounded p-gutter-md flex flex-col gap-gutter-sm"
                  >
                    <div className="font-label text-label-md text-primary">
                      Form Cepat Catat Kedatangan Peserta
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-[minmax(0,1fr)_120px_120px_auto] gap-gutter-sm items-end">
                      <div className="min-w-0">
                        <label className="block font-label text-label-sm text-muted mb-1">
                          Nama Peserta (t_resident)
                        </label>
                        <select
                          value={selectedResidentKey}
                          onChange={(e) => setSelectedResidentKey(e.target.value)}
                          className="h-9 w-full pl-gutter-sm pr-6 rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
                        >
                          <option value="__manual__">-- Input Nama Manual --</option>
                          {residentsForDrill.map((r) => (
                            <option key={r.resident_id} value={String(r.resident_id)}>
                              {r.full_name} ({r.vulnerability_type || r.comm_category})
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="block font-label text-label-sm text-muted mb-1">Jam Berangkat</label>
                        <input
                          type="time"
                          value={departTime}
                          onChange={(e) => setDepartTime(e.target.value)}
                          className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary tabular-nums"
                        />
                      </div>
                      <div>
                        <label className="block font-label text-label-sm text-muted mb-1">Jam Tiba</label>
                        <input
                          type="time"
                          value={arriveTime}
                          onChange={(e) => setArriveTime(e.target.value)}
                          className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary tabular-nums"
                        />
                      </div>
                      <button
                        type="submit"
                        disabled={recordAttendanceMutation.isPending}
                        className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary whitespace-nowrap disabled:opacity-60"
                      >
                        {recordAttendanceMutation.isPending ? 'Menyimpan...' : 'Catat Tiba'}
                      </button>
                    </div>

                    {selectedResidentKey === '__manual__' && (
                      <div>
                        <input
                          type="text"
                          value={manualParticipantName}
                          onChange={(e) => setManualParticipantName(e.target.value)}
                          placeholder="Ketik nama lengkap peserta latihan..."
                          className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
                        />
                      </div>
                    )}

                    <div className="flex flex-wrap items-center justify-between gap-gutter-sm pt-1 border-t border-border-subtle">
                      <div className="flex items-center gap-gutter-sm">
                        <span className="font-body text-body-sm text-muted">Otomatis travel_minutes:</span>
                        <span className="font-mono text-mono-code text-primary tabular-nums">
                          {previewMinutes !== null && previewMinutes >= 0 ? `${previewMinutes} menit` : '-'}
                        </span>
                      </div>
                      {previewMinutes !== null && previewMinutes >= 0 && (
                        <span
                          className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                            previewIsOnTime
                              ? 'bg-secondary text-on-secondary'
                              : 'bg-awas text-awas-foreground'
                          }`}
                        >
                          {previewIsOnTime ? 'TEPAT WAKTU' : 'TERLAMBAT'}
                        </span>
                      )}
                    </div>
                  </form>
                )}

                <div className="w-full border border-border rounded overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead className="bg-canvas border-b border-border">
                      <tr>
                        <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Nama Peserta</th>
                        <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Berangkat</th>
                        <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Tiba</th>
                        <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Durasi</th>
                        <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle bg-surface">
                      {attendancesQuery.isLoading ? (
                        <tr>
                          <td colSpan={5} className="px-gutter-sm py-6 text-center font-body text-body-sm text-muted">
                            Memuat daftar peserta...
                          </td>
                        </tr>
                      ) : attendances.length === 0 ? (
                        <tr>
                          <td colSpan={5} className="px-gutter-sm py-6 text-center font-body text-body-sm text-muted">
                            Belum ada peserta tercatat pada latihan ini.
                          </td>
                        </tr>
                      ) : (
                        attendances.map((att) => (
                          <tr key={att.attendance_id} className="hover:bg-canvas">
                            <td className="px-gutter-sm py-2 font-body text-body-sm text-primary">
                              {att.participant_name}
                            </td>
                            <td className="px-gutter-sm py-2 font-mono text-mono-code text-muted tabular-nums">
                              {formatWibTimeOnly(att.started_at)}
                            </td>
                            <td className="px-gutter-sm py-2 font-mono text-mono-code text-muted tabular-nums">
                              {formatWibTimeOnly(att.arrived_at)}
                            </td>
                            <td
                              className={`px-gutter-sm py-2 font-mono text-mono-code tabular-nums ${
                                att.is_on_time ? 'text-primary' : 'text-awas-ink'
                              }`}
                            >
                              {att.travel_minutes != null ? `${att.travel_minutes} mnt` : '-'}
                            </td>
                            <td className="px-gutter-sm py-2">
                              <span
                                className={`inline-flex items-center px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                                  att.is_on_time
                                    ? 'bg-secondary text-on-secondary'
                                    : 'bg-awas text-awas-foreground'
                                }`}
                              >
                                {att.is_on_time ? 'TEPAT WAKTU' : 'TERLAMBAT'}
                              </span>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </article>
        </section>
      )}

      {/* TAB 2: REKAP LATIHAN & TARGET MOV 80% */}
      {activeTab === 'rekap' && (
        <section className="flex flex-col gap-gutter-base">
          {/* 4 KPI Rekap */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-gutter-base">
            <div className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-1">
              <span className="font-label text-label-sm uppercase text-muted">Pelaksanaan Latihan</span>
              <span className="font-display text-display-kpi text-primary tabular-nums">
                {recap?.total_drills ?? 0}
              </span>
              <span className="font-body text-body-sm text-muted">Jadwal aktif & selesai (non-batal)</span>
            </div>
            <div className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-1">
              <span className="font-label text-label-sm uppercase text-muted">Total Peserta Tercatat</span>
              <span className="font-display text-display-kpi text-primary tabular-nums">
                {recap?.total_participants ?? 0}
              </span>
              <span className="font-body text-body-sm text-muted">
                {recap?.on_time_participants ?? 0} peserta tepat waktu
              </span>
            </div>
            <div className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-1">
              <span className="font-label text-label-sm uppercase text-muted">Ketepatan Waktu vs MOV</span>
              <span
                className={`font-display text-display-kpi tabular-nums ${
                  (recap?.overall_on_time_percentage ?? 0) >= 80 ? 'text-secondary-ink' : 'text-awas-ink'
                }`}
              >
                {recap?.overall_on_time_percentage ?? 0}%
              </span>
              <span className="font-body text-body-sm text-muted">Target MOV minimal 80%</span>
            </div>
            <div className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-1">
              <span className="font-label text-label-sm uppercase text-muted">Keaktifan Nagari</span>
              <span className="font-display text-display-kpi text-primary tabular-nums">
                {recap?.active_nagaris_count ?? 0} / {recap?.total_nagaris_in_scope ?? 0}
              </span>
              <span className="font-body text-body-sm text-muted">
                {recap?.nagari_activity_percentage ?? 0}% nagari berpartisipasi
              </span>
            </div>
          </div>

          {/* Grafik Batang SVG Datar MOV 80% */}
          <article className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            <div className="flex flex-wrap items-center justify-between gap-gutter-sm pb-gutter-md border-b border-border">
              <div>
                <h2 className="font-headline text-headline-card text-primary">
                  Rekap Persentase Peserta Tepat Waktu per Latihan / Nagari
                </h2>
                <p className="font-body text-body-sm text-muted">
                  Perbandingan capaian ketepatan waktu evakuasi terhadap garis target MOV 80%
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-gutter-base font-body text-body-sm text-on-surface">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-3 h-3 rounded-sm bg-secondary inline-block" />
                  Mencapai Target (&ge;80%)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-3 h-3 rounded-sm bg-awas inline-block" />
                  Di Bawah Target (&lt;80%)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-5 border-t-2 border-dashed border-primary inline-block" />
                  Target MOV 80%
                </span>
              </div>
            </div>

            {chartBars.length === 0 ? (
              <div className="py-10 text-center font-body text-body-sm text-muted">
                Belum ada data pencatatan kehadiran latihan untuk ditampilkan pada grafik.
              </div>
            ) : (
              <div className="w-full overflow-x-auto">
                <svg
                  viewBox="0 0 920 320"
                  className="w-full min-w-[680px] h-72"
                  role="img"
                  aria-label="Grafik batang persentase peserta tepat waktu dibandingkan target MOV 80 persen"
                >
                  <g stroke="#E8ECEE" strokeWidth="1">
                    <line x1="64" y1="260" x2="890" y2="260" />
                    <line x1="64" y1="216" x2="890" y2="216" />
                    <line x1="64" y1="172" x2="890" y2="172" />
                    <line x1="64" y1="128" x2="890" y2="128" />
                    <line x1="64" y1="40" x2="890" y2="40" />
                  </g>
                  <g fill="#5C6B73" fontFamily="Red Hat Mono, monospace" fontSize="11" fontWeight="600" textAnchor="end">
                    <text x="54" y="264">0%</text>
                    <text x="54" y="220">20%</text>
                    <text x="54" y="176">40%</text>
                    <text x="54" y="132">60%</text>
                    <text x="54" y="88">80%</text>
                    <text x="54" y="44">100%</text>
                  </g>

                  {chartBars.map((bar, idx) => {
                    const slotWidth = 820 / chartBars.length;
                    const barWidth = Math.min(76, slotWidth * 0.55);
                    const centerX = 64 + slotWidth * idx + slotWidth / 2;
                    const height = (bar.pct / 100) * 220;
                    const y = 260 - height;
                    const metMov = bar.pct >= 80;
                    return (
                      <g key={bar.key}>
                        <rect
                          x={centerX - barWidth / 2}
                          y={y}
                          width={barWidth}
                          height={Math.max(2, height)}
                          rx="4"
                          fill={metMov ? '#2A9D8F' : '#E76F51'}
                        />
                        <text
                          x={centerX}
                          y={Math.max(28, y - 8)}
                          textAnchor="middle"
                          fill={metMov ? '#264653' : '#B54024'}
                          fontFamily="Red Hat Mono, monospace"
                          fontSize="12"
                          fontWeight="700"
                        >
                          {bar.pct}%
                        </text>
                        <text
                          x={centerX}
                          y="284"
                          textAnchor="middle"
                          fill="#264653"
                          fontFamily="Inter, sans-serif"
                          fontSize="12"
                          fontWeight="600"
                        >
                          {bar.label.length > 18 ? `${bar.label.slice(0, 16)}…` : bar.label}
                        </text>
                        <text
                          x={centerX}
                          y="300"
                          textAnchor="middle"
                          fill="#5C6B73"
                          fontFamily="Inter, sans-serif"
                          fontSize="10"
                        >
                          {bar.subLabel}
                        </text>
                      </g>
                    );
                  })}

                  <line x1="64" y1="84" x2="890" y2="84" stroke="#264653" strokeWidth="2" strokeDasharray="6 4" />
                  <rect x="768" y="71" width="118" height="20" rx="4" fill="#264653" />
                  <text x="827" y="85" textAnchor="middle" fill="#FFFFFF" fontFamily="Inter, sans-serif" fontSize="11" fontWeight="700">
                    TARGET MOV 80%
                  </text>
                </svg>
              </div>
            )}
          </article>

          {/* Tabel Rekap per Nagari */}
          <article className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            <div>
              <h2 className="font-headline text-headline-card text-primary">
                Ringkasan Capaian Ketepatan Waktu & Keaktifan per Nagari
              </h2>
              <p className="font-body text-body-sm text-muted">
                Statistik pelaksanaan latihan, ketepatan golden time, dan laporan kesiapsiagaan bulanan
              </p>
            </div>
            <div className="w-full border border-border rounded overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead className="bg-canvas border-b border-border">
                  <tr>
                    <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Nagari</th>
                    <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Latihan</th>
                    <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Peserta Tepat Waktu</th>
                    <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Laporan Bulanan</th>
                    <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Keaktifan</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle bg-surface">
                  {(recap?.per_nagari || []).map((row) => (
                    <tr key={row.nagari_id} className="hover:bg-canvas">
                      <td className="px-gutter-md py-gutter-sm">
                        <div className="font-label text-label-md text-primary">{row.nagari_name}</div>
                        <div className="font-body text-body-sm text-muted">
                          {row.nagari_id} · {row.das_id}
                        </div>
                      </td>
                      <td className="px-gutter-md py-gutter-sm font-mono text-mono-code text-primary tabular-nums">
                        {row.total_drills} ({row.completed_drills} selesai)
                      </td>
                      <td className="px-gutter-md py-gutter-sm font-mono text-mono-code text-primary tabular-nums">
                        {row.on_time_participants}/{row.total_participants} ({row.on_time_percentage}%)
                      </td>
                      <td className="px-gutter-md py-gutter-sm font-mono text-mono-code text-primary tabular-nums">
                        {row.readiness_reports_count} laporan
                      </td>
                      <td className="px-gutter-md py-gutter-sm">
                        <span
                          className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                            row.is_active_nagari
                              ? 'bg-secondary text-on-secondary'
                              : 'bg-canvas border border-border text-muted'
                          }`}
                        >
                          {row.is_active_nagari ? 'AKTIF' : 'BELUM ADA'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </article>
        </section>
      )}

      {/* TAB 3: LAPORAN KESIAPSIAGAAN BULANAN */}
      {activeTab === 'laporan' && (
        <section className="flex flex-col gap-gutter-base">
          {canSubmitReadiness && (
            <article className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
              <div className="pb-gutter-md border-b border-border flex items-center justify-between gap-gutter-sm">
                <div>
                  <h2 className="font-headline text-headline-card text-primary">
                    {editingReportId
                      ? `Koreksi Laporan Kesiapsiagaan #${editingReportId}`
                      : 'Form Laporan Kesiapsiagaan Bulanan (t_readiness_report)'}
                  </h2>
                  <p className="font-body text-body-sm text-muted">
                    Pelaporan rutin status jalur evakuasi, kondisi sirene nagari, dan kesiapan relawan lapangan
                  </p>
                </div>
                {editingReportId && (
                  <button
                    type="button"
                    onClick={() => {
                      setEditingReportId(null);
                      setRepNotes('');
                    }}
                    className="h-8 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
                  >
                    Batal Koreksi
                  </button>
                )}
              </div>

              <form onSubmit={handleSubmitReadiness} className="grid grid-cols-1 md:grid-cols-12 gap-gutter-sm items-end">
                <div className="md:col-span-2">
                  <label className="block font-label text-label-sm text-muted mb-1">Bulan</label>
                  <select
                    disabled={Boolean(editingReportId)}
                    value={repMonth}
                    onChange={(e) => setRepMonth(Number(e.target.value))}
                    className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary disabled:bg-canvas"
                  >
                    {MONTH_NAMES.map((name, idx) => (
                      <option key={name} value={idx + 1}>
                        {name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="md:col-span-1">
                  <label className="block font-label text-label-sm text-muted mb-1">Tahun</label>
                  <input
                    disabled={Boolean(editingReportId)}
                    type="number"
                    min="2026"
                    max="2100"
                    value={repYear}
                    onChange={(e) => setRepYear(Number(e.target.value))}
                    className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary disabled:bg-canvas"
                  />
                </div>
                <div className="md:col-span-2">
                  <label className="block font-label text-label-sm text-muted mb-1">Nagari</label>
                  <select
                    disabled={Boolean(editingReportId) || Boolean(user?.nagari_id)}
                    value={user?.nagari_id || repNagariId}
                    onChange={(e) => setRepNagariId(e.target.value)}
                    className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary disabled:bg-canvas"
                  >
                    {nagariOptions.map((n) => (
                      <option key={n.nagari_id} value={n.nagari_id}>
                        {n.nagari_id} · {n.nagari_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="md:col-span-2">
                  <label className="block font-label text-label-sm text-muted mb-1">Status Kondisi Jalur</label>
                  <select
                    value={repRouteStatus}
                    onChange={(e) => setRepRouteStatus(e.target.value)}
                    className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
                  >
                    <option value="SIAP">SIAP</option>
                    <option value="PERLU_PERBAIKAN">PERLU_PERBAIKAN</option>
                    <option value="TERHAMBAT">TERHAMBAT</option>
                  </select>
                </div>
                <div className="md:col-span-2">
                  <label className="block font-label text-label-sm text-muted mb-1">Status Sirene</label>
                  <select
                    value={repSirenStatus}
                    onChange={(e) => setRepSirenStatus(e.target.value)}
                    className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
                  >
                    <option value="NORMAL">NORMAL</option>
                    <option value="TERGANGGU">TERGANGGU</option>
                    <option value="BELUM_TERPASANG">BELUM_TERPASANG</option>
                  </select>
                </div>
                <div className="md:col-span-1">
                  <label className="block font-label text-label-sm text-muted mb-1">Relawan</label>
                  <input
                    type="number"
                    min="0"
                    value={repVolunteers}
                    onChange={(e) => setRepVolunteers(e.target.value)}
                    className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary tabular-nums"
                  />
                </div>
                <div className="md:col-span-2">
                  <button
                    type="submit"
                    disabled={readinessMutation.isPending}
                    className="h-9 w-full px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary disabled:opacity-60"
                  >
                    {readinessMutation.isPending
                      ? 'Mengirim...'
                      : editingReportId
                        ? 'Simpan Koreksi'
                        : 'Kirim Laporan'}
                  </button>
                </div>
                <div className="md:col-span-12">
                  <input
                    type="text"
                    value={repNotes}
                    onChange={(e) => setRepNotes(e.target.value)}
                    placeholder="Catatan ringkas kondisi jalur/sirene/relawan bulan ini (opsional)..."
                    className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
                  />
                </div>
              </form>
            </article>
          )}

          {/* Riwayat Laporan Kesiapsiagaan */}
          <article className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between gap-gutter-sm">
              <div>
                <h2 className="font-headline text-headline-card text-primary">
                  Riwayat Laporan Kesiapsiagaan Nagari
                </h2>
                <p className="font-body text-body-sm text-muted">
                  Catatan berkala status jalur, sirene, dan jumlah relawan siaga
                </p>
              </div>
              <span className="px-gutter-sm py-1 bg-canvas border border-border rounded-sm font-label text-label-sm text-primary tabular-nums">
                {readinessReports.length} Laporan
              </span>
            </div>

            <div className="w-full border border-border rounded overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead className="bg-canvas border-b border-border">
                  <tr>
                    <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Periode</th>
                    <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Nagari / DAS</th>
                    <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Status Jalur</th>
                    <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Status Sirene</th>
                    <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Relawan Siap</th>
                    <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Dikirim Pada</th>
                    {canSubmitReadiness && (
                      <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Aksi</th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle bg-surface">
                  {readinessQuery.isLoading ? (
                    <tr>
                      <td colSpan={7} className="px-gutter-md py-6 text-center font-body text-body-sm text-muted">
                        Memuat riwayat laporan...
                      </td>
                    </tr>
                  ) : readinessReports.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-gutter-md py-6 text-center font-body text-body-sm text-muted">
                        Belum ada laporan kesiapsiagaan bulanan tercatat.
                      </td>
                    </tr>
                  ) : (
                    readinessReports.map((rep) => (
                      <tr key={rep.readiness_report_id} className="hover:bg-canvas">
                        <td className="px-gutter-md py-gutter-sm font-label text-label-md text-primary">
                          {MONTH_NAMES[rep.period_month - 1] || rep.period_month} {rep.period_year}
                        </td>
                        <td className="px-gutter-md py-gutter-sm">
                          <div className="font-body text-body-sm text-primary">
                            {rep.nagari_name || rep.nagari_id} · {rep.das_id}
                          </div>
                          {rep.summary_notes && (
                            <div className="font-body text-body-sm text-muted">{rep.summary_notes}</div>
                          )}
                        </td>
                        <td className="px-gutter-md py-gutter-sm">
                          <span
                            className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                              ROUTE_CHECK_BADGE[rep.route_check_status] || 'bg-canvas text-primary'
                            }`}
                          >
                            {rep.route_check_status}
                          </span>
                        </td>
                        <td className="px-gutter-md py-gutter-sm">
                          <span
                            className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                              SIREN_CHECK_BADGE[rep.siren_check_status] || 'bg-canvas text-primary'
                            }`}
                          >
                            {rep.siren_check_status}
                          </span>
                        </td>
                        <td className="px-gutter-md py-gutter-sm font-mono text-mono-code text-primary tabular-nums">
                          {rep.volunteer_ready_count} orang
                        </td>
                        <td className="px-gutter-md py-gutter-sm font-body text-body-sm text-muted tabular-nums">
                          {formatWibDateTime(rep.submitted_at)}
                        </td>
                        {canSubmitReadiness && (
                          <td className="px-gutter-md py-gutter-sm">
                            <button
                              type="button"
                              onClick={() => {
                                setEditingReportId(rep.readiness_report_id);
                                setRepNagariId(rep.nagari_id);
                                setRepYear(rep.period_year);
                                setRepMonth(rep.period_month);
                                setRepRouteStatus(rep.route_check_status);
                                setRepSirenStatus(rep.siren_check_status);
                                setRepVolunteers(String(rep.volunteer_ready_count));
                                setRepNotes(rep.summary_notes || '');
                              }}
                              className="h-8 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
                            >
                              Koreksi
                            </button>
                          </td>
                        )}
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </article>
        </section>
      )}

      {/* Modal Tambah/Edit Jadwal Latihan */}
      {drillModalState && (
        <DrillScheduleModal
          drill={drillModalState.drill}
          assemblyPoints={assemblyPointsQuery.data?.items || []}
          nagariOptions={nagariOptions}
          lockedNagariId={user?.nagari_id || null}
          defaultNagariId={user?.nagari_id || nagariOptions[0]?.nagari_id}
          onClose={() => setDrillModalState(null)}
        />
      )}
    </div>
  );
}
