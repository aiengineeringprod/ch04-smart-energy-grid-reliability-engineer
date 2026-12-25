import { useMemo, useState } from 'react';
import { GLOSSARY } from '../../data/glossary';

const CATEGORIES = ['All', 'Grid', 'Agentic', 'Safety', 'Data & ML', 'Platform'] as const;

export function Glossary() {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState<(typeof CATEGORIES)[number]>('All');

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return GLOSSARY.filter(
      (t) =>
        (category === 'All' || t.category === category) &&
        (q === '' || t.term.toLowerCase().includes(q) || t.definition.toLowerCase().includes(q)),
    ).sort((a, b) => a.term.localeCompare(b.term));
  }, [query, category]);

  return (
    <div className="stack">
      <div>
        <h1>Term glossary</h1>
        <p className="lead">Grid, agent, safety and platform terms used across the screens. Search by term or by definition.</p>
      </div>
      <div className="card">
        <div className="form-row">
          <input
            aria-label="Search glossary"
            placeholder="Search terms…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            style={{ minWidth: 280 }}
          />
          <div className="pill-list" role="group" aria-label="Category">
            {CATEGORIES.map((c) => (
              <button key={c} className={c === category ? 'primary' : 'ghost'} aria-pressed={c === category} onClick={() => setCategory(c)}>
                {c}
              </button>
            ))}
          </div>
        </div>
        <p className="muted" data-testid="glossary-count">{rows.length} of {GLOSSARY.length} terms</p>
      </div>
      {rows.length === 0 ? (
        <div className="empty">No term matches “{query}”.</div>
      ) : (
        <dl className="glossary" data-testid="glossary-list">
          {rows.map((t) => (
            <div key={t.term} className="card term">
              <dt>
                <strong>{t.term}</strong> <span className="chip">{t.category}</span>
              </dt>
              <dd className="muted">{t.definition}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}
