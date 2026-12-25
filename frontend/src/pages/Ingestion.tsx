import { useState, type FormEvent } from 'react';
import { ErrorBanner } from '../components/ErrorBanner';
import { StateBadge } from '../components/StateBadge';
import { api } from '../api';
import { useAuth } from '../auth';
import { useLoader, type Page } from '../hooks';

interface Job {
  id: string;
  source: string;
  status: string;
  documents: number;
  chunks_written: number;
  chunks_quarantined: number;
  embedder: string;
  error: string | null;
  started_at: string;
}
interface Hit {
  document_id: string;
  source: string;
  chunk_index: number;
  score: number;
  trusted: boolean;
  delimited_content: string;
}

export function Ingestion() {
  const { role } = useAuth();
  const jobs = useLoader(() => api<Page<Job>>('/v1/ingestion/jobs?limit=20'));
  const [error, setError] = useState<unknown>(null);
  const [running, setRunning] = useState(false);
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<Hit[] | null>(null);

  async function ingest() {
    setRunning(true);
    setError(null);
    try {
      await api<Job>('/v1/ingestion/jobs', { method: 'POST', body: { documents: [] } });
      jobs.reload();
    } catch (e) {
      setError(e);
    } finally {
      setRunning(false);
    }
  }

  async function search(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      setHits(await api<Hit[]>(`/v1/knowledge/search?q=${encodeURIComponent(query)}&k=3`));
    } catch (err) {
      setError(err);
    }
  }

  return (
    <div className="stack">
      <div>
        <h1>Ingestion and knowledge</h1>
        <p className="lead">
          Engineering guides are split with LangChain, checked for instructions aimed at models or control systems, and quarantined
          when they look like that. The rest are embedded and stored in pgvector. Re-running is idempotent.
        </p>
      </div>
      <ErrorBanner error={error} />
      <div className="card">
        <div className="card-title">
          <h2>Ingestion jobs</h2>
          <button className="primary" onClick={ingest} disabled={running || role === 'viewer'}>
            {running ? 'Ingesting…' : 'Ingest bundled guides'}
          </button>
        </div>
        {jobs.data && jobs.data.items.length > 0 ? (
          <table data-testid="job-table">
            <thead>
              <tr><th>Source</th><th>Status</th><th>Documents</th><th>Written</th><th>Quarantined</th><th>Embedder</th></tr>
            </thead>
            <tbody>
              {jobs.data.items.map((j) => (
                <tr key={j.id}>
                  <td>{j.source}</td>
                  <td><StateBadge state={j.status} /></td>
                  <td>{j.documents}</td>
                  <td>{j.chunks_written}</td>
                  <td>
                    {j.chunks_quarantined > 0 ? <StateBadge state="failed" testId="quarantined" /> : '0'}
                  </td>
                  <td className="mono">{j.embedder}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div className="empty">No jobs yet. The demo seed ingests the guides on startup.</div>
        )}
      </div>
      <div className="card">
        <h2>Search trusted guides</h2>
        <form onSubmit={search} className="form-row">
          <input
            aria-label="Search query"
            placeholder="e.g. transformer thermal limits"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            style={{ minWidth: 320 }}
          />
          <button type="submit" disabled={query.length < 3}>Search</button>
        </form>
        {hits && hits.length === 0 && <div className="empty">No matching chunks.</div>}
        {hits && hits.length > 0 && (
          <ul className="evidence" data-testid="hits">
            {hits.map((h) => (
              <li key={`${h.document_id}-${h.chunk_index}`}>
                <span className="chip">{h.source}</span>
                <span className="muted">score {h.score.toFixed(3)} · chunk {h.chunk_index}</span>
                <div className="untrusted">{h.delimited_content}</div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
