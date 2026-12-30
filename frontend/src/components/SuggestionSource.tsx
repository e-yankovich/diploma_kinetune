// "Suggestions from": Rules or AI (Figma "9 · Prepare for class", state C). The coach
// chooses a whole set, the sets are never mixed. With AI open: how it differs from
// Rules, and how AI took the coach's wish into account.
import sparkleIcon from '../assets/icons/sparkle.svg';
import type { RecommendationSet, SessionRecommendations } from '../types/api';
import { differenceText } from '../utils/agentText';

interface Props {
  shown: RecommendationSet;
  ai: SessionRecommendations;
  onChange: (set: RecommendationSet) => void;
  /** opens the form for another AI set; missing while AI works or is not available */
  onAskAgain?: () => void;
}

export function SuggestionSource({ shown, ai, onChange, onAskAgain }: Props) {
  const item = (set: RecommendationSet) =>
    `segmented__item${set === shown ? ' segmented__item--active' : ''}${set === 'ai' ? ' segmented__item--ai' : ''}`;
  return (
    <section className="card source-card" aria-labelledby="source-title">
      <h2 id="source-title" className="source-card__title">
        Suggestions from
      </h2>
      <div
        className="segmented prep-plan__toggle source-card__toggle"
        role="group"
        aria-labelledby="source-title"
      >
        <button
          type="button"
          aria-pressed={shown === 'rules'}
          className={item('rules')}
          onClick={() => onChange('rules')}
        >
          Rules
        </button>
        <button
          type="button"
          aria-pressed={shown === 'ai'}
          className={item('ai')}
          onClick={() => onChange('ai')}
        >
          <img src={sparkleIcon} alt="" width={14} height={14} />
          AI
        </button>
      </div>
      <p className="field__hint">
        {shown === 'ai' ? differenceText(ai) : 'The class uses the set that is selected here.'}
      </p>
      {shown === 'ai' && <WishAnswer ai={ai} />}
      {shown === 'ai' && onAskAgain && (
        <button type="button" className="text-link source-card__again" onClick={onAskAgain}>
          Ask AI again
        </button>
      )}
    </section>
  );
}

/** What the coach asked to consider and the answer of AI. */
export function WishAnswer({ ai }: { ai: SessionRecommendations }) {
  if (!ai.agent?.wish) return null;
  return (
    <div className="wish">
      <p className="muted">You asked: “{ai.agent.wish}”</p>
      {ai.agent.wish_answer && (
        <p>
          <span className="ai-badge">
            <img src={sparkleIcon} alt="" width={12} height={12} />
            AI-written
          </span>{' '}
          {ai.agent.wish_answer}
        </p>
      )}
    </div>
  );
}

/** Hints about the whole class; they change nothing in the plan. */
export function AiNotes({ notes }: { notes: string[] }) {
  if (notes.length === 0) return null;
  return (
    <section className="ai-notes" aria-labelledby="ai-notes-title">
      <h2 id="ai-notes-title">
        <img src={sparkleIcon} alt="" width={16} height={16} />
        Notes from AI
      </h2>
      {notes.length === 1 ? (
        <p>{notes[0]}</p>
      ) : (
        <ul>
          {notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
      <p className="ai-notes__hint">Only hints. They change nothing in the plan.</p>
    </section>
  );
}
