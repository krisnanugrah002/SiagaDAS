import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  DasModal,
  DeviceTokenModal,
  EmergencyContactModal,
  NagariModal,
  SirenModal,
  StationModal,
} from '../components/DataMasterModals';
import { DAS_OPTIONS } from '../config/masterOptions';
import { useAuth } from '../context/AuthContext';
import {
  activateThresholdRequest,
  createThresholdRequest,
  deleteEmergencyContactRequest,
  fetchDasListRequest,
  fetchDeviceTokensRequest,
  fetchEmergencyContactsRequest,
  fetchNagarisRequest,
  fetchSensorsRequest,
  fetchSirensAdminRequest,
  fetchStationsAdminRequest,
  fetchThresholdsRequest,
  revokeDeviceTokenRequest,
  rotateSirenTokenRequest,
} from '../lib/api';

const APPROVAL_BADGE_CLASS = {
  APPROVED: 'bg-secondary text-on-secondary',
  DRAFT: 'bg-waspada text-on-waspada',
  SUPERSEDED: 'bg-canvas border border-border text-muted',
};

function downloadCsvRows(filename, headers, rows) {
  const escapeCell = (v) => {
    const s = String(v ?? '');
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const lines = [
    headers.map(escapeCell).join(','),
    ...rows.map((r) => r.map(escapeCell).join(',')),
  ];
  const blob = new Blob([`\ufeff${lines.join('\n')}`], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function DataMasterPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const roleCode = user?.role_code || '';

  const isAdmin = roleCode === 'A7';
  const canReadMaster = roleCode === 'A1' || roleCode === 'A2' || roleCode === 'A7';

  const [activeTab, setActiveTab] = useState('ambang');
  const [dasFilter, setDasFilter] = useState('');
  const [stationSearch, setStationSearch] = useState('');
  const [selectedStationCode, setSelectedStationCode] = useState('DAS1-T01');
  const [tmaUnit, setTmaUnit] = useState('cm'); // 'cm' | 'm'

  // Threshold form state (always stored in cm internally for accuracy, converted in inputs when tmaUnit='m')
  const [rainWaspada, setRainWaspada] = useState('25');
  const [rainSiaga, setRainSiaga] = useState('40');
  const [rainAwas, setRainAwas] = useState('55');
  const [tmaWaspada, setTmaWaspada] = useState('130');
  const [tmaSiaga, setTmaSiaga] = useState('190');
  const [tmaAwas, setTmaAwas] = useState('250');
  const [dpuRef, setDpuRef] = useState('');
  const [bmkgRef, setBmkgRef] = useState('');
  const [changeReason, setChangeReason] = useState('');
  const [activateImmediately, setActivateImmediately] = useState(true);

  // Modals & one-time token banner
  const [dasModal, setDasModal] = useState(null);
  const [nagariModal, setNagariModal] = useState(null);
  const [stationModal, setStationModal] = useState(null);
  const [sirenModal, setSirenModal] = useState(null);
  const [showTokenModal, setShowTokenModal] = useState(false);
  const [contactModal, setContactModal] = useState(null);
  const [issuedTokenBanner, setIssuedTokenBanner] = useState(null); // { label, rawToken }
  const [feedbackMsg, setFeedbackMsg] = useState(null);

  const sensorsLookupQuery = useQuery({
    queryKey: ['sensors-fallback-for-thresholds'],
    queryFn: fetchSensorsRequest,
  });

  const dasQuery = useQuery({
    queryKey: ['admin-das'],
    queryFn: () => fetchDasListRequest(),
    enabled: canReadMaster,
  });

  const nagarisQuery = useQuery({
    queryKey: ['admin-nagaris'],
    queryFn: () => fetchNagarisRequest(),
    enabled: canReadMaster,
  });

  const stationsQuery = useQuery({
    queryKey: ['admin-stations'],
    queryFn: () => fetchStationsAdminRequest(),
    enabled: canReadMaster,
  });

  const sirensQuery = useQuery({
    queryKey: ['admin-sirens'],
    queryFn: () => fetchSirensAdminRequest(),
    enabled: canReadMaster,
  });

  const tokensQuery = useQuery({
    queryKey: ['admin-device-tokens'],
    queryFn: () => fetchDeviceTokensRequest(),
    enabled: canReadMaster,
  });

  const contactsQuery = useQuery({
    queryKey: ['admin-emergency-contacts'],
    queryFn: () => fetchEmergencyContactsRequest(),
    enabled: canReadMaster,
  });

  const thresholdsQuery = useQuery({
    queryKey: ['thresholds', selectedStationCode],
    queryFn: () => fetchThresholdsRequest({ station_code: selectedStationCode }),
    enabled: Boolean(selectedStationCode),
  });

  const dasList = dasQuery.data?.items || DAS_OPTIONS;
  const nagaris = nagarisQuery.data?.items || [];
  const stations = stationsQuery.data?.items || sensorsLookupQuery.data?.stations || [];
  const sirens = sirensQuery.data?.items || [];
  const tokens = tokensQuery.data?.items || [];
  const contacts = contactsQuery.data?.items || [];
  const thresholdVersions = thresholdsQuery.data?.items || [];

  const filteredStations = useMemo(() => {
    const q = stationSearch.trim().toLowerCase();
    return stations.filter((s) => {
      if (dasFilter && s.das_id !== dasFilter) return false;
      if (!q) return true;
      return (
        s.station_code.toLowerCase().includes(q) ||
        s.station_name.toLowerCase().includes(q)
      );
    });
  }, [stations, dasFilter, stationSearch]);

  useEffect(() => {
    if (filteredStations.length > 0 && !filteredStations.some((s) => s.station_code === selectedStationCode)) {
      setSelectedStationCode(filteredStations[0].station_code);
    }
  }, [filteredStations, selectedStationCode]);

  const activeThreshold = useMemo(
    () => thresholdVersions.find((v) => v.is_active) || thresholdVersions[0] || null,
    [thresholdVersions]
  );

  useEffect(() => {
    if (!activeThreshold) return;
    setRainWaspada(String(activeThreshold.waspada_rain_mm));
    setRainSiaga(String(activeThreshold.siaga_rain_mm));
    setRainAwas(String(activeThreshold.awas_rain_mm));
    setTmaWaspada(String(activeThreshold.waspada_water_cm));
    setTmaSiaga(String(activeThreshold.siaga_water_cm));
    setTmaAwas(String(activeThreshold.awas_water_cm));
  }, [activeThreshold]);

  const createThresholdMutation = useMutation({
    mutationFn: (payload) => createThresholdRequest(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['thresholds', selectedStationCode] });
      setChangeReason('');
      setDpuRef('');
      setBmkgRef('');
      setFeedbackMsg({ type: 'success', text: `Versi ambang baru untuk ${selectedStationCode} berhasil disimpan.` });
    },
    onError: (err) => setFeedbackMsg({ type: 'error', text: err.message }),
  });

  const activateThresholdMutation = useMutation({
    mutationFn: (id) => activateThresholdRequest(id, {}),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['thresholds', selectedStationCode] });
      setFeedbackMsg({
        type: 'success',
        text: `Versi v${res.activated.version_no} kini aktif (versi lama ditandai SUPERSEDED).`,
      });
    },
    onError: (err) => setFeedbackMsg({ type: 'error', text: err.message }),
  });

  const revokeTokenMutation = useMutation({
    mutationFn: (tokenId) => revokeDeviceTokenRequest(tokenId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-device-tokens'] });
      setFeedbackMsg({ type: 'success', text: 'Token perangkat berhasil dicabut.' });
    },
    onError: (err) => setFeedbackMsg({ type: 'error', text: err.message }),
  });

  const rotateSirenMutation = useMutation({
    mutationFn: (sirenId) => rotateSirenTokenRequest(sirenId),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['admin-sirens'] });
      setIssuedTokenBanner({ label: `Token Baru Sirene ${res.siren_id}`, rawToken: res.raw_token });
    },
    onError: (err) => setFeedbackMsg({ type: 'error', text: err.message }),
  });

  const deleteContactMutation = useMutation({
    mutationFn: (contactId) => deleteEmergencyContactRequest(contactId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-emergency-contacts'] });
      setFeedbackMsg({ type: 'success', text: 'Kontak darurat dinonaktifkan.' });
    },
    onError: (err) => setFeedbackMsg({ type: 'error', text: err.message }),
  });

  function formatTmaDisplay(cmVal) {
    const n = Number(cmVal);
    if (Number.isNaN(n)) return '-';
    return tmaUnit === 'm' ? `${(n / 100).toFixed(2)} m` : `${n} cm`;
  }

  function handleUnitChange(nextUnit) {
    setTmaUnit(nextUnit);
  }

  function displayInputTma(cmStr) {
    const num = Number(cmStr);
    if (Number.isNaN(num)) return '';
    return tmaUnit === 'm' ? String(Math.round((num / 100) * 1000) / 1000) : String(num);
  }

  function updateTmaFromInput(valStr, setter) {
    if (valStr === '') {
      setter('0');
      return;
    }
    const num = Number(valStr);
    if (Number.isNaN(num)) return;
    setter(tmaUnit === 'm' ? String(Math.round(num * 100 * 100) / 100) : String(num));
  }

  function handleCreateThreshold(e) {
    e.preventDefault();
    setFeedbackMsg(null);
    createThresholdMutation.mutate({
      station_code: selectedStationCode,
      waspada_rain_mm: Number(rainWaspada),
      siaga_rain_mm: Number(rainSiaga),
      awas_rain_mm: Number(rainAwas),
      waspada_water_cm: Number(tmaWaspada),
      siaga_water_cm: Number(tmaSiaga),
      awas_water_cm: Number(tmaAwas),
      dpu_approval_ref: dpuRef.trim() || null,
      bmkg_approval_ref: bmkgRef.trim() || null,
      change_reason: changeReason.trim(),
      activate_immediately: activateImmediately,
    });
  }

  const tabs = [
    { id: 'ambang', label: 'Batas Ambang Berversi', allowed: true },
    { id: 'das', label: 'DAS & Nagari', allowed: canReadMaster },
    { id: 'titik', label: `Titik Pantau (${stations.length})`, allowed: canReadMaster },
    { id: 'sirene', label: `Sirene (${sirens.length})`, allowed: canReadMaster },
    { id: 'token', label: 'Token Perangkat', allowed: canReadMaster },
    { id: 'kontak', label: 'Kontak Darurat', allowed: canReadMaster },
  ].filter((t) => t.allowed);

  return (
    <div className="flex flex-col gap-gutter-base">
      {/* Navigation Tabs */}
      <section className="bg-surface border border-border rounded-lg px-gutter-base pt-gutter-md">
        <div className="flex flex-wrap items-center gap-gutter-lg" role="tablist">
          {tabs.map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setActiveTab(tab.id)}
                className={`pb-gutter-md border-b-2 transition-colors ${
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

      {/* One-time Raw Token Display Banner */}
      {issuedTokenBanner && (
        <div className="p-gutter-base bg-surface border-2 border-secondary rounded-lg flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="font-label text-label-md text-secondary-ink">
              {issuedTokenBanner.label} — Simpan Sekarang (Hanya Ditampilkan Sekali!)
            </span>
            <button
              type="button"
              onClick={() => setIssuedTokenBanner(null)}
              className="font-label text-label-sm text-muted hover:text-primary"
            >
              Tutup
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <code className="flex-1 p-2 bg-canvas border border-border rounded-sm font-mono text-mono-code text-primary break-all">
              {issuedTokenBanner.rawToken}
            </code>
            <button
              type="button"
              onClick={() => navigator.clipboard?.writeText(issuedTokenBanner.rawToken)}
              className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary"
            >
              Salin Token
            </button>
          </div>
        </div>
      )}

      {/* TAB 1: BATAS AMBANG BERVERSI */}
      {activeTab === 'ambang' && (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-base items-stretch">
          <article className="lg:col-span-5 bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between gap-gutter-sm pb-gutter-md border-b border-border">
              <div>
                <h2 className="font-headline text-headline-card text-primary">Daftar Stasiun Pantau</h2>
                <p className="font-body text-body-sm text-muted">Pilih stasiun untuk melihat atau mengubah versi ambang</p>
              </div>
              <span className="px-gutter-sm py-1 bg-canvas border border-border rounded-sm font-label text-label-sm text-primary tabular-nums">
                {filteredStations.length} Titik
              </span>
            </div>

            <input
              type="search"
              value={stationSearch}
              onChange={(e) => setStationSearch(e.target.value)}
              placeholder="Cari kode/nama stasiun..."
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-canvas font-body text-body-sm text-primary"
            />

            <div className="flex flex-wrap items-center gap-1.5">
              {[
                { id: '', label: 'Semua' },
                { id: 'DAS1', label: 'DAS 1' },
                { id: 'DAS2', label: 'DAS 2' },
                { id: 'DAS3', label: 'DAS 3' },
              ].map((btn) => (
                <button
                  key={btn.id || 'ALL'}
                  type="button"
                  onClick={() => setDasFilter(btn.id)}
                  className={`px-2.5 py-1 rounded-sm border font-label text-label-sm ${
                    dasFilter === btn.id
                      ? 'border-primary bg-primary text-on-primary'
                      : 'border-border bg-surface text-primary hover:bg-canvas'
                  }`}
                >
                  {btn.label}
                </button>
              ))}
            </div>

            <div className="flex flex-col gap-gutter-xs max-h-[460px] overflow-y-auto">
              {filteredStations.map((st) => {
                const selected = st.station_code === selectedStationCode;
                return (
                  <button
                    key={st.station_code}
                    type="button"
                    onClick={() => setSelectedStationCode(st.station_code)}
                    className={`text-left rounded p-gutter-sm flex items-center justify-between gap-2 transition-colors ${
                      selected
                        ? 'border-2 border-primary bg-canvas'
                        : 'border border-border bg-surface hover:bg-canvas'
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="font-mono text-mono-code text-primary">{st.station_code}</div>
                      <div className="font-body text-body-sm text-muted truncate">
                        {st.station_name} · {st.position_zone}
                      </div>
                    </div>
                    <span className="px-1.5 py-0.5 bg-canvas border border-border rounded-sm font-mono text-mono-code text-primary shrink-0">
                      {st.das_id}
                    </span>
                  </button>
                );
              })}
            </div>
          </article>

          <article className="lg:col-span-7 bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            <div className="flex flex-wrap items-center justify-between gap-gutter-sm pb-gutter-md border-b border-border">
              <div>
                <h2 className="font-headline text-headline-card text-primary">
                  Ambang Batas — {selectedStationCode}
                </h2>
                <p className="font-body text-body-sm text-muted">
                  Konfigurasi nilai ambang curah hujan dan tinggi muka air berversi
                </p>
              </div>
              <div className="inline-flex border border-border rounded-sm overflow-hidden">
                {['cm', 'm'].map((u) => (
                  <button
                    key={u}
                    type="button"
                    onClick={() => handleUnitChange(u)}
                    className={`h-8 px-gutter-sm font-label text-label-sm ${
                      tmaUnit === u ? 'bg-primary text-on-primary' : 'bg-surface text-primary hover:bg-canvas'
                    }`}
                  >
                    {u}
                  </button>
                ))}
              </div>
            </div>

            {isAdmin && (
              <form onSubmit={handleCreateThreshold} className="bg-canvas border border-border rounded p-gutter-md flex flex-col gap-gutter-sm">
                <div className="grid grid-cols-1 md:grid-cols-3 gap-gutter-sm">
                  <div className="bg-surface border border-border rounded-sm p-gutter-sm flex flex-col gap-1.5">
                    <span className="w-fit px-1.5 py-0.5 bg-waspada text-on-waspada rounded-sm font-label text-label-sm uppercase">WASPADA</span>
                    <label className="font-label text-label-sm text-muted">Hujan (mm/jam)</label>
                    <input type="number" step="0.01" min="0" value={rainWaspada} onChange={(e) => setRainWaspada(e.target.value)} className="h-8 px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
                    <label className="font-label text-label-sm text-muted">TMA ({tmaUnit})</label>
                    <input type="number" step="0.01" min="0" value={displayInputTma(tmaWaspada)} onChange={(e) => updateTmaFromInput(e.target.value, setTmaWaspada)} className="h-8 px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
                  </div>
                  <div className="bg-surface border border-border rounded-sm p-gutter-sm flex flex-col gap-1.5">
                    <span className="w-fit px-1.5 py-0.5 bg-siaga text-on-siaga rounded-sm font-label text-label-sm uppercase">SIAGA</span>
                    <label className="font-label text-label-sm text-muted">Hujan (mm/jam)</label>
                    <input type="number" step="0.01" min="0" value={rainSiaga} onChange={(e) => setRainSiaga(e.target.value)} className="h-8 px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
                    <label className="font-label text-label-sm text-muted">TMA ({tmaUnit})</label>
                    <input type="number" step="0.01" min="0" value={displayInputTma(tmaSiaga)} onChange={(e) => updateTmaFromInput(e.target.value, setTmaSiaga)} className="h-8 px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
                  </div>
                  <div className="bg-surface border border-border rounded-sm p-gutter-sm flex flex-col gap-1.5">
                    <span className="w-fit px-1.5 py-0.5 bg-awas text-awas-foreground rounded-sm font-label text-label-sm uppercase">AWAS</span>
                    <label className="font-label text-label-sm text-muted">Hujan (mm/jam)</label>
                    <input type="number" step="0.01" min="0" value={rainAwas} onChange={(e) => setRainAwas(e.target.value)} className="h-8 px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
                    <label className="font-label text-label-sm text-muted">TMA ({tmaUnit})</label>
                    <input type="number" step="0.01" min="0" value={displayInputTma(tmaAwas)} onChange={(e) => updateTmaFromInput(e.target.value, setTmaAwas)} className="h-8 px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
                  <input value={dpuRef} onChange={(e) => setDpuRef(e.target.value)} placeholder="Ref Persetujuan DPU (opsional)" className="h-8 px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary" />
                  <input value={bmkgRef} onChange={(e) => setBmkgRef(e.target.value)} placeholder="Ref Persetujuan BMKG (opsional)" className="h-8 px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary" />
                </div>

                <div className="flex flex-wrap items-center gap-gutter-sm">
                  <input required value={changeReason} onChange={(e) => setChangeReason(e.target.value)} placeholder="Alasan perubahan (wajib)..." className="flex-1 min-w-[200px] h-8 px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary" />
                  <label className="inline-flex items-center gap-1.5 font-body text-body-sm text-primary">
                    <input type="checkbox" checked={activateImmediately} onChange={(e) => setActivateImmediately(e.target.checked)} />
                    <span>Aktifkan langsung</span>
                  </label>
                  <button type="submit" disabled={createThresholdMutation.isPending} className="h-8 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary">
                    {createThresholdMutation.isPending ? 'Menyimpan...' : 'Simpan Versi Baru'}
                  </button>
                </div>
              </form>
            )}

            <div className="w-full border border-border rounded overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead className="bg-canvas border-b border-border">
                  <tr>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Versi</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Status</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Hujan (W/S/A)</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">TMA (W/S/A)</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Alasan</th>
                    {isAdmin && <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Aksi</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle bg-surface">
                  {thresholdVersions.map((v) => (
                    <tr key={v.threshold_version_id} className="hover:bg-canvas">
                      <td className="px-gutter-sm py-2 font-mono text-mono-code text-primary">v{v.version_no}</td>
                      <td className="px-gutter-sm py-2">
                        <span className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${APPROVAL_BADGE_CLASS[v.approval_status] || 'bg-canvas'}`}>
                          {v.approval_status}
                        </span>
                      </td>
                      <td className="px-gutter-sm py-2 font-mono text-mono-code text-muted tabular-nums">
                        {v.waspada_rain_mm}/{v.siaga_rain_mm}/{v.awas_rain_mm} mm
                      </td>
                      <td className="px-gutter-sm py-2 font-mono text-mono-code text-primary tabular-nums">
                        {formatTmaDisplay(v.waspada_water_cm)} / {formatTmaDisplay(v.siaga_water_cm)} / {formatTmaDisplay(v.awas_water_cm)}
                      </td>
                      <td className="px-gutter-sm py-2 font-body text-body-sm text-primary">
                        <div>{v.change_reason}</div>
                        {(v.dpu_approval_ref || v.bmkg_approval_ref) && (
                          <div className="font-mono text-label-sm text-muted">
                            {v.dpu_approval_ref ? `DPU: ${v.dpu_approval_ref}` : ''} {v.bmkg_approval_ref ? `BMKG: ${v.bmkg_approval_ref}` : ''}
                          </div>
                        )}
                      </td>
                      {isAdmin && (
                        <td className="px-gutter-sm py-2">
                          {!v.is_active ? (
                            <button
                              type="button"
                              onClick={() => activateThresholdMutation.mutate(v.threshold_version_id)}
                              className="h-7 px-2 bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
                            >
                              Aktifkan
                            </button>
                          ) : (
                            <span className="font-label text-label-sm text-secondary-ink">AKTIF</span>
                          )}
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </article>
        </section>
      )}

      {/* TAB 2: DAS & NAGARI */}
      {activeTab === 'das' && canReadMaster && (
        <div className="flex flex-col gap-gutter-base">
          <section className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between gap-2 pb-gutter-sm border-b border-border">
              <h2 className="font-headline text-headline-card text-primary">Daerah Aliran Sungai ({dasList.length} DAS)</h2>
              {isAdmin && (
                <button type="button" onClick={() => setDasModal({ mode: 'create' })} className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary">
                  + Tambah DAS
                </button>
              )}
            </div>
            <div className="w-full border border-border rounded overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead className="bg-canvas border-b border-border">
                  <tr>
                    <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Kode</th>
                    <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Nama DAS</th>
                    <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Slug</th>
                    <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Status</th>
                    {isAdmin && <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Aksi</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle bg-surface">
                  {dasList.map((d) => (
                    <tr key={d.das_id} className="hover:bg-canvas">
                      <td className="px-gutter-md py-2 font-mono text-mono-code text-primary">{d.das_id}</td>
                      <td className="px-gutter-md py-2 font-body text-body-sm text-primary">{d.das_name}</td>
                      <td className="px-gutter-md py-2 font-mono text-mono-code text-muted">{d.url_slug}</td>
                      <td className="px-gutter-md py-2">
                        <span className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${d.is_active ? 'bg-secondary text-on-secondary' : 'bg-canvas text-muted'}`}>
                          {d.is_active ? 'AKTIF' : 'NONAKTIF'}
                        </span>
                      </td>
                      {isAdmin && (
                        <td className="px-gutter-md py-2">
                          <button type="button" onClick={() => setDasModal({ mode: 'edit', das: d })} className="h-7 px-2 border border-border rounded-sm font-label text-label-sm text-primary hover:bg-canvas">Edit</button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between gap-2 pb-gutter-sm border-b border-border">
              <h2 className="font-headline text-headline-card text-primary">Daftar Nagari ({nagaris.length})</h2>
              {isAdmin && (
                <button type="button" onClick={() => setNagariModal({ mode: 'create' })} className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary">
                  + Tambah Nagari
                </button>
              )}
            </div>
            <div className="w-full border border-border rounded overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead className="bg-canvas border-b border-border">
                  <tr>
                    <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Kode</th>
                    <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">DAS</th>
                    <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Nama Nagari & Slug</th>
                    <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Kecamatan</th>
                    <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Cluster</th>
                    {isAdmin && <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Aksi</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle bg-surface">
                  {nagaris.map((n) => (
                    <tr key={n.nagari_id} className="hover:bg-canvas">
                      <td className="px-gutter-md py-2 font-mono text-mono-code text-primary">{n.nagari_id}</td>
                      <td className="px-gutter-md py-2 font-mono text-mono-code text-primary">{n.das_id}</td>
                      <td className="px-gutter-md py-2">
                        <div className="font-body text-body-sm text-primary">{n.nagari_name}</div>
                        <div className="font-mono text-label-sm text-muted">/{n.slug}</div>
                      </td>
                      <td className="px-gutter-md py-2 font-body text-body-sm text-primary">{n.district_name}</td>
                      <td className="px-gutter-md py-2 font-mono text-mono-code text-primary">Cluster {n.pilot_cluster}</td>
                      {isAdmin && (
                        <td className="px-gutter-md py-2">
                          <button type="button" onClick={() => setNagariModal({ mode: 'edit', nagari: n })} className="h-7 px-2 border border-border rounded-sm font-label text-label-sm text-primary hover:bg-canvas">Edit</button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {/* TAB 3: TITIK PANTAU */}
      {activeTab === 'titik' && canReadMaster && (
        <section className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-gutter-sm border-b border-border">
            <h2 className="font-headline text-headline-card text-primary">Master Titik Pantau Telemetri ({stations.length})</h2>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() =>
                  downloadCsvRows(
                    'titik_pantau_siagadas.csv',
                    ['station_code', 'das_id', 'nagari_id', 'station_name', 'position_zone', 'latitude', 'longitude', 'health_status'],
                    stations.map((s) => [s.station_code, s.das_id, s.nagari_id, s.station_name, s.position_zone, s.latitude, s.longitude, s.health_status])
                  )
                }
                className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
              >
                Ekspor CSV
              </button>
              {isAdmin && (
                <button type="button" onClick={() => setStationModal({ mode: 'create' })} className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary">
                  + Tambah Titik Pantau
                </button>
              )}
            </div>
          </div>
          <div className="w-full border border-border rounded overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead className="bg-canvas border-b border-border">
                <tr>
                  <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Kode</th>
                  <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Nama Stasiun & Wilayah</th>
                  <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Koordinat</th>
                  <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Zona</th>
                  <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Kesehatan</th>
                  {isAdmin && <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Aksi</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle bg-surface">
                {stations.map((s) => (
                  <tr key={s.station_code} className="hover:bg-canvas">
                    <td className="px-gutter-sm py-2 font-mono text-mono-code text-primary">{s.station_code}</td>
                    <td className="px-gutter-sm py-2">
                      <div className="font-body text-body-sm text-primary">{s.station_name}</div>
                      <div className="font-body text-body-sm text-muted">{s.das_id} · {s.nagari_id}</div>
                    </td>
                    <td className="px-gutter-sm py-2 font-mono text-mono-code text-muted tabular-nums">{Number(s.latitude).toFixed(4)}, {Number(s.longitude).toFixed(4)}</td>
                    <td className="px-gutter-sm py-2 font-label text-label-sm text-primary">{s.position_zone}</td>
                    <td className="px-gutter-sm py-2 font-label text-label-sm text-primary">{s.health_status}</td>
                    {isAdmin && (
                      <td className="px-gutter-sm py-2">
                        <button type="button" onClick={() => setStationModal({ mode: 'edit', station: s })} className="h-7 px-2 border border-border rounded-sm font-label text-label-sm text-primary hover:bg-canvas">Edit</button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB 4: SIRENE */}
      {activeTab === 'sirene' && canReadMaster && (
        <section className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-gutter-sm border-b border-border">
            <h2 className="font-headline text-headline-card text-primary">Master Unit Sirene ({sirens.length})</h2>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() =>
                  downloadCsvRows(
                    'sirene_siagadas.csv',
                    ['siren_id', 'nagari_id', 'siren_name', 'siren_type', 'online_status', 'latitude', 'longitude'],
                    sirens.map((s) => [s.siren_id, s.nagari_id, s.siren_name, s.siren_type, s.online_status, s.latitude, s.longitude])
                  )
                }
                className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
              >
                Ekspor CSV
              </button>
              {isAdmin && (
                <button type="button" onClick={() => setSirenModal({ mode: 'create' })} className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary">
                  + Tambah Sirene
                </button>
              )}
            </div>
          </div>
          <div className="w-full border border-border rounded overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead className="bg-canvas border-b border-border">
                <tr>
                  <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Kode</th>
                  <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Nama & Nagari</th>
                  <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Tipe</th>
                  <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Status</th>
                  {isAdmin && <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Aksi</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle bg-surface">
                {sirens.map((sr) => (
                  <tr key={sr.siren_id} className="hover:bg-canvas">
                    <td className="px-gutter-sm py-2 font-mono text-mono-code text-primary">{sr.siren_id}</td>
                    <td className="px-gutter-sm py-2">
                      <div className="font-body text-body-sm text-primary">{sr.siren_name}</div>
                      <div className="font-body text-body-sm text-muted">{sr.nagari_id} · {sr.das_id}</div>
                    </td>
                    <td className="px-gutter-sm py-2 font-label text-label-sm text-primary">{sr.siren_type}</td>
                    <td className="px-gutter-sm py-2">
                      <span className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${sr.online_status === 'ONLINE' ? 'bg-secondary text-on-secondary' : 'bg-awas text-awas-foreground'}`}>
                        {sr.online_status}
                      </span>
                    </td>
                    {isAdmin && (
                      <td className="px-gutter-sm py-2 flex items-center gap-1.5">
                        <button type="button" onClick={() => setSirenModal({ mode: 'edit', siren: sr })} className="h-7 px-2 border border-border rounded-sm font-label text-label-sm text-primary hover:bg-canvas">Edit</button>
                        <button type="button" onClick={() => rotateSirenMutation.mutate(sr.siren_id)} className="h-7 px-2 border border-border rounded-sm font-label text-label-sm text-primary hover:bg-canvas">Rotasi Token</button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB 5: TOKEN PERANGKAT */}
      {activeTab === 'token' && canReadMaster && (
        <section className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-gutter-sm border-b border-border">
            <div>
              <h2 className="font-headline text-headline-card text-primary">Token Autentikasi Perangkat (t_device_token)</h2>
              <p className="font-body text-body-sm text-muted">Token mentah hanya ditampilkan sekali saat diterbitkan; pencabutan berlaku seketika.</p>
            </div>
            {isAdmin && (
              <button type="button" onClick={() => setShowTokenModal(true)} className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary">
                Terbitkan Token Baru
              </button>
            )}
          </div>
          <div className="w-full border border-border rounded overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead className="bg-canvas border-b border-border">
                <tr>
                  <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Titik Pantau</th>
                  <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Label Token</th>
                  <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Hash Preview</th>
                  <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Status</th>
                  {isAdmin && <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Aksi</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle bg-surface">
                {tokens.map((tok) => (
                  <tr key={tok.token_id} className="hover:bg-canvas">
                    <td className="px-gutter-md py-2 font-mono text-mono-code text-primary">{tok.station_code}</td>
                    <td className="px-gutter-md py-2 font-body text-body-sm text-primary">{tok.token_label || `Token #${tok.token_id}`}</td>
                    <td className="px-gutter-md py-2 font-mono text-mono-code text-muted">{tok.token_hash_preview}</td>
                    <td className="px-gutter-md py-2">
                      <span className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${tok.is_active ? 'bg-secondary text-on-secondary' : 'bg-canvas border border-border text-muted'}`}>
                        {tok.is_active ? 'AKTIF' : 'DICABUT'}
                      </span>
                    </td>
                    {isAdmin && (
                      <td className="px-gutter-md py-2">
                        {tok.is_active ? (
                          <button type="button" onClick={() => revokeTokenMutation.mutate(tok.token_id)} className="px-2.5 py-1 border border-border bg-surface rounded-sm font-label text-label-sm text-awas-ink hover:bg-canvas">
                            Cabut Token
                          </button>
                        ) : (
                          <span className="font-body text-body-sm text-muted">Nonaktif</span>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB 6: KONTAK DARURAT */}
      {activeTab === 'kontak' && canReadMaster && (
        <section className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
          <div className="flex items-center justify-between gap-2 pb-gutter-sm border-b border-border">
            <h2 className="font-headline text-headline-card text-primary">Kontak Hotline Darurat ({contacts.length})</h2>
            {isAdmin && (
              <button type="button" onClick={() => setContactModal({ mode: 'create' })} className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary">
                + Tambah Kontak
              </button>
            )}
          </div>
          <div className="w-full border border-border rounded overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead className="bg-canvas border-b border-border">
                <tr>
                  <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Urutan</th>
                  <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Label Posko</th>
                  <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">No. Telepon</th>
                  <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Kategori & Cakupan</th>
                  {isAdmin && <th className="px-gutter-md py-2 font-label text-label-sm uppercase text-primary">Aksi</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle bg-surface">
                {contacts.map((c) => (
                  <tr key={c.contact_id} className="hover:bg-canvas">
                    <td className="px-gutter-md py-2 font-mono text-mono-code text-muted">{c.display_order}</td>
                    <td className="px-gutter-md py-2 font-body text-body-sm text-primary">{c.label}</td>
                    <td className="px-gutter-md py-2 font-mono text-mono-code text-primary">{c.phone_number}</td>
                    <td className="px-gutter-md py-2 font-body text-body-sm text-muted">
                      {c.category} · {c.nagari_id || c.das_id || 'Global'}
                    </td>
                    {isAdmin && (
                      <td className="px-gutter-md py-2 flex items-center gap-1.5">
                        <button type="button" onClick={() => setContactModal({ mode: 'edit', contact: c })} className="h-7 px-2 border border-border rounded-sm font-label text-label-sm text-primary hover:bg-canvas">Edit</button>
                        {c.is_active && (
                          <button type="button" onClick={() => deleteContactMutation.mutate(c.contact_id)} className="h-7 px-2 border border-border rounded-sm font-label text-label-sm text-awas-ink hover:bg-canvas">Nonaktifkan</button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Modals */}
      {dasModal && <DasModal das={dasModal.das} onClose={() => setDasModal(null)} />}
      {nagariModal && <NagariModal nagari={nagariModal.nagari} dasList={dasList} onClose={() => setNagariModal(null)} />}
      {stationModal && <StationModal station={stationModal.station} dasList={dasList} nagaris={nagaris} onClose={() => setStationModal(null)} />}
      {sirenModal && (
        <SirenModal
          siren={sirenModal.siren}
          nagaris={nagaris}
          onIssuedToken={(info) => setIssuedTokenBanner(info)}
          onClose={() => setSirenModal(null)}
        />
      )}
      {showTokenModal && (
        <DeviceTokenModal
          stations={stations}
          onIssuedToken={(info) => setIssuedTokenBanner(info)}
          onClose={() => setShowTokenModal(false)}
        />
      )}
      {contactModal && (
        <EmergencyContactModal
          contact={contactModal.contact}
          dasList={dasList}
          nagaris={nagaris}
          onClose={() => setContactModal(null)}
        />
      )}
    </div>
  );
}
