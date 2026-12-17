import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  ALL_NAV_ITEMS,
  getVisibleNavGroups,
  ROLE_SHORT_LABELS,
} from '../config/navigation';
import { useAuth } from '../context/AuthContext';
import { fetchAlertsRequest } from '../lib/api';
import { ManualAlertModal } from './ManualAlertModal';

function formatWibTime(date) {
  return new Intl.DateTimeFormat('id-ID', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: 'Asia/Jakarta',
  }).format(date);
}

export function LayoutShell() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(() => new Date());
  const [showManualModal, setShowManualModal] = useState(false);
  const [manualNotice, setManualNotice] = useState(null);

  const pendingAlertsQuery = useQuery({
    queryKey: ['pending-alerts-badge'],
    queryFn: () => fetchAlertsRequest({ confirmation_status: 'PENDING', limit: 50 }),
    enabled: Boolean(user),
    refetchInterval: 5000,
  });
  const pendingAlertCount = pendingAlertsQuery.data?.total ?? 0;

  const navGroups = useMemo(
    () => (user ? getVisibleNavGroups(user.role_code) : []),
    [user]
  );

  const activeNavItem = useMemo(
    () => ALL_NAV_ITEMS.find((item) => location.pathname.startsWith(item.path)),
    [location.pathname]
  );

  const roleChipLabel = user
    ? ROLE_SHORT_LABELS[user.role_code] || user.role_code
    : '';

  return (
    <div className="min-h-screen flex bg-canvas">
      {/* 1. FIXED LEFT SIDEBAR (240px expanded / 64px collapsed, solid #264653) */}
      <aside
        className={`${
          sidebarCollapsed ? 'w-16' : 'w-60'
        } shrink-0 min-h-screen bg-primary text-sidebar-text flex flex-col justify-between border-r border-sidebar-divider transition-all duration-state-change ease-state-change`}
      >
        <div>
          {/* Brand Header (64px) */}
          <div className="h-16 px-gutter-base flex items-center gap-gutter-sm border-b border-sidebar-divider">
            <div
              className="w-8 h-8 rounded-sm bg-secondary flex items-center justify-center shrink-0"
              aria-hidden="true"
            >
              <svg
                className="w-5 h-5 text-on-secondary"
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
            {!sidebarCollapsed && (
              <div className="min-w-0">
                <div className="font-headline text-headline-card text-on-primary leading-tight truncate">
                  SiagaDAS
                </div>
                <div className="font-label text-label-sm text-sidebar-muted truncate">
                  Pusdalops BPBD Sumbar
                </div>
              </div>
            )}
          </div>

          {/* Navigation Groups filtered by role_code */}
          <nav className="p-gutter-md flex flex-col gap-gutter-lg" aria-label="Navigasi Utama">
            {navGroups.map((group) => (
              <div key={group.id} className="flex flex-col gap-gutter-xs">
                {!sidebarCollapsed && (
                  <div className="px-gutter-sm pb-gutter-xs font-label text-label-sm uppercase tracking-wider text-sidebar-muted">
                    {group.label}
                  </div>
                )}

                {group.items.map((item) => (
                  <NavLink
                    key={item.id}
                    to={item.path}
                    title={sidebarCollapsed ? item.label : undefined}
                    className={({ isActive }) =>
                      `flex items-center ${
                        sidebarCollapsed ? 'justify-center' : 'justify-between'
                      } px-gutter-sm py-gutter-sm rounded-sm transition-colors duration-state-change ease-state-change ${
                        isActive
                          ? 'bg-secondary text-on-secondary font-label text-label-md'
                          : 'text-sidebar-text hover:bg-sidebar-divider font-body text-body-md'
                      }`
                    }
                  >
                    <span className="flex items-center gap-gutter-sm min-w-0">
                      <span
                        className="material-symbols-outlined text-[18px] shrink-0"
                        aria-hidden="true"
                      >
                        {item.icon}
                      </span>
                      {!sidebarCollapsed && <span className="truncate">{item.label}</span>}
                    </span>
                    {!sidebarCollapsed &&
                      item.id === 'antrean-validasi' &&
                      pendingAlertCount > 0 && (
                        <span
                          role="status"
                          aria-label={`${pendingAlertCount} antrean validasi menunggu`}
                          className="inline-flex items-center justify-center min-w-[20px] h-5 px-1.5 bg-awas text-awas-foreground rounded-sm font-label text-label-sm tabular-nums shrink-0"
                        >
                          {pendingAlertCount}
                        </span>
                      )}
                  </NavLink>
                ))}
              </div>
            ))}
          </nav>
        </div>

        {/* Sidebar Footer */}
        <div className="p-gutter-md border-t border-sidebar-divider flex flex-col gap-gutter-md">
          <div
            className={`flex items-center ${
              sidebarCollapsed ? 'justify-center' : 'justify-between'
            } gap-gutter-sm`}
          >
            {!sidebarCollapsed && user && (
              <div className="min-w-0">
                <div className="font-label text-label-md text-on-primary truncate">
                  {user.full_name}
                </div>
                <div className="font-body text-body-sm text-sidebar-muted truncate">
                  {roleChipLabel}
                </div>
              </div>
            )}
            <button
              type="button"
              onClick={() => setSidebarCollapsed((prev) => !prev)}
              aria-label={sidebarCollapsed ? 'Perluas sidebar' : 'Ciutkan sidebar'}
              className="w-7 h-7 inline-flex items-center justify-center rounded-sm border border-sidebar-divider text-sidebar-text hover:bg-sidebar-divider transition-colors duration-state-change ease-state-change shrink-0"
            >
              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                {sidebarCollapsed ? 'chevron_right' : 'chevron_left'}
              </span>
            </button>
          </div>

          <button
            type="button"
            onClick={logout}
            title={sidebarCollapsed ? 'Keluar' : undefined}
            className="w-full py-1.5 px-gutter-sm rounded-sm border border-sidebar-muted text-sidebar-text font-label text-label-md hover:bg-sidebar-divider transition-colors duration-state-change ease-state-change inline-flex items-center justify-center gap-gutter-xs"
          >
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              logout
            </span>
            {!sidebarCollapsed && <span>Keluar</span>}
          </button>
        </div>
      </aside>

      {/* RIGHT WORKSPACE COLUMN */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* 2. TOP NAVBAR (64px height, solid #FFFFFF, 1px #D8DFE2 bottom border) */}
        <header className="h-16 min-h-16 bg-surface border-b border-border px-gutter-base flex items-center justify-between gap-gutter-xs shrink-0">
          {/* Left: Page Title + Timestamp */}
          <div className="flex items-baseline gap-gutter-sm min-w-0">
            <h1 className="font-headline text-headline-page text-primary truncate">
              {activeNavItem ? activeNavItem.label : 'SiagaDAS'}
            </h1>
            <span className="font-body text-body-sm text-muted tabular-nums whitespace-nowrap">
              Diperbarui {formatWibTime(lastUpdated)} WIB
            </span>
          </div>

          {/* Right: Manual Trigger (A1), Status Pill, Refresh, Role Chip */}
          <div className="flex items-center gap-gutter-xs shrink-0">
            {user?.role_code === 'A1' && (
              <button
                type="button"
                onClick={() => setShowManualModal(true)}
                className="h-8 px-gutter-sm bg-awas text-awas-foreground rounded-sm font-label text-label-sm inline-flex items-center gap-1 shrink-0 hover:opacity-90 transition-colors duration-state-change ease-state-change"
              >
                + Pemicu Manual
              </button>
            )}

            <div
              className="h-8 px-gutter-sm bg-canvas border border-border rounded-sm inline-flex items-center gap-1.5 shrink-0"
              title="Status koneksi sistem"
            >
              <span
                role="status"
                aria-label="Sistem Aktif"
                className="inline-block w-2 h-2 rounded-full bg-secondary shrink-0"
              />
              <span className="font-label text-label-sm text-primary hidden sm:inline">
                Terhubung
              </span>
            </div>

            <button
              type="button"
              onClick={() => setLastUpdated(new Date())}
              aria-label="Muat ulang waktu"
              className="h-8 w-8 bg-surface text-primary border border-border rounded-sm inline-flex items-center justify-center shrink-0 hover:bg-canvas transition-colors duration-state-change ease-state-change"
            >
              <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                refresh
              </span>
            </button>

            <span className="h-8 px-gutter-sm bg-canvas border border-border rounded-sm inline-flex items-center shrink-0 font-label text-label-sm text-primary">
              {roleChipLabel}
            </span>
          </div>
        </header>

        {/* 3. MAIN CONTENT AREA (#F4F6F7 canvas, 24px padding) */}
        <main className="p-page-margin flex-1">
          {manualNotice && (
            <div
              role="status"
              className="mb-gutter-base px-gutter-base py-gutter-sm bg-surface border border-secondary rounded-sm flex items-center justify-between gap-gutter-sm"
            >
              <span className="font-body text-body-md text-primary">{manualNotice}</span>
              <button
                type="button"
                onClick={() => setManualNotice(null)}
                className="font-label text-label-sm text-primary underline shrink-0"
              >
                Tutup
              </button>
            </div>
          )}
          <Outlet />
        </main>
      </div>

      {showManualModal && (
        <ManualAlertModal
          onClose={() => setShowManualModal(false)}
          onTriggered={(created) =>
            setManualNotice(
              `Peringatan manual #${created.alert_id} (${created.alert_level}) untuk ${created.das_id} berhasil dipicu dan disebarkan.`
            )
          }
        />
      )}
    </div>
  );
}
