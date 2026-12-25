import { useState } from 'react';
import { ErrorBanner } from '../components/ErrorBanner';
import { StateBadge } from '../components/StateBadge';
import { WorkflowTimeline, type StepView } from '../components/WorkflowTimeline';
import { api, newIdempotencyKey } from '../api';
import { useAuth } from '../auth';
import { useLoader, type Page } from '../hooks';

interface Evidence {
  kind: string;
  ref_id: string;
  summary: string;
  trusted: boolean;
  observed_at: string | null;
}
interface Hypothesis {
  key: string;
  title: string;
  rank: number;
  score: number;
  confidence: string;
  evidence: Evidence[];
  topology_version: number;
  asset_code?: string | null;
}
interface Incident {
  id: string;
  run_id: string;
  feeder_code: string;
  status: string;
  topology_version: number;
  hypotheses: Hypothesis[];
  narrative: string;
  data_quality: { gap_assets: { asset_code: string; missing_hours: number }[]; stale_assets: string[]; score: number };
}
interface Run {
  id: string;
  status: string;
  paused: boolean;
  steps: StepView[];
  error: string | null;
  feeder_code: string | null;
}
interface Mitigation {
  id: string;
  hypothesis_key: string;
  kind: string;
  title: string;
  asset_code: string | null;
  confidence: number;
  requires_approval: boolean;
  constraints: string[];
}
interface Draft {
  id: string;
  title: string;
  status: string;
  approval_id: string | null;
}
interface FeederRow {
  code: string;
}

export function Incidents() {
  const { role } = useAuth();
  const feeders = useLoader(() => api<{ items: FeederRow[] }>('/v1/feeders'));
  const incidents = useLoader(() => api<Page<Incident>>('/v1/incidents?limit=5'));
  const [feeder, setFeeder] = useState('FDR-N1');
  const [startPaused, setStartPaused] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [incident, setIncident] = useState<Incident | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [mitigations, setMitigations] = useState<Mitigation[]>([]);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});

  async function diagnose() {
    setBusy(true);
    setError(null);
    setDrafts({});
    try {
      // 201 returns the incident; 202 returns a paused run (start_paused=true).
      const body = await api<Incident | Run>('/v1/incidents/diagnose', {
        method: 'POST',
        body: { feeder_code: feeder, start_paused: startPaused },
        allowStatus: [202],
      });
      if ('hypotheses' in body) {
        setIncident(body);
        setRun(await api<Run>(`/v1/workflows/${body.run_id}`));
        setMitigations(await generateMitigations(body.id));
      } else {
        setIncident(null);
        setMitigations([]);
        setRun(body);
      }
      incidents.reload();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function resume() {
    if (!run) return;
    setBusy(true);
    try {
      const resumed = await api<Run>(`/v1/workflows/${run.id}/resume`, { method: 'POST' });
      setRun(resumed);
      if (resumed.status === 'awaiting_review') {
        const list = await api<Page<Incident>>('/v1/incidents?limit=5');
        const created = list.items.find((i) => i.run_id === resumed.id) ?? null;
        setIncident(created);
        if (created) setMitigations(await generateMitigations(created.id));
        incidents.reload();
      }
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function cancel() {
    if (!run) return;
    try {
      setRun(await api<Run>(`/v1/workflows/${run.id}/cancel`, { method: 'POST' }));
    } catch (e) {
      setError(e);
    }
  }

  async function draft(m: Mitigation) {
    setError(null);
    try {
      const wo = await api<Draft>('/v1/work-orders/drafts', {
        method: 'POST',
        body: { mitigation_id: m.id, priority: 'routine' },
        headers: { 'Idempotency-Key': newIdempotencyKey() },
      });
      setDrafts((d) => ({ ...d, [m.id]: wo }));
    } catch (e) {
      setError(e);
    }
  }

  return (
    <div className="stack">
      <div>
        <h1>Incidents and the diagnosis workflow</h1>
        <p className="lead">
          Six agents run in order: quality, context, forecast, health, diagnosis and mitigation. Each step is validated and stored
          before the next one starts. Proposals stop at operator review.
        </p>
      </div>
      <div className="card">
        <div className="form-row">
          <label>
            Feeder
            <select aria-label="Feeder" value={feeder} onChange={(e) => setFeeder(e.target.value)}>
              {(feeders.data?.items ?? [{ code: 'FDR-N1' }]).map((f) => (
                <option key={f.code} value={f.code}>{f.code}</option>
              ))}
            </select>
          </label>
          <label className="toggle">
            <input type="checkbox" checked={startPaused} onChange={(e) => setStartPaused(e.target.checked)} />
            Start paused (resume manually)
          </label>
          <button className="primary" onClick={diagnose} disabled={busy || role === 'viewer'}>
            {busy ? 'Running workflow…' : 'Run diagnosis'}
          </button>
          {role === 'viewer' && <span className="muted">Viewers can read but not start workflows.</span>}
        </div>
      </div>
      <ErrorBanner error={error} />
      {run && (
        <div className="card" data-testid="run-card">
          <WorkflowTimeline steps={run.steps} runStatus={run.status} />
          {run.paused && (
            <div className="row" style={{ marginTop: 12 }}>
              <span className="muted">This run is paused before its next step.</span>
              <button className="primary" onClick={resume} disabled={busy}>Resume run</button>
              <button className="danger" onClick={cancel}>Cancel run</button>
            </div>
          )}
          {run.error && <div className="banner banner-error">{run.error}</div>}
        </div>
      )}
      {incident && (
        <>
          <div className="grid grid-2">
            <div className="card">
              <div className="card-title">
                <h2>Ranked hypotheses</h2>
                <span className="muted" data-testid="topology">topology v{incident.topology_version}</span>
              </div>
              <p className="muted" style={{ fontSize: 13 }}>{incident.narrative}</p>
              <div className="stack">
                {incident.hypotheses.map((h) => (
                  <div key={h.key} className="card hyp" data-testid={`hypothesis-${h.key}`}>
                    <div className="card-title">
                      <div>
                        <div className="hyp-rank">#{h.rank} · score {h.score.toFixed(2)}</div>
                        <strong>{h.title}</strong>
                      </div>
                      <StateBadge state={h.confidence} testId={`confidence-${h.key}`} />
                    </div>
                    <ul className="evidence">
                      {h.evidence.map((e) => (
                        <li key={e.ref_id}>
                          <span className={`chip ${e.trusted ? '' : 'chip-untrusted'}`}>{e.kind}</span>
                          {e.summary}
                          {e.observed_at && <span className="muted"> · {new Date(e.observed_at).toLocaleString()}</span>}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
            <div className="card">
              <div className="card-title"><h2>Data quality</h2><span className="muted">score {incident.data_quality.score}</span></div>
              {incident.data_quality.stale_assets.length > 0 && (
                <div className="banner banner-warn">Stale assets: {incident.data_quality.stale_assets.join(', ')}. Confidence is capped.</div>
              )}
              {incident.data_quality.gap_assets.length > 0 ? (
                <ul className="evidence">
                  {incident.data_quality.gap_assets.map((g) => (
                    <li key={g.asset_code}><span className="mono">{g.asset_code}</span> missing {g.missing_hours} hours of load data</li>
                  ))}
                </ul>
              ) : (
                <p className="muted">No gaps in the observation window.</p>
              )}
              <h3 style={{ marginTop: 16 }}>Mitigation proposals</h3>
              {mitigations.length === 0 ? (
                <p className="muted">No proposals for this incident.</p>
              ) : (
                <table data-testid="mitigation-table">
                  <thead><tr><th>Kind</th><th>Proposal</th><th>Conf.</th><th>Work order</th></tr></thead>
                  <tbody>
                    {mitigations.map((m) => (
                      <tr key={m.id} data-testid={`mitigation-${m.kind}`}>
                        <td><span className="chip">{m.kind.replace(/_/g, ' ')}</span></td>
                        <td>
                          {m.title}
                          <ul className="muted" style={{ fontSize: 12, margin: '4px 0 0 14px' }}>
                            {m.constraints.slice(0, 2).map((c) => <li key={c}>{c}</li>)}
                          </ul>
                        </td>
                        <td>{(m.confidence * 100).toFixed(0)}%</td>
                        <td>
                          {drafts[m.id] ? (
                            <StateBadge state={drafts[m.id].status} />
                          ) : (
                            <button onClick={() => draft(m)} disabled={role !== 'operator' && role !== 'supervisor' && role !== 'admin'}>
                              Create draft
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              <p className="muted" style={{ fontSize: 12 }}>
                Drafts stay pending until a different supervisor approves them. Nothing here changes equipment.
              </p>
            </div>
          </div>
        </>
      )}
      <div className="card">
        <div className="card-title"><h2>Recent incidents</h2><span className="muted">{incidents.data?.total ?? 0} total</span></div>
        {incidents.data && incidents.data.items.length > 0 ? (
          <table>
            <thead><tr><th>Incident</th><th>Feeder</th><th>Top hypothesis</th><th>Status</th></tr></thead>
            <tbody>
              {incidents.data.items.map((i) => (
                <tr key={i.id} onClick={() => setIncident(i)} style={{ cursor: 'pointer' }}>
                  <td className="mono">{i.id.slice(0, 8)}</td>
                  <td>{i.feeder_code}</td>
                  <td>{i.hypotheses[0]?.title ?? '—'}</td>
                  <td><StateBadge state={i.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div className="empty">No incidents yet.</div>
        )}
      </div>
    </div>
  );
}

/** Mitigation generation is idempotent on the server, so repeated calls return the same proposals. */
function generateMitigations(incidentId: string): Promise<Mitigation[]> {
  return api<Mitigation[]>(`/v1/incidents/${incidentId}/mitigations`, { method: 'POST', body: {} });
}
