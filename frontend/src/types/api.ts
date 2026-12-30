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
/** Poses of the library filter; no exercise starts in `front_split` now. */
export const STARTING_POSES: readonly StartingPose[] = [
  'seated',
  'standing',
  'balance',
  'quadruped',
  'downward_dog',
  'supine',
  'prone',
  'kneeling',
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

export type Phase = 'warm_up' | 'main' | 'cool_down';
export type Side = 'both' | 'left' | 'right';
export const PHASES: readonly Phase[] = ['warm_up', 'main', 'cool_down'];

/** The exercise of a plan item (also an exercise deactivated after it was added). */
export interface PlanExercise {
  id: number;
  name: string;
  mode: ExerciseMode;
  difficulty: number;
  is_symmetric: boolean;
  rep_duration_sec: number;
  is_active: boolean;
}

export interface PlanItem {
  id: number;
  phase: Phase;
  /** order within the phase, from 1 */
  position: number;
  side: Side;
  /** total of the item; even for an asymmetric exercise with side both (alternating sides) */
  reps_count: number;
  duration_sec: number;
  exercise: PlanExercise;
}

export interface PlanDetail extends PlanSummary {
  notes: string | null;
  created_at: string;
  /** changes with every change; sent back in If-Match */
  version: string;
  /** in class order: warm-up, main part, cool-down, then position */
  items: PlanItem[];
}

/** One warning of the plan check BR1–BR8 (the UI shows no rule codes). */
export interface PlanWarning {
  rule_id: number;
  message: string;
  /** items the warning is about; empty = the whole plan */
  item_ids: number[];
}

export interface PlanCheck {
  plan_id: number;
  version: string;
  warnings: PlanWarning[];
}

export interface PlanFinishResult {
  plan: PlanDetail;
  warnings: PlanWarning[];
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

// ---- sessions (docs/api/reference/sessions.md) ----

export type SessionStatus = 'open' | 'closed' | 'reviewed' | 'done';
/** Status shown to the coach, calculated by the backend from the status, the day and the end. */
export type SessionDisplayStatus =
  | 'scheduled'
  | 'checkin_open'
  | 'checkin_closed'
  | 'ready'
  | 'completed'
  | 'not_completed';
export type SessionScope = 'upcoming' | 'past';

export interface SessionPlan {
  id: number;
  title: string;
  status: PlanSummary['status'];
  display_status: PlanDisplayStatus;
  duration_sec: number;
  item_count: number;
}

export interface SessionSummary {
  id: number;
  group_name: string;
  starts_at: string;
  /** start + calculated plan duration */
  ends_at: string;
  status: SessionStatus;
  display_status: SessionDisplayStatus;
  checkin_count: number;
  plan: SessionPlan;
}

export interface SessionDetail extends SessionSummary {
  /** the participant link is /c/<checkin_token> */
  checkin_token: string;
  checkin_closed_at: string | null;
  participants_present: number | null;
  /** the set the class uses; 'rules' until the preparation is finished */
  recommendation_set: RecommendationSet;
  created_at: string;
}

export interface CheckinCount {
  count: number;
  status: SessionStatus;
}

// ---- public check-in (docs/api/reference/checkin.md) ----

export type Energy = 'low' | 'normal' | 'high';

export interface CheckinBodyArea {
  id: number;
  code: string;
  name_en: string;
  name_ru: string;
}

/** The participant's form: no group name, no session id, no counts. */
export interface CheckinForm {
  status: 'open' | 'closed';
  coach_name: string;
  starts_at: string;
  body_areas: CheckinBodyArea[];
}

/** One anonymous answer: no name, no contact, no free text. */
export interface CheckinAnswer {
  energy: Energy;
  poor_sleep: boolean;
  discomfort: number[];
  language: 'en' | 'ru';
}

/** Aggregated check-in answers of a session (US3.4): counts only. */
export interface DiscomfortCount {
  body_area_id: number;
  code: string;
  name: string;
  count: number;
}

export interface CheckinSummary {
  session_id: number;
  status: SessionStatus;
  checkin_count: number;
  participants_present: number | null;
  /** the number shares are counted from: present, or the check-ins when higher */
  base_count: number;
  checkins_exceed_present: boolean;
  low_energy_count: number;
  poor_sleep_count: number;
  discomfort: DiscomfortCount[];
}

// ---- group history (docs/api/reference/groups.md) ----

/** One group of the Groups tab. */
export interface GroupListItem {
  group_name: string;
  /** completed classes */
  class_count: number;
  last_class_at: string | null;
  next_session_at: string | null;
}

export interface GroupFactor {
  factor: 'discomfort' | 'low_energy' | 'poor_sleep';
  /** only for discomfort */
  body_area_id: number | null;
  name: string | null;
  /** recent classes in which at least one participant reported it */
  class_count: number;
}

export interface GroupSummary {
  group_name: string;
  /** completed classes */
  class_count: number;
  average_present: number | null;
  /** 0–1 */
  checkin_share: number | null;
  /** the classes the factors are counted in: the latest ones with check-ins, at most 10 */
  recent_class_count: number;
  factors: GroupFactor[];
}

export interface AcceptedChange {
  kind: 'replacement' | 'alternative' | 'advice';
  exercise_name: string;
  /** null for an advice */
  new_exercise_name: string | null;
}

/** One completed class of a group: counts only. */
export interface GroupSession {
  id: number;
  starts_at: string;
  plan: { id: number; title: string };
  participants_present: number;
  checkin_count: number;
  base_count: number;
  low_energy_count: number;
  poor_sleep_count: number;
  discomfort: DiscomfortCount[];
  accepted_changes: AcceptedChange[];
}

/** The logged-in coach (GET /auth/me, login answer). */
export interface CoachAccount {
  id: number;
  email: string;
  display_name: string;
}

// ---- recommendations (docs/api/reference/sessions.md) ----

export type RecommendationForm = 'alternative' | 'replacement';
export type CheckinFactor = 'discomfort' | 'low_energy' | 'poor_sleep';
export type Decision = 'accepted' | 'declined';
/** Two whole sets for one session, never mixed: chosen by the rules, or by AI among what they allow. */
export type RecommendationSet = 'rules' | 'ai';

export interface FactorCount {
  factor: CheckinFactor;
  /** only for discomfort */
  body_area_id: number | null;
  body_area_name: string | null;
  count: number;
}

export interface RecommendedExercise {
  id: number;
  name: string;
  /** false: with side "both" the sides alternate */
  is_symmetric: boolean;
}

/** One plan item, or a left/right pair of one exercise in one phase. */
export interface RecommendedPlace {
  plan_item_id: number;
  pair_plan_item_id: number | null;
  phase: Phase;
  side: Side;
  exercise: RecommendedExercise;
  reps_count: number;
  pair_reps_count: number | null;
}

export interface RecommendationCard {
  id: number;
  /** 9 alternative, 10 replacement, 11 warning; never shown in the UI */
  rule_id: number;
  form: RecommendationForm;
  /** no suitable candidate: general advice only */
  is_warning: boolean;
  place: RecommendedPlace;
  candidate: RecommendedExercise | null;
  candidate_reps_count: number | null;
  pair_candidate_reps_count: number | null;
  affected_count: number;
  /** strongest first */
  factors: FactorCount[];
  explanation: string;
  explanation_source: 'template' | 'llm';
  decision: Decision | null;
  /** AI set only: the Rules set has the same exercise here */
  same_as_rules: boolean | null;
  /** AI set only: what the Rules set suggests here, when it differs */
  rules_candidate: RecommendedExercise | null;
}

/** AI set only: the answer to the coach's wish and hints that change nothing in the plan. */
export interface AgentAnswer {
  wish: string | null;
  wish_answer: string | null;
  notes: string[];
}

export interface SessionRecommendations {
  session_id: number;
  set: RecommendationSet;
  status: SessionStatus;
  base_count: number;
  checkin_count: number;
  /** more than half of the main part has a card: a general notice */
  most_of_main_part_affected: boolean;
  /** in class order */
  items: RecommendationCard[];
  agent: AgentAnswer | null;
}

export type AgentRunStatus = 'running' | 'done' | 'timeout' | 'step_limit' | 'error' | 'outdated';

export interface AgentRun {
  id: number;
  status: AgentRunStatus;
  wish: string | null;
  started_at: string;
  finished_at: string | null;
  /** the finished tool calls, in order */
  steps: { tool: string; is_error: boolean }[];
}

/** GET /sessions/{id}/agent: polled while a run is running. */
export interface AgentState {
  /** false: no language model is configured, only the Rules set */
  is_available: boolean;
  has_set: boolean;
  /** the latest run */
  run: AgentRun | null;
}

export interface PreparationFinishResult {
  /** reviewed when finished, still closed when new warnings wait for "Finish anyway" */
  session: SessionDetail;
  /** warnings of the session plan that the plan itself did not have */
  warnings: PlanWarning[];
}

// ---- the class view (docs/api/reference/sessions.md) ----

export interface ClassExercise {
  id: number;
  name: string;
  is_symmetric: boolean;
}

/** An accepted alternative: shown next to the original, both for the whole group. */
export interface ClassVersion {
  exercise: ClassExercise;
  reps_count: number;
  duration_sec: number;
}

export interface ClassItem {
  plan_item_id: number;
  phase: Phase;
  position: number;
  side: Side;
  /** the exercise done: the candidate of an accepted replacement */
  exercise: ClassExercise;
  reps_count: number;
  duration_sec: number;
  /** the plan's exercise when an accepted replacement took its place (no mark in the UI) */
  replaced_exercise: ClassExercise | null;
  alternatives: ClassVersion[];
  /** an accepted warning: fewer reps, a smaller range, a slower pace */
  keep_in_mind: boolean;
}

export interface SessionClassPlan {
  session_id: number;
  status: SessionStatus;
  duration_sec: number;
  /** in class order */
  items: ClassItem[];
}
