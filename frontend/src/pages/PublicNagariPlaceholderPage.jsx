import { Link, useParams } from 'react-router-dom';

export function PublicNagariPlaceholderPage() {
  const { nagariSlug } = useParams();

  return (
    <div className="min-h-screen bg-canvas flex flex-col">
      <header className="h-16 bg-primary text-on-primary px-gutter-lg border-b border-sidebar-divider flex items-center justify-between">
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
              SiagaDAS — Informasi Publik Warga
            </div>
            <div className="font-body text-body-sm text-sidebar-muted">
              Akses Terbuka Tanpa Login
            </div>
          </div>
        </div>

        <Link
          to="/login"
          className="h-8 px-gutter-md rounded-sm border border-sidebar-muted text-sidebar-text font-label text-label-sm inline-flex items-center hover:bg-sidebar-divider transition-colors duration-state-change ease-state-change"
        >
          Masuk Petugas
        </Link>
      </header>

      <main className="p-page-margin max-w-4xl w-full mx-auto flex-1">
        <div className="bg-surface border border-border rounded-md p-gutter-lg flex flex-col gap-gutter-md">
          <div className="flex items-center justify-between gap-gutter-sm pb-gutter-md border-b border-border">
            <div>
              <span className="px-gutter-sm py-0.5 rounded-sm bg-secondary text-on-secondary font-label text-label-sm">
                RUTE PUBLIK (FE-07)
              </span>
              <h1 className="mt-gutter-sm font-headline text-headline-page text-primary">
                Status Wilayah: <span className="font-mono">{nagariSlug}</span>
              </h1>
            </div>
          </div>

          <p className="font-body text-body-md text-muted">
            Halaman publik warga untuk nagari <strong>{nagariSlug}</strong> dapat diakses
            langsung tanpa login. Konten peta jalur evakuasi resmi, titik kumpul aman, dan
            kontak hotline darurat akan diimplementasikan lengkap pada issue <strong>FE-07</strong>.
          </p>
        </div>
      </main>
    </div>
  );
}
