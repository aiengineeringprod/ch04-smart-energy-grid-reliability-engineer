import { useEffect, useState } from 'react';
import { prefersReducedMotion } from './AnimatedCounter';

export interface Factor {
  name: string;
  weight: number;
  contribution: number;
  detail: string;
}

export function HealthBars({ factors }: { factors: Factor[] }) {
  const [ready, setReady] = useState(prefersReducedMotion());
  useEffect(() => {
    const id = requestAnimationFrame(() => setReady(true));
    return () => cancelAnimationFrame(id);
  }, []);
  const max = Math.max(1, ...factors.map((f) => f.contribution));
  return (
    <ul className="factor-list" aria-label="risk factors">
      {factors.map((f, i) => (
        <li key={f.name} className="factor" data-testid={`factor-${f.name}`}>
          <div className="factor-head">
            <span>{f.name.replace(/_/g, ' ')}</span>
            <span className="muted">+{f.contribution.toFixed(1)} risk points</span>
          </div>
          <div className="bar-track">
            <div
              className="bar-fill"
              style={{ width: ready ? `${(f.contribution / max) * 100}%` : '0%', transitionDelay: `${i * 80}ms` }}
            />
          </div>
          <div className="factor-detail muted">{f.detail}</div>
        </li>
      ))}
    </ul>
  );
}
