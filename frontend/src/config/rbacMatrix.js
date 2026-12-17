export const RBAC_MODULES = [
  {
    code: 'F1',
    label: 'F1 · Dashboard Risiko',
    rTags: ['dashboard:read', 'dashboard:read_nagari'],
    wTags: ['dashboard:write'],
    aTags: ['dashboard:approve'],
    canonical: { R: 'dashboard:read', W: 'dashboard:write', A: 'dashboard:approve' },
  },
  {
    code: 'F2',
    label: 'F2 · Pemantauan Sensor',
    rTags: ['telemetry:read', 'telemetry:read_das', 'telemetry:read_nagari', 'sync_batch:read', 'maintenance:read'],
    wTags: ['maintenance:create', 'maintenance:update', 'telemetry:write'],
    aTags: ['maintenance:approve'],
    canonical: { R: 'telemetry:read', W: 'maintenance:update', A: 'maintenance:approve' },
  },
  {
    code: 'F3',
    label: 'F3 · Antrean Validasi',
    rTags: ['upstream_report:read', 'upstream_report:read_own', 'upstream_report:read_nagari'],
    wTags: ['upstream_report:create'],
    aTags: ['upstream_report:verify'],
    canonical: { R: 'upstream_report:read', W: 'upstream_report:create', A: 'upstream_report:verify' },
  },
  {
    code: 'F4',
    label: 'F4 · Peringatan & CAP',
    rTags: ['alert:read', 'alert:read_nagari', 'alert:read_waspada_plus', 'delivery:read', 'delivery:read_nagari', 'interop:cap_geojson_read'],
    wTags: ['alert:manual'],
    aTags: ['alert:confirm', 'alert:reject', 'alert:cancel_false_alarm'],
    canonical: { R: 'alert:read', W: 'alert:manual', A: 'alert:confirm' },
  },
  {
    code: 'F5',
    label: 'F5 · Templat Pesan',
    rTags: ['template:read', 'template:crud'],
    wTags: ['template:create', 'template:update', 'template:crud'],
    aTags: ['template:approve', 'template:crud'],
    canonical: { R: 'template:read', W: 'template:update', A: 'template:approve' },
  },
  {
    code: 'F6',
    label: 'F6 · Inventaris & Rentan',
    rTags: [
      'resident:read',
      'resident:read_nagari',
      'resident:read_assigned',
      'resident:read_aggregate',
      'resident:crud',
      'resident:crud_nagari',
      'volunteer_assignment:read',
      'volunteer_assignment:read_own',
      'volunteer_assignment:crud',
      'volunteer_assignment:crud_nagari',
    ],
    wTags: [
      'resident:crud',
      'resident:crud_nagari',
      'volunteer_assignment:create',
      'volunteer_assignment:update',
      'volunteer_assignment:crud',
      'volunteer_assignment:crud_nagari',
    ],
    aTags: ['resident:approve'],
    canonical: { R: 'resident:read', W: 'resident:crud', A: 'resident:approve' },
  },
  {
    code: 'F7',
    label: 'F7 · Peta & Jalur Evakuasi',
    rTags: ['evacuation:read', 'evacuation:crud', 'evacuation:crud_nagari'],
    wTags: ['evacuation:crud', 'evacuation:crud_nagari'],
    aTags: ['evacuation:approve'],
    canonical: { R: 'evacuation:read', W: 'evacuation:crud', A: 'evacuation:approve' },
  },
  {
    code: 'F8',
    label: 'F8 · Latihan & Laporan',
    rTags: ['drill:read', 'drill:read_nagari', 'readiness:read', 'readiness:read_nagari'],
    wTags: ['drill:create', 'drill:update', 'drill:attendance', 'readiness:create_nagari', 'readiness:update_nagari'],
    aTags: ['drill:approve', 'readiness:approve'],
    canonical: { R: 'drill:read', W: 'drill:update', A: 'readiness:approve' },
  },
  {
    code: 'F9',
    label: 'F9 · Akun, Master & Audit',
    rTags: ['master:read', 'master:crud', 'threshold:read', 'audit_log:read', 'user:crud'],
    wTags: ['master:crud', 'threshold:create', 'threshold:update', 'user:crud'],
    aTags: ['threshold:activate'],
    canonical: { R: 'master:read', W: 'user:crud', A: 'threshold:activate' },
  },
];

function toTagList(permissionsJson) {
  if (Array.isArray(permissionsJson)) {
    return permissionsJson.filter((item) => typeof item === 'string');
  }
  return [];
}

export function rolePermissionsToMatrix(permissionsJson) {
  const tags = new Set(toTagList(permissionsJson));
  const result = {};

  for (const mod of RBAC_MODULES) {
    result[mod.code] = {
      R: mod.rTags.some((t) => tags.has(t)),
      W: mod.wTags.some((t) => tags.has(t)),
      A: mod.aTags.some((t) => tags.has(t)),
    };
  }
  return result;
}

export function applyMatrixChangesToPermissions(originalPermissionsJson, initialMatrix, nextMatrix) {
  const existingTags = toTagList(originalPermissionsJson);
  const allModuleTags = new Set();
  for (const mod of RBAC_MODULES) {
    mod.rTags.forEach((t) => allModuleTags.add(t));
    mod.wTags.forEach((t) => allModuleTags.add(t));
    mod.aTags.forEach((t) => allModuleTags.add(t));
  }

  const nextSet = new Set(existingTags.filter((t) => !allModuleTags.has(t)));

  for (const mod of RBAC_MODULES) {
    const prevFlags = initialMatrix?.[mod.code] || { R: false, W: false, A: false };
    const currFlags = nextMatrix?.[mod.code] || { R: false, W: false, A: false };
    const changed =
      prevFlags.R !== currFlags.R || prevFlags.W !== currFlags.W || prevFlags.A !== currFlags.A;

    if (!changed) {
      const modBucket = new Set([...mod.rTags, ...mod.wTags, ...mod.aTags]);
      existingTags.forEach((tag) => {
        if (modBucket.has(tag)) {
          nextSet.add(tag);
        }
      });
    } else {
      if (currFlags.R) nextSet.add(mod.canonical.R);
      if (currFlags.W) nextSet.add(mod.canonical.W);
      if (currFlags.A) nextSet.add(mod.canonical.A);
    }
  }

  return Array.from(nextSet);
}

export function areMatricesEqual(a, b) {
  for (const mod of RBAC_MODULES) {
    const rowA = a?.[mod.code] || {};
    const rowB = b?.[mod.code] || {};
    if (Boolean(rowA.R) !== Boolean(rowB.R)) return false;
    if (Boolean(rowA.W) !== Boolean(rowB.W)) return false;
    if (Boolean(rowA.A) !== Boolean(rowB.A)) return false;
  }
  return true;
}
