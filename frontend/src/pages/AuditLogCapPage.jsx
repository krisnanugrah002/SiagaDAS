import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { DAS_OPTIONS } from '../config/masterOptions';
import { useAuth } from '../context/AuthContext';
import {
  fetchAuditLogsRequest,
  fetchInteropCapJsonRequest,
  fetchInteropCapXmlRequest,
  fetchInteropGeoJsonRequest,
} from '../lib/api';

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
    second: '2-digit',
    timeZone: 'Asia/Jakarta',
  })} WIB`;
}

function downloadTextBlob(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function AuditLogCapPage() {
  const { user } = useAuth();
  const roleCode = user?.role_code || '';
  const isAdmin = roleCode === 'A7';

  const [activeTab, setActiveTab] = useState(isAdmin ? 'audit' : 'interop');

  // Audit Log state (A7 only)
  const [auditEntity, setAuditEntity] = useState('');
  const [auditSearch, setAuditSearch] = useState('');
  const [auditOffset, setAuditOffset] = useState(0);
  const [selectedAudit, setSelectedAudit] = useState(null);
  const auditLimit = 25;

  // Interop state (A6 & A7)
  const [interopDas, setInteropDas] = useState('');
  const [interopLayer, setInteropLayer] = useState('all');
  const [previewFormat, setPreviewFormat] = useState('cap_xml'); // 'cap_xml' | 'cap_json' | 'geojson'

  const auditQuery = useQuery({
    queryKey: ['audit-logs', auditEntity, auditSearch, auditOffset],
    queryFn: () =>
      fetchAuditLogsRequest({
        entity_name: auditEntity || undefined,
        search: auditSearch.trim() || undefined,
        limit: auditLimit,
        offset: auditOffset,
      }),
    enabled: isAdmin && activeTab === 'audit',
  });

  const capXmlQuery = useQuery({
    queryKey: ['interop-cap-xml', interopDas],
    queryFn: () => fetchInteropCapXmlRequest({ das_id: interopDas || undefined, limit: 25 }),
    enabled: activeTab === 'interop' && previewFormat === 'cap_xml',
  });

  const capJsonQuery = useQuery({
    queryKey: ['interop-cap-json', interopDas],
    queryFn: () => fetchInteropCapJsonRequest({ das_id: interopDas || undefined, limit: 25 }),
    enabled: activeTab === 'interop' && previewFormat === 'cap_json',
  });

  const geojsonQuery = useQuery({
    queryKey: ['interop-geojson', interopDas, interopLayer],
    queryFn: () =>
      fetchInteropGeoJsonRequest({
        das_id: interopDas || undefined,
        layer: interopLayer,
      }),
    enabled: activeTab === 'interop' && previewFormat === 'geojson',
  });

  const auditItems = auditQuery.data?.items || [];
  const auditTotal = auditQuery.data?.total ?? 0;

  const previewText = useMemo(() => {
    if (previewFormat === 'cap_xml') {
      return capXmlQuery.data || '';
    }
    if (previewFormat === 'cap_json') {
      return capJsonQuery.data ? JSON.stringify(capJsonQuery.data, null, 2) : '';
    }
    return geojsonQuery.data ? JSON.stringify(geojsonQuery.data, null, 2) : '';
  }, [previewFormat, capXmlQuery.data, capJsonQuery.data, geojsonQuery.data]);

  const isPreviewLoading =
    (previewFormat === 'cap_xml' && capXmlQuery.isLoading) ||
    (previewFormat === 'cap_json' && capJsonQuery.isLoading) ||
    (previewFormat === 'geojson' && geojsonQuery.isLoading);

  async function handleDownload(format) {
    try {
      if (format === 'cap_xml') {
        const xml = await fetchInteropCapXmlRequest({ das_id: interopDas || undefined, limit: 100 });
        downloadTextBlob(`siagadas_cap_${interopDas || 'all'}.xml`, xml, 'application/cap+xml;charset=utf-8');
      } else if (format === 'cap_json') {
        const json = await fetchInteropCapJsonRequest({ das_id: interopDas || undefined, limit: 100 });
        downloadTextBlob(`siagadas_cap_${interopDas || 'all'}.json`, JSON.stringify(json, null, 2), 'application/json;charset=utf-8');
      } else {
        const geo = await fetchInteropGeoJsonRequest({ das_id: interopDas || undefined, layer: interopLayer });
        downloadTextBlob(`siagadas_${interopLayer}_${interopDas || 'all'}.geojson`, JSON.stringify(geo, null, 2), 'application/geo+json;charset=utf-8');
      }
    } catch {
      // Errors surface in preview pane
    }
  }

  return (
    <div className="flex flex-col gap-gutter-base">
      {/* Tabs */}
      <section className="bg-surface border border-border rounded-lg px-gutter-base pt-gutter-md">
        <div className="flex flex-wrap items-center gap-gutter-lg" role="tablist">
          {isAdmin && (
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'audit'}
              onClick={() => setActiveTab('audit')}
              className={`pb-gutter-md border-b-2 transition-colors ${
                activeTab === 'audit'
                  ? 'border-primary font-label text-label-md text-primary'
                  : 'border-transparent font-body text-body-md text-muted hover:text-primary'
              }`}
            >
              Jejak Audit Sistem (Read-Only)
            </button>
          )}
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'interop'}
            onClick={() => setActiveTab('interop')}
            className={`pb-gutter-md border-b-2 transition-colors ${
              activeTab === 'interop'
                ? 'border-primary font-label text-label-md text-primary'
                : 'border-transparent font-body text-body-md text-muted hover:text-primary'
            }`}
          >
            Interoperabilitas CAP XML/JSON & GeoJSON
          </button>
        </div>
      </section>

      {/* TAB 1: AUDIT LOG (KHUSUS A7) */}
      {activeTab === 'audit' && isAdmin && (
        <section className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-base items-start">
          <article className="lg:col-span-8 bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-gutter-sm border-b border-border">
              <div>
                <h2 className="font-headline text-headline-card text-primary">
                  Jejak Audit Sistem (t_audit_log · Immutable)
                </h2>
                <p className="font-body text-body-sm text-muted">
                  Catatan permanen aksi kritis (konfirmasi alert, perubahan ambang, RBAC, token). Hanya baca.
                </p>
              </div>
              <span className="px-gutter-sm py-1 bg-canvas border border-border rounded-sm font-label text-label-sm text-primary tabular-nums">
                {auditTotal} Catatan
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-gutter-xs">
              <input
                type="search"
                value={auditSearch}
                onChange={(e) => {
                  setAuditSearch(e.target.value);
                  setAuditOffset(0);
                }}
                placeholder="Cari entity_id, actor, atau action_type..."
                className="h-9 flex-1 min-w-[200px] px-gutter-sm rounded-sm border border-border bg-canvas font-body text-body-sm text-primary"
              />
              <select
                value={auditEntity}
                onChange={(e) => {
                  setAuditEntity(e.target.value);
                  setAuditOffset(0);
                }}
                className="h-9 px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
              >
                <option value="">Semua Entitas</option>
                {[
                  't_alert',
                  't_upstream_report',
                  't_user',
                  't_role',
                  't_threshold_version',
                  't_station',
                  't_siren',
                  't_device_token',
                  't_das',
                  't_nagari',
                  't_emergency_contact',
                ].map((ent) => (
                  <option key={ent} value={ent}>
                    {ent}
                  </option>
                ))}
              </select>
            </div>

            <div className="w-full border border-border rounded overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead className="bg-canvas border-b border-border">
                  <tr>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Waktu (WIB)</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Aktor</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Aksi</th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">Entitas & ID</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle bg-surface">
                  {auditQuery.isLoading ? (
                    <tr>
                      <td colSpan={4} className="px-gutter-sm py-6 text-center font-body text-body-sm text-muted">
                        Memuat log audit...
                      </td>
                    </tr>
                  ) : auditItems.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="px-gutter-sm py-6 text-center font-body text-body-sm text-muted">
                        Belum ada catatan audit sesuai filter.
                      </td>
                    </tr>
                  ) : (
                    auditItems.map((log) => {
                      const active = selectedAudit?.audit_id === log.audit_id;
                      return (
                        <tr
                          key={log.audit_id}
                          onClick={() => setSelectedAudit(log)}
                          className={`cursor-pointer ${active ? 'bg-canvas' : 'hover:bg-canvas'}`}
                        >
                          <td className="px-gutter-sm py-2 font-body text-body-sm text-muted tabular-nums whitespace-nowrap">
                            {formatWibDateTime(log.created_at)}
                          </td>
                          <td className="px-gutter-sm py-2 font-body text-body-sm text-primary">
                            {log.actor_label}
                          </td>
                          <td className="px-gutter-sm py-2">
                            <span className="px-1.5 py-0.5 bg-canvas border border-border rounded-sm font-mono text-label-sm text-primary">
                              {log.action_type}
                            </span>
                          </td>
                          <td className="px-gutter-sm py-2 font-mono text-mono-code text-primary">
                            {log.entity_name} · #{log.entity_id}
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-between pt-2">
              <span className="font-body text-body-sm text-muted tabular-nums">
                Menampilkan {auditItems.length} dari {auditTotal} baris (offset {auditOffset})
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={auditOffset === 0}
                  onClick={() => setAuditOffset((o) => Math.max(0, o - auditLimit))}
                  className="h-8 px-gutter-sm border border-border rounded-sm font-label text-label-sm text-primary disabled:opacity-40"
                >
                  Sebelumnya
                </button>
                <button
                  type="button"
                  disabled={auditOffset + auditLimit >= auditTotal}
                  onClick={() => setAuditOffset((o) => o + auditLimit)}
                  className="h-8 px-gutter-sm border border-border rounded-sm font-label text-label-sm text-primary disabled:opacity-40"
                >
                  Berikutnya
                </button>
              </div>
            </div>
          </article>

          {/* Inspector JSON old_value / new_value */}
          <article className="lg:col-span-4 bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-sm">
            <h3 className="font-headline text-headline-card text-primary border-b border-border pb-gutter-sm">
              Inspektor Perubahan (Diff JSON)
            </h3>
            {!selectedAudit ? (
              <div className="py-6 font-body text-body-sm text-muted">
                Klik salah satu baris log di sebelah kiri untuk melihat detail payload `old_value` dan `new_value`.
              </div>
            ) : (
              <div className="flex flex-col gap-gutter-sm">
                <div className="font-body text-body-sm text-primary">
                  <strong>Audit #{selectedAudit.audit_id}</strong> · {selectedAudit.action_type}
                </div>
                <div className="font-body text-body-sm text-muted">
                  IP: {selectedAudit.ip_address || '-'}
                </div>
                <div>
                  <div className="font-label text-label-sm text-muted mb-1">old_value</div>
                  <pre className="p-2 bg-canvas border border-border rounded-sm font-mono text-label-sm text-primary overflow-x-auto max-h-48">
                    {selectedAudit.old_value ? JSON.stringify(selectedAudit.old_value, null, 2) : 'null'}
                  </pre>
                </div>
                <div>
                  <div className="font-label text-label-sm text-muted mb-1">new_value</div>
                  <pre className="p-2 bg-canvas border border-border rounded-sm font-mono text-label-sm text-primary overflow-x-auto max-h-48">
                    {selectedAudit.new_value ? JSON.stringify(selectedAudit.new_value, null, 2) : 'null'}
                  </pre>
                </div>
              </div>
            )}
          </article>
        </section>
      )}

      {/* TAB 2: INTEROPERABILITAS CAP XML/JSON & GEOJSON (A6 & A7) */}
      {activeTab === 'interop' && (
        <section className="flex flex-col gap-gutter-base">
          <article className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-gutter-sm border-b border-border">
              <div>
                <h2 className="font-headline text-headline-card text-primary">
                  Konsol Pertukaran Data Standar Mitra BMKG / DPU (OASIS CAP v1.2 & RFC 7946 GeoJSON)
                </h2>
                <p className="font-body text-body-sm text-muted">
                  Pratinjau langsung dan unduh feed peringatan CAP XML/JSON serta peta FeatureCollection GeoJSON
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => handleDownload('cap_xml')}
                  className="h-9 px-gutter-sm bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary"
                >
                  Unduh CAP XML
                </button>
                <button
                  type="button"
                  onClick={() => handleDownload('cap_json')}
                  className="h-9 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
                >
                  Unduh CAP JSON
                </button>
                <button
                  type="button"
                  onClick={() => handleDownload('geojson')}
                  className="h-9 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
                >
                  Unduh GeoJSON
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={interopDas}
                  onChange={(e) => setInteropDas(e.target.value)}
                  className="h-9 px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
                >
                  <option value="">Semua DAS</option>
                  {DAS_OPTIONS.map((d) => (
                    <option key={d.das_id} value={d.das_id}>
                      {d.shortLabel} · {d.das_name}
                    </option>
                  ))}
                </select>

                {previewFormat === 'geojson' && (
                  <select
                    value={interopLayer}
                    onChange={(e) => setInteropLayer(e.target.value)}
                    className="h-9 px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
                  >
                    <option value="all">Semua Layer (Routes + Titik Kumpul + Stasiun + Aset)</option>
                    <option value="routes">routes (Jalur Evakuasi)</option>
                    <option value="assembly_points">assembly_points (Titik Kumpul)</option>
                    <option value="stations">stations (42 Titik Pantau)</option>
                    <option value="critical_assets">critical_assets (Aset Kritis)</option>
                  </select>
                )}
              </div>

              <div className="inline-flex border border-border rounded-sm overflow-hidden">
                {[
                  { id: 'cap_xml', label: 'CAP v1.2 XML' },
                  { id: 'cap_json', label: 'CAP v1.2 JSON' },
                  { id: 'geojson', label: 'GeoJSON' },
                ].map((fmt) => (
                  <button
                    key={fmt.id}
                    type="button"
                    onClick={() => setPreviewFormat(fmt.id)}
                    className={`h-8 px-gutter-sm font-label text-label-sm ${
                      previewFormat === fmt.id
                        ? 'bg-primary text-on-primary'
                        : 'bg-surface text-primary hover:bg-canvas'
                    }`}
                  >
                    {fmt.label}
                  </button>
                ))}
              </div>
            </div>

            <pre className="p-gutter-md bg-canvas border border-border rounded font-mono text-mono-code text-primary overflow-x-auto max-h-[460px]">
              {isPreviewLoading ? 'Memuat payload standar...' : previewText || 'Tidak ada data untuk filter ini.'}
            </pre>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-gutter-sm pt-2 border-t border-border">
              <div className="p-2 bg-canvas border border-border rounded-sm">
                <div className="font-label text-label-sm text-muted">Endpoint CAP XML</div>
                <code className="font-mono text-label-sm text-primary break-all">/api/v1/interop/cap.xml</code>
              </div>
              <div className="p-2 bg-canvas border border-border rounded-sm">
                <div className="font-label text-label-sm text-muted">Endpoint CAP JSON</div>
                <code className="font-mono text-label-sm text-primary break-all">/api/v1/interop/cap.json</code>
              </div>
              <div className="p-2 bg-canvas border border-border rounded-sm">
                <div className="font-label text-label-sm text-muted">Endpoint GeoJSON RFC 7946</div>
                <code className="font-mono text-label-sm text-primary break-all">/api/v1/interop/geojson</code>
              </div>
            </div>
          </article>
        </section>
      )}
    </div>
  );
}
