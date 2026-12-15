// Search and filter pills of the exercise list. Filters apply at once (no Apply
// button); the search applies after a short pause (SearchBox).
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
import { PillSelect } from './PillSelect';
import { SearchBox } from './SearchBox';

interface Props {
  value: ExerciseFilters;
  families: Family[];
  bodyAreas: BodyArea[];
  onChange: (filters: ExerciseFilters) => void;
}

const MODE_OPTIONS = EXERCISE_MODES.map((m) => ({ value: m, label: MODE_LABEL[m] }));
const DIFFICULTY_OPTIONS = [1, 2, 3].map((d) => ({ value: String(d), label: DIFFICULTY_LABEL[d] }));
const POSE_OPTIONS = STARTING_POSES.map((p) => ({ value: p, label: poseLabel(p) }));

function toId(text: string): number | '' {
  return text ? Number(text) : '';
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
