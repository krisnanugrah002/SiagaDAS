import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { EvacuationMap } from '../components/EvacuationMap';
import {
  AssemblyPointModal,
  EvacuationRouteModal,
} from '../components/EvacuationModals';
import {
  DAS_OPTIONS,
  extractNagariOptionsFromStations,
} from '../config/masterOptions';
import { useAuth } from '../context/AuthContext';
import {
  deleteAssemblyPointRequest,
  deleteEvacuationRouteRequest,
  fetchAssemblyPointsRequest,
  fetchEvacuationRoutesRequest,
  fetchSensorsRequest,
} from '../lib/api';

const CONDITION_BADGE_CLASS = {
  LAYAK: 'bg-secondary text-on-secondary',
  PERLU_PERBAIKAN: 'bg-waspada text-on-waspada',
  TERPUTUS: 'bg-awas text-awas-foreground',
};

function formatWibDateTime(isoString) {
  if (!isoString) return '-';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return `${date.toLocaleString('id-ID', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Asia/Jakarta',
  })} WIB`;
}

export function PetaJalurEvakuasiPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const roleCode = user?.role_code || '';

  const isNagariScoped = roleCode === 'A3' || (roleCode === 'A4_KOORD' && Boolean(user?.nagari_id));
  const canEditEvacuation = roleCode === 'A3' || roleCode === 'A7';

  const [selectedDas, setSelectedDas] = useState(user?.das_id || '');
  const [rightTab, setRightTab] = useState('assembly_points');
  const [selectedAssemblyPointId, setSelectedAssemblyPointId] = useState(null);
  const [selectedRouteId, setSelectedRouteId] = useState(null);
  const [isFullscreen, setIsFullscreen] = useState(false);

  // Editor state: null | 'pin' | 'route'
  const [editorMode, setEditorMode] = useState(null);
  const [draftPinCoords, setDraftPinCoords] = useState(null);
  const [draftRouteCoords, setDraftRouteCoords] = useState([]);

  // Modals & UI feedback
  const [apModalState, setApModalState] = useState(null);
  const [routeModalState, setRouteModalState] = useState(null);
  const [copiedKey, setCopiedKey] = useState('');
  const [feedbackMsg, setFeedbackMsg] = useState(null);

  const effectiveNagariId = isNagariScoped ? user?.nagari_id || undefined : undefined;

  const sensorsQuery = useQuery({
    queryKey: ['sensors-evac-lookup'],
    queryFn: fetchSensorsRequest,
  });

  const assemblyPointsQuery = useQuery({
    queryKey: ['assembly-points', selectedDas, effectiveNagariId],
    queryFn: () =>
      fetchAssemblyPointsRequest({
        das_id: selectedDas || undefined,
        nagari_id: effectiveNagariId,
        limit: 300,
      }),
  });

  const routesQuery = useQuery({
    queryKey: ['evacuation-routes', selectedDas, effectiveNagariId],
    queryFn: () =>
      fetchEvacuationRoutesRequest({
        das_id: selectedDas || undefined,
        nagari_id: effectiveNagariId,
        limit: 300,
      }),
  });

  const deleteApMutation = useMutation({
    mutationFn: (id) => deleteAssemblyPointRequest(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['assembly-points'] });
      setFeedbackMsg({ type: 'success', text: 'Titik kumpul dinonaktifkan.' });
    },
    onError: (err) => setFeedbackMsg({ type: 'error', text: err.message }),
  });

  const deleteRouteMutation = useMutation({
    mutationFn: (id) => deleteEvacuationRouteRequest(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['evacuation-routes'] });
      setFeedbackMsg({ type: 'success', text: 'Jalur evakuasi dinonaktifkan.' });
    },
    onError: (err) => setFeedbackMsg({ type: 'error', text: err.message }),
  });

  const assemblyPoints = assemblyPointsQuery.data?.items || [];
  const evacuationRoutes = routesQuery.data?.items || [];
  const stationsInDas = useMemo(() => {
    const all = sensorsQuery.data?.stations || [];
    return selectedDas ? all.filter((s) => s.das_id === selectedDas) : all;
  }, [sensorsQuery.data, selectedDas]);

  const nagariOptions = useMemo(
    () => extractNagariOptionsFromStations(sensorsQuery.data?.stations || [], selectedDas),
    [sensorsQuery.data, selectedDas]
  );

  const apMap = useMemo(() => {
    const map = new Map();
    assemblyPoints.forEach((ap) => map.set(ap.assembly_point_id, ap));
    return map;
  }, [assemblyPoints]);

  const activeDasLabel = useMemo(() => {
    if (!selectedDas) return 'Semua DAS (1, 2, & 3)';
    const found = DAS_OPTIONS.find((d) => d.das_id === selectedDas);
    return found ? `${found.shortLabel} · ${found.das_name}` : selectedDas;
  }, [selectedDas]);

  function handleCopyLink(key, url) {
    if (!url || !navigator.clipboard) return;
    navigator.clipboard.writeText(url).then(() => {
      setCopiedKey(key);
      setTimeout(() => setCopiedKey((prev) => (prev === key ? '' : prev)), 2000);
    });
  }

  function handleExportGeoJson() {
    const features = [
      ...evacuationRoutes.map((route) => ({
        type: 'Feature',
        properties: {
          feature_kind: 'evacuation_route',
          route_id: route.route_id,
          nagari_id: route.nagari_id,
          nagari_name: route.nagari_name,
          assembly_point_id: route.assembly_point_id,
          route_name: route.route_name,
          condition_status: route.condition_status,
          length_meters: route.length_meters,
          estimated_minutes: route.estimated_minutes,
          version_no: route.version_no,
        },
        geometry: route.geojson_geom,
      })),
      ...assemblyPoints.map((ap) => ({
        type: 'Feature',
        properties: {
          feature_kind: 'assembly_point',
          assembly_point_id: ap.assembly_point_id,
          nagari_id: ap.nagari_id,
          nagari_name: ap.nagari_name,
          point_name: ap.point_name,
          capacity: ap.capacity,
          gmaps_dir_url: ap.gmaps_dir_url,
        },
        geometry: {
          type: 'Point',
          coordinates: [ap.longitude, ap.latitude],
        },
      })),
    ];

    const fc = {
      type: 'FeatureCollection',
      generated_at: new Date().toISOString(),
      das_filter: selectedDas || 'ALL',
      features,
    };

    const blob = new Blob([JSON.stringify(fc, null, 2)], { type: 'application/geo+json' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `siagadas_evakuasi_${selectedDas || 'all'}.geojson`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  function cancelEditor() {
    setEditorMode(null);
    setDraftPinCoords(null);
    setDraftRouteCoords([]);
  }

  function handleMapClick(lat, lng) {
    if (editorMode === 'pin') {
      setDraftPinCoords([lat, lng]);
    } else if (editorMode === 'route') {
      setDraftRouteCoords((prev) => [...prev, [Number(lng.toFixed(6)), Number(lat.toFixed(6))]]);
    }
  }

  function finishPinEditor() {
    setApModalState({
      mode: 'create',
      presetCoords: draftPinCoords,
    });
    cancelEditor();
  }

  function finishRouteEditor() {
    if (draftRouteCoords.length < 2) {
      setFeedbackMsg({
        type: 'error',
        text: 'Klik minimal 2 titik pada peta untuk membentuk segmen jalur evakuasi.',
      });
      return;
    }
    setRouteModalState({
      mode: 'create',
      presetCoords: draftRouteCoords,
    });
    cancelEditor();
  }

  return (
    <div className="flex flex-col gap-gutter-base">
      {/* 1. Strip Pemilihan DAS */}
      <section className="bg-surface border border-border rounded-lg p-gutter-base flex flex-wrap items-center justify-between gap-gutter-sm">
        <div className="flex flex-col gap-0.5 min-w-0">
          <h2 className="font-headline text-headline-card text-primary">Wilayah Daerah Aliran Sungai</h2>
          <p className="font-body text-body-sm text-muted">
            {activeDasLabel} — {assemblyPoints.length} Titik Kumpul · {evacuationRoutes.length} Koridor Evakuasi
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-gutter-sm shrink-0 print:hidden" role="group" aria-label="Pilih DAS">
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
          className={`px-gutter-base py-2.5 rounded-sm border font-body text-body-sm flex items-center justify-between print:hidden ${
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

      {/* 2. Split Workspace (8 Kolom Peta Kiri · 4 Kolom Panel Kanan) */}
      <section
        className={
          isFullscreen
            ? 'fixed inset-0 z-40 bg-canvas p-gutter-base grid grid-cols-1 lg:grid-cols-12 gap-gutter-base overflow-y-auto'
            : 'grid grid-cols-1 lg:grid-cols-12 gap-gutter-base items-stretch'
        }
      >
        {/* KIRI (8 Kolom): Kanvas Peta Leaflet OSM */}
        <article className="lg:col-span-8 bg-surface border border-border rounded-lg overflow-hidden flex flex-col">
          <div className="px-gutter-base py-gutter-md border-b border-border flex flex-wrap items-center justify-between gap-gutter-sm">
            <div>
              <h2 className="font-headline text-headline-card text-primary">
                Peta Jalur Evakuasi — {selectedDas || 'Seluruh DAS'}
              </h2>
              <p className="font-body text-body-sm text-muted">
                Koridor rute GeoJSON, titik kumpul aman, dan sebaran titik pantau sensor
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-gutter-xs print:hidden">
              <button
                type="button"
                onClick={handleExportGeoJson}
                className="h-9 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm inline-flex items-center gap-1 hover:bg-canvas"
              >
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                  download
                </span>
                <span>Ekspor GeoJSON</span>
              </button>
              <button
                type="button"
                onClick={() => window.print()}
                className="h-9 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm inline-flex items-center gap-1 hover:bg-canvas"
              >
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                  print
                </span>
                <span>Ekspor PDF Cetak</span>
              </button>
              <button
                type="button"
                onClick={() => setIsFullscreen((prev) => !prev)}
                className="h-9 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm inline-flex items-center gap-1 hover:bg-canvas"
              >
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                  {isFullscreen ? 'fullscreen_exit' : 'fullscreen'}
                </span>
                <span>{isFullscreen ? 'Keluar Layar Penuh' : 'Layar Penuh'}</span>
              </button>
            </div>
          </div>

          {editorMode && (
            <div className="px-gutter-base py-2.5 bg-canvas border-b border-border flex flex-wrap items-center justify-between gap-gutter-sm print:hidden">
              <div className="font-body text-body-sm text-primary">
                {editorMode === 'pin'
                  ? draftPinCoords
                    ? `Pin dipilih: ${draftPinCoords[0].toFixed(6)}, ${draftPinCoords[1].toFixed(6)} — klik "Gunakan Koordinat Ini" atau klik ulang peta.`
                    : 'Mode + Pin Titik Kumpul aktif — klik pada peta untuk menandai lokasi titik kumpul baru.'
                  : `Mode + Gambar Jalur GeoJSON aktif — ${draftRouteCoords.length} titik dipilih (minimal 2 titik).`}
              </div>
              <div className="flex items-center gap-gutter-xs">
                {editorMode === 'route' && draftRouteCoords.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setDraftRouteCoords((prev) => prev.slice(0, -1))}
                    className="h-8 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
                  >
                    Undo Titik
                  </button>
                )}
                {editorMode === 'pin' ? (
                  <button
                    type="button"
                    disabled={!draftPinCoords}
                    onClick={finishPinEditor}
                    className="h-8 px-gutter-sm bg-primary text-on-primary rounded-sm font-label text-label-sm disabled:opacity-50"
                  >
                    Gunakan Koordinat Ini
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={draftRouteCoords.length < 2}
                    onClick={finishRouteEditor}
                    className="h-8 px-gutter-sm bg-primary text-on-primary rounded-sm font-label text-label-sm disabled:opacity-50"
                  >
                    Simpan Jalur ({draftRouteCoords.length} titik)
                  </button>
                )}
                <button
                  type="button"
                  onClick={cancelEditor}
                  className="h-8 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
                >
                  Batal
                </button>
              </div>
            </div>
          )}

          <div className="relative flex-1 bg-canvas">
            <EvacuationMap
              assemblyPoints={assemblyPoints}
              evacuationRoutes={evacuationRoutes}
              stations={stationsInDas}
              selectedAssemblyPointId={selectedAssemblyPointId}
              selectedRouteId={selectedRouteId}
              editorMode={editorMode}
              draftPinCoords={draftPinCoords}
              draftRouteCoords={draftRouteCoords}
              isFullscreen={isFullscreen}
              onSelectAssemblyPoint={(id) => {
                setSelectedAssemblyPointId(id);
                setRightTab('assembly_points');
              }}
              onSelectRoute={(id) => {
                setSelectedRouteId(id);
                setRightTab('routes');
              }}
              onMapClick={handleMapClick}
            />
          </div>

          {/* Legend */}
          <div className="px-gutter-base py-gutter-sm bg-canvas border-t border-border flex flex-wrap items-center gap-gutter-md font-body text-body-sm text-primary">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-5 h-1 bg-[#2A9D8F] inline-block" />
              <span>LAYAK (#2A9D8F)</span>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-5 h-1 bg-[#E9C46A] inline-block" />
              <span>PERLU_PERBAIKAN (#E9C46A)</span>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-5 border-b-2 border-dashed border-[#E76F51] inline-block" />
              <span>TERPUTUS (#E76F51)</span>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-full bg-[#2A9D8F] border-2 border-[#264653] inline-block" />
              <span>Titik Kumpul</span>
            </span>
          </div>
        </article>

        {/* KANAN (4 Kolom): Panel Manajemen Lokasi & Jalur */}
        <article className="lg:col-span-4 bg-surface border border-border rounded-lg overflow-hidden flex flex-col print:hidden">
          <div className="px-gutter-base pt-gutter-md border-b border-border">
            <div className="flex flex-wrap items-center justify-between gap-gutter-xs mb-gutter-sm">
              <h2 className="font-headline text-headline-card text-primary">Manajemen Lokasi & Jalur</h2>
              {canEditEvacuation && (
                <div className="flex items-center gap-gutter-xs">
                  <button
                    type="button"
                    onClick={() => {
                      setDraftRouteCoords([]);
                      setDraftPinCoords(null);
                      setEditorMode('pin');
                    }}
                    className="h-8 px-gutter-sm bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary"
                  >
                    + Pin Titik Kumpul
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setDraftPinCoords(null);
                      setDraftRouteCoords([]);
                      setEditorMode('route');
                    }}
                    className="h-8 px-gutter-sm bg-surface text-primary border border-primary rounded-sm font-label text-label-sm hover:bg-canvas"
                  >
                    + Gambar Jalur
                  </button>
                </div>
              )}
            </div>

            <div className="flex items-center gap-gutter-base" role="tablist">
              <button
                type="button"
                role="tab"
                aria-selected={rightTab === 'assembly_points'}
                onClick={() => setRightTab('assembly_points')}
                className={`pb-gutter-sm border-b-2 transition-colors ${
                  rightTab === 'assembly_points'
                    ? 'border-primary font-label text-label-md text-primary'
                    : 'border-transparent font-body text-body-md text-muted hover:text-primary'
                }`}
              >
                Titik Kumpul ({assemblyPoints.length})
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={rightTab === 'routes'}
                onClick={() => setRightTab('routes')}
                className={`pb-gutter-sm border-b-2 transition-colors ${
                  rightTab === 'routes'
                    ? 'border-primary font-label text-label-md text-primary'
                    : 'border-transparent font-body text-body-md text-muted hover:text-primary'
                }`}
              >
                Jalur Evakuasi ({evacuationRoutes.length})
              </button>
            </div>
          </div>

          <div className="p-gutter-base flex flex-col gap-gutter-sm flex-1 max-h-[520px] overflow-y-auto">
            {rightTab === 'assembly_points' ? (
              assemblyPoints.length === 0 ? (
                <div className="py-6 text-center font-body text-body-sm text-muted">
                  Belum ada titik kumpul terdaftar pada wilayah ini.
                </div>
              ) : (
                assemblyPoints.map((ap) => {
                  const selected = selectedAssemblyPointId === ap.assembly_point_id;
                  const copyKey = `ap-${ap.assembly_point_id}`;
                  return (
                    <div
                      key={ap.assembly_point_id}
                      onClick={() => setSelectedAssemblyPointId(ap.assembly_point_id)}
                      className={`rounded p-gutter-md flex flex-col gap-gutter-sm cursor-pointer transition-colors ${
                        selected
                          ? 'border-2 border-primary bg-canvas'
                          : 'border border-border bg-surface hover:bg-canvas'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-gutter-sm">
                        <div>
                          <div className="font-label text-label-md text-primary">{ap.point_name}</div>
                          <div className="font-body text-body-sm text-muted">
                            {ap.nagari_name || ap.nagari_id}
                          </div>
                        </div>
                        <span className="px-1.5 py-0.5 bg-secondary text-on-secondary rounded-sm font-label text-label-sm uppercase shrink-0">
                          AKTIF
                        </span>
                      </div>

                      <div className="grid grid-cols-2 gap-gutter-sm">
                        <div>
                          <div className="font-body text-body-sm text-muted">Kapasitas</div>
                          <div className="font-label text-label-md text-primary tabular-nums">
                            {ap.capacity != null ? `${ap.capacity} jiwa` : '-'}
                          </div>
                        </div>
                        <div>
                          <div className="font-body text-body-sm text-muted">Koordinat</div>
                          <div className="font-mono text-mono-code text-primary tabular-nums">
                            {Number(ap.latitude).toFixed(4)}, {Number(ap.longitude).toFixed(4)}
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-gutter-xs" onClick={(e) => e.stopPropagation()}>
                        <button
                          type="button"
                          onClick={() => handleCopyLink(copyKey, ap.gmaps_dir_url)}
                          className="flex-1 h-8 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm inline-flex items-center justify-center gap-1.5 hover:bg-canvas"
                        >
                          <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
                            content_copy
                          </span>
                          <span>
                            {copiedKey === copyKey ? 'Link Tersalin!' : 'Salin Link Google Maps'}
                          </span>
                        </button>
                        {canEditEvacuation && (
                          <>
                            <button
                              type="button"
                              aria-label={`Edit ${ap.point_name}`}
                              onClick={() => setApModalState({ mode: 'edit', point: ap })}
                              className="h-8 w-8 bg-surface text-primary border border-border rounded-sm inline-flex items-center justify-center hover:bg-canvas"
                            >
                              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                                edit
                              </span>
                            </button>
                            <button
                              type="button"
                              aria-label={`Hapus ${ap.point_name}`}
                              onClick={() => deleteApMutation.mutate(ap.assembly_point_id)}
                              className="h-8 w-8 bg-surface text-awas-ink border border-border rounded-sm inline-flex items-center justify-center hover:bg-canvas"
                            >
                              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                                delete
                              </span>
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  );
                })
              )
            ) : evacuationRoutes.length === 0 ? (
              <div className="py-6 text-center font-body text-body-sm text-muted">
                Belum ada jalur evakuasi GeoJSON pada wilayah ini.
              </div>
            ) : (
              evacuationRoutes.map((route) => {
                const selected = selectedRouteId === route.route_id;
                const targetAp = apMap.get(route.assembly_point_id);
                const copyKey = `route-${route.route_id}`;
                return (
                  <div
                    key={route.route_id}
                    onClick={() => setSelectedRouteId(route.route_id)}
                    className={`rounded p-gutter-md flex flex-col gap-gutter-xs cursor-pointer transition-colors ${
                      selected
                        ? 'border-2 border-primary bg-canvas'
                        : 'border border-border bg-surface hover:bg-canvas'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-gutter-sm">
                      <div className="font-label text-label-md text-primary">{route.route_name}</div>
                      <span
                        className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase shrink-0 ${
                          CONDITION_BADGE_CLASS[route.condition_status] || 'bg-canvas text-primary'
                        }`}
                      >
                        {route.condition_status}
                      </span>
                    </div>
                    <div className="font-body text-body-sm text-muted">
                      Tujuan: {route.assembly_point_name || `#${route.assembly_point_id}`} · v{route.version_no}
                    </div>
                    <div className="flex items-center justify-between gap-gutter-xs font-mono text-mono-code text-primary tabular-nums">
                      <span>{route.length_meters != null ? `${route.length_meters} m` : '-'}</span>
                      <span>{route.estimated_minutes != null ? `${route.estimated_minutes} mnt` : '-'}</span>
                    </div>

                    <div className="flex items-center gap-gutter-xs mt-1" onClick={(e) => e.stopPropagation()}>
                      {targetAp?.gmaps_dir_url && (
                        <button
                          type="button"
                          onClick={() => handleCopyLink(copyKey, targetAp.gmaps_dir_url)}
                          className="flex-1 h-8 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm inline-flex items-center justify-center gap-1.5 hover:bg-canvas"
                        >
                          <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
                            content_copy
                          </span>
                          <span>
                            {copiedKey === copyKey ? 'Link Tersalin!' : 'Salin Link Google Maps'}
                          </span>
                        </button>
                      )}
                      {canEditEvacuation && (
                        <>
                          <button
                            type="button"
                            aria-label={`Edit ${route.route_name}`}
                            onClick={() => setRouteModalState({ mode: 'edit', route })}
                            className="h-8 w-8 bg-surface text-primary border border-border rounded-sm inline-flex items-center justify-center hover:bg-canvas"
                          >
                            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                              edit
                            </span>
                          </button>
                          <button
                            type="button"
                            aria-label={`Hapus ${route.route_name}`}
                            onClick={() => deleteRouteMutation.mutate(route.route_id)}
                            className="h-8 w-8 bg-surface text-awas-ink border border-border rounded-sm inline-flex items-center justify-center hover:bg-canvas"
                          >
                            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                              delete
                            </span>
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </article>
      </section>

      {/* 3. Bagian Bawah: Daftar & Ringkasan Kondisi Jalur */}
      <section className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
        <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
          <div>
            <h2 className="font-headline text-headline-card text-primary">
              Daftar & Ringkasan Kondisi Jalur Evakuasi
            </h2>
            <p className="font-body text-body-sm text-muted">
              Nama koridor evakuasi, titik kumpul tujuan, panjang lintasan, status kondisi lapangan, dan versi GeoJSON
            </p>
          </div>
          <span className="px-gutter-sm py-1 bg-canvas border border-border rounded-sm font-label text-label-sm text-primary tabular-nums">
            {evacuationRoutes.length} Koridor Terdaftar
          </span>
        </div>

        <div className="w-full border border-border rounded overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead className="bg-canvas border-b border-border">
              <tr>
                <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Nama Jalur</th>
                <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Titik Kumpul Tujuan</th>
                <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Panjang & Estimasi</th>
                <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Status Kondisi</th>
                <th className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary">Pembaruan Terakhir</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle bg-surface">
              {evacuationRoutes.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-gutter-md py-6 text-center font-body text-body-sm text-muted">
                    Belum ada jalur evakuasi terdaftar.
                  </td>
                </tr>
              ) : (
                evacuationRoutes.map((route) => (
                  <tr
                    key={route.route_id}
                    onClick={() => {
                      setSelectedRouteId(route.route_id);
                      setRightTab('routes');
                    }}
                    className="hover:bg-canvas cursor-pointer transition-colors"
                  >
                    <td className="px-gutter-md py-gutter-sm">
                      <div className="font-label text-label-md text-primary">{route.route_name}</div>
                      <div className="font-body text-body-sm text-muted">
                        {route.nagari_name || route.nagari_id} · {route.das_id} · Versi {route.version_no}
                      </div>
                    </td>
                    <td className="px-gutter-md py-gutter-sm font-body text-body-sm text-primary">
                      {route.assembly_point_name || `#${route.assembly_point_id}`}
                    </td>
                    <td className="px-gutter-md py-gutter-sm font-mono text-mono-code text-primary tabular-nums">
                      {route.length_meters != null ? `${route.length_meters} m` : '-'}
                      {route.estimated_minutes != null ? ` · ${route.estimated_minutes} mnt` : ''}
                    </td>
                    <td className="px-gutter-md py-gutter-sm">
                      <span
                        className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                          CONDITION_BADGE_CLASS[route.condition_status] || 'bg-canvas text-primary'
                        }`}
                      >
                        {route.condition_status}
                      </span>
                    </td>
                    <td className="px-gutter-md py-gutter-sm font-body text-body-sm text-muted tabular-nums">
                      {formatWibDateTime(route.updated_at)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Modals */}
      {apModalState && (
        <AssemblyPointModal
          point={apModalState.point}
          presetCoords={apModalState.presetCoords}
          nagariOptions={nagariOptions}
          lockedNagariId={roleCode === 'A3' ? user?.nagari_id : null}
          defaultNagariId={effectiveNagariId || nagariOptions[0]?.nagari_id}
          onClose={() => setApModalState(null)}
        />
      )}

      {routeModalState && (
        <EvacuationRouteModal
          route={routeModalState.route}
          presetCoords={routeModalState.presetCoords}
          assemblyPoints={assemblyPoints}
          nagariOptions={nagariOptions}
          lockedNagariId={roleCode === 'A3' ? user?.nagari_id : null}
          defaultNagariId={effectiveNagariId || nagariOptions[0]?.nagari_id}
          onClose={() => setRouteModalState(null)}
        />
      )}
    </div>
  );
}
