import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import {
  createCriticalAssetRequest,
  createResidentRequest,
  createVolunteerAssignmentRequest,
  importResidentsCsvRequest,
  updateCriticalAssetRequest,
  updateResidentRequest,
  updateVolunteerAssignmentRequest,
} from '../lib/api';

export const COMM_CATEGORY_OPTIONS = [
  { value: 'WHATSAPP', label: 'WHATSAPP' },
  { value: 'SMS_ONLY', label: 'SMS_ONLY' },
  { value: 'NO_PHONE', label: 'NO_PHONE' },
];

export const VULNERABILITY_OPTIONS = [
  { value: '', label: 'Tidak ada / Non-Rentan' },
  { value: 'LANSIA', label: 'LANSIA' },
  { value: 'DISABILITAS', label: 'DISABILITAS' },
  { value: 'BALITA_IBU_HAMIL', label: 'BALITA_IBU_HAMIL' },
  { value: 'TANPA_PONSEL', label: 'TANPA_PONSEL' },
];

export const ASSET_CATEGORY_OPTIONS = [
  { value: 'SEKOLAH', label: 'Sekolah' },
  { value: 'PUSKESMAS', label: 'Puskesmas' },
  { value: 'RUMAH_IBADAH', label: 'Rumah Ibadah' },
  { value: 'JEMBATAN', label: 'Jembatan' },
  { value: 'KANTOR_NAGARI', label: 'Kantor Nagari' },
  { value: 'LAINNYA', label: 'Lainnya' },
];

function ModalShell({ title, subtitle, onClose, children }) {
  return (
    <div className="fixed inset-0 z-50 bg-primary/40 flex items-center justify-center p-gutter-base">
      <div className="w-full max-w-xl bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md max-h-[90vh] overflow-y-auto">
        <div className="flex items-start justify-between gap-gutter-sm pb-gutter-sm border-b border-border">
          <div>
            <h3 className="font-headline text-headline-card text-primary">{title}</h3>
            {subtitle && <p className="font-body text-body-sm text-muted mt-0.5">{subtitle}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Tutup modal"
            className="h-8 w-8 bg-surface text-primary border border-border rounded-sm inline-flex items-center justify-center hover:bg-canvas"
          >
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
              close
            </span>
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function ResidentModal({
  resident,
  nagariOptions,
  lockedNagariId,
  defaultNagariId,
  onClose,
}) {
  const queryClient = useQueryClient();
  const isEdit = Boolean(resident);

  const [nagariId, setNagariId] = useState(
    resident?.nagari_id || lockedNagariId || defaultNagariId || nagariOptions[0]?.nagari_id || 'NGR-01'
  );
  const [fullName, setFullName] = useState(resident?.full_name || '');
  const [dusunName, setDusunName] = useState(resident?.dusun_name || '');
  const [commCategory, setCommCategory] = useState(resident?.comm_category || 'WHATSAPP');
  const [phoneNumber, setPhoneNumber] = useState(resident?.phone_number || '');
  const [waOptInStatus, setWaOptInStatus] = useState(resident?.wa_opt_in_status || 'PENDING');
  const [isVulnerable, setIsVulnerable] = useState(resident?.is_vulnerable ?? false);
  const [vulnerabilityType, setVulnerabilityType] = useState(resident?.vulnerability_type || '');
  const [notes, setNotes] = useState(resident?.notes || '');
  const [errorMsg, setErrorMsg] = useState('');

  const mutation = useMutation({
    mutationFn: (payload) =>
      isEdit
        ? updateResidentRequest(resident.resident_id, payload)
        : createResidentRequest(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['residents'] });
      queryClient.invalidateQueries({ queryKey: ['volunteer-assignments'] });
      onClose();
    },
    onError: (err) => setErrorMsg(err.message || 'Gagal menyimpan data penduduk.'),
  });

  function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');
    const effectiveVulnType = vulnerabilityType || null;
    const payload = {
      nagari_id: lockedNagariId || nagariId,
      full_name: fullName.trim(),
      dusun_name: dusunName.trim(),
      comm_category: commCategory,
      phone_number: commCategory === 'NO_PHONE' ? null : phoneNumber.trim() || null,
      wa_opt_in_status: commCategory === 'WHATSAPP' ? waOptInStatus : 'NOT_APPLICABLE',
      is_vulnerable: Boolean(effectiveVulnType) || isVulnerable,
      vulnerability_type: effectiveVulnType,
      notes: notes.trim() || null,
    };
    mutation.mutate(payload);
  }

  return (
    <ModalShell
      title={isEdit ? `Edit Data Warga — ${resident.full_name}` : 'Tambah Data Warga'}
      subtitle="Lengkapi identitas, kategori komunikasi, dan klasifikasi kelompok rentan."
      onClose={onClose}
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-sm">
        {errorMsg && (
          <div className="px-gutter-sm py-2 bg-awas/10 border border-awas rounded-sm font-body text-body-sm text-awas-ink">
            {errorMsg}
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Nagari</label>
            <select
              value={lockedNagariId || nagariId}
              disabled={Boolean(lockedNagariId)}
              onChange={(e) => setNagariId(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary disabled:bg-canvas"
            >
              {nagariOptions.map((n) => (
                <option key={n.nagari_id} value={n.nagari_id}>
                  {n.nagari_id} · {n.nagari_name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Dusun / Jorong *</label>
            <input
              required
              value={dusunName}
              onChange={(e) => setDusunName(e.target.value)}
              placeholder="Contoh: Dusun Koto Indarung"
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
            />
          </div>
        </div>

        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Nama Lengkap *</label>
          <input
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder="Contoh: Hj. Nurhayati"
            className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Kategori Komunikasi</label>
            <select
              value={commCategory}
              onChange={(e) => {
                const next = e.target.value;
                setCommCategory(next);
                if (next === 'WHATSAPP' && waOptInStatus === 'NOT_APPLICABLE') {
                  setWaOptInStatus('PENDING');
                }
              }}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
            >
              {COMM_CATEGORY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block font-label text-label-sm text-muted mb-1">
              Nomor HP {commCategory !== 'NO_PHONE' ? '*' : ''}
            </label>
            <input
              required={commCategory !== 'NO_PHONE'}
              disabled={commCategory === 'NO_PHONE'}
              value={commCategory === 'NO_PHONE' ? '' : phoneNumber}
              onChange={(e) => setPhoneNumber(e.target.value)}
              placeholder={commCategory === 'NO_PHONE' ? 'Tidak memiliki ponsel' : '62812xxxxxxxx'}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary disabled:bg-canvas"
            />
          </div>

          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Status Opt-in WA</label>
            <select
              disabled={commCategory !== 'WHATSAPP'}
              value={commCategory === 'WHATSAPP' ? waOptInStatus : 'NOT_APPLICABLE'}
              onChange={(e) => setWaOptInStatus(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary disabled:bg-canvas"
            >
              <option value="PENDING">PENDING</option>
              <option value="OPTED_IN">OPTED_IN</option>
              <option value="OPTED_OUT">OPTED_OUT</option>
              {commCategory !== 'WHATSAPP' && <option value="NOT_APPLICABLE">NOT_APPLICABLE</option>}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm items-end">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Jenis Kerentanan</label>
            <select
              value={vulnerabilityType}
              onChange={(e) => {
                const val = e.target.value;
                setVulnerabilityType(val);
                if (val) setIsVulnerable(true);
              }}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
            >
              {VULNERABILITY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <label className="h-9 px-gutter-sm bg-canvas border border-border rounded-sm inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={Boolean(vulnerabilityType) || isVulnerable}
              onChange={(e) => setIsVulnerable(e.target.checked)}
              disabled={Boolean(vulnerabilityType)}
              className="rounded-sm border-border text-primary focus:ring-0"
            />
            <span className="font-body text-body-sm text-primary">Tandai sebagai Warga Rentan</span>
          </label>
        </div>

        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Catatan Pendampingan</label>
          <textarea
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Contoh: Memerlukan kursi roda saat evakuasi."
            className="w-full p-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
          />
        </div>

        <div className="flex items-center justify-end gap-gutter-xs pt-gutter-sm border-t border-border">
          <button
            type="button"
            onClick={onClose}
            className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-md hover:bg-canvas"
          >
            Batal
          </button>
          <button
            type="submit"
            disabled={mutation.isPending}
            className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md hover:bg-secondary disabled:opacity-60"
          >
            {mutation.isPending ? 'Menyimpan...' : isEdit ? 'Simpan Perubahan' : 'Simpan Warga'}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

export function AssetModal({
  asset,
  nagariOptions,
  lockedNagariId,
  defaultNagariId,
  onClose,
}) {
  const queryClient = useQueryClient();
  const isEdit = Boolean(asset);

  const [nagariId, setNagariId] = useState(
    asset?.nagari_id || lockedNagariId || defaultNagariId || nagariOptions[0]?.nagari_id || 'NGR-01'
  );
  const [assetName, setAssetName] = useState(asset?.asset_name || '');
  const [assetCategory, setAssetCategory] = useState(asset?.asset_category || 'SEKOLAH');
  const [latitude, setLatitude] = useState(asset?.latitude != null ? String(asset.latitude) : '-0.955400');
  const [longitude, setLongitude] = useState(asset?.longitude != null ? String(asset.longitude) : '100.462800');
  const [capacity, setCapacity] = useState(asset?.capacity != null ? String(asset.capacity) : '');
  const [notes, setNotes] = useState(asset?.notes || '');
  const [errorMsg, setErrorMsg] = useState('');

  const mutation = useMutation({
    mutationFn: (payload) =>
      isEdit
        ? updateCriticalAssetRequest(asset.asset_id, payload)
        : createCriticalAssetRequest(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['critical-assets'] });
      onClose();
    },
    onError: (err) => setErrorMsg(err.message || 'Gagal menyimpan data aset kritis.'),
  });

  function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');
    mutation.mutate({
      nagari_id: lockedNagariId || nagariId,
      asset_name: assetName.trim(),
      asset_category: assetCategory,
      latitude: Number(latitude),
      longitude: Number(longitude),
      capacity: capacity === '' ? null : Number(capacity),
      notes: notes.trim() || null,
    });
  }

  return (
    <ModalShell
      title={isEdit ? `Edit Aset Kritis — ${asset.asset_name}` : 'Tambah Aset Kritis'}
      subtitle="Catat fasilitas vital wilayah (sekolah, puskesmas, jembatan, posko) beserta koordinatnya."
      onClose={onClose}
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-sm">
        {errorMsg && (
          <div className="px-gutter-sm py-2 bg-awas/10 border border-awas rounded-sm font-body text-body-sm text-awas-ink">
            {errorMsg}
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Nagari</label>
            <select
              value={lockedNagariId || nagariId}
              disabled={Boolean(lockedNagariId)}
              onChange={(e) => setNagariId(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary disabled:bg-canvas"
            >
              {nagariOptions.map((n) => (
                <option key={n.nagari_id} value={n.nagari_id}>
                  {n.nagari_id} · {n.nagari_name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Kategori Aset</label>
            <select
              value={assetCategory}
              onChange={(e) => setAssetCategory(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
            >
              {ASSET_CATEGORY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-gutter-sm">
          <div className="md:col-span-2">
            <label className="block font-label text-label-sm text-muted mb-1">Nama Aset *</label>
            <input
              required
              value={assetName}
              onChange={(e) => setAssetName(e.target.value)}
              placeholder="Contoh: SDN 01 Indarung"
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
            />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Kapasitas</label>
            <input
              type="number"
              min="0"
              value={capacity}
              onChange={(e) => setCapacity(e.target.value)}
              placeholder="Opsional"
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Latitude *</label>
            <input
              required
              type="number"
              step="0.000001"
              value={latitude}
              onChange={(e) => setLatitude(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary"
            />
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Longitude *</label>
            <input
              required
              type="number"
              step="0.000001"
              value={longitude}
              onChange={(e) => setLongitude(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary"
            />
          </div>
        </div>

        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Catatan</label>
          <textarea
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            className="w-full p-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
          />
        </div>

        <div className="flex items-center justify-end gap-gutter-xs pt-gutter-sm border-t border-border">
          <button
            type="button"
            onClick={onClose}
            className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-md hover:bg-canvas"
          >
            Batal
          </button>
          <button
            type="submit"
            disabled={mutation.isPending}
            className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md hover:bg-secondary disabled:opacity-60"
          >
            {mutation.isPending ? 'Menyimpan...' : isEdit ? 'Simpan Perubahan' : 'Simpan Aset'}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

export function AssignmentModal({
  assignment,
  presetResident,
  residents,
  volunteers,
  onClose,
}) {
  const queryClient = useQueryClient();
  const isEdit = Boolean(assignment);

  const initialResidentId = assignment?.resident_id || presetResident?.resident_id || residents[0]?.resident_id || '';
  const [residentId, setResidentId] = useState(String(initialResidentId));
  const selectedResident = residents.find((r) => String(r.resident_id) === String(residentId)) || presetResident;

  const [volunteerUserId, setVolunteerUserId] = useState(
    String(assignment?.volunteer_user_id || volunteers[0]?.user_id || '')
  );
  const [priorityLevel, setPriorityLevel] = useState(String(assignment?.priority_level || 1));
  const [notes, setNotes] = useState(assignment?.notes || '');
  const [errorMsg, setErrorMsg] = useState('');

  const mutation = useMutation({
    mutationFn: (payload) =>
      isEdit
        ? updateVolunteerAssignmentRequest(assignment.assignment_id, payload)
        : createVolunteerAssignmentRequest(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['volunteer-assignments'] });
      queryClient.invalidateQueries({ queryKey: ['residents'] });
      onClose();
    },
    onError: (err) => setErrorMsg(err.message || 'Gagal menyimpan penugasan relawan.'),
  });

  function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');
    if (!volunteerUserId) {
      setErrorMsg('Pilih relawan pendamping terlebih dahulu.');
      return;
    }
    if (isEdit) {
      mutation.mutate({
        volunteer_user_id: Number(volunteerUserId),
        priority_level: Number(priorityLevel),
        notes: notes.trim() || null,
      });
    } else {
      if (!selectedResident) {
        setErrorMsg('Pilih warga yang akan didampingi.');
        return;
      }
      mutation.mutate({
        nagari_id: selectedResident.nagari_id,
        volunteer_user_id: Number(volunteerUserId),
        resident_id: Number(selectedResident.resident_id),
        priority_level: Number(priorityLevel),
        notes: notes.trim() || null,
      });
    }
  }

  return (
    <ModalShell
      title={isEdit ? `Edit Penugasan Relawan #${assignment.assignment_id}` : 'Tugaskan Relawan Pendamping'}
      subtitle="Tetapkan relawan lapangan (A4/A4_KOORD) untuk mendampingi warga rentan atau tanpa ponsel."
      onClose={onClose}
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-sm">
        {errorMsg && (
          <div className="px-gutter-sm py-2 bg-awas/10 border border-awas rounded-sm font-body text-body-sm text-awas-ink">
            {errorMsg}
          </div>
        )}

        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Warga Terpapar / Rentan</label>
          {isEdit ? (
            <div className="h-9 px-gutter-sm bg-canvas border border-border rounded-sm flex items-center font-body text-body-sm text-primary">
              {assignment.resident_name} ({assignment.nagari_name || assignment.nagari_id})
            </div>
          ) : (
            <select
              value={residentId}
              disabled={Boolean(presetResident)}
              onChange={(e) => setResidentId(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary disabled:bg-canvas"
            >
              {residents.map((r) => (
                <option key={r.resident_id} value={r.resident_id}>
                  {r.full_name} — {r.nagari_id} · {r.comm_category}
                  {r.vulnerability_type ? ` (${r.vulnerability_type})` : ''}
                </option>
              ))}
            </select>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Relawan Pendamping *</label>
            <select
              required
              value={volunteerUserId}
              onChange={(e) => setVolunteerUserId(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
            >
              <option value="">-- Pilih Relawan --</option>
              {volunteers.map((v) => (
                <option key={v.user_id} value={v.user_id}>
                  {v.full_name} ({v.role_code} · {v.nagari_id || 'Semua'})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Prioritas</label>
            <select
              value={priorityLevel}
              onChange={(e) => setPriorityLevel(e.target.value)}
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
            >
              <option value="1">1 — Mendesak (Prioritas Tinggi)</option>
              <option value="2">2 — Menengah</option>
              <option value="3">3 — Reguler</option>
            </select>
          </div>
        </div>

        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Catatan Pendampingan</label>
          <textarea
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Contoh: Ketuk pintu langsung jika sirine berbunyi."
            className="w-full p-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
          />
        </div>

        <div className="flex items-center justify-end gap-gutter-xs pt-gutter-sm border-t border-border">
          <button
            type="button"
            onClick={onClose}
            className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-md hover:bg-canvas"
          >
            Batal
          </button>
          <button
            type="submit"
            disabled={mutation.isPending}
            className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md hover:bg-secondary disabled:opacity-60"
          >
            {mutation.isPending ? 'Menyimpan...' : isEdit ? 'Simpan Perubahan' : 'Simpan Penugasan'}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}

export function CsvImportModal({ onClose }) {
  const queryClient = useQueryClient();
  const [selectedFile, setSelectedFile] = useState(null);
  const [result, setResult] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');

  const mutation = useMutation({
    mutationFn: (file) => importResidentsCsvRequest(file),
    onSuccess: (data) => {
      setResult(data);
      queryClient.invalidateQueries({ queryKey: ['residents'] });
    },
    onError: (err) => setErrorMsg(err.message || 'Gagal mengimpor berkas CSV.'),
  });

  function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');
    if (!selectedFile) {
      setErrorMsg('Pilih berkas CSV terlebih dahulu.');
      return;
    }
    mutation.mutate(selectedFile);
  }

  return (
    <ModalShell
      title="Impor Data Penduduk (CSV)"
      subtitle="Unggah berkas UTF-8 CSV; baris tidak valid akan dilewati dan ditampilkan pada ringkasan."
      onClose={onClose}
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-sm">
        <div className="p-gutter-sm bg-canvas border border-border rounded-sm font-body text-body-sm text-primary">
          <div className="font-label text-label-sm uppercase text-muted mb-1">Kolom Header CSV</div>
          <code className="font-mono text-mono-code break-all">
            nagari_id,dusun_name,full_name,comm_category,phone_number,is_vulnerable,vulnerability_type,notes
          </code>
        </div>

        {errorMsg && (
          <div className="px-gutter-sm py-2 bg-awas/10 border border-awas rounded-sm font-body text-body-sm text-awas-ink">
            {errorMsg}
          </div>
        )}

        <div>
          <label className="block font-label text-label-sm text-muted mb-1">Pilih Berkas CSV</label>
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={(e) => {
              setSelectedFile(e.target.files?.[0] || null);
              setResult(null);
            }}
            className="w-full text-body-sm text-primary file:mr-3 file:py-1.5 file:px-3 file:rounded-sm file:border file:border-border file:bg-surface file:text-primary file:font-label file:text-label-sm"
          />
        </div>

        {result && (
          <div className="p-gutter-sm bg-canvas border border-border rounded-sm flex flex-col gap-2">
            <div className="font-label text-label-md text-primary">
              Hasil Impor: {result.imported_count} masuk · {result.skipped_count} dilewati (dari {result.total_rows} baris)
            </div>
            {result.errors?.length > 0 && (
              <div className="max-h-36 overflow-y-auto flex flex-col gap-1 border-t border-border pt-2">
                {result.errors.map((err) => (
                  <div key={err.row_number} className="font-body text-body-sm text-awas-ink">
                    Baris {err.row_number}: {err.error}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="flex items-center justify-end gap-gutter-xs pt-gutter-sm border-t border-border">
          <button
            type="button"
            onClick={onClose}
            className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-md hover:bg-canvas"
          >
            Tutup
          </button>
          <button
            type="submit"
            disabled={mutation.isPending}
            className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md hover:bg-secondary disabled:opacity-60"
          >
            {mutation.isPending ? 'Mengimpor...' : 'Unggah & Impor'}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}
