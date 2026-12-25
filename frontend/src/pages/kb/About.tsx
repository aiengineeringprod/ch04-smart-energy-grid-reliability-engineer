import { ABOUT } from '../../data/about';

export function About() {
  return (
    <div className="stack">
      <div>
        <p className="eyebrow">Chapter {ABOUT.chapter.number} · {ABOUT.chapter.domain}</p>
        <h1>{ABOUT.title}</h1>
        <p className="lead">{ABOUT.purpose}</p>
      </div>
      <div className="grid grid-2">
        <div className="card">
          <h2>Who uses it</h2>
          <ul className="list">
            {ABOUT.users.map((u) => <li key={u}>{u}</li>)}
          </ul>
        </div>
        <div className="card">
          <h2>In scope</h2>
          <ul className="list">
            {ABOUT.scope.map((s) => <li key={s}>{s}</li>)}
          </ul>
        </div>
      </div>
      <div className="card">
        <h2>Non-goals</h2>
        <ul className="list">
          {ABOUT.nonGoals.map((s) => <li key={s}>{s}</li>)}
        </ul>
      </div>
      <div className="card">
        <h2>Readiness matrix</h2>
        <p className="muted">Each area states what has and has not been verified. Nothing here is production-ready.</p>
        <table data-testid="readiness">
          <thead><tr><th>Area</th><th>Status</th></tr></thead>
          <tbody>
            {ABOUT.readiness.map((r) => (
              <tr key={r.area}><td>{r.area}</td><td>{r.status}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="card">
        <h2>Known limitations</h2>
        <ul className="list">
          {ABOUT.limitations.map((s) => <li key={s}>{s}</li>)}
        </ul>
      </div>
    </div>
  );
}
