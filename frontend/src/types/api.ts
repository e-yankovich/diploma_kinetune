// Data interfaces of the Kinetune API (docs/api/reference/data-models.md).

export type ExerciseMode = 'dynamic' | 'static' | 'stato_dynamic';
export type StartingPose =
  | 'seated'
  | 'standing'
  | 'balance'
  | 'quadruped'
  | 'downward_dog'
  | 'supine'
  | 'prone'
  | 'kneeling'
  | 'front_split';
export type LoadLevel = 'low' | 'medium' | 'high';
export type VariationLevel = 'same_level' | 'easier' | 'harder';
export type ExerciseSort = 'name' | 'difficulty';

export const EXERCISE_MODES: readonly ExerciseMode[] = ['dynamic', 'static', 'stato_dynamic'];
export const STARTING_POSES: readonly StartingPose[] = [
  'seated',
  'standing',
  'balance',
  'quadruped',
  'downward_dog',
  'supine',
  'prone',
  'kneeling',
  'front_split',
];

export interface ExerciseRef {
  id: number;
  name: string;
  difficulty: number;
}

export interface ExerciseSummary extends ExerciseRef {
  mode: ExerciseMode;
  starting_pose: StartingPose;
  is_symmetric: boolean;
  rep_duration_sec: number;
  is_active: boolean;
  families: string[];
}

export interface JointLoad {
  joint: string;
  is_primary: boolean;
  load_level: LoadLevel;
}

export interface MuscleRef {
  muscle: string;
  is_primary: boolean;
}

export interface Variation extends ExerciseRef {
  level: VariationLevel;
}

export interface ExerciseDetail extends ExerciseSummary {
  description: string | null;
  joints: JointLoad[];
  muscles: MuscleRef[];
  compensations: ExerciseRef[];
  variations: Variation[];
  regressions: ExerciseRef[];
  progressions: ExerciseRef[];
}

export interface Family {
  id: number;
  name: string;
  /** active exercises of the family */
  exercise_count: number;
  /** names of the first active exercises, alphabetical (at most 3) */
  first_exercises: string[];
}

export interface BodyArea {
  id: number;
  code: string;
  name: string;
  joint_count: number;
}

/** One page of a paginated list (same format for every list endpoint). */
export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface ExerciseFilters {
  q: string;
  mode: ExerciseMode | '';
  difficulty: number | '';
  familyId: number | '';
  bodyAreaId: number | '';
  startingPose: StartingPose | '';
  sort: ExerciseSort;
}

// ---- plans (docs/api/reference/plans.md) ----

/** Status shown to the coach: draft (also a completed plan), ready, locked (calculated). */
export type PlanDisplayStatus = 'draft' | 'ready' | 'locked';
export type PlanSort = 'recently_used' | 'last_edited' | 'title' | 'duration';

export const PLAN_STATUSES: readonly PlanDisplayStatus[] = ['draft', 'ready', 'locked'];
export const PLAN_SORTS: readonly PlanSort[] = [
  'recently_used',
  'last_edited',
  'title',
  'duration',
];

export interface PlanSummary {
  id: number;
  title: string;
  status: 'draft' | 'completed' | 'reviewed';
  display_status: PlanDisplayStatus;
  is_locked: boolean;
  target_duration_min: number | null;
  /** calculated from the items, as in the plan check */
  duration_sec: number;
  /** a left/right pair counts as two */
  item_count: number;
  /** sessions of the plan with the check-in closed */
  used_count: number;
  /** start of the latest session in the past */
  last_used_at: string | null;
  updated_at: string;
}

/** Filters of the plans list; '' = all statuses. */
export interface PlanFilters {
  q: string;
  status: PlanDisplayStatus | '';
  sort: PlanSort;
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: { location: string; message: string }[];
    request_id?: string | null;
  };
}
