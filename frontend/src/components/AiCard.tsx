// The AI card of the preparation screen (Figma "9 · Prepare for class", AI card A, B
// and D): ask for a second set of suggestions with an optional wish, watch the run,
// or try again after a run without an answer. The Rules set stays usable all the time.
import { useEffect, useRef, useState } from 'react';
import sparkleIcon from '../assets/icons/sparkle.svg';
import type { AgentRun } from '../types/api';
import { failedTitle, runSteps, WISH_MAX } from '../utils/agentText';
import { Button } from './Button';

interface Props {
  /** the latest run; null before the first one */
  run: AgentRun | null;
  /** an earlier AI set exists: a new one replaces it */
  hasSet: boolean;
  busy: boolean;
  error: string | null;
  onAsk: (wish: string) => void;
  /** closes the form opened with "Ask AI again" */
  onCancel?: () => void;
}

export function AiCard({ run, hasSet, busy, error, onAsk, onCancel }: Props) {
  const [wish, setWish] = useState(run?.wish ?? '');
  const field = useRef<HTMLTextAreaElement>(null);
  const again = onCancel !== undefined;
  // "Ask AI again" stands elsewhere on the page: bring the form to the coach
  useEffect(() => {
    if (again) field.current?.focus();
  }, [again]);

  const running = run?.status === 'running';
  const failed = run && !again ? failedTitle(run.status) : null;
  let title = failed ?? 'Want a second opinion?';
  if (running) title = 'AI is preparing its set';
  else if (again) title = 'Ask AI again';

  return (
    <section className="card ai-card" aria-labelledby="ai-card-title">
      <div className="ai-card__head" aria-live="polite">
        <span className="ai-card__icon">
          <img src={sparkleIcon} alt="" width={18} height={18} />
        </span>
        <h2 id="ai-card-title">{title}</h2>
      </div>
      {running ? (
        <>
          <ul className="ai-card__steps" aria-live="polite">
            {runSteps(run).map((step) => (
              <li key={step.text} className={step.isDone ? 'muted' : 'ai-card__step--current'}>
                <span aria-hidden="true">{step.isDone ? '✓' : '…'}</span>
                {step.text}
              </li>
            ))}
          </ul>
          <p className="field__hint">
            This can take a little while. You can already decide on the Rules set.
          </p>
        </>
      ) : (
        <form
          className="ai-card__form"
          onSubmit={(event) => {
            event.preventDefault();
            onAsk(wish);
          }}
        >
          <p className="muted">
            {failed
              ? `Nothing is lost: the Rules set is complete${hasSet ? ', and the earlier AI set is still here' : ''}.`
              : again
                ? 'The new set replaces the present AI set. The Rules set stays.'
                : 'These suggestions come from the rules. AI can look at the whole class and choose its own set from the exercises the rules allow.'}
          </p>
          <div className="field">
            <label htmlFor="ai-wish">Anything AI should consider? (optional)</label>
            <textarea
              id="ai-wish"
              ref={field}
              rows={3}
              maxLength={WISH_MAX}
              value={wish}
              placeholder="For example: Today we prepare for the front split"
              aria-describedby="ai-wish-hint"
              onChange={(event) => setWish(event.target.value)}
            />
            <p id="ai-wish-hint" className="field__hint">
              Don’t write names or health details of people: the text goes to an external service.
            </p>
          </div>
          {error && (
            <p className="field__error" role="alert">
              {error}
            </p>
          )}
          <div className="ai-card__actions">
            <Button type="submit" variant="secondary" disabled={busy}>
              {failed ? 'Try again' : 'Ask AI'}
            </Button>
            {onCancel && (
              <Button variant="secondary" disabled={busy} onClick={onCancel}>
                Cancel
              </Button>
            )}
          </div>
        </form>
      )}
    </section>
  );
}
