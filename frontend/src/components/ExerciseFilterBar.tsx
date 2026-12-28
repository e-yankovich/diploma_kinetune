// Search and filter pills of the exercise list. Filters apply at once (no Apply
// button); the search applies after a short pause (SearchBox).
import type { BodyArea, ExerciseFilters, Family } from '../types/api';
import { ExerciseFilterPills } from './ExerciseFilterPills';
import { SearchBox } from './SearchBox';

interface Props {
  value: ExerciseFilters;
  families: Family[];
  bodyAreas: BodyArea[];
  onChange: (filters: ExerciseFilters) => void;
}

export function ExerciseFilterBar({ value, families, bodyAreas, onChange }: Props) {
  const set = (patch: Partial<ExerciseFilters>) => onChange({ ...value, ...patch });

  return (
    <div className="filter-bar" role="search" aria-label="Filter exercises">
      <SearchBox
        id="filter-q"
        label="Search by name"
        value={value.q}
        onSearch={(q) => set({ q })}
      />
      <ExerciseFilterPills
        value={value}
        families={families}
        bodyAreas={bodyAreas}
        onChange={onChange}
      />
    </div>
  );
}
