// Exercise picker of the builder: the active exercises of the library with
// search, the five filters of the library and "Show more"; "+" adds the
// exercise to the chosen phase with the default reps and sides. Inactive exercises are
// not offered (the library list returns only active ones; decided 15 Dec 2026).
// Desktop: a side panel; phone: inside a full-screen dialog.
import { memo, useCallback, useState } from 'react';
import { listExercises, PAGE_SIZE } from '../api/exercises';
import { useBodyAreas, useFamilies } from '../hooks/useLibrary';
import { usePagedList } from '../hooks/usePagedList';
import { DEFAULT_FILTERS } from '../state/appState';
import { PHASES, type ExerciseFilters, type ExerciseSummary, type Phase } from '../types/api';
import { plural } from '../utils/format';
import { PHASE_LABEL } from '../utils/planBuilder';
import { Button } from './Button';
import { DifficultyChip, ModeChip } from './Chip';
import { ExerciseFilterPills } from './ExerciseFilterPills';
import { SearchBox } from './SearchBox';
import { SkeletonRows } from './Skeleton';
import { StateMessage } from './StateMessage';

interface Props {
  phase: Phase;
  onPhase: (phase: Phase) => void;
  onAdd: (exercise: ExerciseSummary) => void;
  /** id prefix: the picker exists twice (side panel and dialog) */
  idPrefix: string;
  /** exercises already in the plan and their phases: marked "In plan" (adding one again is allowed) */
  inPlan?: ReadonlyMap<number, Phase[]>;
}

/** Drawn again only when its props change, not while the plan is dragged or saved. */
export const ExercisePicker = memo(function ExercisePicker({
  phase,
  onPhase,
  onAdd,
  idPrefix,
  inPlan,
}: Props) {
  const [filters, setFilters] = useState<ExerciseFilters>(DEFAULT_FILTERS);
  const [added, setAdded] = useState('');
  const families = useFamilies();
  const bodyAreas = useBodyAreas();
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
      <ExerciseFilterPills
        className="picker__filters"
        value={filters}
        families={families.data ?? []}
        bodyAreas={bodyAreas.data ?? []}
        onChange={setFilters}
      />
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
      {/* how much of the library is on the screen: the rest comes with "Show more" */}
      {!list.loading && list.items.length > 0 && list.total !== null && (
        <p className="picker__count" role="status">
          {list.items.length} of {plural(list.total, 'exercise')}
        </p>
      )}
      {!list.loading && list.items.length > 0 && (
        <ul className="picker__list">
          {list.items.map((ex) => (
            <li
              key={ex.id}
              className={inPlan?.has(ex.id) ? 'picker__item picker__item--in-plan' : 'picker__item'}
            >
              <span className="picker__name">{ex.name}</span>
              <span className="chip-list">
                <ModeChip value={ex.mode} />
                <DifficultyChip value={ex.difficulty} />
              </span>
              {inPlan?.has(ex.id) && (
                <span className="picker__in-plan">
                  <span aria-hidden="true">✓ </span>
                  In plan ·{' '}
                  {inPlan
                    .get(ex.id)
                    ?.map((p) => PHASE_LABEL[p])
                    .join(', ')}
                </span>
              )}
              <button
                type="button"
                className="icon-button picker__add"
                aria-label={`Add ${ex.name} to the ${PHASE_LABEL[phase].toLowerCase()}`}
                onClick={() => {
                  const again = inPlan?.has(ex.id) ? ' again: it was already in the plan' : '';
                  onAdd(ex);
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
});
