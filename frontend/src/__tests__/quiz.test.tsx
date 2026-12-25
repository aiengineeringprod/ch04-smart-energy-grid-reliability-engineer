import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { CheckUnderstanding } from '../pages/kb/CheckUnderstanding';
import { QUIZ } from '../data/quiz';

describe('Check My Understanding data', () => {
  it('has at least seven questions with unique ids', () => {
    expect(QUIZ.length).toBeGreaterThanOrEqual(7);
    expect(new Set(QUIZ.map((q) => q.id)).size).toBe(QUIZ.length);
  });

  it('gives every question four options, a valid answer index and an explanation', () => {
    for (const q of QUIZ) {
      expect(q.options).toHaveLength(4);
      expect([0, 1, 2, 3]).toContain(q.answer);
      expect(q.explanation.length).toBeGreaterThan(20);
    }
  });
});

describe('CheckUnderstanding page', () => {
  it('shows feedback and the explanation after answering', () => {
    render(<CheckUnderstanding />);
    const first = QUIZ[0];
    fireEvent.click(screen.getByLabelText(first.options[first.answer === 0 ? 1 : 0]));
    const feedback = screen.getByTestId(`feedback-${first.id}`);
    expect(feedback.textContent).toContain('Not quite');
    expect(feedback.textContent).toContain(first.explanation);
  });

  it('marks the correct option as right', () => {
    render(<CheckUnderstanding />);
    const first = QUIZ[0];
    fireEvent.click(screen.getByLabelText(first.options[first.answer]));
    expect(screen.getByTestId(`feedback-${first.id}`).textContent).toContain('Correct');
  });

  it('reports progress and a score once every question is answered', () => {
    render(<CheckUnderstanding />);
    for (const q of QUIZ) fireEvent.click(screen.getByLabelText(q.options[q.answer]));
    expect(screen.getByTestId('score').textContent).toContain(`Score: ${QUIZ.length} of ${QUIZ.length}`);
  });
});
