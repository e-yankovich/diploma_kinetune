// One recommendation card on the preparation screen (Figma "9 · Prepare for
// class"): the type tag, the trigger ("Knee · 3 of 8"), the original and the
// candidate with their repetitions and sides, why it fits, and the decision. Each
// fact is said once. A decided card collapses to one row with Undo until "Finish
// preparation"; then the decision is final. No rule codes.
import { Fragment } from 'react';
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
          <RecTag kind={kind} short />
          <span className="rec-done__decision">
            {card.decision === 'accepted' && <span aria-hidden="true">✓ </span>}
            {card.decision === null ? 'No decision' : decisionText(card)}
          </span>
          {editable && (
            <button
              type="button"
              className="text-button rec-done__undo"
              disabled={busy}
              aria-label={`Undo the decision on ${original.exercise.name}`}
              onClick={onUndo}
            >
              Undo
            </button>
          )}
        </span>
      </li>
    );
  }

  const buttons = decisionButtons(card);
  const titleId = `rec-${card.id}-title`;
  return (
    <li className={`rec-card rec-card--${kind}`} aria-labelledby={titleId}>
      <div className="rec-card__head">
        <span className="locked-item__number">{position}</span>
        <RecTag kind={kind} />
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
      <div className="rec-card__box">
        {kind === 'replacement' && card.candidate ? (
          <>
            <p className="rec-card__from">
              <span className="visually-hidden">Instead of </span>
              <s>{original.exercise.name}</s>
              {originalReps !== candidateReps && (
                <span className="rec-card__reps">{originalReps}</span>
              )}
            </p>
            <span className="rec-card__arrow" aria-hidden="true">
              ↓
            </span>
            <p id={titleId} className="rec-card__name">
              {card.candidate.name}
              <span className="rec-card__reps">{candidateReps}</span>
            </p>
          </>
        ) : kind === 'alternative' && card.candidate ? (
          <>
            <p id={titleId} className="rec-card__name rec-card__name--plain">
              {original.exercise.name}
              <span className="rec-card__reps">{originalReps}</span>
            </p>
            <span className="rec-card__plus">+ next to it</span>
            <p className="rec-card__name">
              {card.candidate.name}
              <span className="rec-card__reps">{candidateReps}</span>
            </p>
          </>
        ) : (
          <p id={titleId} className="rec-card__name">
            {original.exercise.name}
            <span className="rec-card__reps">{originalReps}</span>
          </p>
        )}
      </div>
      {kind === 'alternative' && (
        <p className="rec-card__note">Show both versions to the whole group.</p>
      )}
      <div className="rec-card__why">
        {card.explanation_source === 'llm' && (
          <p className="rec-card__why-title">
            <span className="ai-badge">✦ AI-written</span>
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
