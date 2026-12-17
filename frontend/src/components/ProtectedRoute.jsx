import { Link, Navigate, useLocation } from 'react-router-dom';
import { getDefaultRouteForRole, ROLE_SHORT_LABELS } from '../config/navigation';
import { useAuth } from '../context/AuthContext';

export function ProtectedRoute({ allowedRoles, children }) {
  const { user, isAuthenticated, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="min-h-screen bg-canvas flex items-center justify-center p-gutter-lg">
        <div className="bg-surface border border-border rounded-md px-gutter-lg py-gutter-base text-body-md text-primary">
          Memeriksa sesi pengguna SiagaDAS...
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.role_code)) {
    const defaultRoute = getDefaultRouteForRole(user.role_code);
    return (
      <div className="bg-surface border border-border rounded-md p-gutter-lg max-w-xl">
        <div className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-sm bg-awas text-awas-foreground font-label text-label-sm uppercase">
          Akses Ditolak (403)
        </div>
        <h2 className="mt-gutter-md font-headline text-headline-card text-primary">
          Peran Anda tidak berwenang membuka halaman ini
        </h2>
        <p className="mt-gutter-sm font-body text-body-md text-muted">
          Akun Anda masuk sebagai{' '}
          <span className="font-label text-primary">
            {ROLE_SHORT_LABELS[user.role_code] || user.role_code}
          </span>
          . Halaman yang diminta tidak termasuk dalam hak akses RBAC peran tersebut.
        </p>
        <div className="mt-gutter-base">
          <Link
            to={defaultRoute}
            className="inline-flex items-center gap-gutter-xs h-9 px-gutter-base rounded-sm bg-primary text-on-primary font-label text-label-md hover:bg-secondary hover:text-on-secondary transition-colors duration-state-change ease-state-change"
          >
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              arrow_back
            </span>
            <span>Kembali ke Halaman Utama</span>
          </Link>
        </div>
      </div>
    );
  }

  return children;
}
