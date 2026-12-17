import { ROLE_FULL_LABELS, ROLE_SHORT_LABELS } from '../config/navigation';
import { useAuth } from '../context/AuthContext';

export function ModulePlaceholderPage({ title, issueId, description }) {
  const { user } = useAuth();

  return (
    <div className="bg-surface border border-border rounded-md p-gutter-lg flex flex-col gap-gutter-md">
      <div className="flex flex-wrap items-center justify-between gap-gutter-sm pb-gutter-md border-b border-border">
        <div>
          <span className="inline-flex items-center px-gutter-sm py-0.5 rounded-sm bg-canvas border border-border font-mono text-mono-code text-primary">
            {issueId}
          </span>
          <h2 className="mt-gutter-sm font-headline text-headline-card text-primary">{title}</h2>
        </div>
        {user && (
          <span className="px-gutter-sm py-1 rounded-sm bg-secondary text-on-secondary font-label text-label-sm">
            {ROLE_SHORT_LABELS[user.role_code] || user.role_code}
          </span>
        )}
      </div>

      <p className="font-body text-body-md text-muted">{description}</p>

      {user && (
        <div className="p-gutter-md rounded-sm bg-canvas border border-border-subtle font-body text-body-sm text-primary flex flex-wrap gap-gutter-lg">
          <div>
            <span className="text-muted">Pengguna: </span>
            <span className="font-label">{user.full_name}</span>
          </div>
          <div>
            <span className="text-muted">Peran: </span>
            <span className="font-label">{ROLE_FULL_LABELS[user.role_code] || user.role_code}</span>
          </div>
          <div>
            <span className="text-muted">Cakupan DAS: </span>
            <span className="font-mono text-mono-code">{user.das_id || 'Semua DAS'}</span>
          </div>
          <div>
            <span className="text-muted">Cakupan Nagari: </span>
            <span className="font-mono text-mono-code">{user.nagari_id || 'Semua Nagari'}</span>
          </div>
        </div>
      )}
    </div>
  );
}
