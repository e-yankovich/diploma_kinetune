// One exercise of the plan in the builder (Figma "4 · Plan builder"): drag
// handle, number, name with mode / difficulty / seconds per rep, reps, side,
// time and remove. Desktop: one row; phone: a card. Reps are saved when the
// field loses the focus or on Enter (one request per change).
import { useSortable } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { useState } from 'react';
import type { PlanItem, Side } from '../types/api';
import { formatClock, validateReps } from '../utils/planBuilder';
import { Chip, DifficultyChip, ModeChip } from './Chip';

interface Props {
  item: PlanItem;
  number: number;
  highlighted: boolean;
  onReps: (reps: number) => void;
  onSide: (side: Side) => void;
  onRemove: () => void;
}

const SIDE_LABEL: Record<Side, string> = { both: 'Alternating', left: 'Left', right: 'Right' };

function RepsField({ item, onReps }: Pick<Props, 'item' | 'onReps'>) {
  const [text, setText] = useState(String(item.reps_count));
  const [shown, setShown] = useState(item.reps_count);
  // the saved value changed (answer of the API, another change): show it
  if (shown !== item.reps_count) {
    setShown(item.reps_count);
    setText(String(item.reps_count));
  }
  const error = validateReps(text, !item.exercise.is_symmetric && item.side === 'both');
  const id = `reps-${item.id}`;

  function commit() {
    if (error) return;
    const reps = Number(text);
    if (reps !== item.reps_count) onReps(reps);
  }

  return (
    <span className="reps-field">
      <label htmlFor={id} className="visually-hidden">
        Reps of {item.exercise.name}
      </label>
      <input
        id={id}
        type="text"
        inputMode="numeric"
        value={text}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Enter') commit();
          if (e.key === 'Escape') setText(String(item.reps_count));
        }}
      />
      <span className="reps-field__unit" aria-hidden="true">
        reps
      </span>
      {error && (
        <span id={`${id}-error`} className="field__error reps-field__error">
          {error}
        </span>
      )}
    </span>
  );
}

export function PlanItemRow({ item, number, highlighted, onReps, onSide, onRemove }: Props) {
  const {
    attributes,
    listeners,
    setNodeRef,
    setActivatorNodeRef,
    transform,
    transition,
    isDragging,
    isOver,
    activeIndex,
  } = useSortable({ id: item.id });
  const { exercise } = item;
  const classes = ['plan-item'];
  if (highlighted) classes.push('plan-item--highlighted');
  // an exercise of another phase would land before this row
  if (isOver && activeIndex === -1) classes.push('plan-item--drop-before');
  if (isDragging) classes.push('plan-item--dragging');

  return (
    <li
      ref={setNodeRef}
      id={`plan-item-${item.id}`}
      className={classes.join(' ')}
      style={{ transform: CSS.Transform.toString(transform), transition }}
    >
      <button
        type="button"
        ref={setActivatorNodeRef}
        className="plan-item__handle"
        aria-label={`Move ${exercise.name}`}
        {...attributes}
        {...listeners}
      >
        <span aria-hidden="true">⠿</span>
      </button>
      <span className="plan-item__number" aria-hidden="true">
        {number}
      </span>
      <div className="plan-item__exercise">
        <span className="plan-item__name">{exercise.name}</span>
        <span className="chip-list">
          <ModeChip value={exercise.mode} />
          <DifficultyChip value={exercise.difficulty} />
          <Chip tone="plain">{exercise.rep_duration_sec} s / rep</Chip>
          {!exercise.is_active && <Chip tone="hard">Not in the library any more</Chip>}
        </span>
      </div>
      <RepsField key={item.id} item={item} onReps={onReps} />
      <span className="plan-item__side">
        {exercise.is_symmetric ? (
          <span className="plan-item__symmetric muted">Symmetric</span>
        ) : (
          <span className="pill-select plan-item__side-select">
            <span className="pill-select__text" aria-hidden="true">
              {SIDE_LABEL[item.side]}
            </span>
            <select
              aria-label={`Side of ${exercise.name}`}
              value={item.side}
              onChange={(e) => onSide(e.target.value as Side)}
            >
              {(Object.keys(SIDE_LABEL) as Side[]).map((side) => (
                <option key={side} value={side}>
                  {SIDE_LABEL[side]}
                </option>
              ))}
            </select>
          </span>
        )}
      </span>
      <span className="plan-item__time">
        <span className="visually-hidden">Time </span>
        {formatClock(item.duration_sec)}
      </span>
      <button
        type="button"
        className="icon-button plan-item__remove"
        aria-label={`Remove ${exercise.name}`}
        onClick={onRemove}
      >
        <span aria-hidden="true">×</span>
      </button>
    </li>
  );
}
