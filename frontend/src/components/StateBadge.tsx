export const STATE_LABELS: Record<string, string> = {
  draft: 'Draft',
  proposed: 'Proposed',
  pending_approval: 'Pending approval',
  approved: 'Approved',
  rejected: 'Rejected',
  executing: 'Executing',
  succeeded: 'Succeeded',
  failed: 'Failed',
  unknown_outcome: 'Unknown outcome',
  awaiting_review: 'Awaiting review',
  paused: 'Paused',
  cancelled: 'Cancelled',
  timed_out: 'Timed out',
  completed: 'Completed',
  created: 'Created',
  pending: 'Pending',
  expired: 'Expired',
  current: 'Running',
  high: 'High',
  medium: 'Medium',
  low: 'Low',
  elevated: 'Elevated',
};

const TONE: Record<string, string> = {
  succeeded: 'good',
  approved: 'good',
  completed: 'good',
  awaiting_review: 'info',
  pending_approval: 'warn',
  pending: 'warn',
  proposed: 'info',
  draft: 'muted',
  executing: 'info',
  current: 'info',
  failed: 'bad',
  rejected: 'bad',
  cancelled: 'muted',
  timed_out: 'bad',
  expired: 'muted',
  unknown_outcome: 'alert',
  paused: 'warn',
  high: 'bad',
  elevated: 'warn',
  medium: 'warn',
  low: 'muted',
};

export function StateBadge({ state, testId }: { state: string; testId?: string }) {
  const tone = TONE[state] ?? 'muted';
  return (
    <span className={`badge badge-${tone} state-${state}`} data-testid={testId ?? `badge-${state}`} aria-label={`state ${state}`}>
      <span className="badge-dot" aria-hidden="true" />
      {STATE_LABELS[state] ?? state}
    </span>
  );
}
