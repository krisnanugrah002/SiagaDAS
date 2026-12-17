import { Navigate, Route, Routes } from 'react-router-dom';
import { LayoutShell } from './components/LayoutShell';
import { ProtectedRoute } from './components/ProtectedRoute';
import { ALL_NAV_ITEMS, getDefaultRouteForRole } from './config/navigation';
import { useAuth } from './context/AuthContext';
import { AntreanValidasiPage } from './pages/AntreanValidasiPage';
import { AuditLogCapPage } from './pages/AuditLogCapPage';
import { DashboardRisikoPage } from './pages/DashboardRisikoPage';
import { DataMasterPage } from './pages/DataMasterPage';
import { InventarisRentanPage } from './pages/InventarisRentanPage';
import { LatihanLaporanPage } from './pages/LatihanLaporanPage';
import { LoginPage } from './pages/LoginPage';
import { ManajemenAkunPage } from './pages/ManajemenAkunPage';
import { ModulePlaceholderPage } from './pages/ModulePlaceholderPage';
import { PemantauanSensorPage } from './pages/PemantauanSensorPage';
import { PeringatanPengirimanPage } from './pages/PeringatanPengirimanPage';
import { PetaJalurEvakuasiPage } from './pages/PetaJalurEvakuasiPage';
import { PublicNagariPage } from './pages/PublicNagariPage';

const MODULE_DESCRIPTIONS = {
  'dashboard-risiko': 'Ringkasan status risiko 3 DAS, ketersediaan 42 titik pantau, antrean konfirmasi 90 detik, dan pengiriman multikanal (FE-09).',
  'pemantauan-sensor': 'Tabel 42 titik pantau update in-place, grafik tren Recharts, toggle cm/m, perawatan, dan offline log (FE-02).',
  'antrean-validasi': 'Antrean konfirmasi 90 detik, bukti validasi silang multi-sensor, laporan hulu, dan checklist titik kumpul (FE-03).',
  'peringatan-pengiriman': 'Riwayat peringatan, progres pengiriman per kanal, lihat CAP/XML, tandai alarm palsu, dan templat pesan (FE-04).',
  'inventaris-rentan': 'Data penduduk terpapar, kelompok rentan, pendampingan pintu ke pintu relawan, dan aset kritis (FE-05).',
  'peta-evakuasi': 'Peta OSM/Leaflet editor pin titik kumpul, polyline jalur evakuasi GeoJSON, dan ekspor PDF/GeoJSON (FE-06).',
  'latihan-nagari': 'Jadwal latihan evakuasi, pencatatan kedatangan golden time, rekap tepat waktu, dan laporan bulanan nagari (FE-08).',
  'manajemen-akun': 'Pengelolaan akun pengguna A1-A7, status aktif, reset sandi, dan matriks hak akses RBAC (FE-10).',
  'data-master': 'Pengelolaan batas ambang berversi, data master 3 DAS & 18 nagari, titik pantau, sirene, dan token perangkat (FE-11).',
  'audit-log': 'Jejak audit immutable serta endpoint pertukaran data standar CAP XML/JSON dan GeoJSON (FE-11).',
};

function RootRedirect() {
  const { isAuthenticated, isLoading, user } = useAuth();
  if (isLoading) {
    return null;
  }
  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }
  return <Navigate to={getDefaultRouteForRole(user.role_code)} replace />;
}

export default function App() {
  return (
    <Routes>
      {/* Route Terbuka Tanpa Login */}
      <Route path="/login" element={<LoginPage />} />
      <Route path="/publik/:nagariSlug" element={<PublicNagariPage />} />

      {/* Route Terproteksi RBAC dengan Layout Shell Sidebar + Top Navbar */}
      <Route
        element={
          <ProtectedRoute>
            <LayoutShell />
          </ProtectedRoute>
        }
      >
        {ALL_NAV_ITEMS.map((item) => (
          <Route
            key={item.id}
            path={item.path}
            element={
              <ProtectedRoute allowedRoles={item.allowedRoles}>
                {item.id === 'dashboard-risiko' ? (
                  <DashboardRisikoPage />
                ) : item.id === 'pemantauan-sensor' ? (
                  <PemantauanSensorPage />
                ) : item.id === 'antrean-validasi' ? (
                  <AntreanValidasiPage />
                ) : item.id === 'peringatan-pengiriman' ? (
                  <PeringatanPengirimanPage />
                ) : item.id === 'inventaris-rentan' ? (
                  <InventarisRentanPage />
                ) : item.id === 'peta-evakuasi' ? (
                  <PetaJalurEvakuasiPage />
                ) : item.id === 'latihan-nagari' ? (
                  <LatihanLaporanPage />
                ) : item.id === 'manajemen-akun' ? (
                  <ManajemenAkunPage />
                ) : item.id === 'data-master' ? (
                  <DataMasterPage />
                ) : item.id === 'audit-log' ? (
                  <AuditLogCapPage />
                ) : (
                  <ModulePlaceholderPage
                    title={item.label}
                    issueId={item.issueId}
                    description={MODULE_DESCRIPTIONS[item.id]}
                  />
                )}
              </ProtectedRoute>
            }
          />
        ))}
      </Route>

      <Route path="/" element={<RootRedirect />} />
      <Route path="*" element={<RootRedirect />} />
    </Routes>
  );
}
