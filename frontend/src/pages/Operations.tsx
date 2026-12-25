import { useState } from 'react';
import { ErrorBanner } from '../components/ErrorBanner';
import { StateBadge } from '../components/StateBadge';
import { api } from '../api';
import { useAuth } from '../auth';
import { useLoader } from '../hooks';

interface Ops {
  emergency_stop: boolean;
  read_only: boolean;
  reason: string;
  updated_by: string;
  updated_at: string | null;
  adapter_fault_mode: string;
  embedding_provider: string;
}
interface ToolRow {
  name: string;
  description: string;
  permission: string;
  side_effect: string;
  idempotent: boolean;
  timeout_s: number;
  requires_approval_token: boolean;
  input_schema: string;
  output_schema: string;
}

export function Operations() {
  const { role } = useAuth();
  const status = useLoader(() => api<Ops>('/v1/ops/status'));
  const tools = useLoader(() => api<{ items: ToolRow[] }>('/v1/meta/tools'));
  const [error, setError] = useState<unknown>(null);
  const [reason, setReason] = useState('Drill: freeze mutations for review');
  const [busy, setBusy] = useState(false);

  async function toggle(enabled: boolean) {
    setBusy(true);
    setError(null);
    try {
      await api<Ops>('/v1/ops/emergency-stop', { method: 'POST', body: { enabled, reason } });
      status.reload();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  const s = status.data;
  return (
    <div className="stack">
      <div>
        <h1>Operations</h1>
        <p className="lead">
          The emergency stop makes the tenant read-only: drafts, approvals, execution and ingestion are blocked. Reads continue. This
          platform has no switching, protection or dispatch path to stop.
        </p>
      </div>
      <ErrorBanner error={error} />
      <div className="grid grid-2">
        <div className="card">
          <div className="card-title"><h2>Status</h2>{s && <StateBadge state={s.emergency_stop ? 'failed' : 'completed'} testId="stop-state" />}</div>
          {s ? (
            <dl className="kv">
              <dt>Emergency stop</dt><dd>{s.emergency_stop ? 'engaged' : 'released'}</dd>
              <dt>Read-only</dt><dd>{s.read_only ? 'yes' : 'no'}</dd>
              <dt>Reason</dt><dd>{s.reason || '—'}</dd>
              <dt>Updated by</dt><dd>{s.updated_by || '—'}</dd>
              <dt>Adapter fault mode</dt><dd className="mono">{s.adapter_fault_mode}</dd>
              <dt>Embedding provider</dt><dd className="mono">{s.embedding_provider}</dd>
            </dl>
          ) : (
            <div className="empty">Loading status…</div>
          )}
        </div>
        <div className="card">
          <h2>Emergency stop control</h2>
          <p className="muted">Only the admin role can change this. The change is audited.</p>
          <label style={{ display: 'block', marginBottom: 10 }}>
            Reason
            <input aria-label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} style={{ width: '100%' }} />
          </label>
          <div className="row">
            <button className="danger" disabled={busy || role !== 'admin' || s?.emergency_stop === true} onClick={() => toggle(true)}>
              Engage stop
            </button>
            <button className="primary" disabled={busy || role !== 'admin' || s?.emergency_stop !== true} onClick={() => toggle(false)}>
              Release stop
            </button>
          </div>
          {role !== 'admin' && <p className="muted">Signed in as {role}. Switch to admin in the header to try it.</p>}
        </div>
      </div>
      <div className="card">
        <div className="card-title"><h2>Allowlisted MCP and agent tools</h2><span className="muted">only these can be called</span></div>
        {tools.data ? (
          <table data-testid="tool-table">
            <thead>
              <tr><th>Tool</th><th>Permission</th><th>Side effect</th><th>Idempotent</th><th>Timeout</th><th>Approval token</th></tr>
            </thead>
            <tbody>
              {tools.data.items.map((t) => (
                <tr key={t.name}>
                  <td className="mono">{t.name}</td>
                  <td className="mono">{t.permission}</td>
                  <td>{t.side_effect}</td>
                  <td>{t.idempotent ? 'yes' : 'no'}</td>
                  <td>{t.timeout_s}s</td>
                  <td>{t.requires_approval_token ? 'required' : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div className="empty">Loading tools…</div>
        )}
      </div>
    </div>
  );
}
