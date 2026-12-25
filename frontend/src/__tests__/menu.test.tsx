import { describe, expect, it } from 'vitest';
import { DOMAIN_NAV, KB_NAV } from '../data/nav';

describe('navigation order', () => {
  it('lists domain screens before the Knowledge Base', () => {
    expect(DOMAIN_NAV[0].label).toBe('Dashboard');
    expect(DOMAIN_NAV.map((n) => n.label)).toEqual(
      expect.arrayContaining([
        'Assets & health',
        'Load forecast',
        'Incidents & workflow',
        'Approvals & work orders',
        'Audit trail',
        'Ingestion & knowledge',
        'Operations & safety',
      ]),
    );
  });

  it('orders the Knowledge Base as glossary, about, tools, code, API, then check my understanding', () => {
    expect(KB_NAV.map((n) => n.label)).toEqual([
      'Term glossary',
      'About this Project',
      'Tools & Frameworks',
      'Explain the Code',
      'API Reference',
      'Check My Understanding',
    ]);
  });

  it('places Check My Understanding last', () => {
    expect(KB_NAV[KB_NAV.length - 1].label).toBe('Check My Understanding');
    expect(KB_NAV[KB_NAV.length - 1].to).toBe('/kb/quiz');
  });

  it('routes every Knowledge Base entry under /kb', () => {
    for (const item of KB_NAV) expect(item.to.startsWith('/kb/')).toBe(true);
  });
});
