import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { EvacuationMap } from '../components/EvacuationMap';
import { fetchPublicNagariRequest } from '../lib/api';

const STATUS_BANNER_STYLE = {
  NORMAL: {
    container: 'bg-surface border-secondary',
    badge: 'bg-secondary text-on-secondary',
    headline: 'Aman Terkendali — Tidak Ada Peringatan Dini Aktif',
  },
  WASPADA: {
    container: 'bg-surface border-waspada',
    badge: 'bg-waspada text-on-waspada',
    headline: 'Status WASPADA — Pantau Kenaikan Muka Air & Cuaca',
  },
  SIAGA: {
    container: 'bg-surface border-siaga',
    badge: 'bg-siaga text-on-siaga',
    headline: 'Status SIAGA — Bersiap Evakuasi ke Titik Kumpul Aman',
  },
  AWAS: {
    container: 'bg-awas/10 border-awas',
    badge: 'bg-awas text-awas-foreground',
    headline: 'Status AWAS — Segera Evakuasi ke Titik Kumpul Aman',
  },
};

const ROUTE_STATUS_BADGE = {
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

export function PublicNagariPage() {
  const { nagariSlug } = useParams();
  const [selectedApId, setSelectedApId] = useState(null);
  const [selectedRouteId, setSelectedRouteId] = useState(null);

  const publicQuery = useQuery({
    queryKey: ['public-nagari', nagariSlug],
    queryFn: () => fetchPublicNagariRequest(nagariSlug),
    enabled: Boolean(nagariSlug),
    refetchInterval: 15000,
    retry: false,
  });

  const info = publicQuery.data;
  const currentStatus = info?.current_status || 'NORMAL';
  const bannerCfg = STATUS_BANNER_STYLE[currentStatus] || STATUS_BANNER_STYLE.NORMAL;

  return (
    <div className="min-h-screen bg-canvas flex flex-col">
      {/* Header Publik */}
      <header className="min-h-16 py-2 bg-primary text-on-primary px-4 sm:px-gutter-lg border-b border-sidebar-divider flex flex-wrap items-center justify-between gap-gutter-sm">
        <div className="flex items-center gap-gutter-sm">
          <div
            className="w-8 h-8 rounded-sm bg-secondary flex items-center justify-center shrink-0"
            aria-hidden="true"
          >
            <span className="material-symbols-outlined text-[18px] text-on-secondary">
              waves
            </span>
          </div>
          <div>
            <div className="font-headline text-headline-card leading-tight">
              SiagaDAS — Info Publik Warga
            </div>
            <div className="font-body text-body-sm text-sidebar-muted">
              Akses Resmi Tanpa Login · Jalur Evakuasi & Titik Kumpul
            </div>
          </div>
        </div>

        <div className="flex items-center gap-gutter-xs">
          <button
            type="button"
            onClick={() => publicQuery.refetch()}
            className="h-8 px-gutter-sm rounded-sm border border-sidebar-divider text-sidebar-text font-label text-label-sm inline-flex items-center gap-1 hover:bg-sidebar-divider"
          >
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              refresh
            </span>
            <span>Perbarui</span>
          </button>
          <Link
            to="/login"
            className="h-8 px-gutter-md rounded-sm border border-sidebar-muted text-sidebar-text font-label text-label-sm inline-flex items-center hover:bg-sidebar-divider transition-colors duration-state-change ease-state-change"
          >
            Masuk Petugas
          </Link>
        </div>
      </header>

      <main className="p-4 sm:p-page-margin max-w-6xl w-full mx-auto flex-1 flex flex-col gap-gutter-base">
        {publicQuery.isLoading ? (
          <div className="bg-surface border border-border rounded-lg p-gutter-lg text-center font-body text-body-md text-muted">
            Memuat informasi status wilayah dan peta evakuasi...
          </div>
        ) : publicQuery.isError ? (
          <div className="bg-surface border border-awas rounded-lg p-gutter-lg flex flex-col gap-gutter-md">
            <div>
              <span className="px-gutter-sm py-0.5 rounded-sm bg-awas text-awas-foreground font-label text-label-sm uppercase">
                WILAYAH TIDAK DITEMUKAN
              </span>
              <h1 className="mt-gutter-sm font-headline text-headline-page text-primary">
                Nagari "{nagariSlug}" belum tersedia
              </h1>
              <p className="mt-1 font-body text-body-md text-muted">
                {publicQuery.error?.message || 'Periksa kembali tautan nagari Anda atau pilih salah satu wilayah berikut:'}
              </p>
            </div>
            <div className="flex flex-wrap gap-gutter-xs">
              {[
                { slug: 'indarung', label: 'Nagari Indarung' },
                { slug: 'banda-buat', label: 'Nagari Banda Buat' },
                { slug: 'lambung-bukit', label: 'Nagari Lambung Bukit' },
              ].map((item) => (
                <Link
                  key={item.slug}
                  to={`/publik/${item.slug}`}
                  className="h-9 px-gutter-md bg-canvas text-primary border border-border rounded-sm font-label text-label-md inline-flex items-center hover:bg-surface"
                >
                  {item.label}
                </Link>
              ))}
            </div>
          </div>
        ) : (
          <>
            {/* 1. Banner Status Bencana Terkini */}
            <section
              aria-label="Status Bencana Wilayah"
              className={`border-2 rounded-lg p-gutter-base sm:p-gutter-lg flex flex-col gap-gutter-sm ${bannerCfg.container}`}
            >
              <div className="flex flex-wrap items-start justify-between gap-gutter-sm">
                <div>
                  <div className="flex flex-wrap items-center gap-gutter-xs">
                    <span
                      className={`px-gutter-sm py-1 rounded-sm font-label text-label-sm uppercase ${bannerCfg.badge}`}
                    >
                      STATUS {currentStatus}
                    </span>
                    <span className="font-body text-body-sm text-muted">
                      {info.das_name} · {info.nagari_id}
                    </span>
                  </div>
                  <h1 className="mt-gutter-xs font-headline text-headline-page text-primary">
                    {info.nagari_name}
                  </h1>
                </div>
                <div className="font-body text-body-sm text-muted tabular-nums">
                  Diperbarui {formatWibDateTime(info.updated_at)}
                </div>
              </div>

              <div className="p-gutter-md bg-canvas border border-border rounded flex flex-col gap-1">
                <div className="font-label text-label-lg text-primary">
                  {bannerCfg.headline}
                </div>
                <p className="font-body text-body-md text-primary">
                  {info.active_alert?.message ||
                    'Kondisi aliran sungai terpantau aman. Tetap kenali lokasi titik kumpul dan jalur evakuasi resmi di bawah ini.'}
                </p>
                {info.active_alert?.triggered_at && (
                  <div className="font-body text-body-sm text-muted tabular-nums">
                    Peringatan dipicu pada: {formatWibDateTime(info.active_alert.triggered_at)}
                  </div>
                )}
              </div>
            </section>

            {/* 2. Peta Jalur Evakuasi + Daftar Titik Kumpul & Rute */}
            <section className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-base items-start">
              {/* Peta OSM */}
              <article className="lg:col-span-7 bg-surface border border-border rounded-lg overflow-hidden flex flex-col">
                <div className="px-gutter-base py-gutter-md border-b border-border">
                  <h2 className="font-headline text-headline-card text-primary">
                    Peta Resmi Jalur Evakuasi & Titik Kumpul
                  </h2>
                  <p className="font-body text-body-sm text-muted">
                    Ketuk penanda titik kumpul atau garis jalur untuk menyorot lokasi aman
                  </p>
                </div>

                <EvacuationMap
                  assemblyPoints={info.assembly_points || []}
                  evacuationRoutes={info.evacuation_routes || []}
                  selectedAssemblyPointId={selectedApId}
                  selectedRouteId={selectedRouteId}
                  onSelectAssemblyPoint={(id) => setSelectedApId(id)}
                  onSelectRoute={(id) => setSelectedRouteId(id)}
                />

                <div className="px-gutter-base py-gutter-sm bg-canvas border-t border-border flex flex-wrap items-center gap-gutter-md font-body text-body-sm text-primary">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="w-5 h-1 bg-[#2A9D8F] inline-block" />
                    <span>LAYAK</span>
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="w-5 h-1 bg-[#E9C46A] inline-block" />
                    <span>PERLU PERBAIKAN</span>
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="w-5 border-b-2 border-dashed border-[#E76F51] inline-block" />
                    <span>TERPUTUS</span>
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="w-3 h-3 rounded-full bg-[#2A9D8F] border-2 border-[#264653] inline-block" />
                    <span>Titik Kumpul Aman</span>
                  </span>
                </div>
              </article>

              {/* Titik Kumpul & Jalur Evakuasi */}
              <div className="lg:col-span-5 flex flex-col gap-gutter-base">
                <article className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-sm">
                  <div className="flex items-center justify-between gap-gutter-sm pb-gutter-sm border-b border-border">
                    <h2 className="font-headline text-headline-card text-primary">
                      Titik Kumpul Aman ({info.assembly_points?.length || 0})
                    </h2>
                  </div>

                  {!info.assembly_points || info.assembly_points.length === 0 ? (
                    <div className="py-4 font-body text-body-sm text-muted">
                      Belum ada titik kumpul aktif terdaftar untuk nagari ini.
                    </div>
                  ) : (
                    info.assembly_points.map((ap) => {
                      const active = selectedApId === ap.assembly_point_id;
                      return (
                        <div
                          key={ap.assembly_point_id}
                          onClick={() => setSelectedApId(ap.assembly_point_id)}
                          className={`rounded p-gutter-md flex flex-col gap-gutter-xs cursor-pointer transition-colors ${
                            active
                              ? 'border-2 border-primary bg-canvas'
                              : 'border border-border bg-surface hover:bg-canvas'
                          }`}
                        >
                          <div className="flex items-start justify-between gap-gutter-sm">
                            <div className="font-label text-label-md text-primary">
                              {ap.point_name}
                            </div>
                            {ap.capacity != null && (
                              <span className="px-1.5 py-0.5 bg-canvas border border-border rounded-sm font-label text-label-sm text-primary shrink-0 tabular-nums">
                                Kapasitas {ap.capacity} jiwa
                              </span>
                            )}
                          </div>
                          {ap.address_desc && (
                            <p className="font-body text-body-sm text-muted">{ap.address_desc}</p>
                          )}
                          <div className="flex flex-wrap items-center gap-gutter-xs pt-1" onClick={(e) => e.stopPropagation()}>
                            <a
                              href={ap.gmaps_dir_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="flex-1 h-9 px-gutter-sm bg-primary text-on-primary rounded-sm font-label text-label-sm inline-flex items-center justify-center gap-1.5 hover:bg-secondary"
                            >
                              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                                directions_walk
                              </span>
                              <span>Navigasi Google Maps</span>
                            </a>
                            <a
                              href={ap.gmaps_search_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="h-9 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm inline-flex items-center justify-center gap-1 hover:bg-canvas"
                            >
                              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                                pin_drop
                              </span>
                              <span>Pin</span>
                            </a>
                          </div>
                        </div>
                      );
                    })
                  )}
                </article>

                <article className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-sm">
                  <div className="pb-gutter-sm border-b border-border">
                    <h2 className="font-headline text-headline-card text-primary">
                      Kondisi Jalur Evakuasi ({info.evacuation_routes?.length || 0})
                    </h2>
                  </div>

                  {!info.evacuation_routes || info.evacuation_routes.length === 0 ? (
                    <div className="py-4 font-body text-body-sm text-muted">
                      Belum ada jalur evakuasi terdaftar.
                    </div>
                  ) : (
                    info.evacuation_routes.map((route) => {
                      const active = selectedRouteId === route.route_id;
                      return (
                        <div
                          key={route.route_id}
                          onClick={() => setSelectedRouteId(route.route_id)}
                          className={`rounded p-gutter-sm flex items-center justify-between gap-gutter-sm cursor-pointer ${
                            active
                              ? 'border-2 border-primary bg-canvas'
                              : 'border border-border bg-surface hover:bg-canvas'
                          }`}
                        >
                          <div className="min-w-0">
                            <div className="font-label text-label-md text-primary truncate">
                              {route.route_name}
                            </div>
                            <div className="font-body text-body-sm text-muted tabular-nums">
                              {route.estimated_minutes != null
                                ? `Estimasi ${route.estimated_minutes} menit jalan kaki`
                                : 'Jalur evakuasi resmi'}
                            </div>
                          </div>
                          <span
                            className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase shrink-0 ${
                              ROUTE_STATUS_BADGE[route.condition_status] || 'bg-canvas text-primary'
                            }`}
                          >
                            {route.condition_status}
                          </span>
                        </div>
                      );
                    })
                  )}
                </article>
              </div>
            </section>

            {/* 3. Daftar Hotline Darurat Resmi */}
            <section
              aria-label="Kontak Hotline Darurat Resmi"
              className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md"
            >
              <div>
                <h2 className="font-headline text-headline-card text-primary">
                  Kontak Hotline Darurat Resmi
                </h2>
                <p className="font-body text-body-sm text-muted">
                  Hubungi posko darurat resmi BPBD, Basarnas, Puskesmas, atau Posko Wali Nagari terdekat
                </p>
              </div>

              {!info.hotlines || info.hotlines.length === 0 ? (
                <div className="font-body text-body-sm text-muted">
                  Belum ada kontak darurat terdaftar.
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-gutter-sm">
                  {info.hotlines.map((hotline, idx) => (
                    <a
                      key={`${hotline.category}-${hotline.phone_number}-${idx}`}
                      href={`tel:${hotline.phone_number.replace(/[^0-9+]/g, '')}`}
                      className="p-gutter-md bg-canvas border border-border rounded flex items-center justify-between gap-gutter-sm hover:border-primary transition-colors"
                    >
                      <div className="min-w-0">
                        <span className="inline-block px-1.5 py-0.5 bg-surface border border-border rounded-sm font-label text-label-sm uppercase text-muted mb-1">
                          {hotline.category}
                        </span>
                        <div className="font-label text-label-md text-primary truncate">
                          {hotline.label}
                        </div>
                        <div className="font-mono text-mono-code text-secondary-ink mt-0.5 tabular-nums">
                          {hotline.phone_number}
                        </div>
                      </div>
                      <span
                        className="w-9 h-9 rounded-sm bg-primary text-on-primary inline-flex items-center justify-center shrink-0"
                        aria-hidden="true"
                      >
                        <span className="material-symbols-outlined text-[18px]">call</span>
                      </span>
                    </a>
                  ))}
                </div>
              )}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
