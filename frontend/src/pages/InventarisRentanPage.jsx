import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ASSET_CATEGORY_OPTIONS,
  AssetModal,
  AssignmentModal,
  COMM_CATEGORY_OPTIONS,
  CsvImportModal,
  ResidentModal,
  VULNERABILITY_OPTIONS,
} from '../components/InventarisModals';
import {
  DAS_OPTIONS,
  extractNagariOptionsFromStations,
} from '../config/masterOptions';
import { useAuth } from '../context/AuthContext';
import {
  deleteCriticalAssetRequest,
  deleteResidentRequest,
  deleteVolunteerAssignmentRequest,
  exportResidentsCsvRequest,
  fetchCriticalAssetsRequest,
  fetchEligibleVolunteersRequest,
  fetchResidentsRequest,
  fetchSensorsRequest,
  fetchVolunteerAssignmentsRequest,
} from '../lib/api';

const COMM_BADGE_CLASS = {
  WHATSAPP: 'bg-secondary text-on-secondary',
  SMS_ONLY: 'bg-waspada text-on-waspada',
  NO_PHONE: 'bg-siaga text-on-siaga',
};

const ASSET_CATEGORY_LABELS = {
  SEKOLAH: 'Sekolah',
  PUSKESMAS: 'Puskesmas',
  RUMAH_IBADAH: 'Rumah Ibadah',
  JEMBATAN: 'Jembatan',
  KANTOR_NAGARI: 'Kantor Nagari',
  LAINNYA: 'Lainnya',
};

const ASSET_BADGE_CLASS = {
  SEKOLAH: 'bg-canvas border border-border text-primary',
  PUSKESMAS: 'bg-secondary text-on-secondary',
  RUMAH_IBADAH: 'bg-canvas border border-border text-primary',
  JEMBATAN: 'bg-waspada text-on-waspada',
  KANTOR_NAGARI: 'bg-canvas border border-border text-primary',
  LAINNYA: 'bg-canvas border border-border text-muted',
};

const PRIORITY_BADGE_CLASS = {
  1: 'bg-awas text-awas-foreground',
  2: 'bg-siaga text-on-siaga',
  3: 'bg-canvas border border-border text-primary',
};

export function InventarisRentanPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const roleCode = user?.role_code || '';

  const isNagariScoped = roleCode === 'A3' || (roleCode === 'A4_KOORD' && Boolean(user?.nagari_id));
  const canManageResidents = roleCode === 'A3' || roleCode === 'A7';
  const canManageAssets = roleCode === 'A3' || roleCode === 'A7';
  const canCreateUpdateAssignment = roleCode === 'A3' || roleCode === 'A4_KOORD' || roleCode === 'A7';
  const canDeleteAssignment = roleCode === 'A3' || roleCode === 'A7';

  const [selectedDas, setSelectedDas] = useState(user?.das_id || '');
  const [activeTab, setActiveTab] = useState('residents');

  // Filter state
  const [nagariFilter, setNagariFilter] = useState(isNagariScoped ? user?.nagari_id || '' : '');
  const [commCategoryFilter, setCommCategoryFilter] = useState('');
  const [vulnFilter, setVulnFilter] = useState('');
  const [residentSearch, setResidentSearch] = useState('');

  const [assetCategoryFilter, setAssetCategoryFilter] = useState('');
  const [assetSearch, setAssetSearch] = useState('');

  const [priorityFilter, setPriorityFilter] = useState('');
  const [volunteerFilter, setVolunteerFilter] = useState('');

  // Modal state
  const [residentModalState, setResidentModalState] = useState(null);
  const [assetModalState, setAssetModalState] = useState(null);
  const [assignmentModalState, setAssignmentModalState] = useState(null);
  const [showImportModal, setShowImportModal] = useState(false);
  const [feedbackMsg, setFeedbackMsg] = useState(null);

  const sensorsQuery = useQuery({
    queryKey: ['sensors-master-lookup'],
    queryFn: fetchSensorsRequest,
  });

  const nagariOptions = useMemo(
    () => extractNagariOptionsFromStations(sensorsQuery.data?.stations || [], selectedDas),
    [sensorsQuery.data, selectedDas]
  );

  const effectiveNagariId = isNagariScoped ? user?.nagari_id || '' : nagariFilter;

  const residentParams = {
    das_id: selectedDas || undefined,
    nagari_id: effectiveNagariId || undefined,
    comm_category: commCategoryFilter || undefined,
    vulnerability_type: vulnFilter || undefined,
    search: residentSearch.trim() || undefined,
    limit: 200,
  };

  const residentsQuery = useQuery({
    queryKey: ['residents', residentParams],
    queryFn: () => fetchResidentsRequest(residentParams),
  });

  const assetsQuery = useQuery({
    queryKey: [
      'critical-assets',
      { das_id: selectedDas, nagari_id: effectiveNagariId, asset_category: assetCategoryFilter, search: assetSearch },
    ],
    queryFn: () =>
      fetchCriticalAssetsRequest({
        das_id: selectedDas || undefined,
        nagari_id: effectiveNagariId || undefined,
        asset_category: assetCategoryFilter || undefined,
        search: assetSearch.trim() || undefined,
        limit: 200,
      }),
  });

  const assignmentsQuery = useQuery({
    queryKey: [
      'volunteer-assignments',
      { das_id: selectedDas, nagari_id: effectiveNagariId, priority_level: priorityFilter, volunteer_user_id: volunteerFilter },
    ],
    queryFn: () =>
      fetchVolunteerAssignmentsRequest({
        das_id: selectedDas || undefined,
        nagari_id: effectiveNagariId || undefined,
        priority_level: priorityFilter || undefined,
        volunteer_user_id: volunteerFilter || undefined,
        limit: 200,
      }),
  });

  const volunteersQuery = useQuery({
    queryKey: ['eligible-volunteers', selectedDas, effectiveNagariId],
    queryFn: () =>
      fetchEligibleVolunteersRequest({
        das_id: selectedDas || undefined,
        nagari_id: effectiveNagariId || undefined,
      }),
  });

  const deleteResidentMutation = useMutation({
    mutationFn: (id) => deleteResidentRequest(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['residents'] });
      setFeedbackMsg({ type: 'success', text: 'Data penduduk dinonaktifkan.' });
    },
    onError: (err) => setFeedbackMsg({ type: 'error', text: err.message }),
  });

  const deleteAssetMutation = useMutation({
    mutationFn: (id) => deleteCriticalAssetRequest(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['critical-assets'] });
      setFeedbackMsg({ type: 'success', text: 'Aset kritis dinonaktifkan.' });
    },
    onError: (err) => setFeedbackMsg({ type: 'error', text: err.message }),
  });

  const deleteAssignmentMutation = useMutation({
    mutationFn: (id) => deleteVolunteerAssignmentRequest(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['volunteer-assignments'] });
      setFeedbackMsg({ type: 'success', text: 'Penugasan relawan dinonaktifkan.' });
    },
    onError: (err) => setFeedbackMsg({ type: 'error', text: err.message }),
  });

  const residents = residentsQuery.data?.items || [];
  const assets = assetsQuery.data?.items || [];
  const assignments = assignmentsQuery.data?.items || [];
  const volunteers = volunteersQuery.data?.items || [];

  // Map resident_id -> active assignment list for quick display in Tab 1
  const assignmentByResident = useMemo(() => {
    const map = new Map();
    assignments.forEach((a) => {
      const list = map.get(a.resident_id) || [];
      list.push(a);
      map.set(a.resident_id, list);
    });
    return map;
  }, [assignments]);

  const kpiStats = useMemo(() => {
    const vulnerableCount = residents.filter((r) => r.is_vulnerable).length;
    const noPhoneCount = residents.filter((r) => r.comm_category === 'NO_PHONE').length;
    return {
      totalResidents: residentsQuery.data?.total ?? residents.length,
      vulnerableCount,
      noPhoneCount,
      totalAssets: assetsQuery.data?.total ?? assets.length,
      totalAssignments: assignmentsQuery.data?.total ?? assignments.length,
    };
  }, [residents, residentsQuery.data, assets.length, assetsQuery.data, assignments.length, assignmentsQuery.data]);

  const activeDasLabel = useMemo(() => {
    if (!selectedDas) return 'Semua DAS (1, 2, & 3)';
    const found = DAS_OPTIONS.find((d) => d.das_id === selectedDas);
    return found ? `${found.shortLabel} · ${found.das_name}` : selectedDas;
  }, [selectedDas]);

  async function handleExportCsv() {
    try {
      const blob = await exportResidentsCsvRequest(residentParams);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `residents_${selectedDas || 'all'}.csv`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setFeedbackMsg({ type: 'error', text: err.message || 'Gagal mengekspor CSV.' });
    }
  }

  function handleSelectDas(nextDas) {
    setSelectedDas(nextDas);
    if (!isNagariScoped) {
      setNagariFilter('');
    }
  }

  return (
    <div className="flex flex-col gap-gutter-base">
      {/* 1. Strip Pemilihan DAS */}
      <section className="bg-surface border border-border rounded-lg p-gutter-base flex flex-wrap items-center justify-between gap-gutter-sm">
        <div className="flex flex-col gap-0.5 min-w-0">
          <h2 className="font-headline text-headline-card text-primary">Wilayah Daerah Aliran Sungai</h2>
          <p className="font-body text-body-sm text-muted">
            {activeDasLabel} — {kpiStats.vulnerableCount} Warga Rentan · {kpiStats.totalAssets} Aset Kritis
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-gutter-sm shrink-0" role="group" aria-label="Pilih DAS">
          <button
            type="button"
            disabled={isNagariScoped}
            onClick={() => handleSelectDas('')}
            className={`h-9 px-gutter-md border rounded-sm font-label text-label-md transition-colors duration-state-change ease-state-change disabled:opacity-50 ${
              selectedDas === ''
                ? 'bg-primary text-on-primary border-primary'
                : 'bg-surface text-primary border-border hover:bg-canvas'
            }`}
          >
            Semua DAS
          </button>
          {DAS_OPTIONS.map((das) => {
            const active = selectedDas === das.das_id;
            return (
              <button
                key={das.das_id}
                type="button"
                disabled={isNagariScoped && user?.das_id !== das.das_id}
                onClick={() => handleSelectDas(das.das_id)}
                className={`h-9 px-gutter-md border rounded-sm font-label text-label-md transition-colors duration-state-change ease-state-change disabled:opacity-50 ${
                  active
                    ? 'bg-primary text-on-primary border-primary'
                    : 'bg-surface text-primary border-border hover:bg-canvas'
                }`}
              >
                {das.shortLabel}
              </button>
            );
          })}
        </div>
      </section>

      {/* 2. KPI Paparan Ringkas */}
      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-gutter-base">
        <div className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-1">
          <span className="font-label text-label-sm uppercase text-muted">Penduduk Terpapar</span>
          <span className="font-display text-display-kpi text-primary tabular-nums">{kpiStats.totalResidents}</span>
          <span className="font-body text-body-sm text-muted">Warga aktif terdata pada filter</span>
        </div>
        <div className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-1">
          <span className="font-label text-label-sm uppercase text-muted">Kelompok Rentan</span>
          <span className="font-display text-display-kpi text-awas-ink tabular-nums">{kpiStats.vulnerableCount}</span>
          <span className="font-body text-body-sm text-muted">Lansia, disabilitas, balita/ibu hamil</span>
        </div>
        <div className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-1">
          <span className="font-label text-label-sm uppercase text-muted">Tanpa Ponsel (NO_PHONE)</span>
          <span className="font-display text-display-kpi text-siaga-ink tabular-nums">{kpiStats.noPhoneCount}</span>
          <span className="font-body text-body-sm text-muted">Memerlukan pendampingan pintu ke pintu</span>
        </div>
        <div className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-1">
          <span className="font-label text-label-sm uppercase text-muted">Aset Kritis & Pendampingan</span>
          <span className="font-display text-display-kpi text-secondary-ink tabular-nums">
            {kpiStats.totalAssets} / {kpiStats.totalAssignments}
          </span>
          <span className="font-body text-body-sm text-muted">Aset vital · penugasan relawan aktif</span>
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

      {/* 3. Tab Workspace */}
      <section className="bg-surface border border-border rounded-lg px-gutter-base pt-gutter-md flex flex-col gap-gutter-md pb-gutter-base">
        <div className="flex flex-wrap items-center justify-between gap-gutter-sm border-b border-border">
          <div className="flex flex-wrap items-center gap-gutter-lg" role="tablist">
            {[
              { id: 'residents', label: `Penduduk & Rentan (${kpiStats.totalResidents})` },
              { id: 'volunteers', label: `Pendampingan Relawan (${kpiStats.totalAssignments})` },
              { id: 'assets', label: `Aset Kritis (${kpiStats.totalAssets})` },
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
        </div>

        {/* TAB 1: PENDUDUK & KELOMPOK RENTAN */}
        {activeTab === 'residents' && (
          <div className="flex flex-col gap-gutter-md">
            <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
              <div className="flex flex-wrap items-center gap-gutter-xs flex-1 min-w-[260px]">
                <div className="relative min-w-[200px] flex-1 max-w-xs">
                  <span
                    className="material-symbols-outlined text-[16px] text-muted absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none"
                    aria-hidden="true"
                  >
                    search
                  </span>
                  <input
                    type="search"
                    value={residentSearch}
                    onChange={(e) => setResidentSearch(e.target.value)}
                    placeholder="Cari nama, dusun, atau HP..."
                    className="h-9 w-full pl-8 pr-gutter-sm rounded-sm border border-border bg-canvas font-body text-body-sm text-primary focus:border-secondary focus:ring-0"
                  />
                </div>

                {!isNagariScoped && (
                  <select
                    value={nagariFilter}
                    onChange={(e) => setNagariFilter(e.target.value)}
                    className="h-9 px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
                  >
                    <option value="">Semua Nagari</option>
                    {nagariOptions.map((n) => (
                      <option key={n.nagari_id} value={n.nagari_id}>
                        {n.nagari_id} · {n.nagari_name}
                      </option>
                    ))}
                  </select>
                )}

                <select
                  value={commCategoryFilter}
                  onChange={(e) => setCommCategoryFilter(e.target.value)}
                  className="h-9 px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
                >
                  <option value="">Semua Komunikasi</option>
                  {COMM_CATEGORY_OPTIONS.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </select>

                <select
                  value={vulnFilter}
                  onChange={(e) => setVulnFilter(e.target.value)}
                  className="h-9 px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
                >
                  <option value="">Semua Kerentanan</option>
                  {VULNERABILITY_OPTIONS.filter((v) => v.value).map((v) => (
                    <option key={v.value} value={v.value}>
                      {v.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex flex-wrap items-center gap-gutter-xs shrink-0">
                <button
                  type="button"
                  onClick={handleExportCsv}
                  className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-md hover:bg-canvas"
                >
                  Ekspor CSV
                </button>
                {canManageResidents && (
                  <>
                    <button
                      type="button"
                      onClick={() => setShowImportModal(true)}
                      className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-md hover:bg-canvas"
                    >
                      Impor CSV
                    </button>
                    <button
                      type="button"
                      onClick={() => setResidentModalState({ mode: 'create' })}
                      className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md hover:bg-secondary"
                    >
                      + Tambah Warga
                    </button>
                  </>
                )}
              </div>
            </div>

            <div className="w-full border border-border rounded overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead className="bg-canvas border-b border-border">
                  <tr>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Nama</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Dusun / Nagari</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Komunikasi & No. HP</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Kerentanan</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Relawan Pendamping</th>
                    {(canManageResidents || canCreateUpdateAssignment) && (
                      <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Aksi</th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle bg-surface">
                  {residentsQuery.isLoading ? (
                    <tr>
                      <td colSpan={6} className="px-gutter-md py-6 text-center font-body text-body-sm text-muted">
                        Memuat data penduduk...
                      </td>
                    </tr>
                  ) : residents.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-gutter-md py-6 text-center font-body text-body-sm text-muted">
                        Belum ada data penduduk sesuai filter yang dipilih.
                      </td>
                    </tr>
                  ) : (
                    residents.map((r) => {
                      const assignedList = assignmentByResident.get(r.resident_id) || [];
                      return (
                        <tr key={r.resident_id} className="hover:bg-canvas transition-colors duration-state-change ease-state-change">
                          <td className="px-gutter-sm py-2">
                            <div className="font-label text-label-md text-primary">{r.full_name}</div>
                            {r.notes && <div className="font-body text-body-sm text-muted">{r.notes}</div>}
                          </td>
                          <td className="px-gutter-sm py-2">
                            <div className="font-body text-body-sm text-primary">{r.dusun_name}</div>
                            <div className="font-body text-body-sm text-muted">
                              {r.nagari_name || r.nagari_id} · {r.das_id}
                            </div>
                          </td>
                          <td className="px-gutter-sm py-2">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span
                                className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                                  COMM_BADGE_CLASS[r.comm_category] || 'bg-canvas text-primary'
                                }`}
                              >
                                {r.comm_category}
                              </span>
                              {r.comm_category === 'WHATSAPP' && (
                                <span className="px-1.5 py-0.5 bg-canvas border border-border rounded-sm font-label text-label-sm text-muted">
                                  {r.wa_opt_in_status}
                                </span>
                              )}
                            </div>
                            {r.comm_category !== 'NO_PHONE' && (
                              <div className="font-mono text-mono-code text-muted mt-1 tabular-nums">
                                {r.phone_number || (roleCode === 'A6' ? 'Tersamarkan (Privasi)' : '-')}
                              </div>
                            )}
                          </td>
                          <td className="px-gutter-sm py-2">
                            {r.vulnerability_type ? (
                              <span className="px-1.5 py-0.5 bg-surface border border-awas text-awas-ink rounded-sm font-label text-label-sm uppercase">
                                {r.vulnerability_type}
                              </span>
                            ) : r.is_vulnerable ? (
                              <span className="px-1.5 py-0.5 bg-waspada text-on-waspada rounded-sm font-label text-label-sm uppercase">
                                RENTAN
                              </span>
                            ) : (
                              <span className="font-body text-body-sm text-muted">Non-Rentan</span>
                            )}
                          </td>
                          <td className="px-gutter-sm py-2">
                            {assignedList.length > 0 ? (
                              <div className="flex flex-col gap-1">
                                {assignedList.map((a) => (
                                  <span key={a.assignment_id} className="font-body text-body-sm text-primary">
                                    {a.volunteer_name} (P{a.priority_level})
                                  </span>
                                ))}
                              </div>
                            ) : (
                              <span className="font-body text-body-sm text-muted">Belum ditugaskan</span>
                            )}
                          </td>
                          {(canManageResidents || canCreateUpdateAssignment) && (
                            <td className="px-gutter-sm py-2">
                              <div className="flex items-center gap-gutter-xs">
                                {canCreateUpdateAssignment && (
                                  <button
                                    type="button"
                                    title="Tugaskan Relawan"
                                    onClick={() => setAssignmentModalState({ mode: 'create', presetResident: r })}
                                    className="h-8 px-2 bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
                                  >
                                    + Relawan
                                  </button>
                                )}
                                {canManageResidents && (
                                  <>
                                    <button
                                      type="button"
                                      aria-label={`Edit ${r.full_name}`}
                                      onClick={() => setResidentModalState({ mode: 'edit', resident: r })}
                                      className="h-8 w-8 bg-surface text-primary border border-border rounded-sm inline-flex items-center justify-center hover:bg-canvas"
                                    >
                                      <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                                        edit
                                      </span>
                                    </button>
                                    <button
                                      type="button"
                                      aria-label={`Hapus ${r.full_name}`}
                                      onClick={() => deleteResidentMutation.mutate(r.resident_id)}
                                      className="h-8 w-8 bg-surface text-awas-ink border border-border rounded-sm inline-flex items-center justify-center hover:bg-canvas"
                                    >
                                      <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                                        delete
                                      </span>
                                    </button>
                                  </>
                                )}
                              </div>
                            </td>
                          )}
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* TAB 2: PENDAMPINGAN RELAWAN */}
        {activeTab === 'volunteers' && (
          <div className="flex flex-col gap-gutter-md">
            <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
              <div className="flex flex-wrap items-center gap-gutter-xs">
                <select
                  value={priorityFilter}
                  onChange={(e) => setPriorityFilter(e.target.value)}
                  className="h-9 px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
                >
                  <option value="">Semua Prioritas</option>
                  <option value="1">Prioritas 1 — Mendesak</option>
                  <option value="2">Prioritas 2 — Menengah</option>
                  <option value="3">Prioritas 3 — Reguler</option>
                </select>
                <select
                  value={volunteerFilter}
                  onChange={(e) => setVolunteerFilter(e.target.value)}
                  className="h-9 px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
                >
                  <option value="">Semua Relawan</option>
                  {volunteers.map((v) => (
                    <option key={v.user_id} value={v.user_id}>
                      {v.full_name} ({v.nagari_id || 'Semua'})
                    </option>
                  ))}
                </select>
              </div>

              {canCreateUpdateAssignment && (
                <button
                  type="button"
                  onClick={() => setAssignmentModalState({ mode: 'create' })}
                  className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md hover:bg-secondary"
                >
                  + Tugaskan Relawan
                </button>
              )}
            </div>

            <div className="w-full border border-border rounded overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead className="bg-canvas border-b border-border">
                  <tr>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Prioritas</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Warga Dampingan</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Kategori & Kerentanan</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Relawan</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Catatan</th>
                    {(canCreateUpdateAssignment || canDeleteAssignment) && (
                      <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Aksi</th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle bg-surface">
                  {assignmentsQuery.isLoading ? (
                    <tr>
                      <td colSpan={6} className="px-gutter-md py-6 text-center font-body text-body-sm text-muted">
                        Memuat penugasan relawan...
                      </td>
                    </tr>
                  ) : assignments.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-gutter-md py-6 text-center font-body text-body-sm text-muted">
                        Belum ada penugasan pendampingan relawan aktif.
                      </td>
                    </tr>
                  ) : (
                    assignments.map((a) => (
                      <tr key={a.assignment_id} className="hover:bg-canvas transition-colors duration-state-change ease-state-change">
                        <td className="px-gutter-sm py-2">
                          <span
                            className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                              PRIORITY_BADGE_CLASS[a.priority_level] || 'bg-canvas text-primary'
                            }`}
                          >
                            Prioritas {a.priority_level}
                          </span>
                        </td>
                        <td className="px-gutter-sm py-2">
                          <div className="font-label text-label-md text-primary">{a.resident_name}</div>
                          <div className="font-body text-body-sm text-muted">
                            {a.resident_dusun} · {a.nagari_name || a.nagari_id}
                          </div>
                        </td>
                        <td className="px-gutter-sm py-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span
                              className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                                COMM_BADGE_CLASS[a.resident_comm_category] || 'bg-canvas text-primary'
                              }`}
                            >
                              {a.resident_comm_category}
                            </span>
                            {a.resident_vulnerability_type && (
                              <span className="px-1.5 py-0.5 bg-surface border border-awas text-awas-ink rounded-sm font-label text-label-sm uppercase">
                                {a.resident_vulnerability_type}
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="px-gutter-sm py-2">
                          <div className="font-body text-body-sm text-primary">{a.volunteer_name}</div>
                          {a.volunteer_phone && (
                            <div className="font-mono text-mono-code text-muted tabular-nums">{a.volunteer_phone}</div>
                          )}
                        </td>
                        <td className="px-gutter-sm py-2 font-body text-body-sm text-muted">{a.notes || '-'}</td>
                        {(canCreateUpdateAssignment || canDeleteAssignment) && (
                          <td className="px-gutter-sm py-2">
                            <div className="flex items-center gap-gutter-xs">
                              {canCreateUpdateAssignment && (
                                <button
                                  type="button"
                                  aria-label={`Edit penugasan ${a.resident_name}`}
                                  onClick={() => setAssignmentModalState({ mode: 'edit', assignment: a })}
                                  className="h-8 w-8 bg-surface text-primary border border-border rounded-sm inline-flex items-center justify-center hover:bg-canvas"
                                >
                                  <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                                    edit
                                  </span>
                                </button>
                              )}
                              {canDeleteAssignment && (
                                <button
                                  type="button"
                                  aria-label={`Hapus penugasan ${a.resident_name}`}
                                  onClick={() => deleteAssignmentMutation.mutate(a.assignment_id)}
                                  className="h-8 w-8 bg-surface text-awas-ink border border-border rounded-sm inline-flex items-center justify-center hover:bg-canvas"
                                >
                                  <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                                    delete
                                  </span>
                                </button>
                              )}
                            </div>
                          </td>
                        )}
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* TAB 3: ASET KRITIS */}
        {activeTab === 'assets' && (
          <div className="flex flex-col gap-gutter-md">
            <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
              <div className="flex flex-wrap items-center gap-gutter-xs flex-1 min-w-[240px]">
                <input
                  type="search"
                  value={assetSearch}
                  onChange={(e) => setAssetSearch(e.target.value)}
                  placeholder="Cari nama aset kritis..."
                  className="h-9 px-gutter-sm rounded-sm border border-border bg-canvas font-body text-body-sm text-primary min-w-[200px]"
                />
                <select
                  value={assetCategoryFilter}
                  onChange={(e) => setAssetCategoryFilter(e.target.value)}
                  className="h-9 px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
                >
                  <option value="">Semua Kategori Aset</option>
                  {ASSET_CATEGORY_OPTIONS.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>

              {canManageAssets && (
                <button
                  type="button"
                  onClick={() => setAssetModalState({ mode: 'create' })}
                  className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md hover:bg-secondary"
                >
                  + Tambah Aset
                </button>
              )}
            </div>

            <div className="w-full border border-border rounded overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead className="bg-canvas border-b border-border">
                  <tr>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Nama Aset</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Kategori</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Lokasi / Nagari</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Kapasitas</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Koordinat</th>
                    {canManageAssets && (
                      <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Aksi</th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle bg-surface">
                  {assetsQuery.isLoading ? (
                    <tr>
                      <td colSpan={6} className="px-gutter-md py-6 text-center font-body text-body-sm text-muted">
                        Memuat aset kritis...
                      </td>
                    </tr>
                  ) : assets.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-gutter-md py-6 text-center font-body text-body-sm text-muted">
                        Belum ada aset kritis terdaftar.
                      </td>
                    </tr>
                  ) : (
                    assets.map((asset) => (
                      <tr key={asset.asset_id} className="hover:bg-canvas transition-colors duration-state-change ease-state-change">
                        <td className="px-gutter-sm py-2">
                          <div className="font-label text-label-md text-primary">{asset.asset_name}</div>
                          {asset.notes && <div className="font-body text-body-sm text-muted">{asset.notes}</div>}
                        </td>
                        <td className="px-gutter-sm py-2">
                          <span
                            className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                              ASSET_BADGE_CLASS[asset.asset_category] || 'bg-canvas text-primary'
                            }`}
                          >
                            {ASSET_CATEGORY_LABELS[asset.asset_category] || asset.asset_category}
                          </span>
                        </td>
                        <td className="px-gutter-sm py-2 font-body text-body-sm text-muted">
                          {asset.nagari_name || asset.nagari_id} · {asset.das_id}
                        </td>
                        <td className="px-gutter-sm py-2 font-body text-body-sm text-primary tabular-nums">
                          {asset.capacity != null ? asset.capacity : '-'}
                        </td>
                        <td className="px-gutter-sm py-2 font-mono text-mono-code text-muted tabular-nums">
                          {Number(asset.latitude).toFixed(4)}, {Number(asset.longitude).toFixed(4)}
                        </td>
                        {canManageAssets && (
                          <td className="px-gutter-sm py-2">
                            <div className="flex items-center gap-gutter-xs">
                              <button
                                type="button"
                                aria-label={`Edit aset ${asset.asset_name}`}
                                onClick={() => setAssetModalState({ mode: 'edit', asset })}
                                className="h-8 w-8 bg-surface text-primary border border-border rounded-sm inline-flex items-center justify-center hover:bg-canvas"
                              >
                                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                                  edit
                                </span>
                              </button>
                              <button
                                type="button"
                                aria-label={`Hapus aset ${asset.asset_name}`}
                                onClick={() => deleteAssetMutation.mutate(asset.asset_id)}
                                className="h-8 w-8 bg-surface text-awas-ink border border-border rounded-sm inline-flex items-center justify-center hover:bg-canvas"
                              >
                                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                                  delete
                                </span>
                              </button>
                            </div>
                          </td>
                        )}
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      {/* Modals */}
      {residentModalState && (
        <ResidentModal
          resident={residentModalState.resident}
          nagariOptions={nagariOptions}
          lockedNagariId={roleCode === 'A3' ? user?.nagari_id : null}
          defaultNagariId={effectiveNagariId || nagariOptions[0]?.nagari_id}
          onClose={() => setResidentModalState(null)}
        />
      )}

      {assetModalState && (
        <AssetModal
          asset={assetModalState.asset}
          nagariOptions={nagariOptions}
          lockedNagariId={roleCode === 'A3' ? user?.nagari_id : null}
          defaultNagariId={effectiveNagariId || nagariOptions[0]?.nagari_id}
          onClose={() => setAssetModalState(null)}
        />
      )}

      {assignmentModalState && (
        <AssignmentModal
          assignment={assignmentModalState.assignment}
          presetResident={assignmentModalState.presetResident}
          residents={residents}
          volunteers={volunteers}
          onClose={() => setAssignmentModalState(null)}
        />
      )}

      {showImportModal && <CsvImportModal onClose={() => setShowImportModal(false)} />}
    </div>
  );
}
