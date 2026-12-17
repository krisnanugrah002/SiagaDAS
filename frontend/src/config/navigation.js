export const ROLE_SHORT_LABELS = {
  A1: 'A1 · Pusdalops',
  A2: 'A2 · Sensor',
  A3: 'A3 · Nagari',
  A4: 'A4 · Relawan',
  A4_KOORD: 'A4 · Koord. Relawan',
  A6: 'A6 · Pimpinan',
  A7: 'A7 · Admin',
};

export const ROLE_FULL_LABELS = {
  A1: 'Operator Pusdalops BPBD',
  A2: 'Pengelola Sensor',
  A3: 'Perangkat Nagari',
  A4: 'Relawan',
  A4_KOORD: 'Koordinator Relawan',
  A6: 'Pimpinan & Mitra Instansi',
  A7: 'Administrator Sistem',
};

export const NAV_GROUPS = [
  {
    id: 'utama',
    label: 'UTAMA',
    items: [
      {
        id: 'dashboard-risiko',
        path: '/dashboard',
        label: 'Dashboard Risiko',
        icon: 'dashboard',
        issueId: 'FE-09',
        allowedRoles: ['A1', 'A2', 'A3', 'A6', 'A7'],
      },
      {
        id: 'pemantauan-sensor',
        path: '/pemantauan-sensor',
        label: 'Pemantauan Sensor',
        icon: 'sensors',
        issueId: 'FE-02',
        allowedRoles: ['A1', 'A2', 'A3', 'A4', 'A4_KOORD', 'A6', 'A7'],
      },
      {
        id: 'antrean-validasi',
        path: '/antrean-validasi',
        label: 'Antrean Validasi',
        icon: 'fact_check',
        issueId: 'FE-03',
        allowedRoles: ['A1', 'A2', 'A3', 'A4', 'A4_KOORD', 'A6', 'A7'],
      },
      {
        id: 'peringatan-pengiriman',
        path: '/peringatan-pengiriman',
        label: 'Peringatan & Pengiriman',
        icon: 'campaign',
        issueId: 'FE-04',
        allowedRoles: ['A1', 'A2', 'A3', 'A4', 'A4_KOORD', 'A6', 'A7'],
      },
      {
        id: 'inventaris-rentan',
        path: '/inventaris-rentan',
        label: 'Inventaris & Rentan',
        icon: 'groups',
        issueId: 'FE-05',
        allowedRoles: ['A1', 'A3', 'A4', 'A4_KOORD', 'A6', 'A7'],
      },
      {
        id: 'peta-evakuasi',
        path: '/peta-evakuasi',
        label: 'Peta & Jalur Evakuasi',
        icon: 'map',
        issueId: 'FE-06',
        allowedRoles: ['A1', 'A3', 'A4', 'A4_KOORD', 'A6', 'A7'],
      },
      {
        id: 'latihan-nagari',
        path: '/latihan-nagari',
        label: 'Latihan & Laporan Nagari',
        icon: 'assignment',
        issueId: 'FE-08',
        allowedRoles: ['A1', 'A3', 'A4', 'A4_KOORD', 'A6', 'A7'],
      },
    ],
  },
  {
    id: 'administrasi',
    label: 'ADMINISTRASI',
    items: [
      {
        id: 'manajemen-akun',
        path: '/manajemen-akun',
        label: 'Manajemen Akun & RBAC',
        icon: 'admin_panel_settings',
        issueId: 'FE-10',
        allowedRoles: ['A7'],
      },
      {
        id: 'data-master',
        path: '/data-master',
        label: 'Data Master & Ambang',
        icon: 'tune',
        issueId: 'FE-11',
        allowedRoles: ['A1', 'A2', 'A6', 'A7'],
      },
      {
        id: 'audit-log',
        path: '/audit-log',
        label: 'Audit Log & API CAP',
        icon: 'history',
        issueId: 'FE-11',
        allowedRoles: ['A6', 'A7'],
      },
    ],
  },
];

export const ALL_NAV_ITEMS = NAV_GROUPS.flatMap((group) => group.items);

export function getVisibleNavGroups(roleCode) {
  return NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => item.allowedRoles.includes(roleCode)),
  })).filter((group) => group.items.length > 0);
}

export function getDefaultRouteForRole(roleCode) {
  if (roleCode === 'A4' || roleCode === 'A4_KOORD') {
    return '/peringatan-pengiriman';
  }
  return '/dashboard';
}
