// Exercise picker of the builder: the active exercises of the library with
// search, Mode / Difficulty / Family filters and "Show more"; "+" adds the
// exercise to the chosen phase with the default reps. Inactive exercises are
// not offered (the library list returns only active ones; decided 15 Dec 2026).
// Desktop: a side panel; phone: inside a full-screen dialog.
import { useCallback, useState } from 'react';
import { listExercises, PAGE_SIZE } from '../api/exercises';
import { useFamilies } from '../hooks/useLibrary';
import { usePagedList } from '../hooks/usePagedList';
import { DEFAULT_FILTERS } from '../state/appState';
import {
  EXERCISE_MODES,
  PHASES,
  type ExerciseFilters,
  type ExerciseMode,
  type Phase,
} from '../types/api';
import { DIFFICULTY_LABEL, MODE_LABEL } from '../utils/format';
import { PHASE_LABEL } from '../utils/planBuilder';
import { Button } from './Button';
import { DifficultyChip, ModeChip } from './Chip';
import { PillSelect } from './PillSelect';
import { SearchBox } from './SearchBox';
import { SkeletonRows } from './Skeleton';
import { StateMessage } from './StateMessage';

interface Props {
  phase: Phase;
  onPhase: (phase: Phase) => void;
  onAdd: (exerciseId: number, name: string) => void;
  /** id prefix: the picker exists twice (side panel and dialog) */
  idPrefix: string;
  /** exercises already in the plan: marked "In plan" (adding one again is allowed) */
  inPlan?: ReadonlySet<number>;
}

const MODE_OPTIONS = EXERCISE_MODES.map((m) => ({ value: m, label: MODE_LABEL[m] }));
const DIFFICULTY_OPTIONS = [1, 2, 3].map((d) => ({ value: String(d), label: DIFFICULTY_LABEL[d] }));

export function ExercisePicker({ phase, onPhase, onAdd, idPrefix, inPlan }: Props) {
  const [filters, setFilters] = useState<ExerciseFilters>(DEFAULT_FILTERS);
  const [added, setAdded] = useState('');
  const families = useFamilies();
  const load = useCallback(
    (offset: number) => listExercises(filters, { limit: PAGE_SIZE, offset }),
    [filters],
  );
  const list = usePagedList(load, JSON.stringify(filters));
  const set = (patch: Partial<ExerciseFilters>) => setFilters((f) => ({ ...f, ...patch }));

  return (
    <div className="picker">
      <SearchBox
        id={`${idPrefix}-q`}
        label="Search exercises"
        value={filters.q}
        onSearch={(q) => set({ q })}
      />
      <div className="filter-pills picker__filters">
        <PillSelect
          label="Mode"
          value={filters.mode}
          options={MODE_OPTIONS}
          onChange={(v) => set({ mode: v as ExerciseMode | '' })}
        />
        <PillSelect
          label="Difficulty"
          value={String(filters.difficulty)}
          options={DIFFICULTY_OPTIONS}
          onChange={(v) => set({ difficulty: v ? Number(v) : '' })}
        />
        <PillSelect
          label="Family"
          value={String(filters.familyId)}
          options={(families.data ?? []).map((f) => ({ value: String(f.id), label: f.name }))}
          onChange={(v) => set({ familyId: v ? Number(v) : '' })}
        />
      </div>
      {/* right above the list: where "+" puts the exercise */}
      <div className="picker__target">
        <span id={`${idPrefix}-phase`} className="picker__target-label">
          Add to
        </span>
        <div
          className="segmented segmented--compact picker__phases"
          role="group"
          aria-labelledby={`${idPrefix}-phase`}
        >
          {PHASES.map((p) => (
            <button
              key={p}
              type="button"
              aria-pressed={p === phase}
              className={
                p === phase ? 'segmented__item segmented__item--active' : 'segmented__item'
              }
              onClick={() => onPhase(p)}
            >
              {PHASE_LABEL[p]}
            </button>
          ))}
        </div>
      </div>
      <p className="visually-hidden" aria-live="polite">
        {added}
      </p>
      {list.loading && <SkeletonRows />}
      {!list.loading && list.error && (
        <StateMessage
          kind="error"
          title="The exercises could not be loaded"
          message={list.error.userMessage}
          onRetry={list.reload}
        />
      )}
      {!list.loading && !list.error && list.items.length === 0 && (
        <StateMessage title="No exercises match" message="Change the search or the filters." />
      )}
      {!list.loading && list.items.length > 0 && (
        <ul className="picker__list">
          {list.items.map((ex) => (
            <li key={ex.id} className="picker__item">
              <span className="picker__name">{ex.name}</span>
              <span className="chip-list">
                <ModeChip value={ex.mode} />
                <DifficultyChip value={ex.difficulty} />
                {inPlan?.has(ex.id) && <span className="chip chip--plain">In plan</span>}
              </span>
              <button
                type="button"
                className="icon-button picker__add"
                aria-label={`Add ${ex.name} to the ${PHASE_LABEL[phase].toLowerCase()}`}
                onClick={() => {
                  const again = inPlan?.has(ex.id) ? ' again: it was already in the plan' : '';
                  onAdd(ex.id, ex.name);
                  setAdded(`${ex.name} added to the ${PHASE_LABEL[phase].toLowerCase()}${again}`);
                }}
              >
                <span aria-hidden="true">+</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {list.hasMore && !list.loading && (
        <div className="show-more">
          <Button variant="secondary" disabled={list.loadingMore} onClick={list.loadMore}>
            {list.loadingMore ? 'Loading…' : 'Show more'}
          </Button>
        </div>
      )}
    </div>
  );
}
