// API data taken from the real library (docs/api/reference/exercises.md).
import type {
  BodyArea,
  ExerciseDetail,
  ExerciseSummary,
  Family,
  Page,
  PlanSummary,
} from '../types/api';

export const exercises: ExerciseSummary[] = [
  {
    id: 2,
    name: 'Ankle Circles – Seated',
    mode: 'dynamic',
    starting_pose: 'seated',
    difficulty: 1,
    is_symmetric: true,
    rep_duration_sec: 2,
    is_active: true,
    families: ['ankle mobility'],
  },
  {
    id: 1,
    name: 'Ankle Circles – Standing',
    mode: 'dynamic',
    starting_pose: 'balance',
    difficulty: 1,
    is_symmetric: false,
    rep_duration_sec: 2,
    is_active: true,
    families: ['ankle mobility'],
  },
];

/** A page of the list endpoint, as GET /exercises returns it. */
export function pageOf<T>(items: T[], total = items.length, limit = 20, offset = 0): Page<T> {
  return { items, total, limit, offset };
}

export const families: Family[] = [
  {
    id: 1,
    name: 'ankle mobility',
    exercise_count: 13,
    first_exercises: [
      'Ankle Circles – Seated',
      'Ankle Circles – Standing',
      'Ankle Flexion and Extension – Seated',
    ],
  },
  { id: 2, name: 'hip mobility', exercise_count: 1, first_exercises: ['Deep Lunge'] },
];

export const bodyAreas: BodyArea[] = [
  { id: 7, code: 'abdomen', name: 'Abdomen', joint_count: 0 },
  { id: 9, code: 'knee', name: 'Knee', joint_count: 1 },
];

export const detail: ExerciseDetail = {
  ...exercises[1],
  description: 'Rotation of foot in circular motions from the ankle joint standing on one leg.',
  joints: [
    { joint: 'ankle', is_primary: true, load_level: 'medium' },
    { joint: 'knee', is_primary: false, load_level: 'low' },
  ],
  muscles: [
    { muscle: 'calves', is_primary: true },
    { muscle: 'tibialis_anterior', is_primary: false },
  ],
  compensations: [],
  variations: [
    { id: 2, name: 'Ankle Circles – Seated', difficulty: 1, level: 'easier' },
    { id: 4, name: 'Ankle Flexion and Extension – Standing', difficulty: 1, level: 'same_level' },
  ],
  regressions: [{ id: 2, name: 'Ankle Circles – Seated', difficulty: 1 }],
  progressions: [],
};

/** Plans as GET /plans returns them (titles from the test data). */
export const plans: PlanSummary[] = [
  {
    id: 1,
    title: 'Hips and hamstrings',
    status: 'reviewed',
    display_status: 'locked',
    is_locked: true,
    target_duration_min: 40,
    duration_sec: 2388,
    item_count: 18,
    used_count: 2,
    last_used_at: '2026-12-15T17:00:00Z',
    updated_at: '2026-11-20T10:00:00Z',
  },
  {
    id: 4,
    title: 'Shoulders (work in progress)',
    status: 'draft',
    display_status: 'draft',
    is_locked: false,
    target_duration_min: null,
    duration_sec: 126,
    item_count: 2,
    used_count: 0,
    last_used_at: null,
    updated_at: '2026-12-13T09:00:00Z',
  },
  {
    id: 6,
    title: 'Ankles and calves',
    status: 'reviewed',
    display_status: 'ready',
    is_locked: false,
    target_duration_min: 8,
    duration_sec: 480,
    item_count: 1,
    used_count: 0,
    last_used_at: null,
    updated_at: '2026-12-01T09:00:00Z',
  },
];
