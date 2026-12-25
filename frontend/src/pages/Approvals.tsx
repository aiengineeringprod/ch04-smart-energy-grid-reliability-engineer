import { useState } from 'react';
import { ErrorBanner } from '../components/ErrorBanner';
import { StateBadge } from '../components/StateBadge';
import { api, newIdempotencyKey } from '../api';
import { useAuth } from '../auth';
import { useLoader, type Page } from '../hooks';

interface Approval {
  id: string;
  work_order_id: string;
  action: string;
  target_id: string;
  params_hash: string;
  requested_by: string;
  status: 'pending' | 'approved' | 'rejected' | 'expired';
  approver: string | null;
  decision_reason: string | null;
  expires_at: string;
  consumed: boolean;
  created_at: string;
}
interface Decision extends Approval {
  approval_token: string | null;
}
interface WorkOrder {
  id: string;
  title: string;
  status: string;
  ack_ref: string | null;
  last_error: string | null;
}
interface Reconcile {
  status: string;
  reconciled: boolean;
  detail: string;
}

export function Approvals() {
  const { role, subject } = useAuth();
  const approvals = useLoader(() => api<Page<Approval>>('/v1/approvals?limit=50'));
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState<string | null>(null);
  // The approval token is shown once by the server. It lives only in this component's memory.
  const [tokens, setTokens] = useState<Record<string, string>>({});
  const [outcome, setOutcome] = useState<Record<string, string>>({});

  const canDecide = role === 'supervisor' || role === 'admin';
  const canExecute = role === 'operator' || role === 'supervisor' || role === 'admin';

  async function decide(a: Approval, decision: 'approve' | 'reject') {
    setBusy(a.id);
    setError(null);
    try {
      const res = await api<Decision>(`/v1/approvals/${a.id}/decision`, {
        method: 'POST',
        body: { decision, reason: decision === 'approve' ? 'Reviewed in UI' : 'Rejected in UI' },
      });
      if (res.approval_token) setTokens((t) => ({ ...t, [a.work_order_id]: res.approval_token as string }));
      setOutcome((o) => ({ ...o, [a.work_order_id]: `Decision recorded: ${res.status}` }));
      approvals.reload();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  }

  async function execute(workOrderId: string) {
    setBusy(workOrderId);
    setError(null);
    try {
      const wo = await api<WorkOrder>(`/v1/work-orders/${workOrderId}/execute`, {
        method: 'POST',
        body: { approval_token: tokens[workOrderId] },
        headers: { 'Idempotency-Key': newIdempotencyKey() },
      });
      setOutcome((o) => ({ ...o, [workOrderId]: `Work order ${wo.status}${wo.ack_ref ? ` · ack ${wo.ack_ref}` : ''}` }));
      setTokens((t) => {
        const next = { ...t };
        delete next[workOrderId];
        return next;
      });
      approvals.reload();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  }

  async function reconcile(workOrderId: string) {
    setBusy(workOrderId);
    try {
      const r = await api<Reconcile>(`/v1/work-orders/${workOrderId}/reconcile`, { method: 'POST' });
      setOutcome((o) => ({ ...o, [workOrderId]: `${r.status}: ${r.detail}` }));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="stack">
      <div>
        <h1>Approvals</h1>
        <p className="lead">
          Every work order needs a second person. The requester cannot approve their own request. The approval token is shown once,
          is stored only as a hash, and is single-use.
        </p>
      </div>
      <ErrorBanner error={error} />
      <div className="card">
        <div className="card-title">
          <h2>Approval requests</h2>
          <span className="muted">signed in as {subject}</span>
        </div>
        {approvals.data && approvals.data.items.length > 0 ? (
          <table data-testid="approval-table">
            <thead>
              <tr><th>Action</th><th>Target</th><th>Requested by</th><th>Status</th><th>Decision</th></tr>
            </thead>
            <tbody>
              {approvals.data.items.map((a) => (
                <tr key={a.id}>
                  <td className="mono">{a.action}</td>
                  <td className="mono">{a.target_id}</td>
                  <td>{a.requested_by}</td>
                  <td><StateBadge state={a.status} testId={`approval-status-${a.id}`} /></td>
                  <td>
                    {a.status === 'pending' && canDecide && (
                      <div className="row">
                        <button className="primary" disabled={busy === a.id} onClick={() => decide(a, 'approve')}>Approve</button>
                        <button className="danger" disabled={busy === a.id} onClick={() => decide(a, 'reject')}>Reject</button>
                      </div>
                    )}
                    {a.status === 'pending' && !canDecide && <span className="muted">Waiting for a supervisor</span>}
                    {a.status === 'approved' && tokens[a.work_order_id] && canExecute && (
                      <button onClick={() => execute(a.work_order_id)} disabled={busy === a.work_order_id}>Execute via CMMS adapter</button>
                    )}
                    {a.status === 'approved' && !tokens[a.work_order_id] && (
                      <span className="muted">Token was shown to the approver only; execute from that session.</span>
                    )}
                    {a.status === 'approved' && (
                      <button className="ghost" onClick={() => reconcile(a.work_order_id)} disabled={busy === a.work_order_id}>Reconcile</button>
                    )}
                    {outcome[a.work_order_id] && <div className="muted" style={{ fontSize: 12 }}>{outcome[a.work_order_id]}</div>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div className="empty">No approval requests yet. Create a draft from an incident mitigation.</div>
        )}
      </div>
      <div className="card">
        <h3>Work-order state machine</h3>
        <div className="pill-list">
          {['draft', 'pending_approval', 'approved', 'executing', 'succeeded', 'failed', 'unknown_outcome', 'rejected'].map((s) => (
            <StateBadge key={s} state={s} />
          ))}
        </div>
        <p className="muted" style={{ fontSize: 13 }}>
          An UNKNOWN_OUTCOME (adapter timed out) is never retried automatically. Reconcile it against the adapter ledger instead.
        </p>
      </div>
    </div>
  );
}
