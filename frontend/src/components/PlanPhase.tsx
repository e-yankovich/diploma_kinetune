// One phase of the plan (warm-up, main part, cool-down): title with its time
// and count, "Add exercise", and the sortable list of items. The phase itself
// is a drop target, so an item can be dropped into an empty phase.
import { useDroppable } from '@dnd-kit/core';
import { SortableContext, verticalListSortingStrategy } from '@dnd-kit/sortable';
import type { Phase, PlanItem, Side } from '../types/api';
import { formatClock, PHASE_LABEL, phaseDropId } from '../utils/planBuilder';
import { plural } from '../utils/format';
import { PlanItemRow } from './PlanItemRow';

interface Props {
  phase: Phase;
  items: PlanItem[];
  highlighted: Set<number>;
  onAdd: () => void;
  onReps: (item: PlanItem, reps: number) => void;
  onSide: (item: PlanItem, side: Side) => void;
  onRemove: (item: PlanItem) => void;
}

export function PlanPhase({ phase, items, highlighted, onAdd, onReps, onSide, onRemove }: Props) {
  const { setNodeRef, isOver } = useDroppable({ id: phaseDropId(phase) });
  const seconds = items.reduce((sum, item) => sum + item.duration_sec, 0);
  const headingId = `phase-${phase}`;
  return (
    <section
      ref={setNodeRef}
      className={isOver ? 'card plan-phase plan-phase--over' : 'card plan-phase'}
      aria-labelledby={headingId}
    >
      <div className="plan-phase__head">
        <h2 id={headingId} className="plan-phase__title">
          {PHASE_LABEL[phase]}
        </h2>
        <span className="muted plan-phase__meta">
          {formatClock(seconds)} · {plural(items.length, 'exercise')}
        </span>
        <button type="button" className="button button--secondary plan-phase__add" onClick={onAdd}>
          <span aria-hidden="true">+</span>
          {/* one flex item, so the words keep a normal space; the spaces stay outside the
              inner spans: an accessible name does not keep a space at the start of one */}
          <span>
            Add <span className="plan-phase__add-word">exercise</span>{' '}
            <span className="visually-hidden">to the {PHASE_LABEL[phase].toLowerCase()}</span>
          </span>
        </button>
      </div>
      {items.length > 0 && (
        <div className="plan-phase__columns" aria-hidden="true">
          <span>Exercise</span>
          <span>Reps</span>
          <span>Side</span>
          <span>Time</span>
        </div>
      )}
      <SortableContext items={items.map((i) => i.id)} strategy={verticalListSortingStrategy}>
        <ol className="plan-phase__items">
          {items.map((item, index) => (
            <PlanItemRow
              key={item.id}
              item={item}
              number={index + 1}
              highlighted={highlighted.has(item.id)}
              onReps={(reps) => onReps(item, reps)}
              onSide={(side) => onSide(item, side)}
              onRemove={() => onRemove(item)}
            />
          ))}
        </ol>
      </SortableContext>
      {isOver && items.length > 0 && <div className="plan-phase__drop-end" aria-hidden="true" />}
      {items.length === 0 && (
        <p className="muted plan-phase__empty">No exercises yet. Add one or drag one here.</p>
      )}
    </section>
  );
}
