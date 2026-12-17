import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  applyMatrixChangesToPermissions,
  areMatricesEqual,
  RBAC_MODULES,
  rolePermissionsToMatrix,
} from '../config/rbacMatrix';
import { useAuth } from '../context/AuthContext';
import {
  fetchDasListRequest,
  fetchNagarisRequest,
  fetchRolesRequest,
  fetchUsersRequest,
  updateRoleRequest,
  updateUserRequest,
} from '../lib/api';

function formatLastLogin(value) {
  if (!value) return 'Belum pernah login';
  try {
    const dt = new Date(value);
    return new Intl.DateTimeFormat('id-ID', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
      timeZone: 'Asia/Jakarta',
    }).format(dt);
  } catch {
    return String(value);
  }
}

export function ManajemenAkunPage() {
  const queryClient = useQueryClient();
  const { user: currentUser } = useAuth();

  const [activeTab, setActiveTab] = useState('pengguna');
  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [feedback, setFeedback] = useState(null);

  const [selectedUserId, setSelectedUserId] = useState(null);
  const [editForm, setEditForm] = useState({
    full_name: '',
    username: '',
    email: '',
    role_id: '',
    das_id: '',
    nagari_id: '',
    agency_name: '',
  });

  const [draftMatrices, setDraftMatrices] = useState({});
  const [rbacSavedNotice, setRbacSavedNotice] = useState(false);

  const usersQuery = useQuery({
    queryKey: ['admin-users'],
    queryFn: () => fetchUsersRequest({ limit: 500 }),
  });

  const rolesQuery = useQuery({
    queryKey: ['admin-roles'],
    queryFn: () => fetchRolesRequest(),
  });

  const dasQuery = useQuery({
    queryKey: ['admin-das-list'],
    queryFn: () => fetchDasListRequest(),
  });

  const nagarisQuery = useQuery({
    queryKey: ['admin-nagaris-list'],
    queryFn: () => fetchNagarisRequest(),
  });

  const users = usersQuery.data?.items || [];
  const roles = rolesQuery.data?.items || [];
  const dasList = dasQuery.data?.items || [];
  const nagariList = nagarisQuery.data?.items || [];

  const dasMap = useMemo(() => {
    const map = new Map();
    dasList.forEach((d) => map.set(d.das_id, d));
    return map;
  }, [dasList]);

  const nagariMap = useMemo(() => {
    const map = new Map();
    nagariList.forEach((n) => map.set(n.nagari_id, n));
    return map;
  }, [nagariList]);

  const initialMatrices = useMemo(() => {
    const map = {};
    roles.forEach((role) => {
      map[role.role_id] = rolePermissionsToMatrix(role.permissions_json);
    });
    return map;
  }, [roles]);

  useEffect(() => {
    if (roles.length > 0) {
      setDraftMatrices(initialMatrices);
    }
  }, [initialMatrices, roles.length]);

  const formatScopeLabel = (u) => {
    if (!u.das_id && !u.nagari_id) return 'Global (Sistem)';
    const parts = [];
    if (u.das_id) {
      const dasObj = dasMap.get(u.das_id);
      parts.push(dasObj ? `${u.das_id} · ${dasObj.das_name}` : u.das_id);
    }
    if (u.nagari_id) {
      const nagObj = nagariMap.get(u.nagari_id);
      parts.push(nagObj ? nagObj.nagari_name : u.nagari_id);
    }
    return parts.join(' · ');
  };

  const filteredUsers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return users.filter((u) => {
      const matchesQuery =
        !q ||
        u.full_name.toLowerCase().includes(q) ||
        u.username.toLowerCase().includes(q) ||
        (u.email && u.email.toLowerCase().includes(q)) ||
        (u.agency_name && u.agency_name.toLowerCase().includes(q));
      const matchesRole = roleFilter === 'ALL' || u.role_code === roleFilter;
      const statusText = u.is_active ? 'AKTIF' : 'NONAKTIF';
      const matchesStatus = statusFilter === 'ALL' || statusText === statusFilter;
      return matchesQuery && matchesRole && matchesStatus;
    });
  }, [users, searchQuery, roleFilter, statusFilter]);

  const availableEditNagaris = useMemo(() => {
    if (!editForm.das_id) return nagariList;
    return nagariList.filter((n) => n.das_id === editForm.das_id);
  }, [nagariList, editForm.das_id]);

  const toggleStatusMutation = useMutation({
    mutationFn: ({ userId, isActive }) => updateUserRequest(userId, { is_active: isActive }),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ['admin-users'] });
      setFeedback({
        type: 'success',
        text: `Status akun ${updated.full_name} diubah menjadi ${updated.is_active ? 'AKTIF' : 'NONAKTIF'}.`,
      });
    },
    onError: (err) => {
      setFeedback({
        type: 'error',
        text: err.message || 'Gagal mengubah status akun.',
      });
    },
  });

  const updateUserMutation = useMutation({
    mutationFn: ({ userId, payload }) => updateUserRequest(userId, payload),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ['admin-users'] });
      setFeedback({
        type: 'success',
        text: `Perubahan data akun ${updated.full_name} berhasil disimpan.`,
      });
      setSelectedUserId(null);
    },
    onError: (err) => {
      setFeedback({
        type: 'error',
        text: err.message || 'Gagal menyimpan perubahan data akun.',
      });
    },
  });

  const saveRbacMutation = useMutation({
    mutationFn: async () => {
      const changedRoles = roles.filter(
        (role) => !areMatricesEqual(initialMatrices[role.role_id], draftMatrices[role.role_id])
      );
      if (changedRoles.length === 0) {
        return 0;
      }
      await Promise.all(
        changedRoles.map((role) => {
          const nextPermissions = applyMatrixChangesToPermissions(
            role.permissions_json,
            initialMatrices[role.role_id],
            draftMatrices[role.role_id]
          );
          return updateRoleRequest(role.role_id, { permissions_json: nextPermissions });
        })
      );
      return changedRoles.length;
    },
    onSuccess: (updatedCount) => {
      queryClient.invalidateQueries({ queryKey: ['admin-roles'] });
      setRbacSavedNotice(true);
      setFeedback({
        type: 'success',
        text:
          updatedCount > 0
            ? `Matriks RBAC untuk ${updatedCount} peran berhasil disimpan.`
            : 'Tidak ada perubahan pada matriks RBAC.',
      });
    },
    onError: (err) => {
      setFeedback({
        type: 'error',
        text: err.message || 'Gagal menyimpan matriks RBAC.',
      });
    },
  });

  const handleOpenDetail = (targetUser) => {
    setSelectedUserId(targetUser.user_id);
    setEditForm({
      full_name: targetUser.full_name || '',
      username: targetUser.username || '',
      email: targetUser.email || '',
      role_id: String(targetUser.role_id),
      das_id: targetUser.das_id || '',
      nagari_id: targetUser.nagari_id || '',
      agency_name: targetUser.agency_name || '',
    });
  };

  const handleCloseDetail = () => {
    setSelectedUserId(null);
  };

  const handleToggleStatus = (targetUser) => {
    if (currentUser && targetUser.user_id === currentUser.user_id && targetUser.is_active) {
      setFeedback({
        type: 'error',
        text: 'Anda tidak dapat menonaktifkan akun Anda sendiri yang sedang login.',
      });
      return;
    }
    toggleStatusMutation.mutate({
      userId: targetUser.user_id,
      isActive: !targetUser.is_active,
    });
  };

  const handleEditDasChange = (nextDasId) => {
    setEditForm((prev) => {
      const currentNagari = prev.nagari_id ? nagariMap.get(prev.nagari_id) : null;
      const keepNagari = !nextDasId || (currentNagari && currentNagari.das_id === nextDasId);
      return {
        ...prev,
        das_id: nextDasId,
        nagari_id: keepNagari ? prev.nagari_id : '',
      };
    });
  };

  const handleEditNagariChange = (nextNagariId) => {
    const nag = nextNagariId ? nagariMap.get(nextNagariId) : null;
    setEditForm((prev) => ({
      ...prev,
      nagari_id: nextNagariId,
      das_id: nag ? nag.das_id : prev.das_id,
    }));
  };

  const handleSubmitEdit = (e) => {
    e.preventDefault();
    if (!selectedUserId) return;
    updateUserMutation.mutate({
      userId: selectedUserId,
      payload: {
        full_name: editForm.full_name.trim(),
        username: editForm.username.trim(),
        email: editForm.email.trim() || null,
        role_id: Number(editForm.role_id),
        das_id: editForm.das_id || null,
        nagari_id: editForm.nagari_id || null,
        agency_name: editForm.agency_name.trim() || null,
      },
    });
  };

  const handleToggleMatrixCell = (roleId, moduleCode, flag) => {
    setRbacSavedNotice(false);
    setDraftMatrices((prev) => {
      const roleMatrix = prev[roleId] || {};
      const modFlags = roleMatrix[moduleCode] || { R: false, W: false, A: false };
      return {
        ...prev,
        [roleId]: {
          ...roleMatrix,
          [moduleCode]: {
            ...modFlags,
            [flag]: !modFlags[flag],
          },
        },
      };
    });
  };

  const editingUser = useMemo(
    () => users.find((u) => u.user_id === selectedUserId) || null,
    [users, selectedUserId]
  );

  return (
    <div className="flex flex-col gap-gutter-base">
      {/* 2 TAB DATAR NAVIGATION STRIP */}
      <section
        aria-label="Navigasi Manajemen Akun dan RBAC"
        className="bg-surface border border-border rounded-lg px-gutter-base pt-gutter-md"
      >
        <div
          className="flex flex-wrap items-center gap-gutter-lg"
          role="tablist"
          aria-label="Tab Manajemen Akun dan RBAC"
        >
          {[
            { id: 'pengguna', label: 'Daftar Pengguna' },
            { id: 'matriks', label: 'Peran & Matriks Hak Akses (RBAC)' },
          ].map((tab) => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setActiveTab(tab.id)}
                className={`pb-gutter-md border-b-2 transition-colors duration-state-change ease-state-change ${
                  active
                    ? 'border-primary font-label text-label-md text-primary'
                    : 'border-transparent font-body text-body-md text-muted hover:text-primary'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </section>

      {/* Inline Action Feedback Banner */}
      {feedback && (
        <div
          role="status"
          className={`px-gutter-md py-2 rounded-sm border font-body text-body-sm flex items-center justify-between gap-gutter-sm ${
            feedback.type === 'error'
              ? 'bg-awas/10 border-awas text-awas-ink'
              : 'bg-canvas border-border text-primary'
          }`}
        >
          <span>{feedback.text}</span>
          <button
            type="button"
            onClick={() => setFeedback(null)}
            className="font-label text-label-sm text-muted hover:text-primary"
          >
            Tutup
          </button>
        </div>
      )}

      {/* ================================================================= */}
      {/* TAB 1: DAFTAR PENGGUNA (Full Width Toolbar & Tabel t_user)        */}
      {/* ================================================================= */}
      {activeTab === 'pengguna' && (
        <section
          id="panel-pengguna"
          aria-label="Daftar Pengguna Sistem"
          className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md"
        >
          {/* Toolbar: Pencarian, Filter Peran, Filter Status, Chip Jumlah */}
          <div className="flex flex-wrap items-center justify-between gap-gutter-sm pb-gutter-md border-b border-border">
            <div className="flex flex-wrap items-center gap-gutter-sm flex-1 min-w-0">
              <div className="relative flex-1 min-w-[240px] max-w-sm">
                <span
                  className="material-symbols-outlined text-[18px] text-muted absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none"
                  aria-hidden="true"
                >
                  search
                </span>
                <input
                  id="user-search"
                  type="search"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Cari nama, username, atau email..."
                  aria-label="Cari nama, username, atau email"
                  className="h-9 w-full pl-9 pr-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary placeholder:text-muted focus:border-secondary focus:ring-0"
                />
              </div>

              <select
                id="filter-role"
                aria-label="Filter peran"
                value={roleFilter}
                onChange={(e) => setRoleFilter(e.target.value)}
                className="h-9 pl-gutter-sm pr-8 rounded-sm border border-border bg-surface font-body text-body-sm text-primary focus:border-secondary focus:ring-0"
              >
                <option value="ALL">Semua Peran</option>
                {roles.map((r) => (
                  <option key={r.role_id} value={r.role_code}>
                    {r.role_code} · {r.role_name}
                  </option>
                ))}
              </select>

              <select
                id="filter-status"
                aria-label="Filter status akun"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="h-9 pl-gutter-sm pr-8 rounded-sm border border-border bg-surface font-body text-body-sm text-primary focus:border-secondary focus:ring-0"
              >
                <option value="ALL">Semua Status</option>
                <option value="AKTIF">AKTIF</option>
                <option value="NONAKTIF">NONAKTIF</option>
              </select>
            </div>

            <div className="flex items-center gap-gutter-sm shrink-0">
              <span
                id="user-count-chip"
                className="px-gutter-sm py-1.5 bg-canvas border border-border rounded-sm font-label text-label-sm text-primary tabular-nums"
              >
                {filteredUsers.length} Akun
              </span>
            </div>
          </div>

          {/* Tabel t_user */}
          <div className="w-full border border-border rounded overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead className="bg-canvas border-b border-border">
                <tr>
                  <th
                    scope="col"
                    className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary"
                  >
                    Nama &amp; Username
                  </th>
                  <th
                    scope="col"
                    className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary"
                  >
                    Peran (t_role)
                  </th>
                  <th
                    scope="col"
                    className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary"
                  >
                    Cakupan Wilayah
                  </th>
                  <th
                    scope="col"
                    className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary"
                  >
                    Instansi
                  </th>
                  <th
                    scope="col"
                    className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary"
                  >
                    Status
                  </th>
                  <th
                    scope="col"
                    className="px-gutter-md py-gutter-sm font-label text-label-sm uppercase text-primary"
                  >
                    Aksi
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle bg-surface">
                {usersQuery.isLoading ? (
                  <tr>
                    <td
                      colSpan={6}
                      className="px-gutter-md py-gutter-lg text-center font-body text-body-sm text-muted"
                    >
                      Memuat daftar pengguna...
                    </td>
                  </tr>
                ) : usersQuery.isError ? (
                  <tr>
                    <td
                      colSpan={6}
                      className="px-gutter-md py-gutter-lg text-center font-body text-body-sm text-awas-ink"
                    >
                      {usersQuery.error?.message || 'Gagal memuat daftar pengguna.'}
                    </td>
                  </tr>
                ) : filteredUsers.length === 0 ? (
                  <tr>
                    <td
                      colSpan={6}
                      className="px-gutter-md py-gutter-lg text-center font-body text-body-sm text-muted"
                    >
                      Tidak ada pengguna yang cocok dengan filter.
                    </td>
                  </tr>
                ) : (
                  filteredUsers.map((u) => {
                    const isSelected = selectedUserId === u.user_id;
                    const isAdminRole = u.role_code === 'A7';
                    return (
                      <tr
                        key={u.user_id}
                        className={`hover:bg-canvas transition-colors duration-state-change ease-state-change ${
                          isSelected ? 'bg-canvas' : ''
                        }`}
                      >
                        <td className="px-gutter-md py-gutter-sm">
                          <div className="font-label text-label-md text-primary">{u.full_name}</div>
                          <details className="mt-0.5">
                            <summary className="cursor-pointer font-mono text-mono-code text-muted hover:text-primary inline-flex items-center gap-0.5 select-none list-none">
                              <span>@{u.username}</span>
                              <span
                                className="material-symbols-outlined text-[14px]"
                                aria-hidden="true"
                              >
                                expand_more
                              </span>
                            </summary>
                            <div className="mt-1 px-2.5 py-1.5 bg-canvas border border-border rounded-sm flex flex-col gap-0.5">
                              <div className="font-mono text-mono-code text-primary">
                                {u.email || 'Email tidak diatur'}
                              </div>
                              <div className="font-mono text-mono-code text-muted tabular-nums">
                                Login terakhir: {formatLastLogin(u.last_login_at)}
                              </div>
                            </div>
                          </details>
                        </td>

                        <td className="px-gutter-md py-gutter-sm">
                          <span
                            className={`inline-flex items-center px-1.5 py-0.5 rounded-sm font-label text-label-sm ${
                              isAdminRole
                                ? 'bg-primary text-on-primary'
                                : 'bg-canvas border border-border text-primary'
                            }`}
                          >
                            {u.role_code} · {u.role_name}
                          </span>
                        </td>

                        <td className="px-gutter-md py-gutter-sm font-body text-body-sm text-primary">
                          {formatScopeLabel(u)}
                        </td>

                        <td className="px-gutter-md py-gutter-sm font-body text-body-sm text-muted">
                          {u.agency_name || '—'}
                        </td>

                        <td className="px-gutter-md py-gutter-sm">
                          <button
                            type="button"
                            role="switch"
                            aria-checked={u.is_active}
                            aria-label={`Ubah status ${u.full_name}`}
                            disabled={toggleStatusMutation.isPending}
                            onClick={() => handleToggleStatus(u)}
                            className="inline-flex items-center gap-2 disabled:opacity-60"
                          >
                            <span
                              className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors duration-state-change ease-state-change ${
                                u.is_active ? 'bg-secondary' : 'bg-border'
                              }`}
                            >
                              <span
                                className={`inline-block h-3.5 w-3.5 rounded-full bg-surface transition-transform duration-state-change ease-state-change ${
                                  u.is_active ? 'translate-x-4' : 'translate-x-0.5'
                                }`}
                              />
                            </span>
                            <span
                              className={`font-label text-label-sm uppercase ${
                                u.is_active ? 'text-primary' : 'text-muted'
                              }`}
                            >
                              {u.is_active ? 'AKTIF' : 'NONAKTIF'}
                            </span>
                          </button>
                        </td>

                        <td className="px-gutter-md py-gutter-sm">
                          <button
                            type="button"
                            onClick={() => handleOpenDetail(u)}
                            className="px-2.5 py-1 border border-border bg-surface rounded-sm font-label text-label-sm text-primary hover:bg-canvas transition-colors duration-state-change ease-state-change whitespace-nowrap"
                          >
                            Lihat Detail
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>

          {/* Form Detail & Update Data Pengguna (muncul saat Lihat Detail diklik) */}
          {editingUser && (
            <form
              id="user-detail-form"
              onSubmit={handleSubmitEdit}
              className="bg-canvas border border-border rounded p-gutter-base flex flex-col gap-gutter-md"
            >
              <div className="flex flex-wrap items-center justify-between gap-gutter-sm pb-gutter-sm border-b border-border">
                <div>
                  <h3 className="font-headline text-headline-card text-primary">
                    Detail &amp; Ubah Data Akun — {editingUser.full_name}
                  </h3>
                  <p className="font-body text-body-sm text-muted">
                    Perbarui informasi pengguna, peran, dan cakupan wilayah akun
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleCloseDetail}
                  className="h-8 px-gutter-sm border border-border bg-surface rounded-sm font-label text-label-sm text-primary hover:bg-canvas transition-colors duration-state-change ease-state-change"
                >
                  Tutup
                </button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-12 gap-gutter-sm">
                <div className="md:col-span-4">
                  <label
                    htmlFor="edit-name"
                    className="block font-label text-label-sm text-muted mb-1"
                  >
                    Nama Lengkap
                  </label>
                  <input
                    id="edit-name"
                    type="text"
                    required
                    value={editForm.full_name}
                    onChange={(e) => setEditForm((p) => ({ ...p, full_name: e.target.value }))}
                    className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary focus:border-secondary focus:ring-0"
                  />
                </div>

                <div className="md:col-span-4">
                  <label
                    htmlFor="edit-username"
                    className="block font-label text-label-sm text-muted mb-1"
                  >
                    Username
                  </label>
                  <input
                    id="edit-username"
                    type="text"
                    required
                    value={editForm.username}
                    onChange={(e) => setEditForm((p) => ({ ...p, username: e.target.value }))}
                    className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary focus:border-secondary focus:ring-0"
                  />
                </div>

                <div className="md:col-span-4">
                  <label
                    htmlFor="edit-email"
                    className="block font-label text-label-sm text-muted mb-1"
                  >
                    Email
                  </label>
                  <input
                    id="edit-email"
                    type="email"
                    value={editForm.email}
                    onChange={(e) => setEditForm((p) => ({ ...p, email: e.target.value }))}
                    className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary focus:border-secondary focus:ring-0"
                  />
                </div>

                <div className="md:col-span-3">
                  <label
                    htmlFor="edit-role"
                    className="block font-label text-label-sm text-muted mb-1"
                  >
                    Peran (t_role)
                  </label>
                  <select
                    id="edit-role"
                    value={editForm.role_id}
                    onChange={(e) => setEditForm((p) => ({ ...p, role_id: e.target.value }))}
                    className="h-9 w-full pl-gutter-sm pr-8 rounded-sm border border-border bg-surface font-body text-body-sm text-primary focus:border-secondary focus:ring-0"
                  >
                    {roles.map((r) => (
                      <option key={r.role_id} value={String(r.role_id)}>
                        {r.role_code} · {r.role_name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="md:col-span-3">
                  <label
                    htmlFor="edit-das"
                    className="block font-label text-label-sm text-muted mb-1"
                  >
                    Cakupan DAS
                  </label>
                  <select
                    id="edit-das"
                    value={editForm.das_id}
                    onChange={(e) => handleEditDasChange(e.target.value)}
                    className="h-9 w-full pl-gutter-sm pr-8 rounded-sm border border-border bg-surface font-body text-body-sm text-primary focus:border-secondary focus:ring-0"
                  >
                    <option value="">Global (Semua DAS)</option>
                    {dasList.map((d) => (
                      <option key={d.das_id} value={d.das_id}>
                        {d.das_id} · {d.das_name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="md:col-span-3">
                  <label
                    htmlFor="edit-nagari"
                    className="block font-label text-label-sm text-muted mb-1"
                  >
                    Cakupan Nagari
                  </label>
                  <select
                    id="edit-nagari"
                    value={editForm.nagari_id}
                    onChange={(e) => handleEditNagariChange(e.target.value)}
                    className="h-9 w-full pl-gutter-sm pr-8 rounded-sm border border-border bg-surface font-body text-body-sm text-primary focus:border-secondary focus:ring-0"
                  >
                    <option value="">Semua / Tingkat DAS</option>
                    {availableEditNagaris.map((n) => (
                      <option key={n.nagari_id} value={n.nagari_id}>
                        {n.nagari_id} · {n.nagari_name}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="md:col-span-3">
                  <label
                    htmlFor="edit-instansi"
                    className="block font-label text-label-sm text-muted mb-1"
                  >
                    Instansi
                  </label>
                  <input
                    id="edit-instansi"
                    type="text"
                    value={editForm.agency_name}
                    onChange={(e) => setEditForm((p) => ({ ...p, agency_name: e.target.value }))}
                    className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary focus:border-secondary focus:ring-0"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-end gap-gutter-sm pt-gutter-sm border-t border-border-subtle">
                <button
                  type="button"
                  onClick={handleCloseDetail}
                  className="h-9 px-gutter-md border border-border bg-surface rounded-sm font-label text-label-sm text-primary hover:bg-canvas transition-colors duration-state-change ease-state-change"
                >
                  Batal
                </button>
                <button
                  type="submit"
                  disabled={updateUserMutation.isPending}
                  className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary transition-colors duration-state-change ease-state-change disabled:opacity-60"
                >
                  {updateUserMutation.isPending ? 'Menyimpan...' : 'Save'}
                </button>
              </div>
            </form>
          )}
        </section>
      )}

      {/* ================================================================= */}
      {/* TAB 2: PERAN & MATRIKS HAK AKSES (RBAC) (t_role)                  */}
      {/* ================================================================= */}
      {activeTab === 'matriks' && (
        <section
          id="panel-matriks"
          aria-label="Peran dan Matriks Hak Akses RBAC"
          className="bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md"
        >
          <div className="flex flex-wrap items-center justify-between gap-gutter-sm pb-gutter-md border-b border-border">
            <div>
              <h2 className="font-headline text-headline-card text-primary">
                Matriks Hak Akses Peran (t_role) terhadap Modul F1–F9
              </h2>
              <p className="font-body text-body-sm text-muted">
                Centang izin Read (R), Write (W), dan Approve (A) per peran operasional SiagaDAS.
                Perubahan disimpan ke{' '}
                <span className="font-mono text-mono-code">t_role.permissions_json</span>;
                enforcement endpoint API backend tetap mengikuti matriks RBAC sistem (A1–A7).
              </p>
            </div>
            <div className="flex items-center gap-gutter-sm shrink-0">
              {rbacSavedNotice && (
                <span className="px-gutter-sm py-1 bg-canvas border border-border rounded-sm font-label text-label-sm text-secondary">
                  Perubahan RBAC disimpan
                </span>
              )}
              <button
                type="button"
                disabled={saveRbacMutation.isPending || rolesQuery.isLoading}
                onClick={() => saveRbacMutation.mutate()}
                className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-sm hover:bg-secondary transition-colors duration-state-change ease-state-change disabled:opacity-60"
              >
                {saveRbacMutation.isPending ? 'Menyimpan...' : 'Simpan Matriks RBAC'}
              </button>
            </div>
          </div>

          <div className="w-full border border-border rounded overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead className="bg-canvas border-b border-border">
                <tr>
                  <th
                    scope="col"
                    className="px-gutter-sm py-gutter-sm font-label text-label-sm uppercase text-primary min-w-[210px]"
                  >
                    Modul Sistem (F1–F9)
                  </th>
                  {roles.map((role) => (
                    <th
                      key={role.role_id}
                      scope="col"
                      className="px-gutter-sm py-gutter-sm font-label text-label-sm uppercase text-primary text-center min-w-[130px]"
                      title={role.description || role.role_name}
                    >
                      <div>{role.role_code}</div>
                      <div className="font-body text-[11px] font-normal normal-case text-muted">
                        {role.role_name}
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle bg-surface">
                {rolesQuery.isLoading ? (
                  <tr>
                    <td
                      colSpan={Math.max(roles.length + 1, 2)}
                      className="px-gutter-md py-gutter-lg text-center font-body text-body-sm text-muted"
                    >
                      Memuat matriks hak akses...
                    </td>
                  </tr>
                ) : (
                  RBAC_MODULES.map((mod) => (
                    <tr key={mod.code} className="hover:bg-canvas">
                      <td className="px-gutter-sm py-2 font-label text-label-md text-primary">
                        {mod.label}
                      </td>
                      {roles.map((role) => {
                        const flags = draftMatrices[role.role_id]?.[mod.code] || {
                          R: false,
                          W: false,
                          A: false,
                        };
                        return (
                          <td key={`${mod.code}-${role.role_id}`} className="px-gutter-sm py-2 text-center">
                            <div className="inline-flex items-center gap-2 font-mono text-mono-code text-muted">
                              {['R', 'W', 'A'].map((flag) => (
                                <label
                                  key={flag}
                                  className="inline-flex items-center gap-1 cursor-pointer select-none"
                                >
                                  <input
                                    type="checkbox"
                                    checked={Boolean(flags[flag])}
                                    onChange={() =>
                                      handleToggleMatrixCell(role.role_id, mod.code, flag)
                                    }
                                    aria-label={`${mod.label} ${role.role_code} ${flag}`}
                                    className="rounded-sm border-border text-secondary focus:ring-0"
                                  />
                                  {flag}
                                </label>
                              ))}
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
