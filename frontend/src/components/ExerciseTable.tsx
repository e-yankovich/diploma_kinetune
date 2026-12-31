// Exercise list as a table with sortable columns. On small screens each row is
// laid out as a card (name, chips, families): one markup, no horizontal scroll.
// The whole row opens the exercise card (the name link covers the row).
import { memo } from 'react';
import { Link } from 'react-router-dom';
import type { ExerciseSort, ExerciseSummary } from '../types/api';
import { poseLabel } from '../utils/format';
import { DifficultyChip, ModeChip } from './Chip';

interface Props {
  exercises: ExerciseSummary[];
  sort: ExerciseSort;
  onSort: (sort: ExerciseSort) => void;
}

function SortButton({
  column,
  label,
  sort,
  onSort,
}: { column: ExerciseSort; label: string } & Omit<Props, 'exercises'>) {
  const active = sort === column;
  return (
    <button
      type="button"
      className={active ? 'sort sort--active' : 'sort'}
      aria-pressed={active}
      onClick={() => onSort(column)}
    >
      {label}
      {active && <span aria-hidden="true"> ↑</span>}
    </button>
  );
}

/** Up to 100 rows: drawn again only when the list or the sort changes, not for a toast. */
export const ExerciseTable = memo(function ExerciseTable({ exercises, sort, onSort }: Props) {
  return (
    <div className="table-wrap">
      <table className="table exercise-table">
        <caption className="visually-hidden">Exercises, sorted by {sort}</caption>
        <thead>
          <tr>
            <th scope="col" aria-sort={sort === 'name' ? 'ascending' : 'none'}>
              <SortButton column="name" label="Name" sort={sort} onSort={onSort} />
            </th>
            <th scope="col">Mode</th>
            <th scope="col">Starting pose</th>
            <th scope="col" aria-sort={sort === 'difficulty' ? 'ascending' : 'none'}>
              <SortButton column="difficulty" label="Difficulty" sort={sort} onSort={onSort} />
            </th>
            <th scope="col">Families</th>
            <th scope="col">
              <span className="visually-hidden">Open</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {exercises.map((ex) => (
            <tr key={ex.id}>
              <td data-label="Name" className="exercise-table__name">
                <Link to={`/library/exercises/${ex.id}`} className="table__link">
                  {ex.name}
                </Link>
              </td>
              <td data-label="Mode" className="exercise-table__mode">
                <ModeChip value={ex.mode} />
              </td>
              <td data-label="Starting pose" className="exercise-table__pose">
                {poseLabel(ex.starting_pose)}
              </td>
              <td data-label="Difficulty" className="exercise-table__difficulty">
                <DifficultyChip value={ex.difficulty} />
              </td>
              <td data-label="Families" className="exercise-table__families">
                {ex.families.join(', ') || '—'}
              </td>
              <td className="exercise-table__chevron" aria-hidden="true">
                ›
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
});
