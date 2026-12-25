import { TOOLS } from '../../data/tools';

const ORDER = ['Backend', 'Agents', 'Data', 'Frontend', 'Platform', 'Quality'] as const;

export function ToolsFrameworks() {
  return (
    <div className="stack">
      <div>
        <h1>Tools and frameworks</h1>
        <p className="lead">What each dependency does in this project, grouped by layer. Versions are declared ranges; the lock files pin the exact builds.</p>
      </div>
      {ORDER.map((cat) => {
        const rows = TOOLS.filter((t) => t.category === cat);
        if (rows.length === 0) return null;
        return (
          <div className="card" key={cat}>
            <h2>{cat}</h2>
            <table>
              <thead><tr><th>Tool</th><th>Version</th><th>Role here</th></tr></thead>
              <tbody>
                {rows.map((t) => (
                  <tr key={t.name}>
                    <td><strong>{t.name}</strong></td>
                    <td className="mono">{t.version}</td>
                    <td className="muted">{t.role}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      })}
    </div>
  );
}
