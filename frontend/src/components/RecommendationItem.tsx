// One recommendation card on the preparation screen (Figma "9 · Prepare for
// class"): the type tag, the trigger ("Knee · 3 of 8"), the original and the
// candidate with their repetitions and sides, why it fits, and the decision. Each
// fact is said once. A decided card collapses to one row with Undo until "Finish
// preparation"; then the decision is final. No rule codes. A card of the AI set says
// that its text is AI-written and whether Rules suggest the same exercise.
import { Fragment } from 'react';
import sparkleIcon from '../assets/icons/sparkle.svg';
import type { Decision, RecommendationCard } from '../types/api';
import {
  cardKind,
  decisionButtons,
  decisionText,
  factorText,
  repsText,
  shortExplanation,
} from '../utils/recommendationText';
import { Button } from './Button';
import { RecTag } from './RecTag';

interface Props {
  card: RecommendationCard;
  /** the number the shares are counted from */
  base: number;
  /** the place in the phase: "31", or "31–32" for a left/right pair */
  position: string;
  /** decisions and Undo are possible (session closed) */
  editable: boolean;
  busy: boolean;
  onDecide: (decision: Decision) => void;
  onUndo: () => void;
}

export function RecommendationItem({
  card,
  base,
  position,
  editable,
  busy,
  onDecide,
  onUndo,
}: Props) {
  const kind = cardKind(card);
  const original = card.place;
  const originalReps = repsText(
    original.reps_count,
    original.pair_reps_count,
    original.side,
    original.exercise.is_symmetric,
  );
  const candidateReps =
    card.candidate === null || card.candidate_reps_count === null
      ? ''
      : repsText(
          card.candidate_reps_count,
          card.pair_candidate_reps_count,
          original.side,
          card.candidate.is_symmetric,
        );

  if (card.decision !== null || !editable) {
    // an accepted replacement is what the class does now
    const replaced = kind === 'replacement' && card.decision === 'accepted' && card.candidate;
    return (
      <li className="rec-done">
        <span className="rec-done__line">
          <span className="locked-item__number">{position}</span>
          <span className="rec-done__name">
            {replaced ? replaced.name : original.exercise.name}
            <span className="rec-card__reps">{replaced ? candidateReps : originalReps}</span>
            {kind === 'alternative' && card.decision === 'accepted' && card.candidate && (
              <span className="rec-done__extra">
                + {card.candidate.name}
                <span className="rec-card__reps">{candidateReps}</span>
              </span>
            )}
          </span>
        </span>
        <span className="rec-done__line rec-done__meta">
          {card.decision !== 'declined' && <RecTag kind={kind} short />}
          <span
            className={
              card.decision === 'declined'
                ? 'rec-done__decision rec-done__decision--declined'
                : 'rec-done__decision'
            }
          >
            {card.decision === 'accepted' && <span aria-hidden="true">✓ </span>}
            {card.decision === null ? 'No decision' : decisionText(card)}
          </span>
          {editable && (
            <button
              type="button"
              className="rec-done__undo"
              disabled={busy}
              aria-label={`Undo the decision on ${original.exercise.name}`}
              onClick={onUndo}
            >
              <span className="rec-done__undo-pill">
                <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
                  <path d="M6 3 2.5 6.5 6 10M3 6.5h6.5a3.5 3.5 0 0 1 0 7H7" />
                </svg>
                Undo
              </span>
            </button>
          )}
        </span>
      </li>
    );
  }

  const buttons = decisionButtons(card);
  return (
    <li className={`rec-card rec-card--${kind}`} aria-label={original.exercise.name}>
      <div className="rec-card__head">
        <span className="locked-item__number">{position}</span>
        <RecTag kind={kind} />
        {card.same_as_rules && <span className="rec-card__same">Same as Rules</span>}
      </div>
      <p className="rec-card__trigger">
        {card.factors.map((f, i) => (
          // the space stands outside: the line can break only between factors
          <Fragment key={`${f.factor}-${f.body_area_id}`}>
            {i > 0 && ' '}
            <span className="rec-card__factor">
              {factorText(f, base)}
              {i < card.factors.length - 1 && ','}
            </span>
          </Fragment>
        ))}
      </p>
      {card.candidate ? (
        // two blocks: what the plan has, and the proposed exercise in the colour of the tag
        <div className="rec-card__blocks">
          <div className="rec-card__box">
            <p className="rec-card__label">In your plan</p>
            <p className="rec-card__name rec-card__name--plain">
              {kind === 'replacement' ? <s>{original.exercise.name}</s> : original.exercise.name}
            </p>
            <p className="rec-card__reps">{originalReps}</p>
          </div>
          <div className={`rec-card__box rec-card__box--${kind}`}>
            <p className="rec-card__label">
              {kind === 'replacement' ? 'Replace with' : '+ Also show to the group'}
            </p>
            <p className="rec-card__name">{card.candidate.name}</p>
            <p className="rec-card__reps">{candidateReps}</p>
          </div>
        </div>
      ) : (
        <div className="rec-card__box">
          <p className="rec-card__name">{original.exercise.name}</p>
          <p className="rec-card__reps">{originalReps}</p>
        </div>
      )}
      {card.same_as_rules === false && (
        <p className="rec-card__different">
          <span className="ai-badge">
            <img src={sparkleIcon} alt="" width={12} height={12} />
            Different from Rules
          </span>
          {card.rules_candidate && <span>Rules suggest: {card.rules_candidate.name}</span>}
        </p>
      )}
      <div className="rec-card__why">
        {card.explanation_source === 'llm' && (
          <p className="rec-card__why-title">
            <span className="ai-badge">
              <img src={sparkleIcon} alt="" width={12} height={12} />
              AI-written
            </span>
          </p>
        )}
        <p>{shortExplanation(card)}</p>
      </div>
      <div className="rec-card__actions">
        <Button variant="secondary" disabled={busy} onClick={() => onDecide('declined')}>
          {buttons.decline}
        </Button>
        <Button variant="dark" disabled={busy} onClick={() => onDecide('accepted')}>
          {buttons.accept}
        </Button>
      </div>
    </li>
  );
}
