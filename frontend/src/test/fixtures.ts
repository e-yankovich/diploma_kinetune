// API data taken from the real library (docs/api/reference/exercises.md).
import type {
  AgentRun,
  AgentState,
  CoachAccount,
  BodyArea,
  CheckinSummary,
  ExerciseDetail,
  ExerciseSummary,
  Family,
  Page,
  PlanDetail,
  PlanSummary,
  RecommendationCard,
  SessionClassPlan,
  SessionDetail,
  SessionRecommendations,
  SessionSummary,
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

/** A draft plan as GET /plans/{id} returns it: warm-up 1, main part a left/right pair, cool-down 1. */
export function planDetail(overrides: Partial<PlanDetail> = {}): PlanDetail {
  const ankle = {
    id: 2,
    name: 'Ankle Circles – Seated',
    mode: 'dynamic' as const,
    difficulty: 1,
    is_symmetric: true,
    rep_duration_sec: 2,
    is_active: true,
  };
  const split = {
    id: 40,
    name: 'Half Split Hamstring Stretch – Static',
    mode: 'static' as const,
    difficulty: 2,
    is_symmetric: false,
    rep_duration_sec: 15,
    is_active: true,
  };
  const child = {
    ...split,
    id: 50,
    name: "Child's Pose – Static",
    difficulty: 1,
    is_symmetric: true,
  };
  return {
    id: 7,
    title: 'Hips and hamstrings (copy)',
    status: 'draft',
    display_status: 'draft',
    is_locked: false,
    target_duration_min: 4,
    duration_sec: 260,
    item_count: 4,
    used_count: 0,
    last_used_at: null,
    updated_at: '2026-12-15T10:00:00Z',
    notes: null,
    created_at: '2026-12-15T09:00:00Z',
    version: '100',
    items: [
      {
        id: 701,
        phase: 'warm_up',
        position: 1,
        side: 'both',
        reps_count: 10,
        duration_sec: 20,
        exercise: ankle,
      },
      {
        id: 702,
        phase: 'main',
        position: 1,
        side: 'left',
        reps_count: 4,
        duration_sec: 60,
        exercise: split,
      },
      {
        id: 703,
        phase: 'main',
        position: 2,
        side: 'right',
        reps_count: 4,
        duration_sec: 60,
        exercise: split,
      },
      {
        id: 704,
        phase: 'cool_down',
        position: 1,
        side: 'both',
        reps_count: 8,
        duration_sec: 120,
        exercise: child,
      },
    ],
    ...overrides,
  };
}

/** Sessions as the API returns them (times in UTC; the studio is UTC+2 in December). */
export function sessionSummary(overrides: Partial<SessionSummary> = {}): SessionSummary {
  return {
    id: 4,
    group_name: 'Tuesday evening',
    starts_at: '2026-12-22T17:00:00Z',
    ends_at: '2026-12-22T17:45:00Z',
    status: 'open',
    display_status: 'scheduled',
    checkin_count: 0,
    plan: {
      id: 1,
      title: 'Hips and hamstrings',
      status: 'reviewed',
      display_status: 'locked',
      duration_sec: 2700,
      item_count: 18,
    },
    ...overrides,
  };
}

export function sessionDetail(overrides: Partial<SessionDetail> = {}): SessionDetail {
  return {
    ...sessionSummary(),
    checkin_token: 'test_session_04_xxxxxxxxxxxxxxxxxxxxxxxxxxx',
    checkin_closed_at: null,
    participants_present: null,
    recommendation_set: 'rules',
    created_at: '2026-12-10T09:00:00Z',
    ...overrides,
  };
}

/** Group counts of session 4: 7 check-ins, 6 present (more check-ins than people). */
export function checkinSummary(overrides: Partial<CheckinSummary> = {}): CheckinSummary {
  return {
    session_id: 4,
    status: 'closed',
    checkin_count: 7,
    participants_present: 6,
    base_count: 7,
    checkins_exceed_present: true,
    low_energy_count: 2,
    poor_sleep_count: 1,
    discomfort: [
      { body_area_id: 1, code: 'head_neck', name: 'Head and neck', count: 0 },
      { body_area_id: 6, code: 'lower_back', name: 'Lower back', count: 1 },
      { body_area_id: 9, code: 'knee', name: 'Knee', count: 3 },
    ],
    ...overrides,
  };
}

export const coachAccount: CoachAccount = {
  id: 2,
  email: 'laura@kinetune.test',
  display_name: 'Laura',
};

/**
 * Recommendations of closed session 4 on planDetail(): a replacement of the
 * left/right pair 702/703 (one card) and a warning on the cool-down item 704.
 */
export function recommendationCards(): RecommendationCard[] {
  return [
    {
      id: 31,
      rule_id: 10,
      form: 'replacement',
      is_warning: false,
      place: {
        plan_item_id: 702,
        pair_plan_item_id: 703,
        phase: 'main',
        side: 'left',
        exercise: { id: 40, name: 'Half Split Hamstring Stretch – Static', is_symmetric: false },
        reps_count: 4,
        pair_reps_count: 4,
      },
      candidate: { id: 41, name: 'Supine Hamstring Stretch – Static', is_symmetric: false },
      candidate_reps_count: 5,
      pair_candidate_reps_count: 5,
      affected_count: 4,
      factors: [
        { factor: 'discomfort', body_area_id: 9, body_area_name: 'Knee', count: 4 },
        { factor: 'low_energy', body_area_id: null, body_area_name: null, count: 2 },
      ],
      explanation:
        '4 of 8 participants (50%) reported discomfort in the knee. Replacing "Half Split Hamstring Stretch – Static" with "Supine Hamstring Stretch – Static" for the whole group is suggested: a gentler version of the same stretch, a lower load on the knee.',
      explanation_source: 'template',
      decision: null,
      same_as_rules: null,
      rules_candidate: null,
    },
    {
      id: 32,
      rule_id: 11,
      form: 'alternative',
      is_warning: true,
      place: {
        plan_item_id: 704,
        pair_plan_item_id: null,
        phase: 'cool_down',
        side: 'both',
        exercise: { id: 50, name: "Child's Pose – Static", is_symmetric: true },
        reps_count: 8,
        pair_reps_count: null,
      },
      candidate: null,
      candidate_reps_count: null,
      pair_candidate_reps_count: null,
      affected_count: 2,
      factors: [{ factor: 'discomfort', body_area_id: 9, body_area_name: 'Knee', count: 2 }],
      explanation:
        'No suitable substitute for "Child\'s Pose – Static" was found in the library (discomfort in the knee). Consider fewer repetitions, a smaller amplitude or a slower pace.',
      explanation_source: 'template',
      decision: null,
      same_as_rules: null,
      rules_candidate: null,
    },
  ];
}

export function sessionRecommendations(
  overrides: Partial<SessionRecommendations> = {},
): SessionRecommendations {
  return {
    session_id: 4,
    set: 'rules',
    status: 'closed',
    base_count: 8,
    checkin_count: 7,
    most_of_main_part_affected: false,
    items: recommendationCards(),
    agent: null,
    ...overrides,
  };
}

/** The AI set of session 4: another exercise for card 31, the same advice for card 32. */
export function aiRecommendations(
  overrides: Partial<SessionRecommendations> = {},
): SessionRecommendations {
  const [replacement, advice] = recommendationCards();
  return sessionRecommendations({
    set: 'ai',
    items: [
      {
        ...replacement,
        id: 131,
        candidate: { id: 42, name: 'Seated Hamstring Stretch – Static', is_symmetric: false },
        explanation: 'The same muscles while sitting: nobody has to kneel.',
        explanation_source: 'llm',
        same_as_rules: false,
        rules_candidate: replacement.candidate,
      },
      {
        ...advice,
        id: 132,
        explanation: 'Offer a cushion under the knees and fewer repetitions.',
        explanation_source: 'llm',
        same_as_rules: true,
      },
    ],
    agent: {
      wish: 'I want everyone to stay on the mat',
      wish_answer: 'Every suggested exercise is done sitting or lying.',
      notes: ['The lunge also works the knees. Suggest a smaller range to those who need it.'],
    },
    ...overrides,
  });
}

export function agentState(overrides: Partial<AgentState> = {}): AgentState {
  return { is_available: true, has_set: false, run: null, ...overrides };
}

export function agentRun(overrides: Partial<AgentRun> = {}): AgentRun {
  return {
    id: 9,
    status: 'running',
    wish: null,
    started_at: '2026-12-22T16:50:00Z',
    finished_at: null,
    steps: [],
    ...overrides,
  };
}

/**
 * The class plan of session 4 after the decisions: an accepted alternative in the
 * warm-up, a replaced left/right pair in the main part, an accepted warning in
 * the cool-down.
 */
export function classPlan(overrides: Partial<SessionClassPlan> = {}): SessionClassPlan {
  const supine = { id: 41, name: 'Supine Hamstring Stretch – Static', is_symmetric: false };
  const split = { id: 40, name: 'Half Split Hamstring Stretch – Static', is_symmetric: false };
  return {
    session_id: 4,
    status: 'reviewed',
    duration_sec: 300,
    items: [
      {
        plan_item_id: 701,
        phase: 'warm_up',
        position: 1,
        side: 'both',
        exercise: { id: 2, name: 'Ankle Circles – Seated', is_symmetric: true },
        reps_count: 10,
        duration_sec: 20,
        replaced_exercise: null,
        alternatives: [
          {
            exercise: { id: 3, name: 'Ankle Circles – Standing', is_symmetric: false },
            reps_count: 10,
            duration_sec: 40,
          },
        ],
        keep_in_mind: false,
      },
      {
        plan_item_id: 702,
        phase: 'main',
        position: 1,
        side: 'left',
        exercise: supine,
        reps_count: 5,
        duration_sec: 75,
        replaced_exercise: split,
        alternatives: [],
        keep_in_mind: false,
      },
      {
        plan_item_id: 703,
        phase: 'main',
        position: 2,
        side: 'right',
        exercise: supine,
        reps_count: 5,
        duration_sec: 75,
        replaced_exercise: split,
        alternatives: [],
        keep_in_mind: false,
      },
      {
        plan_item_id: 704,
        phase: 'cool_down',
        position: 1,
        side: 'both',
        exercise: { id: 50, name: "Child's Pose – Static", is_symmetric: true },
        reps_count: 8,
        duration_sec: 130,
        replaced_exercise: null,
        alternatives: [],
        keep_in_mind: true,
      },
    ],
    ...overrides,
  };
}
