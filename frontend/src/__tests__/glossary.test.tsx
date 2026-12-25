import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Glossary } from '../pages/kb/Glossary';
import { GLOSSARY } from '../data/glossary';
import { curlFor } from '../pages/kb/ApiReference';
import { CODE_SNIPPETS } from '../data/codeSnippets';

describe('Glossary', () => {
  it('has about forty unique terms', () => {
    expect(GLOSSARY.length).toBeGreaterThanOrEqual(35);
    expect(new Set(GLOSSARY.map((t) => t.term)).size).toBe(GLOSSARY.length);
  });

  it('filters by term text', () => {
    render(<Glossary />);
    fireEvent.change(screen.getByLabelText('Search glossary'), { target: { value: 'SCADA' } });
    expect(screen.getByTestId('glossary-list').textContent).toContain('SCADA');
    expect(screen.getByTestId('glossary-count').textContent).toMatch(/^\d+ of \d+ terms$/);
  });

  it('shows an empty state when nothing matches', () => {
    render(<Glossary />);
    fireEvent.change(screen.getByLabelText('Search glossary'), { target: { value: 'zzzz-no-such-term' } });
    expect(screen.getByText(/No term matches/)).toBeTruthy();
  });
});

describe('API reference helpers', () => {
  it('replaces path parameters with placeholders and never embeds a real token', () => {
    const cmd = curlFor('get', '/v1/assets/{asset_code}/health', false);
    expect(cmd).toContain('/v1/assets/<asset_code>/health');
    expect(cmd).toContain('Bearer $TOKEN');
    expect(cmd).not.toMatch(/eyJ/);
  });

  it('adds a JSON body header for operations with a request body', () => {
    expect(curlFor('post', '/v1/forecasts', true)).toContain('Content-Type: application/json');
  });
});

describe('Explain the Code snippets', () => {
  it('has at least five excerpts with file names and lines', () => {
    expect(CODE_SNIPPETS.length).toBeGreaterThanOrEqual(5);
    for (const s of CODE_SNIPPETS) {
      expect(s.file.startsWith('backend/')).toBe(true);
      expect(s.lines.length).toBeGreaterThan(0);
    }
  });
});
