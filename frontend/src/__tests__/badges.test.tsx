import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { STATE_LABELS, StateBadge } from '../components/StateBadge';

describe('StateBadge', () => {
  it('renders a human label for workflow and work-order states', () => {
    render(<StateBadge state="awaiting_review" testId="b1" />);
    expect(screen.getByTestId('b1').textContent).toBe(STATE_LABELS.awaiting_review);
    expect(STATE_LABELS.awaiting_review).toBe('Awaiting review');
  });

  it('labels unknown_outcome so it is never mistaken for a failure', () => {
    expect(STATE_LABELS.unknown_outcome).toBe('Unknown outcome');
  });

  it('falls back to the raw state for an unmapped value', () => {
    render(<StateBadge state="something_new" testId="b2" />);
    expect(screen.getByTestId('b2').textContent).toBe('something_new');
  });
});
