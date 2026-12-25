import { useState } from 'react';
import { QUIZ } from '../../data/quiz';

export function CheckUnderstanding() {
  const [picked, setPicked] = useState<Record<string, number>>({});
  const answered = Object.keys(picked).length;
  const correct = QUIZ.filter((q) => picked[q.id] === q.answer).length;
  const done = answered === QUIZ.length;

  return (
    <div className="stack">
      <div>
        <h1>Check my understanding</h1>
        <p className="lead">{QUIZ.length} questions on the design. Answer each one; feedback appears immediately with the reasoning.</p>
      </div>
      {QUIZ.map((q, i) => {
        const choice = picked[q.id];
        const answeredQ = choice !== undefined;
        return (
          <section className="card quiz" key={q.id} data-testid={`question-${q.id}`}>
            <h3>{i + 1}. {q.prompt}</h3>
            <fieldset>
              <legend className="sr-only">Options for question {i + 1}</legend>
              {q.options.map((opt, idx) => {
                const isRight = idx === q.answer;
                const cls = answeredQ ? (isRight ? 'opt right' : choice === idx ? 'opt wrong' : 'opt') : 'opt';
                return (
                  <label key={opt} className={cls}>
                    <input
                      type="radio"
                      name={q.id}
                      value={idx}
                      checked={choice === idx}
                      onChange={() => setPicked((p) => ({ ...p, [q.id]: idx }))}
                    />
                    {opt}
                  </label>
                );
              })}
            </fieldset>
            {answeredQ && (
              <p className={choice === q.answer ? 'feedback good' : 'feedback bad'} role="status" data-testid={`feedback-${q.id}`}>
                {choice === q.answer ? 'Correct. ' : 'Not quite. '}
                {q.explanation}
              </p>
            )}
          </section>
        );
      })}
      <div className="card" data-testid="score">
        {done ? (
          <h2>Score: {correct} of {QUIZ.length}</h2>
        ) : (
          <p className="muted">Answered {answered} of {QUIZ.length}.</p>
        )}
        {done && correct === QUIZ.length && <p>Every answer matches the design. Next, read the threat model in docs/threat-model.md.</p>}
        {done && correct < QUIZ.length && <p>Review the Explain the Code page, then try the questions you missed.</p>}
      </div>
    </div>
  );
}
