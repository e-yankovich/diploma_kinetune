// "Class plan" of the preparation screen (Figma "9 · Prepare for class"): the
// plan by phase with the recommendation cards at their places, "Full plan" or
// "Only changes". A card stands for its item, or for both items of a left/right
// pair (one card, one decision). The plan itself never changes: decisions change
// only this session.
import { useState } from 'react';
import { PHASES, type Decision, type PlanDetail, type RecommendationCard } from '../types/api';
import { formatMinutes } from '../utils/format';
import { itemsOf, PHASE_LABEL, phaseSeconds } from '../utils/planBuilder';
import { placeNumber, repsText } from '../utils/recommendationText';
import { RecommendationItem } from './RecommendationItem';

type View = 'full' | 'changes';

interface Props {
  plan: PlanDetail;
  cards: RecommendationCard[];
  base: number;
  editable: boolean;
  /** the card a request is running for */
  busyId: number | null;
  onDecide: (card: RecommendationCard, decision: Decision) => void;
  onUndo: (card: RecommendationCard) => void;
}

export function PreparationPlan({ plan, cards, base, editable, busyId, onDecide, onUndo }: Props) {
  const [view, setView] = useState<View>('full');
  const byItem = new Map(cards.map((c) => [c.place.plan_item_id, c]));
  const pairItems = new Set(
    cards.map((c) => c.place.pair_plan_item_id).filter((id) => id !== null),
  );
  const positionOf = new Map(plan.items.map((i) => [i.id, i.position]));
  const decided = cards.filter((c) => c.decision !== null).length;

  return (
    <section className="prep-plan" aria-labelledby="prep-plan-title">
      <div className="prep-plan__head">
        <h2 id="prep-plan-title">Class plan</h2>
        {cards.length > 0 && (
          <span className="muted">
            {decided} of {cards.length} decided
          </span>
        )}
      </div>
      {cards.length > 0 && (
        <div className="segmented prep-plan__toggle" role="group" aria-label="Show">
          {(['full', 'changes'] as const).map((v) => (
            <button
              key={v}
              type="button"
              aria-pressed={view === v}
              className={view === v ? 'segmented__item segmented__item--active' : 'segmented__item'}
              onClick={() => setView(v)}
            >
              {v === 'full' ? 'Full plan' : 'Only changes'}
            </button>
          ))}
        </div>
      )}
      {PHASES.map((phase) => {
        // the second item of a pair is shown by the card of the first one
        const items = itemsOf(plan, phase).filter((i) => !pairItems.has(i.id));
        const shown = view === 'full' ? items : items.filter((i) => byItem.has(i.id));
        if (shown.length === 0) return null;
        return (
          <section key={phase} className="prep-plan__phase" aria-labelledby={`prep-${phase}`}>
            <div className="locked-plan__phase-head">
              <h3 id={`prep-${phase}`}>{PHASE_LABEL[phase]}</h3>
              <span className="muted">{formatMinutes(phaseSeconds(plan, phase))}</span>
            </div>
            <ol className="locked-plan__items">
              {shown.map((item) => {
                const card = byItem.get(item.id);
                if (card) {
                  return (
                    <RecommendationItem
                      key={item.id}
                      card={card}
                      base={base}
                      position={placeNumber(
                        item.position,
                        positionOf.get(card.place.pair_plan_item_id ?? -1) ?? null,
                      )}
                      editable={editable}
                      busy={busyId === card.id}
                      onDecide={(decision) => onDecide(card, decision)}
                      onUndo={() => onUndo(card)}
                    />
                  );
                }
                return (
                  <li key={item.id} className="locked-item prep-item">
                    <span className="locked-item__number">{item.position}</span>
                    <span className="locked-item__name">{item.exercise.name}</span>
                    <span className="muted prep-item__reps">
                      {repsText(item.reps_count, null, item.side, item.exercise.is_symmetric)}
                    </span>
                  </li>
                );
              })}
            </ol>
          </section>
        );
      })}
    </section>
  );
}
