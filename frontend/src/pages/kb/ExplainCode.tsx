import { CODE_SNIPPETS } from '../../data/codeSnippets';

export function ExplainCode() {
  return (
    <div className="stack">
      <div>
        <h1>Explain the code</h1>
        <p className="lead">
          Five short excerpts that carry the safety design. Each one is copied verbatim from the repository and checked by a test,
          so the explanation stays tied to the code that runs.
        </p>
      </div>
      {CODE_SNIPPETS.map((s) => (
        <section className="card" key={s.id} data-testid={`snippet-${s.id}`}>
          <h2>{s.title}</h2>
          <p className="muted">{s.why}</p>
          <p className="mono" style={{ fontSize: 12 }}>{s.file}</p>
          <pre className="code"><code>{s.lines.join('\n')}</code></pre>
        </section>
      ))}
    </div>
  );
}
