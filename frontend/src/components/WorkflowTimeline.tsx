import { StateBadge } from './StateBadge';

export interface StepView {
  name: string;
  status: string;
}

export function WorkflowTimeline({ steps, runStatus }: { steps: StepView[]; runStatus: string }) {
  const done = steps.filter((s) => s.status === 'succeeded').length;
  const pct = steps.length ? Math.round((done / steps.length) * 100) : 0;
  return (
    <div className="timeline" data-testid="timeline">
      <div className="timeline-head">
        <span>Workflow progress</span>
        <StateBadge state={runStatus} testId="run-status" />
      </div>
      <div className="progress" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
        <div className="progress-fill" style={{ width: `${pct}%` }} />
      </div>
      <ol className="steps">
        {steps.map((s, i) => (
          <li key={s.name} className={`step step-${s.status}`} style={{ animationDelay: `${i * 90}ms` }} data-testid={`step-${s.name}`}>
            <span className="step-node" aria-hidden="true">{s.status === 'succeeded' ? '✓' : i + 1}</span>
            <span className="step-name">{s.name}</span>
            <span className="step-status muted">{s.status}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
