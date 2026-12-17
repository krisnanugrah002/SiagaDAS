import { useMemo, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { createDrillRequest, updateDrillRequest } from '../lib/api';

const DRILL_STATUS_OPTIONS = ['PLANNED', 'ONGOING', 'COMPLETED', 'CANCELLED'];

function toLocalDateTimeInput(isoString) {
  if (!isoString) {
    const now = new Date();
    now.setMinutes(0, 0, 0);
    return now.toISOString().slice(0, 16);
  }
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function DrillScheduleModal({
  drill = null,
  assemblyPoints = [],
  nagariOptions = [],
  lockedNagariId = null,
  defaultNagariId = 'NGR-01',
  onClose,
}) {
  const queryClient = useQueryClient();
  const isEdit = Boolean(drill);

  const [nagariId, setNagariId] = useState(
    drill?.nagari_id || lockedNagariId || defaultNagariId || nagariOptions[0]?.nagari_id || 'NGR-01'
  );
  const filteredPoints = useMemo(
    () => assemblyPoints.filter((ap) => ap.nagari_id === (lockedNagariId || nagariId)),
    [assemblyPoints, lockedNagariId, nagariId]
  );

  const [assemblyPointId, setAssemblyPointId] = useState(
    String(drill?.assembly_point_id || filteredPoints[0]?.assembly_point_id || '')
  );
  const [title, setTitle] = useState(drill?.title || '');
  const [scheduledAt, setScheduledAt] = useState(toLocalDateTimeInput(drill?.scheduled_at));
  const [goldenTimeMinutes, setGoldenTimeMinutes] = useState(
    String(drill?.golden_time_minutes || 20)
  );
  const [targetParticipants, setTargetParticipants] = useState(
    drill?.target_participants != null ? String(drill.target_participants) : '30'
  );
  const [drillStatus, setDrillStatus] = useState(drill?.drill_status || 'PLANNED');
  const [errorMsg, setErrorMsg] = useState('');

  const mutation = useMutation({
    mutationFn: (payload) =>
      isEdit ? updateDrillRequest(drill.drill_id, payload) : createDrillRequest(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['drills'] });
      queryClient.invalidateQueries({ queryKey: ['drills-recap'] });
      queryClient.invalidateQueries({ queryKey: ['drill-attendances'] });
      onClose();
    },
    onError: (err) => setErrorMsg(err.message || 'Gagal menyimpan jadwal latihan.'),
  });

  function handleSubmit(e) {
    e.preventDefault();
    setErrorMsg('');
    if (!assemblyPointId) {
      setErrorMsg('Pilih titik kumpul evakuasi pada nagari terkait.');
      return;
    }

    const parsedDate = new Date(scheduledAt);
    if (Number.isNaN(parsedDate.getTime())) {
      setErrorMsg('Format tanggal & jam pelaksanaan tidak valid.');
      return;
    }

    if (isEdit) {
      mutation.mutate({
        assembly_point_id: Number(assemblyPointId),
        title: title.trim(),
        scheduled_at: parsedDate.toISOString(),
        golden_time_minutes: Number(goldenTimeMinutes),
        target_participants: targetParticipants === '' ? null : Number(targetParticipants),
        drill_status: drillStatus,
      });
    } else {
      mutation.mutate({
        nagari_id: lockedNagariId || nagariId,
        assembly_point_id: Number(assemblyPointId),
        title: title.trim(),
        scheduled_at: parsedDate.toISOString(),
        golden_time_minutes: Number(goldenTimeMinutes),
        target_participants: targetParticipants === '' ? null : Number(targetParticipants),
        drill_status: drillStatus,
      });
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-primary/40 flex items-center justify-center p-gutter-base">
      <div className="w-full max-w-xl bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md max-h-[90vh] overflow-y-auto">
        <div className="flex items-start justify-between gap-gutter-sm pb-gutter-sm border-b border-border">
          <div>
            <h3 className="font-headline text-headline-card text-primary">
              {isEdit ? `Edit Jadwal Latihan — ${drill.title}` : 'Tambah Jadwal Latihan Evakuasi'}
            </h3>
            <p className="font-body text-body-sm text-muted mt-0.5">
              Tetapkan titik kumpul tujuan dan target batas golden time (menit).
            </p>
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
                disabled={isEdit || Boolean(lockedNagariId)}
                onChange={(e) => {
                  const nextNag = e.target.value;
                  setNagariId(nextNag);
                  const firstAp = assemblyPoints.find((ap) => ap.nagari_id === nextNag);
                  setAssemblyPointId(firstAp ? String(firstAp.assembly_point_id) : '');
                }}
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
              <label className="block font-label text-label-sm text-muted mb-1">Titik Kumpul Tujuan *</label>
              <select
                required
                value={assemblyPointId}
                onChange={(e) => setAssemblyPointId(e.target.value)}
                className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
              >
                <option value="">-- Pilih Titik Kumpul --</option>
                {filteredPoints.map((ap) => (
                  <option key={ap.assembly_point_id} value={ap.assembly_point_id}>
                    {ap.point_name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="block font-label text-label-sm text-muted mb-1">Judul Latihan Evakuasi *</label>
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Contoh: Simulasi Evakuasi Banjir Bandang Indarung"
              className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
            <div>
              <label className="block font-label text-label-sm text-muted mb-1">Waktu Pelaksanaan *</label>
              <input
                required
                type="datetime-local"
                value={scheduledAt}
                onChange={(e) => setScheduledAt(e.target.value)}
                className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary"
              />
            </div>
            <div>
              <label className="block font-label text-label-sm text-muted mb-1">Status Latihan</label>
              <select
                value={drillStatus}
                onChange={(e) => setDrillStatus(e.target.value)}
                className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-body text-body-sm text-primary"
              >
                {DRILL_STATUS_OPTIONS.map((st) => (
                  <option key={st} value={st}>
                    {st}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
            <div>
              <label className="block font-label text-label-sm text-muted mb-1">Target Golden Time (menit) *</label>
              <input
                required
                type="number"
                min="1"
                max="300"
                value={goldenTimeMinutes}
                onChange={(e) => setGoldenTimeMinutes(e.target.value)}
                className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary"
              />
            </div>
            <div>
              <label className="block font-label text-label-sm text-muted mb-1">Target Jumlah Peserta</label>
              <input
                type="number"
                min="0"
                value={targetParticipants}
                onChange={(e) => setTargetParticipants(e.target.value)}
                className="h-9 w-full px-gutter-sm rounded-sm border border-border bg-surface font-mono text-mono-code text-primary"
              />
            </div>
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
              {mutation.isPending ? 'Menyimpan...' : isEdit ? 'Simpan Perubahan' : 'Buat Jadwal'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
