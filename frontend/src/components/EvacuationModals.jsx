import { useMemo, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  createAssemblyPointRequest,
  createEvacuationRouteRequest,
  updateAssemblyPointRequest,
  updateEvacuationRouteRequest,
} from '../lib/api';

export const ROUTE_CONDITIONS = [
  { value: 'LAYAK', label: 'LAYAK' },
  { value: 'PERLU_PERBAIKAN', label: 'PERLU_PERBAIKAN' },
  { value: 'TERPUTUS', label: 'TERPUTUS' },
];

export function computeLineStringDistanceMeters(coords) {
  if (!Array.isArray(coords) || coords.length < 2) return null;
  const toRad = (deg) => (deg * Math.PI) / 180;
  let total = 0;
  for (let i = 1; i < coords.length; i += 1) {
    const [lng1, lat1] = coords[i - 1];
    const [lng2, lat2] = coords[i];
    const dLat = toRad(lat2 - lat1);
    const dLng = toRad(lng2 - lng1);
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
    total += 6371000 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  }
  return Math.round(total * 100) / 100;
}

function ModalFrame({ title, subtitle, onClose, children }) {
  return (
    <div className="fixed inset-0 z-[1000] bg-primary/40 flex items-center justify-center p-gutter-base">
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

export function AssemblyPointModal({
  point,
  presetCoords = null,
  nagariOptions,
  lockedNagariId,
  defaultNagariId,
  onClose,
}) {
  const queryClient = useQueryClient();
  const isEdit = Boolean(point);

  const [nagariId, setNagariId] = useState(
    point?.nagari_id || lockedNagariId || defaultNagariId || nagariOptions[0]?.nagari_id || 'NGR-01'
  );
  const [pointName, setPointName] = useState(point?.point_name || '');
  const [addressDesc, setAddressDesc] = useState(point?.address_desc || '');
  const [latitude, setLatitude] = useState(
    point?.latitude != null
      ? String(point.latitude)
      : presetCoords
        ? presetCoords[0].toFixed(6)
        : '-0.953200'
  );
  const [longitude, setLongitude] = useState(
    point?.longitude != null
      ? String(point.longitude)
      : presetCoords
        ? presetCoords[1].toFixed(6)
        : '100.461500'
  );
  const [capacity, setCapacity] = useState(point?.capacity != null ? String(point.capacity) : '');
  const [errorMsg, setErrorMsg] = useState('');

  const mutation = useMutation({
    mutationFn: (payload) =>
      isEdit
        ? updateAssemblyPointRequest(point.assembly_point_id, payload)
        : createAssemblyPointRequest(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['assembly-points'] });
      onClose();
    },
    onError: (err) => setErrorMsg(err.message || 'Gagal menyimpan titik kumpul.'),
  });

  function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');
    mutation.mutate({
      nagari_id: lockedNagariId || nagariId,
      point_name: pointName.trim(),
      address_desc: addressDesc.trim() || null,
      latitude: Number(latitude),
      longitude: Number(longitude),
      capacity: capacity === '' ? null : Number(capacity),
    });
  }

  return (
    <ModalFrame
      title={isEdit ? `Edit Titik Kumpul — ${point.point_name}` : 'Tambah Titik Kumpul Aman'}
      subtitle="Koordinat dipakai otomatis untuk pin peta OSM dan tautan navigasi Google Maps."
      onClose={onClose}
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-sm">
        {errorMsg && (
          <div className="px-gutter-sm py-2 bg-awas/10 border border-awas rounded-sm font-body text-body-sm text-awas-ink">
            {errorMsg}
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Nagari</label>
            <select
              value={lockedNagariId || nagariId}
              disabled={Boolean(lockedNagariId)}
              onChange={(e) => setNagariId(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary disabled:bg-canvas"
            >
              {nagariOptions.map((n) => (
                <option key={n.nagari_id} value={n.nagari_id}>
                  {n.nagari_id} · {n.nagari_name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Kapasitas (jiwa)</label>
            <input
              type="number"
              min="0"
              value={capacity}
              onChange={(e) => setCapacity(e.target.value)}
              placeholder="Contoh: 400"
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary"
            />
          </div>
        </div>

        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Nama Titik Kumpul *</label>
          <input
            required
            value={pointName}
            onChange={(e) => setPointName(e.target.value)}
            placeholder="Contoh: Lapangan Bukit Indarung"
            className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Latitude *</label>
            <input
              required
              type="number"
              step="0.000001"
              value={latitude}
              onChange={(e) => setLatitude(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary"
            />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Longitude *</label>
            <input
              required
              type="number"
              step="0.000001"
              value={longitude}
              onChange={(e) => setLongitude(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary"
            />
          </div>
        </div>

        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Alamat / Keterangan Lokasi</label>
          <textarea
            rows={2}
            value={addressDesc}
            onChange={(e) => setAddressDesc(e.target.value)}
            placeholder="Contoh: Zona Aman Dataran Tinggi"
            className="w-full p-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
          />
        </div>

        <div className="flex items-center justify-end gap-gutter-xs pt-gutter-sm border-t border-border">
          <button
            type="button"
            onClick={onClose}
            className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-md hover:bg-canvas"
          >
            Batal
          </button>
          <button
            type="submit"
            disabled={mutation.isPending}
            className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md hover:bg-secondary disabled:opacity-60"
          >
            {mutation.isPending ? 'Menyimpan...' : isEdit ? 'Simpan Perubahan' : 'Simpan Titik Kumpul'}
          </button>
        </div>
      </form>
    </ModalFrame>
  );
}

export function EvacuationRouteModal({
  route,
  presetCoords = null, // [[lng, lat], ...]
  assemblyPoints = [],
  nagariOptions,
  lockedNagariId,
  defaultNagariId,
  onClose,
}) {
  const queryClient = useQueryClient();
  const isEdit = Boolean(route);

  const initialNagari =
    route?.nagari_id || lockedNagariId || defaultNagariId || nagariOptions[0]?.nagari_id || 'NGR-01';
  const [nagariId, setNagariId] = useState(initialNagari);

  const filteredPoints = useMemo(
    () => assemblyPoints.filter((ap) => ap.nagari_id === (lockedNagariId || nagariId)),
    [assemblyPoints, lockedNagariId, nagariId]
  );

  const [assemblyPointId, setAssemblyPointId] = useState(
    String(route?.assembly_point_id || filteredPoints[0]?.assembly_point_id || '')
  );
  const [routeName, setRouteName] = useState(route?.route_name || '');
  const [conditionStatus, setConditionStatus] = useState(route?.condition_status || 'LAYAK');

  const initialGeom = route?.geojson_geom || {
    type: 'LineString',
    coordinates:
      presetCoords && presetCoords.length >= 2
        ? presetCoords
        : [
            [100.459, -0.9562],
            [100.4615, -0.9532],
          ],
  };
  const autoDist =
    route?.length_meters ?? computeLineStringDistanceMeters(initialGeom.coordinates);
  const autoMins =
    route?.estimated_minutes ?? (autoDist ? Math.max(1, Math.round(autoDist / 75)) : '');

  const [lengthMeters, setLengthMeters] = useState(autoDist != null ? String(autoDist) : '');
  const [estimatedMinutes, setEstimatedMinutes] = useState(
    autoMins !== '' && autoMins != null ? String(autoMins) : ''
  );
  const [geojsonText, setGeojsonText] = useState(JSON.stringify(initialGeom, null, 2));
  const [errorMsg, setErrorMsg] = useState('');

  const mutation = useMutation({
    mutationFn: (payload) =>
      isEdit
        ? updateEvacuationRouteRequest(route.route_id, payload)
        : createEvacuationRouteRequest(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['evacuation-routes'] });
      onClose();
    },
    onError: (err) => setErrorMsg(err.message || 'Gagal menyimpan jalur evakuasi.'),
  });

  function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');

    let parsedGeom;
    try {
      parsedGeom = JSON.parse(geojsonText);
    } catch {
      setErrorMsg('Format GeoJSON tidak valid. Pastikan JSON valid dengan type LineString.');
      return;
    }

    if (!assemblyPointId) {
      setErrorMsg('Pilih titik kumpul tujuan pada nagari yang sama terlebih dahulu.');
      return;
    }

    mutation.mutate({
      nagari_id: lockedNagariId || nagariId,
      assembly_point_id: Number(assemblyPointId),
      route_name: routeName.trim(),
      condition_status: conditionStatus,
      length_meters: lengthMeters === '' ? null : Number(lengthMeters),
      estimated_minutes: estimatedMinutes === '' ? null : Number(estimatedMinutes),
      geojson_geom: parsedGeom,
    });
  }

  return (
    <ModalFrame
      title={isEdit ? `Edit Jalur Evakuasi — ${route.route_name}` : 'Simpan Jalur Evakuasi GeoJSON'}
      subtitle="Rute berformat GeoJSON LineString menuju titik kumpul aman beserta status kondisi lapangan."
      onClose={onClose}
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-sm">
        {errorMsg && (
          <div className="px-gutter-sm py-2 bg-awas/10 border border-awas rounded-sm font-body text-body-sm text-awas-ink">
            {errorMsg}
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Nagari</label>
            <select
              value={lockedNagariId || nagariId}
              disabled={Boolean(lockedNagariId)}
              onChange={(e) => {
                const nextNagari = e.target.value;
                setNagariId(nextNagari);
                const firstAp = assemblyPoints.find((ap) => ap.nagari_id === nextNagari);
                setAssemblyPointId(firstAp ? String(firstAp.assembly_point_id) : '');
              }}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary disabled:bg-canvas"
            >
              {nagariOptions.map((n) => (
                <option key={n.nagari_id} value={n.nagari_id}>
                  {n.nagari_id} · {n.nagari_name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Titik Kumpul Tujuan *</label>
            <select
              required
              value={assemblyPointId}
              onChange={(e) => setAssemblyPointId(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
            >
              <option value="">-- Pilih Titik Kumpul --</option>
              {filteredPoints.map((ap) => (
                <option key={ap.assembly_point_id} value={ap.assembly_point_id}>
                  {ap.point_name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Nama Jalur Evakuasi *</label>
          <input
            required
            value={routeName}
            onChange={(e) => setRouteName(e.target.value)}
            placeholder="Contoh: Jalur Dusun Koto ke Masjid Raya Indarung"
            className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Status Kondisi</label>
            <select
              value={conditionStatus}
              onChange={(e) => setConditionStatus(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
            >
              {ROUTE_CONDITIONS.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Panjang (meter)</label>
            <input
              type="number"
              min="0"
              step="0.01"
              value={lengthMeters}
              onChange={(e) => setLengthMeters(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary"
            />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Estimasi (menit)</label>
            <input
              type="number"
              min="1"
              value={estimatedMinutes}
              onChange={(e) => setEstimatedMinutes(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary"
            />
          </div>
        </div>

        <div>
          <label className="block font-label text-label-sm text-muted mb-1">
            Geometri GeoJSON (`LineString` / `MultiLineString`)
          </label>
          <textarea
            rows={5}
            value={geojsonText}
            onChange={(e) => setGeojsonText(e.target.value)}
            className="w-full p-gutter-sm rounded-sm border border-border bg-canvas font-mono text-mono-code text-primary"
          />
        </div>

        <div className="flex items-center justify-end gap-gutter-xs pt-gutter-sm border-t border-border">
          <button
            type="button"
            onClick={onClose}
            className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-md hover:bg-canvas"
          >
            Batal
          </button>
          <button
            type="submit"
            disabled={mutation.isPending}
            className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md hover:bg-secondary disabled:opacity-60"
          >
            {mutation.isPending ? 'Menyimpan...' : isEdit ? 'Simpan Perubahan' : 'Simpan Jalur'}
          </button>
        </div>
      </form>
    </ModalFrame>
  );
}
