// One recommendation card on the preparation screen (Figma "9 · Prepare for
// class"): the type tag, the trigger ("Knee · 3 of 8"), the original and the
// candidate, why it fits, and the decision. A decided card collapses to one row
// with Undo until "Finish preparation"; then the decision is final. No rule codes.
import type { Decision, RecommendationCard } from '../types/api';
import {
  KIND_TAG,
  cardKind,
  decisionButtons,
  decisionText,
  factorText,
  repsText,
  type CardKind,
} from '../utils/recommendationText';
import { Button } from './Button';

interface Props {
  card: RecommendationCard;
  /** the number the shares are counted from */
  base: number;
  /** the position of the item in its phase */
  position: number;
  /** decisions and Undo are possible (session closed) */
  editable: boolean;
  busy: boolean;
  onDecide: (decision: Decision) => void;
  onUndo: () => void;
}

function KindIcon({ kind }: { kind: CardKind }) {
  const common = {
    viewBox: '0 0 16 16',
    width: 14,
    height: 14,
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.5,
    strokeLinecap: 'round' as const,
    'aria-hidden': true,
  };
  if (kind === 'replacement') {
    return (
      <svg {...common}>
        <path d="M2.5 5.5h10l-2.5-2.5M13.5 10.5h-10l2.5 2.5" />
      </svg>
    );
  }
  if (kind === 'alternative') {
    return (
      <svg {...common}>
        <path d="M8 14V9M8 9 4 4M8 9l4-5M4 4v2.5M4 4h2.5M12 4v2.5M12 4H9.5" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <circle cx="8" cy="8" r="6" />
      <path d="M8 4.75v3.75M8 11v.25" />
    </svg>
  );
}

function Tag({ kind }: { kind: CardKind }) {
  return (
    <span className={`rec-tag rec-tag--${kind}`}>
      <KindIcon kind={kind} />
      {KIND_TAG[kind]}
    </span>
  );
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
  const originalReps = repsText(original.reps_count, original.pair_reps_count);
  const candidateReps =
    card.candidate_reps_count === null
      ? ''
      : repsText(card.candidate_reps_count, card.pair_candidate_reps_count);

  if (card.decision !== null || !editable) {
    // an accepted replacement is what the class does now
    const name =
      kind === 'replacement' && card.decision === 'accepted' && card.candidate
        ? card.candidate.name
        : original.exercise.name;
    return (
      <li className="rec-done">
        <span className="rec-done__line">
          <span className="locked-item__number">{position}</span>
          <span className="rec-done__name">{name}</span>
        </span>
        <span className="rec-done__line rec-done__meta">
          <Tag kind={kind} />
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
        <Tag kind={kind} />
      </div>
      <p className="rec-card__trigger">
        {card.factors.map((f, i) => (
          <span key={`${f.factor}-${f.body_area_id}`} className="rec-card__factor">
            {factorText(f, base)}
            {i < card.factors.length - 1 && ', '}
          </span>
        ))}
      </p>
      <div className="rec-card__box">
        {kind === 'replacement' && card.candidate ? (
          <>
            <p className="rec-card__from">
              <span className="visually-hidden">Instead of </span>
              <s>
                {original.exercise.name} · {originalReps}
              </s>
            </p>
            <span className="rec-card__arrow" aria-hidden="true">
              ↓
            </span>
            <p id={titleId} className="rec-card__name">
              {card.candidate.name} · {candidateReps}
            </p>
          </>
        ) : kind === 'alternative' && card.candidate ? (
          <>
            <p id={titleId} className="rec-card__name rec-card__name--plain">
              {original.exercise.name} · {originalReps}
            </p>
            <span className="rec-card__plus">+ next to it</span>
            <p className="rec-card__name">
              {card.candidate.name} · {candidateReps}
            </p>
          </>
        ) : (
          <p id={titleId} className="rec-card__name">
            {original.exercise.name} · {originalReps}
          </p>
        )}
      </div>
      {kind === 'alternative' && (
        <p className="rec-card__note">Show both versions to the whole group.</p>
      )}
      <div className="rec-card__why">
        <p className="rec-card__why-title">
          Why
          {card.explanation_source === 'llm' && <span className="ai-badge">✦ AI-written</span>}
        </p>
        <p>{card.explanation}</p>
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
