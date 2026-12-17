import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  createDasRequest,
  createEmergencyContactRequest,
  createNagariRequest,
  createSirenRequest,
  createStationRequest,
  issueDeviceTokenRequest,
  updateDasRequest,
  updateEmergencyContactRequest,
  updateNagariRequest,
  updateSirenRequest,
  updateStationRequest,
} from '../lib/api';

function ModalBox({ title, subtitle, onClose, children }) {
  return (
    <div className="fixed inset-0 z-50 bg-primary/40 flex items-center justify-center p-gutter-base">
      <div className="w-full max-w-xl bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md max-h-[90vh] overflow-y-auto">
        <div className="flex items-start justify-between gap-gutter-sm pb-gutter-sm border-b border-border">
          <div>
            <h3 className="font-headline text-headline-card text-primary">{title}</h3>
            {subtitle && <p className="font-body text-body-sm text-muted mt-0.5">{subtitle}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Tutup modal"
            className="h-8 w-8 bg-surface text-primary border border-border rounded-sm inline-flex items-center justify-center hover:bg-canvas"
          >
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
              close
            </span>
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function DasModal({ das = null, onClose }) {
  const queryClient = useQueryClient();
  const isEdit = Boolean(das);
  const [dasId, setDasId] = useState(das?.das_id || '');
  const [dasName, setDasName] = useState(das?.das_name || '');
  const [urlSlug, setUrlSlug] = useState(das?.url_slug || '');
  const [description, setDescription] = useState(das?.description || '');
  const [isActive, setIsActive] = useState(das?.is_active ?? true);
  const [errorMsg, setErrorMsg] = useState('');

  const mutation = useMutation({
    mutationFn: (payload) => (isEdit ? updateDasRequest(das.das_id, payload) : createDasRequest(payload)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-das'] });
      onClose();
    },
    onError: (err) => setErrorMsg(err.message),
  });

  function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');
    mutation.mutate(
      isEdit
        ? { das_name: dasName, url_slug: urlSlug, description: description || null, is_active: isActive }
        : { das_id: dasId, das_name: dasName, url_slug: urlSlug, description: description || null, is_active: isActive }
    );
  }

  return (
    <ModalBox title={isEdit ? `Edit DAS ${das.das_id}` : 'Tambah Daerah Aliran Sungai (DAS)'} onClose={onClose}>
      <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-sm">
        {errorMsg && <div className="p-2 bg-awas/10 border border-awas rounded-sm text-body-sm text-awas-ink">{errorMsg}</div>}
        <div className="grid grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Kode DAS *</label>
            <input required disabled={isEdit} value={dasId} onChange={(e) => setDasId(e.target.value)} placeholder="DAS4" className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary disabled:bg-canvas" />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">URL Slug *</label>
            <input required value={urlSlug} onChange={(e) => setUrlSlug(e.target.value)} placeholder="das4" className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
          </div>
        </div>
        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Nama DAS *</label>
          <input required value={dasName} onChange={(e) => setDasName(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary" />
        </div>
        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Deskripsi</label>
          <textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} className="w-full p-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary" />
        </div>
        <label className="inline-flex items-center gap-2 font-body text-body-sm text-primary">
          <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} />
          <span>DAS Aktif</span>
        </label>
        <div className="flex justify-end gap-2 pt-2 border-t border-border">
          <button type="button" onClick={onClose} className="h-9 px-gutter-md bg-surface border border-border rounded-sm font-label text-label-md text-primary">Batal</button>
          <button type="submit" disabled={mutation.isPending} className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md">{mutation.isPending ? 'Menyimpan...' : 'Simpan'}</button>
        </div>
      </form>
    </ModalBox>
  );
}

export function NagariModal({ nagari = null, dasList = [], onClose }) {
  const queryClient = useQueryClient();
  const isEdit = Boolean(nagari);
  const [nagariId, setNagariId] = useState(nagari?.nagari_id || '');
  const [dasId, setDasId] = useState(nagari?.das_id || dasList[0]?.das_id || 'DAS1');
  const [nagariName, setNagariName] = useState(nagari?.nagari_name || '');
  const [slug, setSlug] = useState(nagari?.slug || '');
  const [districtName, setDistrictName] = useState(nagari?.district_name || '');
  const [pilotCluster, setPilotCluster] = useState(String(nagari?.pilot_cluster || 1));
  const [isActive, setIsActive] = useState(nagari?.is_active ?? true);
  const [errorMsg, setErrorMsg] = useState('');

  const mutation = useMutation({
    mutationFn: (payload) => (isEdit ? updateNagariRequest(nagari.nagari_id, payload) : createNagariRequest(payload)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-nagaris'] });
      onClose();
    },
    onError: (err) => setErrorMsg(err.message),
  });

  function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');
    const base = {
      das_id: dasId,
      nagari_name: nagariName,
      slug,
      district_name: districtName,
      pilot_cluster: Number(pilotCluster),
      is_active: isActive,
    };
    mutation.mutate(isEdit ? base : { nagari_id: nagariId, ...base });
  }

  return (
    <ModalBox title={isEdit ? `Edit Nagari ${nagari.nagari_id}` : 'Tambah Nagari'} onClose={onClose}>
      <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-sm">
        {errorMsg && <div className="p-2 bg-awas/10 border border-awas rounded-sm text-body-sm text-awas-ink">{errorMsg}</div>}
        <div className="grid grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Kode Nagari *</label>
            <input required disabled={isEdit} value={nagariId} onChange={(e) => setNagariId(e.target.value)} placeholder="NGR-19" className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary disabled:bg-canvas" />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">DAS *</label>
            <select value={dasId} onChange={(e) => setDasId(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary">
              {dasList.map((d) => (
                <option key={d.das_id} value={d.das_id}>{d.das_id} · {d.das_name}</option>
              ))}
            </select>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Nama Nagari *</label>
            <input required value={nagariName} onChange={(e) => setNagariName(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary" />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Slug Publik *</label>
            <input required value={slug} onChange={(e) => setSlug(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
          </div>
        </div>
        <div className="grid grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Kecamatan *</label>
            <input required value={districtName} onChange={(e) => setDistrictName(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary" />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Pilot Cluster (1-3)</label>
            <select value={pilotCluster} onChange={(e) => setPilotCluster(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary">
              <option value="1">Cluster 1</option>
              <option value="2">Cluster 2</option>
              <option value="3">Cluster 3</option>
            </select>
          </div>
        </div>
        <label className="inline-flex items-center gap-2 font-body text-body-sm text-primary">
          <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} />
          <span>Nagari Aktif</span>
        </label>
        <div className="flex justify-end gap-2 pt-2 border-t border-border">
          <button type="button" onClick={onClose} className="h-9 px-gutter-md bg-surface border border-border rounded-sm font-label text-label-md text-primary">Batal</button>
          <button type="submit" disabled={mutation.isPending} className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md">{mutation.isPending ? 'Menyimpan...' : 'Simpan'}</button>
        </div>
      </form>
    </ModalBox>
  );
}

export function StationModal({ station = null, dasList = [], nagaris = [], onClose }) {
  const queryClient = useQueryClient();
  const isEdit = Boolean(station);
  const [stationCode, setStationCode] = useState(station?.station_code || '');
  const [dasId, setDasId] = useState(station?.das_id || dasList[0]?.das_id || 'DAS1');
  const [nagariId, setNagariId] = useState(station?.nagari_id || nagaris[0]?.nagari_id || 'NGR-01');
  const [stationName, setStationName] = useState(station?.station_name || '');
  const [positionZone, setPositionZone] = useState(station?.position_zone || 'HULU');
  const [pilotCluster, setPilotCluster] = useState(String(station?.pilot_cluster || 1));
  const [latitude, setLatitude] = useState(station?.latitude != null ? String(station.latitude) : '-0.950000');
  const [longitude, setLongitude] = useState(station?.longitude != null ? String(station.longitude) : '100.460000');
  const [isActive, setIsActive] = useState(station?.is_active ?? true);
  const [errorMsg, setErrorMsg] = useState('');

  const mutation = useMutation({
    mutationFn: (payload) => (isEdit ? updateStationRequest(station.station_code, payload) : createStationRequest(payload)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-stations'] });
      onClose();
    },
    onError: (err) => setErrorMsg(err.message),
  });

  function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');
    const base = {
      das_id: dasId,
      nagari_id: nagariId,
      station_name: stationName,
      position_zone: positionZone,
      pilot_cluster: Number(pilotCluster),
      latitude: Number(latitude),
      longitude: Number(longitude),
      is_active: isActive,
    };
    mutation.mutate(isEdit ? base : { station_code: stationCode, ...base });
  }

  return (
    <ModalBox title={isEdit ? `Edit Titik Pantau ${station.station_code}` : 'Tambah Titik Pantau'} onClose={onClose}>
      <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-sm">
        {errorMsg && <div className="p-2 bg-awas/10 border border-awas rounded-sm text-body-sm text-awas-ink">{errorMsg}</div>}
        <div className="grid grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Kode Stasiun *</label>
            <input required disabled={isEdit} value={stationCode} onChange={(e) => setStationCode(e.target.value)} placeholder="DAS1-T15" className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary disabled:bg-canvas" />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Zona *</label>
            <select value={positionZone} onChange={(e) => setPositionZone(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary">
              <option value="HULU">HULU</option>
              <option value="TENGAH">TENGAH</option>
              <option value="HILIR">HILIR</option>
            </select>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">DAS</label>
            <select value={dasId} onChange={(e) => setDasId(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary">
              {dasList.map((d) => <option key={d.das_id} value={d.das_id}>{d.das_id}</option>)}
            </select>
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Nagari</label>
            <select value={nagariId} onChange={(e) => setNagariId(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary">
              {nagaris.filter((n) => !dasId || n.das_id === dasId).map((n) => <option key={n.nagari_id} value={n.nagari_id}>{n.nagari_id} · {n.nagari_name}</option>)}
            </select>
          </div>
        </div>
        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Nama Stasiun *</label>
          <input required value={stationName} onChange={(e) => setStationName(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary" />
        </div>
        <div className="grid grid-cols-3 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Latitude *</label>
            <input required type="number" step="0.000001" value={latitude} onChange={(e) => setLatitude(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Longitude *</label>
            <input required type="number" step="0.000001" value={longitude} onChange={(e) => setLongitude(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Cluster</label>
            <input type="number" min="1" max="3" value={pilotCluster} onChange={(e) => setPilotCluster(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
          </div>
        </div>
        <label className="inline-flex items-center gap-2 font-body text-body-sm text-primary">
          <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} />
          <span>Titik Pantau Aktif</span>
        </label>
        <div className="flex justify-end gap-2 pt-2 border-t border-border">
          <button type="button" onClick={onClose} className="h-9 px-gutter-md bg-surface border border-border rounded-sm font-label text-label-md text-primary">Batal</button>
          <button type="submit" disabled={mutation.isPending} className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md">{mutation.isPending ? 'Menyimpan...' : 'Simpan'}</button>
        </div>
      </form>
    </ModalBox>
  );
}

export function SirenModal({ siren = null, nagaris = [], onIssuedToken, onClose }) {
  const queryClient = useQueryClient();
  const isEdit = Boolean(siren);
  const [sirenId, setSirenId] = useState(siren?.siren_id || '');
  const [nagariId, setNagariId] = useState(siren?.nagari_id || nagaris[0]?.nagari_id || 'NGR-01');
  const [sirenName, setSirenName] = useState(siren?.siren_name || '');
  const [sirenType, setSirenType] = useState(siren?.siren_type || 'WEB_SIRENE');
  const [latitude, setLatitude] = useState(siren?.latitude != null ? String(siren.latitude) : '-0.955900');
  const [longitude, setLongitude] = useState(siren?.longitude != null ? String(siren.longitude) : '100.459800');
  const [powerSource, setPowerSource] = useState(siren?.power_source || 'PLN_SOLAR');
  const [isActive, setIsActive] = useState(siren?.is_active ?? true);
  const [errorMsg, setErrorMsg] = useState('');

  const mutation = useMutation({
    mutationFn: (payload) => (isEdit ? updateSirenRequest(siren.siren_id, payload) : createSirenRequest(payload)),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['admin-sirens'] });
      if (res?.raw_token && onIssuedToken) {
        onIssuedToken({ label: `Token Sirene ${res.siren_id}`, rawToken: res.raw_token });
      }
      onClose();
    },
    onError: (err) => setErrorMsg(err.message),
  });

  function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');
    const base = {
      nagari_id: nagariId,
      siren_name: sirenName,
      siren_type: sirenType,
      latitude: Number(latitude),
      longitude: Number(longitude),
      power_source: powerSource || null,
      is_active: isActive,
    };
    mutation.mutate(isEdit ? base : { siren_id: sirenId, issue_token: true, ...base });
  }

  return (
    <ModalBox title={isEdit ? `Edit Sirene ${siren.siren_id}` : 'Tambah Unit Sirene'} onClose={onClose}>
      <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-sm">
        {errorMsg && <div className="p-2 bg-awas/10 border border-awas rounded-sm text-body-sm text-awas-ink">{errorMsg}</div>}
        <div className="grid grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Kode Sirene *</label>
            <input required disabled={isEdit} value={sirenId} onChange={(e) => setSirenId(e.target.value)} placeholder="SRN-19" className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary disabled:bg-canvas" />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Nagari *</label>
            <select value={nagariId} onChange={(e) => setNagariId(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary">
              {nagaris.map((n) => <option key={n.nagari_id} value={n.nagari_id}>{n.nagari_id} · {n.nagari_name}</option>)}
            </select>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Nama Unit *</label>
            <input required value={sirenName} onChange={(e) => setSirenName(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary" />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Tipe Perangkat</label>
            <select value={sirenType} onChange={(e) => setSirenType(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary">
              <option value="WEB_SIRENE">WEB_SIRENE</option>
              <option value="SIRENE_FISIK">SIRENE_FISIK</option>
              <option value="PENGERAS_SUARA">PENGERAS_SUARA</option>
            </select>
          </div>
        </div>
        <div className="grid grid-cols-3 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Latitude *</label>
            <input required type="number" step="0.000001" value={latitude} onChange={(e) => setLatitude(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Longitude *</label>
            <input required type="number" step="0.000001" value={longitude} onChange={(e) => setLongitude(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Sumber Daya</label>
            <input value={powerSource} onChange={(e) => setPowerSource(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary" />
          </div>
        </div>
        <label className="inline-flex items-center gap-2 font-body text-body-sm text-primary">
          <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} />
          <span>Unit Sirene Aktif</span>
        </label>
        <div className="flex justify-end gap-2 pt-2 border-t border-border">
          <button type="button" onClick={onClose} className="h-9 px-gutter-md bg-surface border border-border rounded-sm font-label text-label-md text-primary">Batal</button>
          <button type="submit" disabled={mutation.isPending} className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md">{mutation.isPending ? 'Menyimpan...' : 'Simpan'}</button>
        </div>
      </form>
    </ModalBox>
  );
}

export function DeviceTokenModal({ stations = [], onIssuedToken, onClose }) {
  const queryClient = useQueryClient();
  const [stationCode, setStationCode] = useState(stations[0]?.station_code || 'DAS1-T01');
  const [tokenLabel, setTokenLabel] = useState('');
  const [revokeExisting, setRevokeExisting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const mutation = useMutation({
    mutationFn: (payload) => issueDeviceTokenRequest(payload),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['admin-device-tokens'] });
      onIssuedToken({ label: `Token Perangkat ${res.station_code} (${res.token_label || `#${res.token_id}`})`, rawToken: res.raw_token });
      onClose();
    },
    onError: (err) => setErrorMsg(err.message),
  });

  function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');
    mutation.mutate({ station_code: stationCode, token_label: tokenLabel || null, revoke_existing: revokeExisting });
  }

  return (
    <ModalBox title="Terbitkan Token Perangkat Baru" subtitle="Token mentah hanya ditampilkan satu kali setelah diterbitkan." onClose={onClose}>
      <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-sm">
        {errorMsg && <div className="p-2 bg-awas/10 border border-awas rounded-sm text-body-sm text-awas-ink">{errorMsg}</div>}
        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Titik Pantau *</label>
          <select value={stationCode} onChange={(e) => setStationCode(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary">
            {stations.filter((s) => s.is_active).map((s) => (
              <option key={s.station_code} value={s.station_code}>{s.station_code} · {s.station_name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Label Token</label>
          <input value={tokenLabel} onChange={(e) => setTokenLabel(e.target.value)} placeholder="Contoh: Gateway LoRa Hulu 05" className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary" />
        </div>
        <label className="inline-flex items-center gap-2 font-body text-body-sm text-primary">
          <input type="checkbox" checked={revokeExisting} onChange={(e) => setRevokeExisting(e.target.checked)} />
          <span>Cabut seluruh token aktif sebelumnya pada stasiun ini</span>
        </label>
        <div className="flex justify-end gap-2 pt-2 border-t border-border">
          <button type="button" onClick={onClose} className="h-9 px-gutter-md bg-surface border border-border rounded-sm font-label text-label-md text-primary">Batal</button>
          <button type="submit" disabled={mutation.isPending} className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md">{mutation.isPending ? 'Menerbitkan...' : 'Terbitkan Token'}</button>
        </div>
      </form>
    </ModalBox>
  );
}

export function EmergencyContactModal({ contact = null, dasList = [], nagaris = [], onClose }) {
  const queryClient = useQueryClient();
  const isEdit = Boolean(contact);
  const [label, setLabel] = useState(contact?.label || '');
  const [phoneNumber, setPhoneNumber] = useState(contact?.phone_number || '');
  const [category, setCategory] = useState(contact?.category || 'BPBD');
  const [dasId, setDasId] = useState(contact?.das_id || '');
  const [nagariId, setNagariId] = useState(contact?.nagari_id || '');
  const [displayOrder, setDisplayOrder] = useState(String(contact?.display_order ?? 1));
  const [errorMsg, setErrorMsg] = useState('');

  const mutation = useMutation({
    mutationFn: (payload) =>
      isEdit ? updateEmergencyContactRequest(contact.contact_id, payload) : createEmergencyContactRequest(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-emergency-contacts'] });
      onClose();
    },
    onError: (err) => setErrorMsg(err.message),
  });

  function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');
    mutation.mutate({
      label,
      phone_number: phoneNumber,
      category,
      das_id: dasId || null,
      nagari_id: nagariId || null,
      display_order: Number(displayOrder),
    });
  }

  return (
    <ModalBox title={isEdit ? `Edit Kontak Darurat — ${contact.label}` : 'Tambah Kontak Hotline Darurat'} onClose={onClose}>
      <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-sm">
        {errorMsg && <div className="p-2 bg-awas/10 border border-awas rounded-sm text-body-sm text-awas-ink">{errorMsg}</div>}
        <div className="grid grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Label Posko *</label>
            <input required value={label} onChange={(e) => setLabel(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary" />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Nomor Telepon *</label>
            <input required value={phoneNumber} onChange={(e) => setPhoneNumber(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
          </div>
        </div>
        <div className="grid grid-cols-3 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Kategori</label>
            <select value={category} onChange={(e) => setCategory(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary">
              {['BPBD', 'PUSKESMAS', 'WALI_NAGARI', 'SAR', 'POLSEK', 'LAINNYA'].map((cat) => (
                <option key={cat} value={cat}>{cat}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Cakupan DAS</label>
            <select value={dasId} onChange={(e) => setDasId(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary">
              <option value="">Global (Semua DAS)</option>
              {dasList.map((d) => <option key={d.das_id} value={d.das_id}>{d.das_id}</option>)}
            </select>
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Urutan Tampil</label>
            <input type="number" min="0" value={displayOrder} onChange={(e) => setDisplayOrder(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-mono text-mono-code text-primary" />
          </div>
        </div>
        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Cakupan Nagari (Opsional)</label>
          <select value={nagariId} onChange={(e) => setNagariId(e.target.value)} className="h-9 w-full px-2 rounded-sm border border-border bg-surface font-body text-body-sm text-primary">
            <option value="">Semua Nagari dalam DAS/Global</option>
            {nagaris.map((n) => <option key={n.nagari_id} value={n.nagari_id}>{n.nagari_id} · {n.nagari_name}</option>)}
          </select>
        </div>
        <div className="flex justify-end gap-2 pt-2 border-t border-border">
          <button type="button" onClick={onClose} className="h-9 px-gutter-md bg-surface border border-border rounded-sm font-label text-label-md text-primary">Batal</button>
          <button type="submit" disabled={mutation.isPending} className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md">{mutation.isPending ? 'Menyimpan...' : 'Simpan'}</button>
        </div>
      </form>
    </ModalBox>
  );
}
