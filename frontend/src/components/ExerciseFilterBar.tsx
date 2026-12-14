// Search and filter pills of the exercise list. Filters apply at once (no Apply
// button); the search applies 300 ms after the coach stops typing, and only a
// valid text (2–100 characters, or empty) is sent to the API.
import { useEffect, useRef, useState } from 'react';
import {
  EXERCISE_MODES,
  STARTING_POSES,
  type BodyArea,
  type ExerciseFilters,
  type ExerciseMode,
  type Family,
  type StartingPose,
} from '../types/api';
import { DIFFICULTY_LABEL, MODE_LABEL, poseLabel } from '../utils/format';
import { SEARCH_DELAY_MS, SEARCH_MAX, validateSearch } from '../utils/validation';

interface Props {
  value: ExerciseFilters;
  families: Family[];
  bodyAreas: BodyArea[];
  onChange: (filters: ExerciseFilters) => void;
}

interface Option {
  value: string;
  label: string;
}

/**
 * A filter pill: the visible text is the chosen option (or the filter name),
 * and a transparent native select lies over it, so the pill is as wide as its
 * text, while the keyboard, screen readers and the phone's own picker still
 * work with a real select. Dark when a value is chosen.
 */
function PillSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Option[];
  onChange: (value: string) => void;
}) {
  const shown = options.find((o) => o.value === value)?.label ?? label;
  return (
    <span className={value ? 'pill-select pill-select--active' : 'pill-select'}>
      <span className="pill-select__text" aria-hidden="true">
        {shown}
      </span>
      <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{label}</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </span>
  );
}

const MODE_OPTIONS = EXERCISE_MODES.map((m) => ({ value: m, label: MODE_LABEL[m] }));
const DIFFICULTY_OPTIONS = [1, 2, 3].map((d) => ({ value: String(d), label: DIFFICULTY_LABEL[d] }));
const POSE_OPTIONS = STARTING_POSES.map((p) => ({ value: p, label: poseLabel(p) }));

function toId(text: string): number | '' {
  return text ? Number(text) : '';
}

export function ExerciseFilterBar({ value, families, bodyAreas, onChange }: Props) {
  const [text, setText] = useState(value.q);
  // the text as it was when the coach paused: the error is shown for it, not on every key
  const [pausedText, setPausedText] = useState(value.q);
  const latest = useRef({ value, onChange });
  latest.current = { value, onChange };

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setPausedText(text);
      const { value: current, onChange: apply } = latest.current;
      const q = text.trim();
      if (validateSearch(text) === null && q !== current.q) apply({ ...current, q });
    }, SEARCH_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [text]);

  const searchError = validateSearch(pausedText);
  const set = (patch: Partial<ExerciseFilters>) => onChange({ ...value, ...patch });

  return (
    <div className="filter-bar" role="search" aria-label="Filter exercises">
      <div className="search-field">
        <label htmlFor="filter-q" className="visually-hidden">
          Search by name
        </label>
        <input
          id="filter-q"
          type="search"
          placeholder="Search by name"
          value={text}
          maxLength={SEARCH_MAX}
          autoComplete="off"
          aria-invalid={searchError ? true : undefined}
          aria-describedby={searchError ? 'filter-q-error' : undefined}
          onChange={(e) => setText(e.target.value)}
        />
        {searchError && (
          <span id="filter-q-error" className="field__error">
            {searchError}
          </span>
        )}
      </div>
      <div className="filter-pills">
        <PillSelect
          label="Mode"
          value={value.mode}
          options={MODE_OPTIONS}
          onChange={(v) => set({ mode: v as ExerciseMode | '' })}
        />
        <PillSelect
          label="Difficulty"
          value={String(value.difficulty)}
          options={DIFFICULTY_OPTIONS}
          onChange={(v) => set({ difficulty: toId(v) })}
        />
        <PillSelect
          label="Family"
          value={String(value.familyId)}
          options={families.map((f) => ({
            value: String(f.id),
            label: `${f.name} (${f.exercise_count})`,
          }))}
          onChange={(v) => set({ familyId: toId(v) })}
        />
        <PillSelect
          label="Body part"
          value={String(value.bodyAreaId)}
          // an area without joints (abdomen) would always find nothing
          options={bodyAreas
            .filter((a) => a.joint_count > 0)
            .map((a) => ({ value: String(a.id), label: a.name }))}
          onChange={(v) => set({ bodyAreaId: toId(v) })}
        />
        <PillSelect
          label="Starting pose"
          value={value.startingPose}
          options={POSE_OPTIONS}
          onChange={(v) => set({ startingPose: v as StartingPose | '' })}
        />
      </div>
    </div>
  );
}
