// Data types of the Kinetune API, by the names the screens use. The types come from
// api.generated.ts, which is generated from the API specification ("npm run api-types"),
// so a change of the API that the screens do not follow is a build error.
import type { components } from './api.generated';

type Schemas = components['schemas'];

// ---- lists and errors ----

/** One page of a paginated list (same format for every list endpoint). */
export type Page<T> = Omit<Schemas['Page_ExerciseSummary_'], 'items'> & { items: T[] };
export type ApiErrorBody = Schemas['ErrorResponse'];

// ---- exercise library ----

export type ExerciseMode = Schemas['ExerciseMode'];
export type StartingPose = Schemas['StartingPose'];
export type LoadLevel = Schemas['LoadLevel'];
export type VariationLevel = Schemas['VariationLevel'];
export type ExerciseSort = Schemas['ExerciseSort'];
export type ExerciseRef = Schemas['ExerciseRef'];
export type ExerciseSummary = Schemas['ExerciseSummary'];
export type ExerciseDetail = Schemas['ExerciseDetail'];
export type JointLoad = Schemas['JointLoad'];
export type MuscleRef = Schemas['MuscleRef'];
export type Variation = Schemas['Variation'];
export type Family = Schemas['FamilyOut'];
export type BodyArea = Schemas['BodyAreaOut'];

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

/** Filters of the library; '' = no filter. */
export interface ExerciseFilters {
  q: string;
  mode: ExerciseMode | '';
  difficulty: number | '';
  familyId: number | '';
  bodyAreaId: number | '';
  startingPose: StartingPose | '';
  sort: ExerciseSort;
}

// ---- plans ----

/** Status shown to the coach: draft (also a completed plan), ready, locked (calculated). */
export type PlanDisplayStatus = Schemas['PlanDisplayStatus'];
export type PlanSort = Schemas['PlanSort'];
export type Phase = Schemas['Phase'];
export type Side = Schemas['Side'];
export type PlanSummary = Schemas['PlanSummary'];
export type PlanDetail = Schemas['PlanDetail'];
export type PlanItem = Schemas['PlanItemOut'];
export type PlanExercise = Schemas['PlanExercise'];
/** One warning of the plan check BR1–BR8 (the UI shows no rule codes). */
export type PlanWarning = Schemas['PlanWarning'];
export type PlanCheck = Schemas['PlanCheck'];
export type PlanFinishResult = Schemas['PlanFinishResult'];

export type PlanCreate = Schemas['PlanCreate'];
export type PlanUpdate = Schemas['PlanUpdate'];
export type PlanItemCreate = Schemas['PlanItemCreate'];
export type PlanItemUpdate = Schemas['PlanItemUpdate'];

export const PLAN_STATUSES: readonly PlanDisplayStatus[] = ['draft', 'ready', 'locked'];
export const PLAN_SORTS: readonly PlanSort[] = [
  'recently_used',
  'last_edited',
  'title',
  'duration',
];
export const PHASES: readonly Phase[] = ['warm_up', 'main', 'cool_down'];

/** Filters of the plans list; '' = all statuses. */
export interface PlanFilters {
  q: string;
  status: PlanDisplayStatus | '';
  sort: PlanSort;
}

// ---- sessions ----

export type SessionStatus = Schemas['SessionStatus'];
/** Status shown to the coach, calculated by the backend from the status, the day and the end. */
export type SessionDisplayStatus = Schemas['SessionDisplayStatus'];
export type SessionScope = Schemas['SessionScope'];
export type SessionPlan = Schemas['SessionPlan'];
export type SessionSummary = Schemas['SessionSummary'];
export type SessionDetail = Schemas['SessionDetail'];
export type CheckinCount = Schemas['CheckinCount'];
export type DiscomfortCount = Schemas['DiscomfortCount'];
/** Aggregated check-in answers of a session (US3.4): counts only. */
export type CheckinSummary = Schemas['CheckinSummary'];

export type SessionCreate = Schemas['SessionCreate'];
export type SessionUpdate = Schemas['SessionUpdate'];

// ---- public check-in ----

export type Energy = Schemas['Energy'];
export type CheckinBodyArea = Schemas['CheckinBodyArea'];
/** The participant's form: no group name, no session id, no counts. */
export type CheckinForm = Schemas['CheckinForm'];
/** One anonymous answer: no name, no contact, no free text. */
export type CheckinAnswer = Schemas['CheckinCreate'];

// ---- group history ----

/** One group of the Groups tab. */
export type GroupListItem = Schemas['GroupListItem'];
export type GroupFactor = Schemas['GroupFactor'];
export type GroupSummary = Schemas['GroupSummary'];
export type AcceptedChange = Schemas['AcceptedChange'];
/** One completed class of a group: counts only. */
export type GroupSession = Schemas['GroupSession'];

// ---- the coach ----

/** The logged-in coach (GET /auth/me, login answer). */
export type CoachAccount = Schemas['CoachAccount'];

// ---- recommendations ----

export type RecommendationForm = Schemas['RecommendationForm'];
export type CheckinFactor = Schemas['CheckinFactor'];
export type Decision = Schemas['Decision'];
/** Two whole sets for one session, never mixed: chosen by the rules, or by AI among what they allow. */
export type RecommendationSet = Schemas['RecommendationSet'];
export type FactorCount = Schemas['FactorCount'];
export type RecommendedExercise = Schemas['RecommendedExercise'];
/** One plan item, or a left/right pair of one exercise in one phase. */
export type RecommendedPlace = Schemas['RecommendedPlace'];
/** AI set only: the answer to the coach's wish and hints that change nothing in the plan. */
export type AgentAnswer = Schemas['AgentAnswer'];

// The API always sends the fields that have a default value in the specification.
export type RecommendationCard = Required<Schemas['RecommendationCard']>;
export type SessionRecommendations = Required<Omit<Schemas['SessionRecommendations'], 'items'>> & {
  items: RecommendationCard[];
};

export type AgentRunStatus = Schemas['AgentRunStatus'];
export type AgentRun = Schemas['AgentRunInfo'];
/** GET /sessions/{id}/agent: polled while a run is running. */
export type AgentState = Schemas['AgentState'];
export type PreparationFinishResult = Schemas['PreparationFinishResult'];

// ---- the class view ----

export type ClassExercise = Schemas['ClassExercise'];
/** An accepted alternative: shown next to the original, both for the whole group. */
export type ClassVersion = Schemas['ClassVersion'];
export type ClassItem = Schemas['ClassItem'];
export type SessionClassPlan = Schemas['SessionClassPlan'];
