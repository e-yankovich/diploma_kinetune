// /library/exercises — the library list: search, instant filters, sorting and
// "Show more" (20 exercises at a time). The filters live in the global state,
// so they are kept when the coach opens an exercise and comes back.
import { useCallback, useState } from 'react';
import { Button } from '../components/Button';
import { ExerciseFilterBar } from '../components/ExerciseFilterBar';
import { ExerciseTable } from '../components/ExerciseTable';
import { LibraryHeader } from '../components/LibraryHeader';
import { PillSelect } from '../components/PillSelect';
import { SkeletonRows } from '../components/Skeleton';
import { StateMessage } from '../components/StateMessage';
import { useBodyAreas, useExercises, useFamilies } from '../hooks/useLibrary';
import { hasActiveFilters, useAppState } from '../state/appState';
import type { ExerciseSort } from '../types/api';
import { plural } from '../utils/format';

const SORT_OPTIONS: { value: ExerciseSort; label: string }[] = [
  { value: 'name', label: 'Name' },
  { value: 'difficulty', label: 'Difficulty' },
];

export function ExerciseListPage() {
  const { state, setFilters, resetFilters } = useAppState();
  const { filters } = state;
  const exercises = useExercises(filters);
  const families = useFamilies();
  const bodyAreas = useBodyAreas();
  // a new key clears the search box together with the filters
  const [resetCount, setResetCount] = useState(0);

  const changeSort = useCallback(
    (sort: ExerciseSort) => setFilters({ ...filters, sort }),
    [filters, setFilters],
  );

  function reset() {
    resetFilters();
    setResetCount((n) => n + 1);
  }

  const left = exercises.total === null ? 0 : exercises.total - exercises.items.length;
  const filtered = hasActiveFilters(filters);

  return (
    <>
      <LibraryHeader />
      <ExerciseFilterBar
        key={resetCount}
        value={filters}
        families={families.data ?? []}
        bodyAreas={bodyAreas.data ?? []}
        onChange={setFilters}
      />
      <div className="list-meta">
        <p className="muted" aria-live="polite">
          {!exercises.loading && exercises.total !== null && plural(exercises.total, 'exercise')}
        </p>
        {filtered && (
          <button type="button" className="link-button" onClick={reset}>
            Reset filters
          </button>
        )}
        {/* phones: the list has no table header, so the sort is chosen here */}
        <div className="list-meta__sort">
          <PillSelect
            kind="choice"
            compact
            label="Sort"
            value={filters.sort}
            options={SORT_OPTIONS}
            onChange={(v) => changeSort(v as ExerciseSort)}
          />
        </div>
      </div>
      {exercises.loading && <SkeletonRows />}
      {!exercises.loading && exercises.error && (
        <StateMessage
          kind="error"
          title="The exercises could not be loaded"
          message={exercises.error.userMessage}
          onRetry={exercises.reload}
        />
      )}
      {!exercises.loading && !exercises.error && exercises.items.length === 0 && (
        <StateMessage
          title="No exercises match the filters"
          message="Change or reset the filters."
        />
      )}
      {!exercises.loading && exercises.items.length > 0 && (
        <>
          <ExerciseTable exercises={exercises.items} sort={filters.sort} onSort={changeSort} />
          {exercises.hasMore && (
            <div className="show-more">
              <Button
                variant="secondary"
                disabled={exercises.loadingMore}
                onClick={exercises.loadMore}
              >
                {exercises.loadingMore ? 'Loading…' : `Show more · ${left} left`}
              </Button>
            </div>
          )}
        </>
      )}
    </>
  );
}
