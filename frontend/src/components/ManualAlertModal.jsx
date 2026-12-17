import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { fetchSensorsRequest, triggerManualAlertRequest } from '../lib/api';

const NAGARI_LABELS = {
  'NGR-01': 'Nagari Indarung',
  'NGR-02': 'Nagari Banda Buat',
  'NGR-03': 'Nagari Lubuk Begalung Nan XX',
  'NGR-04': 'Nagari Mata Air',
  'NGR-05': 'Nagari Seberang Palinggam',
  'NGR-06': 'Nagari Batang Arau',
  'NGR-07': 'Nagari Lambung Bukit',
  'NGR-08': 'Nagari Limau Manis',
  'NGR-09': 'Nagari Gunung Sarik',
  'NGR-10': 'Nagari Kuranji',
  'NGR-11': 'Nagari Surau Gadang',
  'NGR-12': 'Nagari Ulak Karang Selatan',
  'NGR-13': 'Nagari Silaiang Bawah',
  'NGR-14': 'Nagari Singgalang',
  'NGR-15': 'Nagari Guguak',
  'NGR-16': 'Nagari Kayu Tanam',
  'NGR-17': 'Nagari Lubuk Alung',
  'NGR-18': 'Nagari Kataping',
};

export function ManualAlertModal({ onClose, onTriggered }) {
  const queryClient = useQueryClient();
  const [dasId, setDasId] = useState('DAS1');
  const [nagariId, setNagariId] = useState('');
  const [alertLevel, setAlertLevel] = useState('SIAGA');
  const [reason, setReason] = useState('');
  const [message, setMessage] = useState('');

  const sensorsQuery = useQuery({
    queryKey: ['sensors-for-manual-alert'],
    queryFn: fetchSensorsRequest,
  });

  const dasList = sensorsQuery.data?.das_list || [
    { das_id: 'DAS1', das_name: 'DAS Batang Arau' },
    { das_id: 'DAS2', das_name: 'DAS Batang Kuranji' },
    { das_id: 'DAS3', das_name: 'DAS Batang Anai' },
  ];

  const nagariOptions = useMemo(() => {
    const stations = sensorsQuery.data?.stations || [];
    const ids = Array.from(
      new Set(stations.filter((s) => s.das_id === dasId).map((s) => s.nagari_id))
    ).sort();
    return ids.map((id) => ({
      nagari_id: id,
      nagari_name: NAGARI_LABELS[id] || id,
    }));
  }, [sensorsQuery.data, dasId]);

  const manualMutation = useMutation({
    mutationFn: (payload) => triggerManualAlertRequest(payload),
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['alerts-validation-workspace'] });
      queryClient.invalidateQueries({ queryKey: ['alerts-delivery-workspace'] });
      queryClient.invalidateQueries({ queryKey: ['pending-alerts-badge'] });
      queryClient.invalidateQueries({ queryKey: ['alert-deliveries'] });
      if (onTriggered) {
        onTriggered(created);
      }
      onClose();
    },
  });

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!reason.trim()) return;
    manualMutation.mutate({
      das_id: dasId,
      nagari_id: nagariId || null,
      alert_level: alertLevel,
      reason: reason.trim(),
      message: message.trim() || null,
    });
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="manual-alert-modal-title"
      className="fixed inset-0 z-50 bg-primary/50 flex items-center justify-center p-gutter-base"
    >
      <div className="w-full max-w-lg bg-surface border border-border rounded-lg overflow-hidden">
        <div className="px-gutter-base py-gutter-md bg-canvas border-b border-border flex items-center justify-between gap-gutter-sm">
          <div className="flex items-center gap-gutter-xs">
            <span className="px-1.5 py-0.5 bg-awas text-awas-foreground rounded-sm font-label text-label-sm uppercase">
              Pemicu Manual
            </span>
            <h3 id="manual-alert-modal-title" className="font-headline text-headline-card text-primary">
              Kirim Peringatan Dini Manual
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Tutup modal pemicu manual"
            className="w-7 h-7 rounded-sm border border-border bg-surface text-primary inline-flex items-center justify-center hover:bg-canvas"
          >
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              close
            </span>
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-gutter-base flex flex-col gap-gutter-md">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm">
            <label className="flex flex-col gap-1">
              <span className="font-label text-label-md text-primary">Wilayah DAS</span>
              <select
                value={dasId}
                onChange={(e) => {
                  setDasId(e.target.value);
                  setNagariId('');
                }}
                className="h-9 px-gutter-sm bg-surface border border-border rounded-sm font-body text-body-md text-primary focus:outline-none focus:border-primary"
              >
                {dasList.map((d) => (
                  <option key={d.das_id} value={d.das_id}>
                    {d.das_id} · {d.das_name}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex flex-col gap-1">
              <span className="font-label text-label-md text-primary">Nagari (Opsional)</span>
              <select
                value={nagariId}
                onChange={(e) => setNagariId(e.target.value)}
                className="h-9 px-gutter-sm bg-surface border border-border rounded-sm font-body text-body-md text-primary focus:outline-none focus:border-primary"
              >
                <option value="">Seluruh Nagari di {dasId}</option>
                {nagariOptions.map((n) => (
                  <option key={n.nagari_id} value={n.nagari_id}>
                    {n.nagari_id} · {n.nagari_name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="flex flex-col gap-1">
            <span className="font-label text-label-md text-primary">Level Peringatan</span>
            <div className="grid grid-cols-3 gap-gutter-xs">
              {[
                { val: 'WASPADA', label: 'WASPADA (Internal)', activeCls: 'bg-waspada text-on-waspada border-primary' },
                { val: 'SIAGA', label: 'SIAGA (Sirine + WA)', activeCls: 'bg-siaga text-on-siaga border-primary' },
                { val: 'AWAS', label: 'AWAS (Evakuasi)', activeCls: 'bg-awas text-awas-foreground border-awas-ink' },
              ].map((opt) => (
                <button
                  key={opt.val}
                  type="button"
                  onClick={() => setAlertLevel(opt.val)}
                  className={`h-9 px-gutter-xs rounded-sm border font-label text-label-sm transition-colors duration-state-change ease-state-change ${
                    alertLevel === opt.val
                      ? opt.activeCls
                      : 'bg-surface text-primary border-border hover:bg-canvas'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <label className="flex flex-col gap-1">
            <span className="font-label text-label-md text-primary">
              Alasan Pemicu Manual (Tercatat di Audit Log)
            </span>
            <textarea
              required
              rows={2}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Contoh: Laporan visual luapan debit sungai di hulu bendungan dari pos jaga."
              className="w-full px-gutter-sm py-2 bg-surface border border-border rounded-sm font-body text-body-md text-primary focus:outline-none focus:border-primary"
            />
          </label>

          <label className="flex flex-col gap-1">
            <span className="font-label text-label-md text-primary">
              Pesan Khusus Tambahan (Opsional)
            </span>
            <textarea
              rows={2}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Kosongkan untuk memakai templat resmi atau alasan pemicu."
              className="w-full px-gutter-sm py-2 bg-surface border border-border rounded-sm font-body text-body-md text-primary focus:outline-none focus:border-primary"
            />
          </label>

          {manualMutation.isError && (
            <div className="p-gutter-sm bg-awas text-awas-foreground rounded-sm font-body text-body-sm">
              {manualMutation.error.message}
            </div>
          )}

          <div className="flex items-center justify-end gap-gutter-sm">
            <button
              type="button"
              onClick={onClose}
              disabled={manualMutation.isPending}
              className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-md hover:bg-canvas"
            >
              Batal
            </button>
            <button
              type="submit"
              disabled={manualMutation.isPending || !reason.trim()}
              className="h-9 px-gutter-md bg-awas text-awas-foreground rounded-sm font-label text-label-md disabled:opacity-50"
            >
              {manualMutation.isPending ? 'Mengirim...' : 'Sebarkan Peringatan Manual'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
