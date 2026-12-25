import { useState } from 'react';
import { ErrorBanner } from '../components/ErrorBanner';
import { HealthBars, type Factor } from '../components/HealthBars';
import { StateBadge } from '../components/StateBadge';
import { api } from '../api';
import { useLoader, type Page } from '../hooks';

interface AssetRow {
  id: string;
  code: string;
  asset_type: string;
  feeder_code: string;
  condition_index: number;
  failure_count_24m: number;
}
interface HealthRow {
  asset_code: string;
  health_score: number;
  risk_band: string;
  confidence: string;
  factors: Factor[];
  data_quality: { stale: boolean; last_sample_at: string | null; quality_score: number; thermal_z: number };
  evidence_refs: { kind: string; ref_id: string; summary: string; trusted: boolean }[];
}

async function loadAssets() {
  const page = await api<Page<AssetRow>>('/v1/assets?limit=50');
  const health = await Promise.all(page.items.map((a) => api<HealthRow>(`/v1/assets/${encodeURIComponent(a.code)}/health`)));
  return page.items.map((a, i) => ({ ...a, health: health[i] }));
}

type Row = AssetRow & { health: HealthRow };

export function Assets() {
  const { data, error, loading } = useLoader(loadAssets);
  const [selected, setSelected] = useState<string | null>(null);
  const current: Row | undefined = data?.find((a) => a.code === (selected ?? data[0]?.code));

  return (
    <div className="stack">
      <div>
        <h1>Assets and health</h1>
        <p className="lead">
          Each score is the sum of named risk factors, so every point can be explained. Stale telemetry lowers confidence to low
          and the banner shows it.
        </p>
      </div>
      <ErrorBanner error={error} />
      {loading && !data && <div className="empty">Scoring assets…</div>}
      {data && (
        <div className="grid grid-2" style={{ gridTemplateColumns: 'minmax(0,1.4fr) minmax(0,1fr)' }}>
          <div className="card">
            <div className="card-title"><h2>Grid assets</h2><span className="muted">{data.length} assets</span></div>
            <table data-testid="asset-table">
              <thead>
                <tr><th>Asset</th><th>Feeder</th><th>Type</th><th>Health</th><th>Risk</th><th>Confidence</th></tr>
              </thead>
              <tbody>
                {data.map((a) => (
                  <tr
                    key={a.id}
                    onClick={() => setSelected(a.code)}
                    style={{ cursor: 'pointer', background: current?.code === a.code ? 'rgba(245,185,62,0.08)' : undefined }}
                  >
                    <td className="mono">{a.code}</td>
                    <td>{a.feeder_code}</td>
                    <td>{a.asset_type.replace('_', ' ')}</td>
                    <td>
                      <div className="bar-track" style={{ width: 90 }}>
                        <div className="bar-fill" style={{ width: `${a.health.health_score}%` }} />
                      </div>
                      <span className="muted">{a.health.health_score.toFixed(1)}</span>
                    </td>
                    <td><StateBadge state={a.health.risk_band} /></td>
                    <td>{a.health.data_quality.stale ? <StateBadge state="low" testId="stale-flag" /> : <span className="muted">{a.health.confidence}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {current && (
            <div className="card" data-testid="asset-detail">
              <div className="card-title">
                <h2 className="mono">{current.code}</h2>
                <StateBadge state={current.health.risk_band} />
              </div>
              {current.health.data_quality.stale && (
                <div className="banner banner-warn" role="status">
                  Telemetry is stale (last sample {current.health.data_quality.last_sample_at ?? 'never'}). Confidence is capped at low.
                </div>
              )}
              <p className="muted">
                Condition index {current.condition_index}/100 · {current.failure_count_24m} failures in 24 months · thermal z-score{' '}
                {current.health.data_quality.thermal_z.toFixed(2)}
              </p>
              <HealthBars factors={current.health.factors} />
              <h3 style={{ marginTop: 14 }}>Evidence</h3>
              <ul className="evidence">
                {current.health.evidence_refs.map((e) => (
                  <li key={e.ref_id}>
                    <span className={`chip ${e.trusted ? '' : 'chip-untrusted'}`}>{e.trusted ? e.kind : `${e.kind} · untrusted text`}</span>
                    {e.summary}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
