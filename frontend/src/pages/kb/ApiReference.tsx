import { useEffect, useMemo, useState } from 'react';

interface OpenApiOperation {
  summary?: string;
  description?: string;
  tags?: string[];
  parameters?: { name: string; in: string; required?: boolean }[];
  requestBody?: unknown;
  responses?: Record<string, { description?: string }>;
}
interface OpenApiDoc {
  info: { title: string; version: string };
  paths: Record<string, Record<string, OpenApiOperation>>;
}

const METHODS = ['get', 'post', 'put', 'delete', 'patch'] as const;

/** Builds a curl example. Placeholder values only; never a real token. */
export function curlFor(method: string, path: string, hasBody: boolean): string {
  const url = `http://localhost:3004/api${path.replace(/\{([^}]+)\}/g, (_m, name: string) => `<${name}>`)}`;
  const parts = [`curl -sS -X ${method.toUpperCase()} "${url}"`, '  -H "Authorization: Bearer $TOKEN"'];
  if (hasBody) parts.push('  -H "Content-Type: application/json"', `  -d '{}'`);
  return parts.join(' \\\n');
}

export function ApiReference() {
  const [doc, setDoc] = useState<OpenApiDoc | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    fetch('/api/openapi.json')
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json() as Promise<OpenApiDoc>;
      })
      .then((d) => alive && setDoc(d))
      .catch((e: unknown) => alive && setError(e instanceof Error ? e.message : 'failed'));
    return () => {
      alive = false;
    };
  }, []);

  const groups = useMemo(() => {
    const map = new Map<string, { method: string; path: string; op: OpenApiOperation }[]>();
    if (!doc) return map;
    for (const [path, ops] of Object.entries(doc.paths)) {
      for (const method of METHODS) {
        const op = ops[method];
        if (!op) continue;
        const tag = op.tags?.[0] ?? 'Other';
        map.set(tag, [...(map.get(tag) ?? []), { method, path, op }]);
      }
    }
    return map;
  }, [doc]);

  return (
    <div className="stack">
      <div>
        <h1>API reference</h1>
        <p className="lead">
          Every endpoint served by the API, read live from the OpenAPI document. The interactive Swagger UI is at{' '}
          <a href="/docs" target="_blank" rel="noreferrer">/docs</a> and the raw schema at{' '}
          <a href="/openapi.json" target="_blank" rel="noreferrer">/openapi.json</a>.
        </p>
        <p className="muted">Send a bearer token from <code>POST /v1/auth/dev-token</code> (demo issuer). Examples use placeholders.</p>
      </div>
      {error && <div className="banner banner-error">Could not load the OpenAPI document: {error}</div>}
      {!doc && !error && <div className="empty">Loading the API schema…</div>}
      {doc && (
        <p className="muted" data-testid="api-count">
          {doc.info.title} v{doc.info.version} · {Array.from(groups.values()).reduce((n, g) => n + g.length, 0)} operations
        </p>
      )}
      {Array.from(groups.entries()).map(([tag, ops]) => (
        <section className="card" key={tag} data-testid={`api-group-${tag}`}>
          <h2>{tag}</h2>
          {ops.map(({ method, path, op }) => (
            <details key={`${method}-${path}`} className="endpoint">
              <summary>
                <span className={`method method-${method}`}>{method.toUpperCase()}</span>
                <span className="mono">{path}</span>
                <span className="muted"> {op.summary}</span>
              </summary>
              {op.description && <p className="muted">{op.description}</p>}
              {op.parameters && op.parameters.length > 0 && (
                <ul className="list">
                  {op.parameters.map((p) => (
                    <li key={`${p.in}-${p.name}`}>
                      <span className="mono">{p.name}</span> <span className="muted">({p.in}{p.required ? ', required' : ''})</span>
                    </li>
                  ))}
                </ul>
              )}
              <p className="muted" style={{ fontSize: 12 }}>
                Responses: {Object.entries(op.responses ?? {}).map(([code, r]) => `${code} ${r.description ?? ''}`.trim()).join(' · ')}
              </p>
              <pre className="code"><code>{curlFor(method, path, Boolean(op.requestBody))}</code></pre>
            </details>
          ))}
        </section>
      ))}
    </div>
  );
}
