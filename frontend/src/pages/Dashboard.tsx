import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { AnimatedCounter } from '../components/AnimatedCounter';
import { ErrorBanner } from '../components/ErrorBanner';
import { Infographic } from '../components/Infographic';
import { StateBadge } from '../components/StateBadge';
import { api } from '../api';
import { useLoader, type Page } from '../hooks';

interface AssetRow {
  id: string;
  code: string;
  asset_type: string;
  feeder_code: string;
}
interface HealthRow {
  asset_code: string;
  health_score: number;
  risk_band: string;
}
interface ApprovalRow {
  status: string;
}
interface IncidentRow {
  id: string;
  feeder_code: string;
  status: string;
  created_at: string;
}

async function loadDashboard() {
  const [assets, approvals, incidents, ops] = await Promise.all([
    api<Page<AssetRow>>('/v1/assets?limit=50'),
    api<Page<ApprovalRow>>('/v1/approvals?limit=50'),
    api<Page<IncidentRow>>('/v1/incidents?limit=5'),
    api<{ read_only: boolean; emergency_stop: boolean }>('/v1/ops/status'),
  ]);
  const health = await Promise.all(
    assets.items.map((a) => api<HealthRow>(`/v1/assets/${encodeURIComponent(a.code)}/health`)),
  );
  return { assets: assets.items, health, approvals: approvals.items, incidents: incidents.items, ops };
}

export function Dashboard() {
  const { data, error, loading } = useLoader(loadDashboard);
  const avgHealth = data && data.health.length ? data.health.reduce((s, h) => s + h.health_score, 0) / data.health.length : 0;
  const high = data ? data.health.filter((h) => h.risk_band === 'high').length : 0;
  const pending = data ? data.approvals.filter((a) => a.status === 'pending').length : 0;
  const chart = data
    ? data.health.map((h) => ({ asset: h.asset_code, health: Number(h.health_score.toFixed(1)) }))
    : [];

  return (
    <div className="stack">
      <div>
        <h1>Grid reliability dashboard</h1>
        <p className="lead">
          Live view of asset health, approvals and the last incidents for the selected tenant. Every number comes from the API and
          every conclusion carries its evidence.
        </p>
      </div>
      <ErrorBanner error={error} />
      {data?.ops.read_only && (
        <div className="banner banner-warn" role="status">
          Emergency stop is engaged for this tenant. Mutations are blocked; reads continue.
        </div>
      )}
      <div className="grid grid-4">
        <div className="card kpi">
          <div className="value"><AnimatedCounter value={data?.assets.length ?? 0} /></div>
          <div className="label">Assets monitored</div>
          <div className="accent" />
        </div>
        <div className="card kpi">
          <div className="value"><AnimatedCounter value={avgHealth} decimals={1} /></div>
          <div className="label">Average health score (0–100)</div>
          <div className="accent" />
        </div>
        <div className="card kpi">
          <div className="value"><AnimatedCounter value={high} /></div>
          <div className="label">Assets in high risk band</div>
          <div className="accent" />
        </div>
        <div className="card kpi">
          <div className="value"><AnimatedCounter value={pending} /></div>
          <div className="label">Approvals awaiting a decision</div>
          <div className="accent" />
        </div>
      </div>
      <div className="grid grid-2">
        <div className="card">
          <div className="card-title"><h2>Asset health</h2><span className="muted">higher is healthier</span></div>
          {loading && !data ? (
            <div className="empty">Loading assets…</div>
          ) : chart.length === 0 ? (
            <div className="empty">No assets for this tenant.</div>
          ) : (
            <div style={{ width: '100%', height: 260 }}>
              <ResponsiveContainer>
                <BarChart data={chart} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                  <CartesianGrid stroke="#22314f" strokeDasharray="3 3" />
                  <XAxis dataKey="asset" tick={{ fill: '#8fa0bf', fontSize: 11 }} interval={0} angle={-25} textAnchor="end" height={60} />
                  <YAxis domain={[0, 100]} tick={{ fill: '#8fa0bf', fontSize: 11 }} />
                  <Tooltip contentStyle={{ background: '#111a2e', border: '1px solid #22314f' }} />
                  <Bar dataKey="health" fill="#37c2a1" radius={[6, 6, 0, 0]} isAnimationActive />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
        <div className="card">
          <div className="card-title"><h2>Latest incidents</h2><span className="muted">newest first</span></div>
          {!data || data.incidents.length === 0 ? (
            <div className="empty">No incidents yet. Run a diagnosis from the Incidents page.</div>
          ) : (
            <table>
              <thead><tr><th>Feeder</th><th>Status</th><th>Created</th></tr></thead>
              <tbody>
                {data.incidents.map((i) => (
                  <tr key={i.id}>
                    <td>{i.feeder_code}</td>
                    <td><StateBadge state={i.status} /></td>
                    <td className="muted">{new Date(i.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
      <Infographic />
      <div className="card">
        <h2>Workflow state legend</h2>
        <p className="muted">Work moves left to right. Unknown outcome is never retried; it is reconciled.</p>
        <div className="pill-list">
          {['proposed', 'pending_approval', 'approved', 'executing', 'succeeded', 'failed', 'unknown_outcome'].map((s) => (
            <StateBadge key={s} state={s} />
          ))}
        </div>
      </div>
    </div>
  );
}
