import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useAuth, type Role, type Tenant } from '../auth';
import { DOMAIN_NAV, KB_NAV } from '../data/nav';

const ROLES: Role[] = ['viewer', 'operator', 'supervisor', 'admin'];
const TENANTS: Tenant[] = ['north-utility', 'south-utility'];

export function Layout() {
  const { role, tenant, setRole, setTenant, ready, error } = useAuth();
  const location = useLocation();
  return (
    <div className="shell">
      <aside className="sidebar" aria-label="Main navigation">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">⚡</span>
          <div>
            <div className="brand-title">Grid Reliability</div>
            <div className="brand-sub">Engineer · Chapter 04</div>
          </div>
        </div>
        <nav>
          <div className="nav-group-title">Operations</div>
          <ul className="nav-list">
            {DOMAIN_NAV.map((item) => (
              <li key={item.to}>
                <NavLink to={item.to} end={item.to === '/'} className="nav-link">
                  <span className="nav-icon" aria-hidden="true">{item.icon}</span>
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>
          <div className="nav-group-title">Knowledge Base</div>
          <ul className="nav-list" data-testid="kb-menu">
            {KB_NAV.map((item) => (
              <li key={item.to}>
                <NavLink to={item.to} className="nav-link nav-kb">
                  <span className="nav-icon" aria-hidden="true">{item.icon}</span>
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="sidebar-foot muted">Demo data only · not production ready</div>
      </aside>
      <div className="main">
        <header className="topbar">
          <div className="crumb muted">{location.pathname === '/' ? 'Dashboard' : location.pathname.replace(/^\//, '').replace(/[/-]/g, ' › ')}</div>
          <div className="controls">
            <label>
              Role
              <select aria-label="Role" value={role} onChange={(e) => setRole(e.target.value as Role)}>
                {ROLES.map((r) => (
                  <option key={r} value={r}>{r}</option>
                ))}
              </select>
            </label>
            <label>
              Tenant
              <select aria-label="Tenant" value={tenant} onChange={(e) => setTenant(e.target.value as Tenant)}>
                {TENANTS.map((t) => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </select>
            </label>
            <span className={`session ${ready ? 'ok' : 'wait'}`} data-testid="session">
              {error ? `session error: ${error}` : ready ? 'signed in (demo token)' : 'signing in…'}
            </span>
          </div>
        </header>
        <main className="content" key={location.pathname}>
          <div className="page-enter">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
