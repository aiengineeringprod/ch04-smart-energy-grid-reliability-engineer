import { useState } from 'react';
import { ErrorBanner } from '../components/ErrorBanner';
import { StateBadge } from '../components/StateBadge';
import { api } from '../api';
import { useLoader, type Page } from '../hooks';

interface AuditEvent {
  id: number;
  actor: string;
  action: string;
  resource_type: string;
  resource_id: string;
  policy_decision: string;
  outcome: string;
  correlation_id: string;
  hash: string;
  prev_hash: string;
  created_at: string;
}
interface IncidentAudit {
  incident_id: string;
  chain_valid: boolean;
  events: AuditEvent[];
}
interface IncidentRow {
  id: string;
  feeder_code: string;
}

export function Audit() {
  const events = useLoader(() => api<Page<AuditEvent>>('/v1/audit/events?limit=50'));
  const incidents = useLoader(() => api<Page<IncidentRow>>('/v1/incidents?limit=10'));
  const [selected, setSelected] = useState<string | null>(null);
  const [error] = useState<unknown>(null);
  const chain = useLoader(
    () => (selected ? api<IncidentAudit>(`/v1/audit/incidents/${selected}`) : Promise.resolve(null)),
    [selected],
  );

  return (
    <div className="stack">
      <div>
        <h1>Audit trail</h1>
        <p className="lead">
          Append-only, hash-chained events. A database trigger rejects updates and deletes. Denials are recorded too, with the rule
          that blocked them.
        </p>
      </div>
      <ErrorBanner error={error ?? events.error ?? incidents.error} />
      <div className="card">
        <div className="card-title">
          <h2>Chain verification for an incident</h2>
          <select aria-label="Incident" value={selected ?? ''} onChange={(e) => setSelected(e.target.value || null)}>
            <option value="">Choose an incident…</option>
            {incidents.data?.items.map((i) => (
              <option key={i.id} value={i.id}>{i.feeder_code} · {i.id.slice(0, 8)}</option>
            ))}
          </select>
        </div>
        {chain.data && (
          <p data-testid="chain-status">
            Chain status: <StateBadge state={chain.data.chain_valid ? 'completed' : 'failed'} testId="chain-valid" />{' '}
            <span className="muted">{chain.data.events.length} events for this incident</span>
          </p>
        )}
        {chain.error ? <p className="muted">{String((chain.error as Error).message)}</p> : null}
        {!selected && <div className="empty">Select an incident to verify its audit chain.</div>}
      </div>
      <div className="card">
        <div className="card-title"><h2>Recent events</h2><span className="muted">{events.data?.total ?? 0} total</span></div>
        {events.data && events.data.items.length > 0 ? (
          <div style={{ overflowX: 'auto' }}>
            <table data-testid="audit-table">
              <thead>
                <tr><th>#</th><th>Actor</th><th>Action</th><th>Resource</th><th>Policy</th><th>Outcome</th><th>Hash</th></tr>
              </thead>
              <tbody>
                {events.data.items.map((e) => (
                  <tr key={e.id}>
                    <td>{e.id}</td>
                    <td>{e.actor}</td>
                    <td className="mono">{e.action}</td>
                    <td className="mono">{e.resource_type}:{e.resource_id.slice(0, 10)}</td>
                    <td>
                      <span className={`chip ${e.policy_decision.startsWith('deny') ? 'chip-untrusted' : ''}`}>
                        {e.policy_decision}
                      </span>
                    </td>
                    <td>{e.outcome}</td>
                    <td className="mono muted">{e.hash.slice(0, 12)}…</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty">No audit events yet.</div>
        )}
      </div>
    </div>
  );
}
