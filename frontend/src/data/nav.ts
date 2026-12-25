export interface NavItem {
  to: string;
  label: string;
  icon: string;
}

/** Domain workflow screens first. */
export const DOMAIN_NAV: NavItem[] = [
  { to: '/', label: 'Dashboard', icon: '◎' },
  { to: '/assets', label: 'Assets & health', icon: '⚙' },
  { to: '/forecasts', label: 'Load forecast', icon: '∿' },
  { to: '/incidents', label: 'Incidents & workflow', icon: '⬡' },
  { to: '/approvals', label: 'Approvals & work orders', icon: '✔' },
  { to: '/audit', label: 'Audit trail', icon: '☰' },
  { to: '/ingestion', label: 'Ingestion & knowledge', icon: '⇪' },
  { to: '/operations', label: 'Operations & safety', icon: '⏻' },
];

/**
 * Knowledge Base menu, in the mandated order. "Check My Understanding" must stay last.
 */
export const KB_NAV: NavItem[] = [
  { to: '/kb/glossary', label: 'Term glossary', icon: 'Aa' },
  { to: '/kb/about', label: 'About this Project', icon: 'i' },
  { to: '/kb/tools', label: 'Tools & Frameworks', icon: '⚒' },
  { to: '/kb/code', label: 'Explain the Code', icon: '</>' },
  { to: '/kb/api', label: 'API Reference', icon: '{}' },
  { to: '/kb/quiz', label: 'Check My Understanding', icon: '?' },
];
