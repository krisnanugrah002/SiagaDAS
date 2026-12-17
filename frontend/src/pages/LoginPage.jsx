import { useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { getDefaultRouteForRole } from '../config/navigation';
import { useAuth } from '../context/AuthContext';

export function LoginPage() {
  const { isAuthenticated, user, login, isLoggingIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');

  if (isAuthenticated && user) {
    return <Navigate to={getDefaultRouteForRole(user.role_code)} replace />;
  }

  const handleSubmit = async (event) => {
    event.preventDefault();
    setErrorMessage('');

    const trimmedUsername = username.trim();
    if (!trimmedUsername || !password) {
      setErrorMessage('Nama pengguna dan kata sandi wajib diisi.');
      return;
    }

    try {
      const response = await login({
        username: trimmedUsername,
        password,
      });
      const fromPath = location.state?.from?.pathname;
      const targetPath =
        fromPath && fromPath !== '/login'
          ? fromPath
          : getDefaultRouteForRole(response.user.role_code);
      navigate(targetPath, { replace: true });
    } catch (err) {
      setErrorMessage(err.message || 'Gagal masuk. Periksa kembali kredensial Anda.');
    }
  };

  return (
    <div className="min-h-screen bg-canvas flex flex-col justify-between p-page-margin">
      <div className="flex-1 flex items-center justify-center">
        <div className="w-full max-w-md bg-surface border border-border rounded-lg overflow-hidden">
          {/* Brand Header (Flat solid #264653 matching Sidebar Header) */}
          <div className="bg-primary px-gutter-lg py-gutter-lg border-b border-sidebar-divider flex items-center gap-gutter-md">
            <div
              className="w-10 h-10 rounded-sm bg-secondary flex items-center justify-center shrink-0"
              aria-hidden="true"
            >
              <svg
                className="w-6 h-6 text-on-secondary"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M2 7c2.5-2 5-2 7.5 0s5 2 7.5 0 3.5-1.5 5 0" />
                <path d="M2 12.5c2.5-2 5-2 7.5 0s5 2 7.5 0 3.5-1.5 5 0" />
                <path d="M2 18c2.5-2 5-2 7.5 0s5 2 7.5 0 3.5-1.5 5 0" />
              </svg>
            </div>
            <div>
              <h1 className="font-headline text-headline-page text-on-primary leading-tight">
                SiagaDAS
              </h1>
              <p className="font-body text-body-sm text-sidebar-muted">
                Sistem Mitigasi Risiko Banjir Bandang Terpadu · BPBD Sumbar
              </p>
            </div>
          </div>

          {/* Login Form */}
          <form onSubmit={handleSubmit} className="p-gutter-lg flex flex-col gap-gutter-base">
            <div>
              <h2 className="font-headline text-headline-card text-primary">
                Masuk ke Portal Operasional
              </h2>
              <p className="mt-gutter-xs font-body text-body-sm text-muted">
                Gunakan akun resmi Pusdalops, Pengelola Sensor, Perangkat Nagari, Relawan,
                Pimpinan, atau Administrator.
              </p>
            </div>

            {errorMessage && (
              <div
                role="alert"
                className="px-gutter-md py-gutter-sm rounded-sm border border-awas bg-canvas text-awas-ink font-body text-body-sm flex items-start gap-gutter-sm"
              >
                <span className="material-symbols-outlined text-[18px] shrink-0" aria-hidden="true">
                  error
                </span>
                <span>{errorMessage}</span>
              </div>
            )}

            <div className="flex flex-col gap-gutter-xs">
              <label
                htmlFor="username"
                className="font-label text-label-md text-primary"
              >
                Nama Pengguna (Username)
              </label>
              <input
                id="username"
                name="username"
                type="text"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Contoh: pusdalops"
                className="h-10 px-gutter-md rounded-sm border border-border bg-surface font-body text-body-md text-primary placeholder:text-muted focus:outline-none focus:border-secondary"
              />
            </div>

            <div className="flex flex-col gap-gutter-xs">
              <label
                htmlFor="password"
                className="font-label text-label-md text-primary"
              >
                Kata Sandi
              </label>
              <div className="relative flex items-center">
                <input
                  id="password"
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Masukkan kata sandi"
                  className="h-10 w-full pl-gutter-md pr-10 rounded-sm border border-border bg-surface font-body text-body-md text-primary placeholder:text-muted focus:outline-none focus:border-secondary"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Sembunyikan kata sandi' : 'Tampilkan kata sandi'}
                  className="absolute right-2 h-7 w-7 inline-flex items-center justify-center rounded-sm text-muted hover:text-primary"
                >
                  <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                    {showPassword ? 'visibility_off' : 'visibility'}
                  </span>
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={isLoggingIn}
              className="mt-gutter-xs h-10 px-gutter-base rounded-sm bg-primary text-on-primary font-label text-label-lg hover:bg-secondary hover:text-on-secondary disabled:opacity-60 transition-colors duration-state-change ease-state-change inline-flex items-center justify-center gap-gutter-sm"
            >
              <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                login
              </span>
              <span>{isLoggingIn ? 'Memproses...' : 'Masuk'}</span>
            </button>

            <div className="pt-gutter-md border-t border-border flex items-center justify-between gap-gutter-sm">
              <span className="font-body text-body-sm text-muted">
                Warga mencari jalur evakuasi?
              </span>
              <Link
                to="/publik/indarung"
                className="font-label text-label-sm text-secondary-ink hover:underline whitespace-nowrap"
              >
                Buka Halaman Publik Warga
              </Link>
            </div>
          </form>
        </div>
      </div>

      <footer className="text-center font-body text-body-sm text-muted pt-gutter-base">
        SiagaDAS · 3 DAS (Batang Arau, Batang Kuranji, Batang Anai) · 18 Nagari · 42 Titik Pantau
      </footer>
    </div>
  );
}
