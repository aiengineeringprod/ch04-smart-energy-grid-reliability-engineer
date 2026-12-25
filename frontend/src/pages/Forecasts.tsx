import { useState } from 'react';
import { Area, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ErrorBanner } from '../components/ErrorBanner';
import { api, describeError } from '../api';
import { useLoader } from '../hooks';

interface FeederRow {
  code: string;
  name: string;
  rated_capacity_kw: number;
}
interface Point {
  at: string;
  p10: number;
  p50: number;
  p90: number;
}
interface ForecastOut {
  id: string;
  feeder_code: string;
  points: Point[];
  metrics: {
    model: { mae: number; mape: number };
    baseline: { mae: number; mape: number };
    provenance: { imputed_hours: number; partial_hours: number; peak_p90_ratio: number; rated_capacity_kw: number };
  };
  baseline: string;
  model: string;
}

export function Forecasts() {
  const feeders = useLoader(() => api<{ items: FeederRow[] }>('/v1/feeders'));
  const [feeder, setFeeder] = useState('FDR-N1');
  const [horizon, setHorizon] = useState(24);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<ForecastOut | null>(null);
  const [error, setError] = useState<unknown>(null);

  async function run() {
    setRunning(true);
    setError(null);
    try {
      setResult(await api<ForecastOut>('/v1/forecasts', { method: 'POST', body: { feeder_code: feeder, horizon_hours: horizon } }));
    } catch (e) {
      setError(e);
      setResult(null);
    } finally {
      setRunning(false);
    }
  }

  const chart = result?.points.map((p) => ({ t: new Date(p.at).getUTCHours() + ':00', band: [p.p10, p.p90], p50: p.p50 })) ?? [];
  const maeGain = result ? ((result.metrics.baseline.mae - result.metrics.model.mae) / result.metrics.baseline.mae) * 100 : 0;

  return (
    <div className="stack">
      <div>
        <h1>Load forecast</h1>
        <p className="lead">
          An hour-of-day profile model with P10/P50/P90 bands, compared with a seasonal-naive baseline on the last 24 hours. The
          comparison is shown even when the model does not win.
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
          <label>
            Horizon (hours)
            <input aria-label="Horizon" type="number" min={1} max={48} value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} style={{ width: 110 }} />
          </label>
          <button className="primary" onClick={run} disabled={running}>{running ? 'Forecasting…' : 'Run forecast'}</button>
        </div>
      </div>
      <ErrorBanner error={error} />
      {result && (
        <>
          <div className="grid grid-3">
            <div className="card kpi">
              <div className="label">Model MAE (kW)</div>
              <div className="value">{result.metrics.model.mae.toFixed(1)}</div>
              <div className="accent" />
            </div>
            <div className="card kpi">
              <div className="label">Seasonal-naive MAE (kW)</div>
              <div className="value">{result.metrics.baseline.mae.toFixed(1)}</div>
              <div className="accent" style={{ background: 'var(--blue)' }} />
            </div>
            <div className="card kpi" data-testid="mae-delta">
              <div className="label">Model vs baseline</div>
              <div className="value" style={{ color: maeGain >= 0 ? 'var(--good)' : 'var(--warn)' }}>{maeGain >= 0 ? '−' : '+'}{Math.abs(maeGain).toFixed(1)}%</div>
              <div className="label">{maeGain >= 0 ? 'lower error than baseline' : 'higher error than baseline on this window'}</div>
            </div>
          </div>
          <div className="card">
            <div className="card-title">
              <h2>{result.feeder_code} · next {result.points.length} hours</h2>
              <span className="muted">
                peak P90 at {(result.metrics.provenance.peak_p90_ratio * 100).toFixed(0)}% of rated capacity · imputed hours {result.metrics.provenance.imputed_hours}
              </span>
            </div>
            <div style={{ width: '100%', height: 300 }}>
              <ResponsiveContainer>
                <ComposedChart data={chart} margin={{ top: 8, right: 16, left: -10, bottom: 0 }}>
                  <CartesianGrid stroke="#22314f" strokeDasharray="3 3" />
                  <XAxis dataKey="t" tick={{ fill: '#8fa0bf', fontSize: 11 }} />
                  <YAxis tick={{ fill: '#8fa0bf', fontSize: 11 }} />
                  <Tooltip contentStyle={{ background: '#111a2e', border: '1px solid #22314f' }} />
                  <Legend />
                  <Area type="monotone" dataKey="band" name="P10–P90 band" stroke="none" fill="#f5b93e" fillOpacity={0.18} isAnimationActive />
                  <Line type="monotone" dataKey="p50" name="P50 forecast (kW)" stroke="#37c2a1" strokeWidth={2.5} dot={false} isAnimationActive />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            <p className="muted" style={{ fontSize: 13 }}>
              Model {result.model} · baseline {result.baseline}. Backtest: MAPE {result.metrics.model.mape.toFixed(2)}% vs {result.metrics.baseline.mape.toFixed(2)}%.
              Synthetic fixture data only.
            </p>
          </div>
        </>
      )}
      {!result && !error && <div className="empty">Choose a feeder and run a forecast.</div>}
      {error ? <p className="muted">{describeError(error)}</p> : null}
    </div>
  );
}
