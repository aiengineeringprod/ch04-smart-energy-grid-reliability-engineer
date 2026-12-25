/** Architecture infographic: telemetry to decision to approval to audit. Pure inline SVG with CSS motion. */
const FLOW = 'M170 60 H250 M420 60 H500 M672 60 H750';

function Node({ x, y, title, sub, tone }: { x: number; y: number; title: string; sub: string; tone: string }) {
  return (
    <g className={`info-node info-${tone}`} transform={`translate(${x},${y})`}>
      <rect width="168" height="62" rx="12" />
      <text x="84" y="26" textAnchor="middle" className="info-title">
        {title}
      </text>
      <text x="84" y="46" textAnchor="middle" className="info-sub">
        {sub}
      </text>
    </g>
  );
}

export function Infographic() {
  return (
    <figure className="infographic" aria-label="Architecture: telemetry to approved work order">
      <svg viewBox="0 0 940 260" role="img" aria-labelledby="info-title">
        <title id="info-title">Architecture from telemetry to audited work order</title>
        <path className="info-path" d={`${FLOW} M84 92 V150 H250 M420 180 H500 M672 180 H750`} />
        <Node x={0} y={30} title="Telemetry" sub="SCADA / AMI (synthetic)" tone="blue" />
        <Node x={250} y={30} title="Quality gate" sub="units, skew, gaps, stale" tone="amber" />
        <Node x={500} y={30} title="LangGraph" sub="six agents, validated steps" tone="teal" />
        <Node x={750} y={30} title="Policy + approval" sub="role, token, separation" tone="violet" />
        <Node x={0} y={150} title="pgvector" sub="guides as untrusted data" tone="blue" />
        <Node x={250} y={150} title="Forecast + health" sub="P10/P50/P90, factors" tone="amber" />
        <Node x={500} y={150} title="Mitigations" sub="advisories only, no control" tone="teal" />
        <Node x={750} y={150} title="Audit chain" sub="hash-linked, append-only" tone="violet" />
        {[0, 1, 2].map((i) => (
          <circle key={i} r="5" cx="170" cy="60" className="info-pulse">
            <animateMotion dur="5.5s" repeatCount="indefinite" begin={`${i * 1.1}s`} path={FLOW} />
          </circle>
        ))}
      </svg>
      <figcaption className="muted">
        Telemetry passes a quality gate into the orchestrator. Proposals stop at a human approval gate, and every step lands in the audit chain.
      </figcaption>
    </figure>
  );
}
