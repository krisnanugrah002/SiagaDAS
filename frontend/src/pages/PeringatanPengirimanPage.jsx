import { Fragment, useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../context/AuthContext';
import {
  cancelFalseAlarmRequest,
  createMessageTemplateRequest,
  fetchAlertDeliveriesRequest,
  fetchAlertsRequest,
  fetchMessageTemplatesRequest,
  fetchVolunteerAssistanceRequest,
  retryFailedDeliveriesRequest,
  sendFalseAlarmClarificationRequest,
  updateMessageTemplateRequest,
} from '../lib/api';

const DELIVERY_READ_ROLES = new Set(['A1', 'A3', 'A6', 'A7']);
const TEMPLATE_READ_ROLES = new Set(['A1', 'A7']);
const ASSISTANCE_READ_ROLES = new Set(['A1', 'A3', 'A4', 'A4_KOORD', 'A6', 'A7']);

const LEVEL_BADGE_CLASS = {
  AWAS: 'bg-awas text-awas-foreground',
  SIAGA: 'bg-siaga text-on-siaga',
  WASPADA: 'bg-waspada text-on-waspada',
  FALSE_ALARM_CLARIFICATION: 'bg-terracotta text-on-terracotta',
  OPT_IN: 'bg-canvas border border-border text-primary',
};

const STATUS_BADGE_CLASS = {
  CONFIRMED: 'bg-secondary text-awas-foreground',
  FAILSAFE_SENT: 'bg-terracotta text-on-terracotta',
  AUTO_SENT: 'bg-canvas border border-border text-primary',
  PENDING: 'bg-siaga text-on-siaga',
  REJECTED: 'bg-canvas border border-border text-muted',
  CANCELLED_FALSE_ALARM: 'bg-waspada text-on-waspada',
};

const DELIVERY_STATUS_BADGE = {
  ACKED: 'bg-secondary text-awas-foreground',
  DELIVERED: 'bg-secondary text-awas-foreground',
  SENT: 'bg-canvas border border-border text-primary',
  QUEUED: 'bg-waspada text-on-waspada',
  FAILED: 'bg-awas text-awas-foreground',
};

const WA_APPROVAL_BADGE = {
  APPROVED: 'bg-secondary text-awas-foreground',
  PENDING: 'bg-waspada text-on-waspada',
  DRAFT: 'bg-canvas border border-border text-muted',
  REJECTED: 'bg-awas text-awas-foreground',
};

const CHANNEL_LABELS = {
  WHATSAPP: 'WhatsApp',
  SIREN: 'Sirene Virtual',
  WEB: 'Notifikasi Web',
  SMS_DIRECT: 'SMS (Catatan Mock)',
  SMS_FALLBACK: 'SMS Fallback',
};

function formatWibTime(isoString) {
  if (!isoString) return '—';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return '—';
  return `${new Intl.DateTimeFormat('id-ID', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: 'Asia/Jakarta',
  }).format(date)} WIB`;
}

function formatDasArea(alert) {
  const numMatch = (alert.das_id || '').match(/\d+/);
  const num = numMatch ? numMatch[0] : alert.das_id;
  const nagari = alert.nagari_name || alert.nagari_id || 'Seluruh DAS';
  return `DAS ${num} · ${nagari}`;
}

function format48hCountdown(deadlineIso, nowMs) {
  if (!deadlineIso) return '00:00:00';
  const targetMs = new Date(deadlineIso).getTime();
  if (Number.isNaN(targetMs)) return '00:00:00';
  const diffSec = Math.max(0, Math.floor((targetMs - nowMs) / 1000));
  const hrs = String(Math.floor(diffSec / 3600)).padStart(2, '0');
  const mins = String(Math.floor((diffSec % 3600) / 60)).padStart(2, '0');
  const secs = String(diffSec % 60).padStart(2, '0');
  return `${hrs}:${mins}:${secs}`;
}

function exportDeliveriesCsv(alert, items) {
  const header = [
    'alert_id',
    'delivery_id',
    'channel',
    'recipient_type',
    'recipient_name',
    'recipient_contact',
    'delivery_status',
    'failure_reason',
    'sent_at',
    'delivered_or_acked_at',
  ];
  const rows = (items || []).map((row) =>
    [
      row.alert_id,
      row.delivery_id,
      row.channel,
      row.recipient_type,
      `"${(row.recipient_name || '').replace(/"/g, '""')}"`,
      `"${(row.recipient_contact || '').replace(/"/g, '""')}"`,
      row.delivery_status,
      `"${(row.failure_reason || '').replace(/"/g, '""')}"`,
      row.sent_at || '',
      row.delivered_or_acked_at || '',
    ].join(',')
  );
  const csv = [header.join(','), ...rows].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `log-pengiriman-alert-${alert.alert_id}.csv`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

function CapXmlModal({ alert, onClose }) {
  const [copied, setCopied] = useState(false);
  const xmlText =
    alert.cap_xml_payload ||
    '<!-- CAP/XML belum dibuat karena peringatan belum dikonfirmasi atau masih PENDING. -->';

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(xmlText);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="cap-xml-modal-title"
      className="fixed inset-0 z-50 bg-primary/50 flex items-center justify-center p-gutter-base"
    >
      <div className="w-full max-w-2xl bg-surface border border-border rounded-lg overflow-hidden">
        <div className="px-gutter-base py-gutter-md bg-canvas border-b border-border flex items-center justify-between gap-gutter-sm">
          <div>
            <h3 id="cap-xml-modal-title" className="font-headline text-headline-card text-primary">
              Payload Standar CAP v1.2 — Alert #{alert.alert_id}
            </h3>
            <div className="font-mono text-mono-code text-muted">{alert.cap_identifier}</div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Tutup modal CAP XML"
            className="w-7 h-7 rounded-sm border border-border bg-surface text-primary inline-flex items-center justify-center hover:bg-canvas"
          >
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              close
            </span>
          </button>
        </div>

        <div className="p-gutter-base flex flex-col gap-gutter-md">
          <pre className="p-gutter-md bg-canvas border border-border rounded-sm font-mono text-body-sm text-primary overflow-x-auto max-h-[400px] whitespace-pre-wrap">
            {xmlText}
          </pre>

          <div className="flex items-center justify-end gap-gutter-sm">
            <button
              type="button"
              onClick={handleCopy}
              className="h-9 px-gutter-md bg-surface text-primary border border-primary rounded-sm font-label text-label-md hover:bg-canvas"
            >
              {copied ? 'XML Tersalin' : 'Salin XML'}
            </button>
            <button
              type="button"
              onClick={onClose}
              className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md"
            >
              Tutup
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function FalseAlarmModal({ alert, isPending, errorMessage, onClose, onSubmit }) {
  const [reason, setReason] = useState('');

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!reason.trim()) return;
    onSubmit(reason.trim());
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="fe04-false-alarm-title"
      className="fixed inset-0 z-50 bg-primary/50 flex items-center justify-center p-gutter-base"
    >
      <div className="w-full max-w-lg bg-surface border border-border rounded-lg overflow-hidden">
        <div className="px-gutter-base py-gutter-md bg-canvas border-b border-border flex items-center justify-between gap-gutter-sm">
          <h3 id="fe04-false-alarm-title" className="font-headline text-headline-card text-primary">
            Tandai Alarm Palsu — #{alert.alert_id}
          </h3>
          <button
            type="button"
            onClick={onClose}
            aria-label="Tutup modal"
            className="w-7 h-7 rounded-sm border border-border bg-surface text-primary inline-flex items-center justify-center hover:bg-canvas"
          >
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              close
            </span>
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-gutter-base flex flex-col gap-gutter-md">
          <p className="p-gutter-sm bg-canvas border border-border rounded-sm font-body text-body-sm text-primary">
            Sirine Web Virtual untuk <strong>{formatDasArea(alert)}</strong> akan dihentikan dan
            klarifikasi resmi ke warga dikirim dalam batas 48 jam.
          </p>

          <label className="flex flex-col gap-1">
            <span className="font-label text-label-md text-primary">
              Alasan Pembatalan Alarm Palsu
            </span>
            <textarea
              required
              rows={3}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="Contoh: Gangguan sensor sementara; hasil pantau relawan menunjukkan kondisi aman."
              className="w-full px-gutter-sm py-2 bg-surface border border-border rounded-sm font-body text-body-md text-primary focus:outline-none focus:border-primary"
            />
          </label>

          {errorMessage && (
            <div className="p-gutter-sm bg-awas text-awas-foreground rounded-sm font-body text-body-sm">
              {errorMessage}
            </div>
          )}

          <div className="flex items-center justify-end gap-gutter-sm">
            <button
              type="button"
              onClick={onClose}
              disabled={isPending}
              className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-md hover:bg-canvas"
            >
              Batal
            </button>
            <button
              type="submit"
              disabled={isPending || !reason.trim()}
              className="h-9 px-gutter-md bg-awas text-awas-foreground rounded-sm font-label text-label-md disabled:opacity-50"
            >
              {isPending ? 'Memproses...' : 'Batalkan & Kirim Klarifikasi'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function CreateTemplateModal({ isPending, errorMessage, onClose, onSubmit }) {
  const [templateCode, setTemplateCode] = useState('');
  const [channel, setChannel] = useState('WHATSAPP');
  const [alertLevel, setAlertLevel] = useState('SIAGA');
  const [waTemplateName, setWaTemplateName] = useState('');
  const [waApprovalStatus, setWaApprovalStatus] = useState('DRAFT');
  const [bodyText, setBodyText] = useState('');

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!templateCode.trim() || !bodyText.trim()) return;
    onSubmit({
      template_code: templateCode.trim(),
      channel,
      alert_level: alertLevel,
      wa_template_name: waTemplateName.trim() || null,
      wa_approval_status: waApprovalStatus,
      body_text: bodyText.trim(),
      is_active: true,
    });
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="create-tpl-modal-title"
      className="fixed inset-0 z-50 bg-primary/50 flex items-center justify-center p-gutter-base"
    >
      <div className="w-full max-w-lg bg-surface border border-border rounded-lg overflow-hidden">
        <div className="px-gutter-base py-gutter-md bg-canvas border-b border-border flex items-center justify-between gap-gutter-sm">
          <h3 id="create-tpl-modal-title" className="font-headline text-headline-card text-primary">
            Tambah Templat Pesan Baru
          </h3>
          <button
            type="button"
            onClick={onClose}
            aria-label="Tutup modal templat"
            className="w-7 h-7 rounded-sm border border-border bg-surface text-primary inline-flex items-center justify-center hover:bg-canvas"
          >
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              close
            </span>
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-gutter-base flex flex-col gap-gutter-md">
          <label className="flex flex-col gap-1">
            <span className="font-label text-label-md text-primary">Kode Templat</span>
            <input
              required
              type="text"
              value={templateCode}
              onChange={(e) => setTemplateCode(e.target.value)}
              placeholder="Contoh: WA_SIAGA_CADANGAN_V2"
              className="h-9 px-gutter-sm bg-surface border border-border rounded-sm font-mono text-mono-code text-primary focus:outline-none focus:border-primary"
            />
          </label>

          <div className="grid grid-cols-2 gap-gutter-sm">
            <label className="flex flex-col gap-1">
              <span className="font-label text-label-md text-primary">Kanal</span>
              <select
                value={channel}
                onChange={(e) => setChannel(e.target.value)}
                className="h-9 px-gutter-sm bg-surface border border-border rounded-sm font-body text-body-md text-primary"
              >
                <option value="WHATSAPP">WHATSAPP</option>
                <option value="WEB">WEB</option>
                <option value="SIREN_TTS">SIREN_TTS</option>
                <option value="SMS">SMS</option>
              </select>
            </label>

            <label className="flex flex-col gap-1">
              <span className="font-label text-label-md text-primary">Level / Jenis</span>
              <select
                value={alertLevel}
                onChange={(e) => setAlertLevel(e.target.value)}
                className="h-9 px-gutter-sm bg-surface border border-border rounded-sm font-body text-body-md text-primary"
              >
                <option value="WASPADA">WASPADA</option>
                <option value="SIAGA">SIAGA</option>
                <option value="AWAS">AWAS</option>
                <option value="FALSE_ALARM_CLARIFICATION">FALSE_ALARM_CLARIFICATION</option>
                <option value="OPT_IN">OPT_IN</option>
              </select>
            </label>
          </div>

          <div className="grid grid-cols-2 gap-gutter-sm">
            <label className="flex flex-col gap-1">
              <span className="font-label text-label-md text-primary">Nama Templat Meta</span>
              <input
                type="text"
                value={waTemplateName}
                onChange={(e) => setWaTemplateName(e.target.value)}
                placeholder="siagadas_siaga_v2"
                className="h-9 px-gutter-sm bg-surface border border-border rounded-sm font-body text-body-md text-primary"
              />
            </label>

            <label className="flex flex-col gap-1">
              <span className="font-label text-label-md text-primary">Status Meta</span>
              <select
                value={waApprovalStatus}
                onChange={(e) => setWaApprovalStatus(e.target.value)}
                className="h-9 px-gutter-sm bg-surface border border-border rounded-sm font-body text-body-md text-primary"
              >
                <option value="DRAFT">DRAFT</option>
                <option value="PENDING">PENDING</option>
                <option value="APPROVED">APPROVED</option>
                <option value="REJECTED">REJECTED</option>
              </select>
            </label>
          </div>

          <label className="flex flex-col gap-1">
            <span className="font-label text-label-md text-primary">Isi Templat Pesan</span>
            <textarea
              required
              rows={4}
              value={bodyText}
              onChange={(e) => setBodyText(e.target.value)}
              placeholder="Gunakan variabel {{nagari_name}}, {{das_name}}, {{assembly_point_name}}, {{gmaps_dir_url}}, {{public_info_url}}"
              className="w-full px-gutter-sm py-2 bg-surface border border-border rounded-sm font-body text-body-md text-primary focus:outline-none focus:border-primary"
            />
          </label>

          {errorMessage && (
            <div className="p-gutter-sm bg-awas text-awas-foreground rounded-sm font-body text-body-sm">
              {errorMessage}
            </div>
          )}

          <div className="flex items-center justify-end gap-gutter-sm">
            <button
              type="button"
              onClick={onClose}
              disabled={isPending}
              className="h-9 px-gutter-md bg-surface text-primary border border-border rounded-sm font-label text-label-md hover:bg-canvas"
            >
              Batal
            </button>
            <button
              type="submit"
              disabled={isPending}
              className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md disabled:opacity-50"
            >
              {isPending ? 'Menyimpan...' : 'Simpan Templat'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

function ChannelProgressCard({ channelSummary }) {
  const { channel, total, queued, sent, delivered, failed, acked } = channelSummary;
  const completed = sent + delivered + acked;
  const safeTotal = total > 0 ? total : 1;
  const completedPct = Math.round((completed / safeTotal) * 100);
  const queuedPct = Math.round((queued / safeTotal) * 100);
  const failedPct = Math.max(0, 100 - completedPct - queuedPct);

  const statSummary =
    channel === 'SIREN'
      ? `${acked} ACKED · ${sent + queued} Aktif`
      : `${completedPct}% Terkirim · ${queued} Antre · ${failed} Gagal`;

  return (
    <div
      className={`border rounded p-gutter-sm flex flex-col gap-1.5 bg-surface ${
        failed > 0 ? 'border-awas' : 'border-border'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-label text-label-sm text-primary">
          {CHANNEL_LABELS[channel] || channel}
        </span>
        <span className="font-body text-body-sm text-muted tabular-nums">{statSummary}</span>
      </div>

      {/* Stacked bar solid (tanpa gradient / shadow) */}
      <div className="w-full h-2.5 bg-canvas rounded-sm overflow-hidden flex">
        {completed > 0 && (
          <div className="h-full bg-secondary" style={{ width: `${completedPct}%` }} />
        )}
        {queued > 0 && <div className="h-full bg-waspada" style={{ width: `${queuedPct}%` }} />}
        {failed > 0 && <div className="h-full bg-awas" style={{ width: `${failedPct}%` }} />}
      </div>
    </div>
  );
}

export function PeringatanPengirimanPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const roleCode = user?.role_code || '';
  const isOperatorA1 = roleCode === 'A1';
  const isAdminA7 = roleCode === 'A7';
  const canRetryFailed = isOperatorA1 || isAdminA7;
  const canReadDeliveries = DELIVERY_READ_ROLES.has(roleCode);
  const canReadTemplates = TEMPLATE_READ_ROLES.has(roleCode);
  const canReadAssistance = ASSISTANCE_READ_ROLES.has(roleCode);

  const [activeTab, setActiveTab] = useState('log');
  const [selectedAlertId, setSelectedAlertId] = useState(null);
  const [deliveryChannelFilter, setDeliveryChannelFilter] = useState('');
  const [deliveryStatusFilter, setDeliveryStatusFilter] = useState('');
  const [capModalAlert, setCapModalAlert] = useState(null);
  const [falseAlarmTarget, setFalseAlarmTarget] = useState(null);
  const [feedbackBanner, setFeedbackBanner] = useState(null);

  // Tab 2: Templat Pesan states
  const [templateChannelFilter, setTemplateChannelFilter] = useState('ALL');
  const [selectedTemplateId, setSelectedTemplateId] = useState(null);
  const [editingTemplateId, setEditingTemplateId] = useState(null);
  const [editChannel, setEditChannel] = useState('WHATSAPP');
  const [editBodyText, setEditBodyText] = useState('');
  const [editApprovalStatus, setEditApprovalStatus] = useState('APPROVED');
  const [showCreateTemplateModal, setShowCreateTemplateModal] = useState(false);

  // Tab 3: Klarifikasi Alarm Palsu states
  const [selectedFalseAlarmId, setSelectedFalseAlarmId] = useState(null);
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const alertsQuery = useQuery({
    queryKey: ['alerts-delivery-workspace'],
    queryFn: () => fetchAlertsRequest({ limit: 50 }),
    refetchInterval: 5000,
  });

  const allAlerts = alertsQuery.data?.items || [];
  const falseAlarmAlerts = useMemo(
    () => allAlerts.filter((a) => a.is_false_alarm || a.confirmation_status === 'CANCELLED_FALSE_ALARM'),
    [allAlerts]
  );

  useEffect(() => {
    if (allAlerts.length === 0) {
      setSelectedAlertId(null);
      return;
    }
    if (!allAlerts.some((a) => a.alert_id === selectedAlertId)) {
      setSelectedAlertId(allAlerts[0].alert_id);
    }
  }, [allAlerts, selectedAlertId]);

  useEffect(() => {
    if (falseAlarmAlerts.length === 0) {
      setSelectedFalseAlarmId(null);
      return;
    }
    if (!falseAlarmAlerts.some((a) => a.alert_id === selectedFalseAlarmId)) {
      setSelectedFalseAlarmId(falseAlarmAlerts[0].alert_id);
    }
  }, [falseAlarmAlerts, selectedFalseAlarmId]);

  const selectedAlert = useMemo(
    () => allAlerts.find((a) => a.alert_id === selectedAlertId) || null,
    [allAlerts, selectedAlertId]
  );

  const selectedFalseAlarm = useMemo(
    () => falseAlarmAlerts.find((a) => a.alert_id === selectedFalseAlarmId) || null,
    [falseAlarmAlerts, selectedFalseAlarmId]
  );

  const deliveriesQuery = useQuery({
    queryKey: ['alert-deliveries', selectedAlertId],
    queryFn: () => fetchAlertDeliveriesRequest(selectedAlertId),
    enabled: canReadDeliveries && selectedAlertId !== null,
    refetchInterval: 5000,
  });

  const falseAlarmDeliveriesQuery = useQuery({
    queryKey: ['alert-deliveries', selectedFalseAlarmId],
    queryFn: () => fetchAlertDeliveriesRequest(selectedFalseAlarmId),
    enabled: canReadDeliveries && selectedFalseAlarmId !== null,
    refetchInterval: 5000,
  });

  const assistanceQuery = useQuery({
    queryKey: ['alert-volunteer-assistance', selectedAlertId],
    queryFn: () => fetchVolunteerAssistanceRequest(selectedAlertId),
    enabled: canReadAssistance && selectedAlertId !== null,
    refetchInterval: 10000,
  });

  const templatesQuery = useQuery({
    queryKey: ['message-templates'],
    queryFn: () => fetchMessageTemplatesRequest(),
    enabled: canReadTemplates,
  });

  const templates = templatesQuery.data?.items || [];
  const filteredTemplates = useMemo(() => {
    if (templateChannelFilter === 'ALL') return templates;
    return templates.filter((t) => t.channel === templateChannelFilter);
  }, [templates, templateChannelFilter]);

  useEffect(() => {
    if (filteredTemplates.length === 0) {
      setSelectedTemplateId(null);
      return;
    }
    if (!filteredTemplates.some((t) => t.template_id === selectedTemplateId)) {
      setSelectedTemplateId(filteredTemplates[0].template_id);
    }
  }, [filteredTemplates, selectedTemplateId]);

  const selectedTemplate = useMemo(
    () => templates.find((t) => t.template_id === selectedTemplateId) || null,
    [templates, selectedTemplateId]
  );

  const invalidateAll = () => {
    queryClient.invalidateQueries({ queryKey: ['alerts-delivery-workspace'] });
    queryClient.invalidateQueries({ queryKey: ['alerts-validation-workspace'] });
    queryClient.invalidateQueries({ queryKey: ['pending-alerts-badge'] });
    queryClient.invalidateQueries({ queryKey: ['alert-deliveries'] });
    queryClient.invalidateQueries({ queryKey: ['alert-volunteer-assistance'] });
    queryClient.invalidateQueries({ queryKey: ['message-templates'] });
  };

  const retryMutation = useMutation({
    mutationFn: (alertId) => retryFailedDeliveriesRequest(alertId),
    onSuccess: (res) => {
      setFeedbackBanner({
        tone: 'success',
        text: `Kirim Ulang Gagal selesai untuk Alert #${res.alert_id}: ${res.sent_count} terkirim, ${res.failed_count} masih gagal.`,
      });
      invalidateAll();
    },
    onError: (err) => setFeedbackBanner({ tone: 'error', text: err.message }),
  });

  const cancelFalseAlarmMutation = useMutation({
    mutationFn: ({ alertId, reason }) => cancelFalseAlarmRequest(alertId, reason),
    onSuccess: (updated) => {
      setFalseAlarmTarget(null);
      setFeedbackBanner({
        tone: 'success',
        text: `Alert #${updated.alert_id} ditandai alarm palsu. Sirine dihentikan & klarifikasi dijadwalkan.`,
      });
      invalidateAll();
    },
  });

  const sendClarificationMutation = useMutation({
    mutationFn: (alertId) => sendFalseAlarmClarificationRequest(alertId),
    onSuccess: (res) => {
      setFeedbackBanner({
        tone: 'success',
        text: `Klarifikasi alarm palsu Alert #${res.alert_id} diproses: ${res.sent_count} terkirim, ${res.failed_count} gagal.`,
      });
      invalidateAll();
    },
    onError: (err) => setFeedbackBanner({ tone: 'error', text: err.message }),
  });

  const createTemplateMutation = useMutation({
    mutationFn: (payload) => createMessageTemplateRequest(payload),
    onSuccess: (created) => {
      setShowCreateTemplateModal(false);
      setSelectedTemplateId(created.template_id);
      setFeedbackBanner({
        tone: 'success',
        text: `Templat ${created.template_code} berhasil ditambahkan.`,
      });
      invalidateAll();
    },
  });

  const updateTemplateMutation = useMutation({
    mutationFn: ({ templateId, payload }) => updateMessageTemplateRequest(templateId, payload),
    onSuccess: (updated) => {
      setEditingTemplateId(null);
      setFeedbackBanner({
        tone: 'success',
        text: `Templat ${updated.template_code} berhasil diperbarui.`,
      });
      invalidateAll();
    },
    onError: (err) => setFeedbackBanner({ tone: 'error', text: err.message }),
  });

  const deliveryData = deliveriesQuery.data || null;
  const channelSummary = deliveryData?.channel_summary || [];
  const allDeliveryItems = deliveryData?.items || [];
  const failedDeliveryCount = channelSummary.reduce((acc, ch) => acc + (ch.failed || 0), 0);

  const filteredDeliveryItems = useMemo(
    () =>
      allDeliveryItems.filter(
        (item) =>
          (!deliveryChannelFilter || item.channel === deliveryChannelFilter) &&
          (!deliveryStatusFilter || item.delivery_status === deliveryStatusFilter)
      ),
    [allDeliveryItems, deliveryChannelFilter, deliveryStatusFilter]
  );

  const assistanceItems = assistanceQuery.data?.items || [];
  const noPhoneCount = assistanceItems.filter((a) => a.comm_category === 'NO_PHONE').length;

  const falseAlarmDeliverySummary = falseAlarmDeliveriesQuery.data?.channel_summary || [];
  const falseAlarmWaStats = falseAlarmDeliverySummary.find((c) => c.channel === 'WHATSAPP');
  const falseAlarmRenderedMsg = falseAlarmDeliveriesQuery.data?.rendered_messages
    ? Object.values(falseAlarmDeliveriesQuery.data.rendered_messages)[0] || ''
    : '';

  return (
    <div className="flex flex-col gap-gutter-base">
      {feedbackBanner && (
        <div
          role="status"
          className={`px-gutter-base py-gutter-sm rounded-sm border flex items-center justify-between gap-gutter-sm ${
            feedbackBanner.tone === 'error'
              ? 'bg-awas text-awas-foreground border-awas-ink'
              : 'bg-surface text-primary border-secondary'
          }`}
        >
          <span className="font-body text-body-md">{feedbackBanner.text}</span>
          <button
            type="button"
            onClick={() => setFeedbackBanner(null)}
            className="font-label text-label-sm underline shrink-0"
          >
            Tutup
          </button>
        </div>
      )}

      {/* TOP FLAT 3-TAB BAR */}
      <div
        className="bg-surface border border-border rounded-lg px-gutter-base pt-gutter-md flex flex-wrap items-center gap-gutter-lg"
        role="tablist"
        aria-label="Bagian Peringatan dan Pengiriman"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'log'}
          onClick={() => setActiveTab('log')}
          className={`pb-gutter-md border-b-2 transition-colors duration-state-change ease-state-change ${
            activeTab === 'log'
              ? 'border-primary font-label text-label-md text-primary'
              : 'border-transparent font-body text-body-md text-muted hover:text-primary'
          }`}
        >
          Log Peringatan &amp; Distribusi
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'templat'}
          onClick={() => setActiveTab('templat')}
          className={`pb-gutter-md border-b-2 transition-colors duration-state-change ease-state-change ${
            activeTab === 'templat'
              ? 'border-primary font-label text-label-md text-primary'
              : 'border-transparent font-body text-body-md text-muted hover:text-primary'
          }`}
        >
          Templat Pesan
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'klarifikasi'}
          onClick={() => setActiveTab('klarifikasi')}
          className={`pb-gutter-md border-b-2 transition-colors duration-state-change ease-state-change ${
            activeTab === 'klarifikasi'
              ? 'border-primary font-label text-label-md text-primary'
              : 'border-transparent font-body text-body-md text-muted hover:text-primary'
          }`}
        >
          Klarifikasi Alarm Palsu ({falseAlarmAlerts.length})
        </button>
      </div>

      {/* TAB 1: LOG PERINGATAN & DISTRIBUSI */}
      {activeTab === 'log' && (
        <section
          aria-label="Log Peringatan dan Distribusi"
          className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-base items-stretch"
        >
          {/* KIRI (5 cols): Daftar Riwayat t_alert */}
          <article className="lg:col-span-5 h-full bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-sm">
            <div className="flex items-center justify-between gap-gutter-sm pb-gutter-sm border-b border-border">
              <h2 className="font-headline text-headline-card text-primary">Riwayat Peringatan</h2>
              <span className="font-body text-body-sm text-muted tabular-nums">
                {allAlerts.length} insiden
              </span>
            </div>

            <div className="flex flex-col gap-gutter-sm max-h-[680px] overflow-y-auto">
              {alertsQuery.isLoading ? (
                <div className="py-gutter-lg text-center font-body text-body-md text-muted">
                  Memuat riwayat peringatan...
                </div>
              ) : allAlerts.length === 0 ? (
                <div className="p-gutter-base bg-canvas border border-border rounded text-center font-body text-body-md text-muted">
                  Belum ada peringatan tercatat di sistem.
                </div>
              ) : (
                allAlerts.map((alert) => {
                  const isSelected = alert.alert_id === selectedAlertId;
                  return (
                    <button
                      key={alert.alert_id}
                      type="button"
                      onClick={() => setSelectedAlertId(alert.alert_id)}
                      className={`w-full text-left border border-border rounded p-gutter-md flex flex-col gap-gutter-xs transition-colors duration-state-change ease-state-change ${
                        isSelected
                          ? 'bg-canvas border-l-[3px] border-l-secondary'
                          : 'bg-surface hover:bg-canvas'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-gutter-xs w-full">
                        <div className="flex items-center gap-gutter-xs">
                          <span
                            className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                              LEVEL_BADGE_CLASS[alert.alert_level] || 'bg-waspada text-on-waspada'
                            }`}
                          >
                            {alert.alert_level}
                          </span>
                          <span className="font-mono text-mono-code text-muted">
                            #{alert.alert_id}
                          </span>
                        </div>
                        <span
                          className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                            STATUS_BADGE_CLASS[alert.confirmation_status] ||
                            'bg-canvas text-primary'
                          }`}
                        >
                          {alert.confirmation_status}
                        </span>
                      </div>
                      <div className="font-label text-label-md text-primary">
                        {formatDasArea(alert)}
                      </div>
                      <div className="flex items-center justify-between gap-gutter-xs w-full">
                        <span className="font-body text-body-sm text-muted">
                          {alert.source_type}
                        </span>
                        <span className="font-body text-body-sm text-muted tabular-nums">
                          {formatWibTime(alert.confirmed_at || alert.triggered_at)}
                        </span>
                      </div>
                    </button>
                  );
                })
              )}
            </div>
          </article>

          {/* KANAN (7 cols): Detail Pengiriman */}
          <article className="lg:col-span-7 h-full bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            {!selectedAlert ? (
              <div className="py-gutter-xl text-center font-body text-body-md text-muted">
                Pilih satu peringatan di sebelah kiri untuk melihat detail distribusi dan CAP/XML.
              </div>
            ) : (
              <>
                {/* Header + Action Buttons */}
                <div className="flex flex-wrap items-center justify-between gap-gutter-sm pb-gutter-md border-b border-border">
                  <div className="flex flex-col gap-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-gutter-xs">
                      <h2 className="font-headline text-headline-card text-primary">
                        Detail Pengiriman #{selectedAlert.alert_id}
                      </h2>
                      <span
                        className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                          LEVEL_BADGE_CLASS[selectedAlert.alert_level] ||
                          'bg-waspada text-on-waspada'
                        }`}
                      >
                        {selectedAlert.alert_level}
                      </span>
                      <span
                        className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                          STATUS_BADGE_CLASS[selectedAlert.confirmation_status] ||
                          'bg-canvas text-primary'
                        }`}
                      >
                        {selectedAlert.confirmation_status}
                      </span>
                    </div>
                    <p className="font-body text-body-sm text-muted">
                      {formatDasArea(selectedAlert)} · Dipicu{' '}
                      {formatWibTime(selectedAlert.triggered_at)}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-gutter-xs shrink-0">
                    <button
                      type="button"
                      onClick={() => setCapModalAlert(selectedAlert)}
                      className="h-8 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
                    >
                      Lihat CAP/XML
                    </button>

                    {canReadDeliveries && (
                      <button
                        type="button"
                        onClick={() => exportDeliveriesCsv(selectedAlert, allDeliveryItems)}
                        disabled={allDeliveryItems.length === 0}
                        className="h-8 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas disabled:opacity-50"
                      >
                        Ekspor CSV
                      </button>
                    )}

                    {canRetryFailed && (
                      <button
                        type="button"
                        disabled={failedDeliveryCount === 0 || retryMutation.isPending}
                        onClick={() => retryMutation.mutate(selectedAlert.alert_id)}
                        className="h-8 px-gutter-sm bg-surface text-primary border border-primary rounded-sm font-label text-label-sm hover:bg-canvas disabled:opacity-50"
                      >
                        {retryMutation.isPending
                          ? 'Mengirim Ulang...'
                          : `Kirim Ulang Gagal (${failedDeliveryCount})`}
                      </button>
                    )}

                    {isOperatorA1 &&
                      (selectedAlert.confirmation_status === 'CONFIRMED' ||
                        selectedAlert.confirmation_status === 'FAILSAFE_SENT') && (
                        <button
                          type="button"
                          onClick={() => setFalseAlarmTarget(selectedAlert)}
                          className="h-8 px-gutter-sm bg-surface text-primary border border-awas rounded-sm font-label text-label-sm hover:bg-canvas"
                        >
                          Tandai Alarm Palsu
                        </button>
                      )}
                  </div>
                </div>

                {/* 1. Bar Progres Distribusi per Kanal */}
                <div className="flex flex-col gap-gutter-sm">
                  <h3 className="font-label text-label-md text-primary">Distribusi per Kanal</h3>
                  {!canReadDeliveries ? (
                    <div className="p-gutter-sm bg-canvas border border-border rounded font-body text-body-sm text-muted">
                      Log distribusi detail per penerima hanya tersedia untuk peran A1, A3, A6, dan
                      A7.
                    </div>
                  ) : channelSummary.length === 0 ? (
                    <div className="p-gutter-sm bg-canvas border border-border rounded font-body text-body-sm text-muted">
                      Belum ada catatan pengiriman untuk peringatan ini.
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-sm">
                      {channelSummary.map((ch) => (
                        <ChannelProgressCard key={ch.channel} channelSummary={ch} />
                      ))}
                    </div>
                  )}
                </div>

                {/* 2. Ringkasan Warga NO_PHONE & Pendampingan Relawan */}
                {canReadAssistance && (
                  <div className="bg-canvas border border-border rounded p-gutter-md flex flex-col gap-gutter-sm">
                    <div className="flex items-start gap-gutter-sm">
                      <span className="px-1.5 py-0.5 bg-siaga text-on-siaga rounded-sm font-label text-label-sm uppercase shrink-0">
                        NO_PHONE
                      </span>
                      <div className="min-w-0">
                        <div className="font-label text-label-md text-primary">
                          {noPhoneCount} Warga Tanpa Ponsel &amp; {assistanceItems.length} Daftar
                          Pendampingan Relawan
                        </div>
                        <p className="font-body text-body-sm text-muted">
                          Warga tanpa ponsel tidak dikirim WhatsApp dan otomatis masuk daftar
                          kunjungan pintu ke pintu relawan.
                        </p>
                      </div>
                    </div>

                    {assistanceItems.length > 0 && (
                      <div className="w-full border border-border rounded overflow-x-auto bg-surface">
                        <table className="w-full text-left border-collapse">
                          <thead className="bg-canvas border-b border-border">
                            <tr>
                              <th className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary">
                                Nama Warga
                              </th>
                              <th className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary">
                                Dusun / Nagari
                              </th>
                              <th className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary">
                                Relawan Pendamping
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border-subtle bg-surface">
                            {assistanceItems.map((item) => (
                              <tr key={item.assignment_id}>
                                <td className="px-gutter-sm py-1.5 font-body text-body-sm text-primary">
                                  {item.resident_name}
                                  {item.vulnerability_type ? ` (${item.vulnerability_type})` : ''}
                                </td>
                                <td className="px-gutter-sm py-1.5 font-body text-body-sm text-muted">
                                  {item.dusun_name}, {item.nagari_name}
                                </td>
                                <td className="px-gutter-sm py-1.5 font-body text-body-sm text-primary">
                                  {item.volunteer_name}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                )}

                {/* 3. Tabel Status Penerima (t_alert_delivery) */}
                {canReadDeliveries && (
                  <div className="flex flex-col gap-gutter-xs">
                    <div className="flex flex-wrap items-center justify-between gap-gutter-xs">
                      <h3 className="font-label text-label-md text-primary">
                        Status Penerima ({filteredDeliveryItems.length})
                      </h3>
                      <div className="flex flex-wrap items-center gap-gutter-xs">
                        <select
                          aria-label="Filter kanal pengiriman"
                          value={deliveryChannelFilter}
                          onChange={(e) => setDeliveryChannelFilter(e.target.value)}
                          className="h-8 px-gutter-sm bg-surface border border-border rounded-sm font-body text-body-sm text-primary"
                        >
                          <option value="">Semua Kanal</option>
                          <option value="WHATSAPP">WhatsApp</option>
                          <option value="SIREN">Sirene</option>
                          <option value="WEB">Web</option>
                          <option value="SMS_DIRECT">SMS Mock</option>
                        </select>
                        <select
                          aria-label="Filter status pengiriman"
                          value={deliveryStatusFilter}
                          onChange={(e) => setDeliveryStatusFilter(e.target.value)}
                          className="h-8 px-gutter-sm bg-surface border border-border rounded-sm font-body text-body-sm text-primary"
                        >
                          <option value="">Semua Status</option>
                          <option value="SENT">SENT</option>
                          <option value="ACKED">ACKED</option>
                          <option value="QUEUED">QUEUED</option>
                          <option value="FAILED">FAILED</option>
                        </select>
                      </div>
                    </div>

                    <div className="w-full border border-border rounded overflow-x-auto max-h-[280px] overflow-y-auto">
                      <table className="w-full text-left border-collapse">
                        <thead className="bg-canvas border-b border-border sticky top-0">
                          <tr>
                            <th className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary">
                              Penerima
                            </th>
                            <th className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary">
                              Kontak / ID
                            </th>
                            <th className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary">
                              Kanal
                            </th>
                            <th className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary">
                              Status
                            </th>
                            <th className="px-gutter-sm py-1.5 font-label text-label-sm uppercase text-primary">
                              Waktu
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border-subtle bg-surface">
                          {filteredDeliveryItems.length === 0 ? (
                            <tr>
                              <td
                                colSpan={5}
                                className="px-gutter-sm py-gutter-md text-center font-body text-body-sm text-muted"
                              >
                                Tidak ada catatan pengiriman untuk filter yang dipilih.
                              </td>
                            </tr>
                          ) : (
                            filteredDeliveryItems.map((row) => (
                              <tr key={row.delivery_id}>
                                <td className="px-gutter-sm py-1.5 font-body text-body-sm text-primary">
                                  {row.recipient_name}
                                  {row.failure_reason && (
                                    <div className="font-body text-body-sm text-awas-ink">
                                      {row.failure_reason}
                                    </div>
                                  )}
                                </td>
                                <td className="px-gutter-sm py-1.5 font-mono text-mono-code text-muted">
                                  {row.recipient_contact || '—'}
                                </td>
                                <td className="px-gutter-sm py-1.5 font-body text-body-sm text-primary">
                                  {row.channel}
                                </td>
                                <td className="px-gutter-sm py-1.5">
                                  <span
                                    className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                                      DELIVERY_STATUS_BADGE[row.delivery_status] ||
                                      'bg-canvas text-primary'
                                    }`}
                                  >
                                    {row.delivery_status}
                                  </span>
                                </td>
                                <td className="px-gutter-sm py-1.5 font-body text-body-sm text-muted tabular-nums">
                                  {formatWibTime(
                                    row.delivered_or_acked_at || row.sent_at || row.queued_at
                                  )}
                                </td>
                              </tr>
                            ))
                          )}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </>
            )}
          </article>
        </section>
      )}

      {/* TAB 2: TEMPLAT PESAN */}
      {activeTab === 'templat' && (
        <section
          aria-label="Daftar dan Pratinjau Templat Pesan"
          className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-base items-start"
        >
          {!canReadTemplates ? (
            <div className="lg:col-span-12 bg-surface border border-border rounded-lg p-gutter-lg text-center font-body text-body-md text-muted">
              Pengelolaan dan daftar templat pesan hanya dapat diakses oleh Operator Pusdalops (A1)
              dan Administrator Sistem (A7).
            </div>
          ) : (
            <>
              <article className="lg:col-span-8 bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
                <div className="flex flex-wrap items-center justify-between gap-gutter-sm pb-gutter-md border-b border-border">
                  <div>
                    <h2 className="font-headline text-headline-card text-primary">
                      Daftar Templat Pesan (t_message_template)
                    </h2>
                    <p className="font-body text-body-sm text-muted">
                      Templat WhatsApp, Sirene TTS, dan Notifikasi Web beserta status persetujuan
                      Meta
                    </p>
                  </div>
                  {isAdminA7 && (
                    <button
                      type="button"
                      onClick={() => setShowCreateTemplateModal(true)}
                      className="h-9 px-gutter-md bg-primary text-on-primary rounded-sm font-label text-label-md hover:bg-secondary transition-colors duration-state-change ease-state-change shrink-0"
                    >
                      + Tambah Templat
                    </button>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-gutter-xs" role="group">
                  {[
                    { id: 'ALL', label: `Semua Kanal (${templates.length})` },
                    { id: 'WHATSAPP', label: 'WhatsApp' },
                    { id: 'SIREN_TTS', label: 'Sirene TTS' },
                    { id: 'WEB', label: 'Notifikasi Web' },
                    { id: 'SMS', label: 'SMS' },
                  ].map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => setTemplateChannelFilter(f.id)}
                      className={`h-8 px-gutter-sm border rounded-sm font-label text-label-sm ${
                        templateChannelFilter === f.id
                          ? 'bg-primary text-on-primary border-primary'
                          : 'bg-surface text-primary border-border hover:bg-canvas'
                      }`}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>

                <div className="w-full border border-border rounded overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead className="bg-canvas border-b border-border">
                      <tr>
                        <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">
                          Level
                        </th>
                        <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">
                          Kanal
                        </th>
                        <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">
                          Kode
                        </th>
                        <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">
                          Status Meta
                        </th>
                        {isAdminA7 && (
                          <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary text-right">
                            Aksi
                          </th>
                        )}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border-subtle bg-surface">
                      {filteredTemplates.map((tpl) => {
                        const isSelected = tpl.template_id === selectedTemplateId;
                        const isEditing = tpl.template_id === editingTemplateId;
                        return (
                          <Fragment key={tpl.template_id}>
                            <tr
                              onClick={() => setSelectedTemplateId(tpl.template_id)}
                              className={`cursor-pointer ${
                                isSelected ? 'bg-canvas' : 'hover:bg-canvas'
                              }`}
                            >
                              <td className="px-gutter-sm py-2">
                                <span
                                  className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                                    LEVEL_BADGE_CLASS[tpl.alert_level] || 'bg-canvas text-primary'
                                  }`}
                                >
                                  {tpl.alert_level}
                                </span>
                              </td>
                              <td className="px-gutter-sm py-2 font-body text-body-sm text-primary">
                                {tpl.channel}
                              </td>
                              <td className="px-gutter-sm py-2 font-mono text-mono-code text-primary">
                                {tpl.template_code}
                              </td>
                              <td className="px-gutter-sm py-2">
                                <span
                                  className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                                    WA_APPROVAL_BADGE[tpl.wa_approval_status] ||
                                    'bg-canvas text-muted'
                                  }`}
                                >
                                  {tpl.wa_approval_status || 'N/A'}
                                </span>
                              </td>
                              {isAdminA7 && (
                                <td
                                  className="px-gutter-sm py-2 text-right"
                                  onClick={(e) => e.stopPropagation()}
                                >
                                  <button
                                    type="button"
                                    onClick={() => {
                                      if (isEditing) {
                                        setEditingTemplateId(null);
                                      } else {
                                        setEditingTemplateId(tpl.template_id);
                                        setEditChannel(tpl.channel);
                                        setEditBodyText(tpl.body_text);
                                        setEditApprovalStatus(tpl.wa_approval_status || 'APPROVED');
                                      }
                                    }}
                                    className="px-gutter-sm py-1 bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
                                  >
                                    {isEditing ? 'Tutup' : 'Edit'}
                                  </button>
                                </td>
                              )}
                            </tr>
                            {isEditing && isAdminA7 && (
                              <tr className="bg-canvas">
                                <td colSpan={5} className="p-gutter-md">
                                  <div className="bg-surface border border-border rounded p-gutter-md flex flex-col gap-gutter-sm">
                                    <div className="grid grid-cols-2 gap-gutter-sm">
                                      <label className="flex flex-col gap-1">
                                        <span className="font-label text-label-sm text-muted">
                                          Kanal
                                        </span>
                                        <select
                                          value={editChannel}
                                          onChange={(e) => setEditChannel(e.target.value)}
                                          className="h-8 px-gutter-sm bg-canvas border border-border rounded-sm font-body text-body-sm text-primary"
                                        >
                                          <option value="WHATSAPP">WHATSAPP</option>
                                          <option value="WEB">WEB</option>
                                          <option value="SIREN_TTS">SIREN_TTS</option>
                                          <option value="SMS">SMS</option>
                                        </select>
                                      </label>
                                      <label className="flex flex-col gap-1">
                                        <span className="font-label text-label-sm text-muted">
                                          Status Meta
                                        </span>
                                        <select
                                          value={editApprovalStatus}
                                          onChange={(e) => setEditApprovalStatus(e.target.value)}
                                          className="h-8 px-gutter-sm bg-canvas border border-border rounded-sm font-body text-body-sm text-primary"
                                        >
                                          <option value="APPROVED">APPROVED</option>
                                          <option value="PENDING">PENDING</option>
                                          <option value="DRAFT">DRAFT</option>
                                          <option value="REJECTED">REJECTED</option>
                                        </select>
                                      </label>
                                    </div>
                                    <label className="flex flex-col gap-1">
                                      <span className="font-label text-label-sm text-muted">
                                        Isi Templat Pesan
                                      </span>
                                      <textarea
                                        rows={3}
                                        value={editBodyText}
                                        onChange={(e) => setEditBodyText(e.target.value)}
                                        className="w-full px-gutter-sm py-1.5 bg-canvas border border-border rounded-sm font-body text-body-sm text-primary"
                                      />
                                    </label>
                                    <div className="flex items-center justify-end gap-gutter-xs">
                                      <button
                                        type="button"
                                        onClick={() => setEditingTemplateId(null)}
                                        className="h-8 px-gutter-sm bg-surface text-primary border border-border rounded-sm font-label text-label-sm"
                                      >
                                        Batal
                                      </button>
                                      <button
                                        type="button"
                                        disabled={updateTemplateMutation.isPending}
                                        onClick={() =>
                                          updateTemplateMutation.mutate({
                                            templateId: tpl.template_id,
                                            payload: {
                                              channel: editChannel,
                                              wa_approval_status: editApprovalStatus,
                                              body_text: editBodyText,
                                            },
                                          })
                                        }
                                        className="h-8 px-gutter-md bg-secondary text-awas-foreground rounded-sm font-label text-label-sm disabled:opacity-50"
                                      >
                                        {updateTemplateMutation.isPending
                                          ? 'Menyimpan...'
                                          : 'Simpan'}
                                      </button>
                                    </div>
                                  </div>
                                </td>
                              </tr>
                            )}
                          </Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </article>

              <aside className="lg:col-span-4 bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
                <div className="pb-gutter-sm border-b border-border">
                  <h2 className="font-headline text-headline-card text-primary">
                    Pratinjau Templat Terpilih
                  </h2>
                  <p className="font-body text-body-sm text-muted">
                    Variabel otomatis diganti saat distribusi peringatan
                  </p>
                </div>

                {!selectedTemplate ? (
                  <div className="font-body text-body-sm text-muted">
                    Pilih templat pada tabel untuk melihat pratinjau pesan.
                  </div>
                ) : (
                  <>
                    <div className="flex items-center justify-between gap-gutter-xs">
                      <span className="font-mono text-mono-code text-primary">
                        {selectedTemplate.template_code}
                      </span>
                      <span
                        className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                          WA_APPROVAL_BADGE[selectedTemplate.wa_approval_status] ||
                          'bg-canvas text-muted'
                        }`}
                      >
                        {selectedTemplate.wa_approval_status || 'N/A'}
                      </span>
                    </div>

                    <div className="bg-canvas border border-secondary rounded p-gutter-sm">
                      <pre className="font-body text-body-sm text-primary whitespace-pre-wrap leading-relaxed">
                        {selectedTemplate.body_text}
                      </pre>
                    </div>

                    <div className="font-body text-body-sm text-muted">
                      Diperbarui: {formatWibTime(selectedTemplate.updated_at)}
                    </div>
                  </>
                )}
              </aside>
            </>
          )}
        </section>
      )}

      {/* TAB 3: KLARIFIKASI ALARM PALSU (<= 48 JAM) */}
      {activeTab === 'klarifikasi' && (
        <section
          aria-label="Daftar dan Detail Klarifikasi Alarm Palsu"
          className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-base items-start"
        >
          <article className="lg:col-span-7 bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            <div className="flex flex-wrap items-center justify-between gap-gutter-sm pb-gutter-md border-b border-border">
              <div>
                <h2 className="font-headline text-headline-card text-primary">
                  Daftar Klarifikasi Alarm Palsu
                </h2>
                <p className="font-body text-body-sm text-muted">
                  Insiden yang ditandai sebagai alarm palsu beserta hitung mundur tenggat
                  klarifikasi 48 jam
                </p>
              </div>
              <span className="font-body text-body-sm text-muted tabular-nums">
                {falseAlarmAlerts.filter((a) => a.clarification_sent_at).length} Terkirim ·{' '}
                {falseAlarmAlerts.filter((a) => !a.clarification_sent_at).length} Belum Dikirim
              </span>
            </div>

            <div className="w-full border border-border rounded overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead className="bg-canvas border-b border-border">
                  <tr>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">
                      ID Insiden
                    </th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">
                      DAS / Nagari
                    </th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">
                      Tenggat 48 Jam
                    </th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary">
                      Status
                    </th>
                    <th className="px-gutter-sm py-2 font-label text-label-sm uppercase text-primary text-right">
                      Aksi
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle bg-surface">
                  {falseAlarmAlerts.length === 0 ? (
                    <tr>
                      <td
                        colSpan={5}
                        className="px-gutter-sm py-gutter-lg text-center font-body text-body-md text-muted"
                      >
                        Belum ada insiden yang ditandai sebagai alarm palsu.
                      </td>
                    </tr>
                  ) : (
                    falseAlarmAlerts.map((item) => {
                      const isSelected = item.alert_id === selectedFalseAlarmId;
                      const isSent = Boolean(item.clarification_sent_at);
                      return (
                        <tr
                          key={item.alert_id}
                          onClick={() => setSelectedFalseAlarmId(item.alert_id)}
                          className={`cursor-pointer ${
                            isSelected ? 'bg-canvas' : 'hover:bg-canvas'
                          }`}
                        >
                          <td className="px-gutter-sm py-2 font-mono text-mono-code text-primary">
                            #{item.alert_id}
                          </td>
                          <td className="px-gutter-sm py-2 font-body text-body-sm text-primary">
                            {formatDasArea(item)}
                          </td>
                          <td className="px-gutter-sm py-2 font-mono text-mono-code text-primary tabular-nums">
                            {format48hCountdown(item.clarification_deadline_at, nowMs)}
                          </td>
                          <td className="px-gutter-sm py-2">
                            <span
                              className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                                isSent
                                  ? 'bg-secondary text-awas-foreground'
                                  : 'bg-waspada text-on-waspada'
                              }`}
                            >
                              {isSent ? 'TERKIRIM' : 'BELUM DIKIRIM'}
                            </span>
                          </td>
                          <td className="px-gutter-sm py-2 text-right">
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelectedFalseAlarmId(item.alert_id);
                              }}
                              className="px-gutter-sm py-1 bg-surface text-primary border border-border rounded-sm font-label text-label-sm hover:bg-canvas"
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
          </article>

          <aside className="lg:col-span-5 bg-surface border border-border rounded-lg p-gutter-base flex flex-col gap-gutter-md">
            {!selectedFalseAlarm ? (
              <div className="py-gutter-lg text-center font-body text-body-md text-muted">
                Pilih insiden alarm palsu untuk melihat detail klarifikasi dan sisa tenggat 48 jam.
              </div>
            ) : (
              <>
                <div className="flex flex-wrap items-center justify-between gap-gutter-xs pb-gutter-sm border-b border-border">
                  <div>
                    <h2 className="font-headline text-headline-card text-primary">
                      Detail Klarifikasi #{selectedFalseAlarm.alert_id}
                    </h2>
                    <p className="font-body text-body-sm text-muted">
                      {formatDasArea(selectedFalseAlarm)} ·{' '}
                      {formatWibTime(selectedFalseAlarm.resolved_at)}
                    </p>
                  </div>
                  <span
                    className={`px-1.5 py-0.5 rounded-sm font-label text-label-sm uppercase ${
                      selectedFalseAlarm.clarification_sent_at
                        ? 'bg-secondary text-awas-foreground'
                        : 'bg-waspada text-on-waspada'
                    }`}
                  >
                    {selectedFalseAlarm.clarification_sent_at ? 'TERKIRIM' : 'BELUM DIKIRIM'}
                  </span>
                </div>

                <div className="bg-canvas border border-border rounded p-gutter-sm flex items-center justify-between gap-gutter-sm">
                  <span className="font-label text-label-sm uppercase text-muted">
                    Sisa Tenggat 48 Jam
                  </span>
                  <span className="font-mono text-headline-card text-primary tabular-nums">
                    {format48hCountdown(selectedFalseAlarm.clarification_deadline_at, nowMs)}
                  </span>
                </div>

                <div className="flex flex-col gap-1">
                  <span className="font-label text-label-sm uppercase text-muted">
                    Alasan Penandaan Alarm Palsu
                  </span>
                  <p className="font-body text-body-sm text-primary leading-relaxed">
                    {selectedFalseAlarm.validation_summary?.false_alarm_reason ||
                      'Dibatalkan oleh Operator Pusdalops.'}
                  </p>
                </div>

                <div className="flex flex-col gap-1.5">
                  <span className="font-label text-label-sm uppercase text-muted">
                    Pesan Klarifikasi WhatsApp
                  </span>
                  <div className="bg-canvas border border-secondary rounded p-gutter-sm">
                    <pre className="font-body text-body-sm text-primary whitespace-pre-wrap leading-relaxed">
                      {falseAlarmRenderedMsg ||
                        'Peringatan sebelumnya dinyatakan batal (alarm palsu). Kondisi sungai aman terkendali.'}
                    </pre>
                  </div>
                </div>

                {canReadDeliveries && falseAlarmWaStats && (
                  <div className="grid grid-cols-2 gap-gutter-sm">
                    <div className="border border-border rounded p-gutter-sm bg-surface">
                      <div className="font-label text-label-sm text-muted uppercase">
                        WhatsApp Terkirim
                      </div>
                      <div className="font-body text-body-sm text-primary tabular-nums mt-0.5">
                        {falseAlarmWaStats.sent + falseAlarmWaStats.delivered} /{' '}
                        {falseAlarmWaStats.total}
                      </div>
                    </div>
                    <div className="border border-border rounded p-gutter-sm bg-surface">
                      <div className="font-label text-label-sm text-muted uppercase">Gagal</div>
                      <div className="font-body text-body-sm text-primary tabular-nums mt-0.5">
                        {falseAlarmWaStats.failed}
                      </div>
                    </div>
                  </div>
                )}

                <div className="pt-gutter-sm border-t border-border flex items-center gap-gutter-xs">
                  {canReadDeliveries && (
                    <button
                      type="button"
                      onClick={() =>
                        exportDeliveriesCsv(
                          selectedFalseAlarm,
                          falseAlarmDeliveriesQuery.data?.items || []
                        )
                      }
                      className="flex-1 h-8 px-gutter-sm bg-surface text-primary border border-primary rounded-sm font-label text-label-sm hover:bg-canvas"
                    >
                      Unduh Bukti Log
                    </button>
                  )}

                  {isOperatorA1 && (
                    <button
                      type="button"
                      disabled={sendClarificationMutation.isPending}
                      onClick={() => sendClarificationMutation.mutate(selectedFalseAlarm.alert_id)}
                      className="flex-1 h-8 px-gutter-sm bg-secondary text-awas-foreground rounded-sm font-label text-label-sm disabled:opacity-50"
                    >
                      {sendClarificationMutation.isPending
                        ? 'Mengirim...'
                        : selectedFalseAlarm.clarification_sent_at
                        ? 'Kirim Ulang Klarifikasi'
                        : 'Kirim Klarifikasi'}
                    </button>
                  )}
                </div>
              </>
            )}
          </aside>
        </section>
      )}

      {capModalAlert && (
        <CapXmlModal alert={capModalAlert} onClose={() => setCapModalAlert(null)} />
      )}

      {falseAlarmTarget && (
        <FalseAlarmModal
          alert={falseAlarmTarget}
          isPending={cancelFalseAlarmMutation.isPending}
          errorMessage={cancelFalseAlarmMutation.error?.message || ''}
          onClose={() => {
            cancelFalseAlarmMutation.reset();
            setFalseAlarmTarget(null);
          }}
          onSubmit={(reason) =>
            cancelFalseAlarmMutation.mutate({
              alertId: falseAlarmTarget.alert_id,
              reason,
            })
          }
        />
      )}

      {showCreateTemplateModal && (
        <CreateTemplateModal
          isPending={createTemplateMutation.isPending}
          errorMessage={createTemplateMutation.error?.message || ''}
          onClose={() => {
            createTemplateMutation.reset();
            setShowCreateTemplateModal(false);
          }}
          onSubmit={(payload) => createTemplateMutation.mutate(payload)}
        />
      )}
    </div>
  );
}
