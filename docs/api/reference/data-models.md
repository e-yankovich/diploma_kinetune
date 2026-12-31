# Reference: data models

The JSON schemas are defined in the specification ([openapi.json](../schemas/openapi.json), `components.schemas`). This page explains them.

## ExerciseSummary

| Field | Type | Description |
|---|---|---|
| `id` | integer | Exercise id |
| `name` | string | Unique name (up to 120 characters) |
| `mode` | [ExerciseMode](#exercisemode) | Execution mode |
| `starting_pose` | [StartingPose](#startingpose) | Starting position |
| `difficulty` | integer 1–3 | 1 easy, 2 medium, 3 hard |
| `is_symmetric` | boolean | `false` = performed on one side and then the other |
| `rep_duration_sec` | integer | Seconds for one repetition (static: one hold) |
| `is_active` | boolean | Deactivated exercises stay in old plans but are not offered |
| `families` | string[] | Family names, sorted |

## ExerciseDetail

All fields of ExerciseSummary, plus:

| Field | Type | Description |
|---|---|---|
| `description` | string \| null | Execution notes |
| `joints` | [JointLoad](#jointload)[] | Joints involved, main first |
| `muscles` | [MuscleRef](#muscleref)[] | Muscles, main (stretched) first |
| `compensations` | [ExerciseRef](#exerciseref)[] | Acceptable compensating exercises (BR6) |
| `variations` | [Variation](#variation)[] | Exercises sharing a family |
| `regressions` | [ExerciseRef](#exerciseref)[] | One step easier |
| `progressions` | [ExerciseRef](#exerciseref)[] | One step harder |

## ExerciseRef

`{ "id": integer, "name": string, "difficulty": integer }`

## Variation

ExerciseRef plus `level`: [VariationLevel](#variationlevel).

## JointLoad

| Field | Type | Description |
|---|---|---|
| `joint` | string | Joint name, e.g. `knee` |
| `is_primary` | boolean | Main joint of the exercise |
| `load_level` | [LoadLevel](#loadlevel) | Load on this joint |

## MuscleRef

`{ "muscle": string, "is_primary": boolean }` — main muscle = the muscle that is stretched.

## Page

One page of a list endpoint (same format for every paginated list; [strategy](../strategy.md#pagination)).

| Field | Type | Description |
|---|---|---|
| `items` | array | The items of this page (at most `limit`) |
| `total` | integer | Number of items that match the filters, on all pages |
| `limit` | integer | Page size used, 1–100 |
| `offset` | integer | Number of items skipped before this page |

## FamilyOut

| Field | Type | Description |
|---|---|---|
| `id` | integer | Use as `family_id` in `GET /exercises` |
| `name` | string | Family name |
| `exercise_count` | integer | Number of active exercises in the family |
| `first_exercises` | string[] | Names of the first active exercises, alphabetical, at most 3 |

## BodyAreaOut

| Field | Type | Description |
|---|---|---|
| `id` | integer | Use as `body_area_id` in `GET /exercises` |
| `code` | string | Stable code, e.g. `knee` |
| `name` | string | English name, e.g. `Knee` |
| `joint_count` | integer | Number of joints of the area (0 for `abdomen`) |

## Account models

- **LoginRequest** (`POST /auth/login`): `email`, `password`.
- **CoachAccount** (answer of the login and of `GET`, `PATCH /auth/me`): `id`, `email`, `display_name`.
- **AccountUpdate** (`PATCH /auth/me`): `display_name` (1–80 characters).
- **PasswordChange** (`PUT /auth/me/password`): `current_password`, `new_password` (10–256 characters).

Rules and examples: [authentication](auth.md).

## PlanSummary

One plan in `GET /plans` ([plans](plans.md)).

| Field | Type | Description |
|---|---|---|
| `id` | integer | Plan id |
| `title` | string | Up to 120 characters |
| `status` | [PlanStatus](#planstatus) | Status stored in the database |
| `display_status` | [PlanDisplayStatus](#plandisplaystatus) | Status shown to the coach |
| `is_locked` | boolean | The check-in of a session that uses the plan is closed; the plan never changes again |
| `target_duration_min` | integer \| null | Planned class length; `null` only in a draft |
| `duration_sec` | integer | Calculated from the items (BR8 formula) |
| `item_count` | integer | Number of items; a left/right pair counts as two |
| `used_count` | integer | Sessions of the plan with the check-in closed |
| `last_used_at` | date-time \| null | Start of the latest session in the past |
| `updated_at` | date-time | Last change of the plan or its items |

## PlanDetail

All fields of PlanSummary, plus `notes` (string \| null), `created_at` (date-time), `version` (string; changes with every change of the plan or its items, also sent as the `ETag` header; send it back in `If-Match`) and `items` ([PlanItemOut](#planitemout)[], in class order).

## PlanItemOut

| Field | Type | Description |
|---|---|---|
| `id` | integer | Item id |
| `phase` | [Phase](#phase) | Part of the class |
| `position` | integer ≥ 1 | Order within the phase |
| `side` | [Side](#side) | `both`, or one side of an asymmetric exercise |
| `reps_count` | integer > 0 | Total of the item. `side: both` of an asymmetric exercise means alternating sides, so the number is even; `left` or `right` counts its own side |
| `duration_sec` | integer | Calculated: `reps_count` × repetition duration |
| `exercise` | [PlanExercise](#planexercise) | The exercise |

## PlanExercise

`{ "id", "name", "mode", "difficulty", "is_symmetric", "rep_duration_sec", "is_active" }` — the fields of [ExerciseSummary](#exercisesummary) that the plan builder needs.

## Plan builder requests

Unknown fields are refused with `422` in all of them. Details and examples: [plans](plans.md).

| Model | Used by | Fields |
|---|---|---|
| PlanCreate | `POST /plans` | `title` (1–120, required), `notes` (≤ 2000), `target_duration_min` (1–240) |
| PlanUpdate | `PATCH /plans/{id}` | the same fields, all optional, at least one; `null` clears notes or target |
| PlanItemCreate | `POST /plans/{id}/items` | `exercise_id`, `phase`, `reps_count` (1–200) required; `position` (≥ 1), `side` (default `both`) |
| PlanItemUpdate | `PATCH /plans/{id}/items/{item_id}` | `phase`, `position`, `side`, `reps_count`, all optional, at least one, no `null` |
| PlanCopyCreate | `POST /plans/{id}/copies` (optional body) | `title` (1–120) |
| PlanFinish | `POST /plans/{id}/finish` (optional body) | `confirm_warnings` (boolean, default false) |

## PlanWarning, PlanCheck, PlanFinishResult

- **PlanWarning**: `rule_id` (1–8), `message` (text for the coach, no rule code), `item_ids` (items the warning is about; empty = the whole plan).
- **PlanCheck** (`GET /plans/{id}/check`): `plan_id`, `version` (of the checked plan), `warnings` (empty = no issues found).
- **PlanFinishResult** (`POST /plans/{id}/finish`): `plan` ([PlanDetail](#plandetail)) and `warnings` (the check that was run).

## SessionSummary

| Field | Type | Description |
|---|---|---|
| `id` | integer | Session id |
| `group_name` | string | Free text, 1–80 characters |
| `starts_at`, `ends_at` | date-time | Start; planned end = start + calculated plan duration |
| `status` | [SessionStatus](#sessionstatus) | Stored status |
| `display_status` | [SessionDisplayStatus](#sessiondisplaystatus) | What the coach sees |
| `checkin_count` | integer ≥ 0 | Number of check-ins received (only the count) |
| `plan` | SessionPlan | `id`, `title`, `status`, `display_status`, `duration_sec`, `item_count` of the session's plan |

## SessionDetail

All fields of SessionSummary, plus `checkin_token` (43 characters; the participant link is `/c/{checkin_token}`), `checkin_closed_at` (date-time \| null), `participants_present` (integer \| null), `recommendation_set` (`rules`, `ai`: the set the class uses, `rules` until the preparation is finished) and `created_at`.

## Session requests

| Model | Used by | Fields |
|---|---|---|
| SessionCreate | `POST /sessions` | `plan_id`, `group_name` (1–80), `starts_at` (date-time with offset), all required |
| SessionUpdate | `PATCH /sessions/{id}` | `plan_id`, `group_name`, `starts_at`, `participants_present` (1–200), all optional, no `null`; `confirm_recalculation` (boolean, default false) |
| SessionClose | `POST /sessions/{id}/close` | `participants_present` (1–200), required |

## CheckinCount, CheckinSummary

- **CheckinCount**: `count`, `status`.
- **CheckinSummary**: `session_id`, `status`, `checkin_count`, `participants_present`, `base_count`, `checkins_exceed_present`, `low_energy_count`, `poor_sleep_count`, `discomfort` (DiscomfortCount: `body_area_id`, `code`, `name`, `count` for every body part of the check-in form). Counts only, never a single answer.

## SessionRecommendations, RecommendationCard

- **SessionRecommendations** (`GET /sessions/{id}/recommendations`): `session_id`, `set` (`rules`, `ai`), `status`, `base_count`, `checkin_count`, `most_of_main_part_affected`, `items` (RecommendationCard, class order, not paginated), `agent` (AgentAnswer: `wish`, `wish_answer`, `notes`; AI set only).
- **AgentStart** (`POST /sessions/{id}/agent`): `wish` (≤ 300 characters or null), `confirm_replace` (boolean, default false).
- **AgentState** (`GET`, `POST /sessions/{id}/agent`): `is_available`, `has_set`, `run` (AgentRunInfo: `id`, `status`, `wish`, `started_at`, `finished_at`, `steps`: AgentStep with `tool` and `is_error`).
- **RecommendationCard**: `id`, `rule_id` (9, 10, 11), `form` ([RecommendationForm](#recommendationform)), `is_warning`, `place` (RecommendedPlace), `candidate` (RecommendedExercise or null for a warning), `candidate_reps_count`, `pair_candidate_reps_count`, `affected_count`, `factors` (FactorCount, strongest first), `explanation`, `explanation_source` (`template`, `llm`), `decision` ([Decision](#decision) or null); AI set only: `same_as_rules` (boolean) and `rules_candidate` (the exercise of the Rules set, if it differs), else null.
- **RecommendedPlace**: `plan_item_id`, `pair_plan_item_id` (the other side of a left/right pair or null), `phase`, `side`, `exercise` (RecommendedExercise), `reps_count`, `pair_reps_count`.
- **RecommendedExercise**: `id`, `name`, `is_symmetric` (`false`: with `side: both` the sides alternate).
- **FactorCount**: `factor` ([CheckinFactor](#checkinfactor)), `body_area_id` and `body_area_name` (only for discomfort), `count`.

## DecisionCreate, PreparationFinish, PreparationFinishResult

- **DecisionCreate**: `decision` ([Decision](#decision)). Unknown fields are refused.
- **PreparationFinish**: `recommendation_set` (`rules` by default, or `ai`: the set the class uses), `confirm_warnings` (boolean, default false: "Finish anyway").
- **PreparationFinishResult**: `session` ([SessionDetail](#sessiondetail): `reviewed` when finished, still `closed` when not), `warnings` (PlanWarning: the new warnings of the session plan).

## SessionClassPlan, ClassItem, ClassFinish

- **SessionClassPlan** (`GET /sessions/{id}/plan`): `session_id`, `status`, `duration_sec` (sum of the items), `items` (ClassItem, class order, not paginated).
- **ClassItem**: `plan_item_id`, `phase`, `position`, `side`, `exercise` (ClassExercise: what is done), `reps_count`, `duration_sec`, `replaced_exercise` (ClassExercise or null), `alternatives` (ClassVersion), `keep_in_mind` (boolean).
- **ClassVersion**: `exercise` (ClassExercise), `reps_count`, `duration_sec`.
- **ClassExercise**: `id`, `name`, `is_symmetric`.
- **ClassFinish** (`POST /sessions/{id}/finish`): `participants_present` (1–200, only for an open class without check-ins). Unknown fields are refused.

## GroupListItem, GroupSummary, GroupSession

- **GroupListItem** (`GET /groups`, paginated): `group_name`, `class_count`, `last_class_at` (date-time or null), `next_session_at` (date-time or null).
- **GroupSummary** (`GET /groups/summary`): `group_name`, `class_count`, `average_present` (number or null), `checkin_share` (0–1 or null), `recent_class_count`, `factors` (GroupFactor, most frequent first).
- **GroupFactor**: `factor` (`discomfort`, `low_energy`, `poor_sleep`), `body_area_id` and `name` (only for discomfort), `class_count`.
- **GroupSession** (`GET /groups/sessions`, paginated): `id`, `starts_at`, `plan` (GroupSessionPlan: `id`, `title`), `participants_present`, `checkin_count`, `base_count`, `low_energy_count`, `poor_sleep_count`, `discomfort` (only reported body parts), `accepted_changes` (AcceptedChange, class order).
- **AcceptedChange**: `kind` (`replacement`, `alternative`, `advice`), `exercise_name`, `new_exercise_name` (null for an advice).

## CheckinForm, CheckinCreate (public)

- **CheckinForm** (`GET /checkin/{token}`): `status` (`open`, `closed`), `coach_name`, `starts_at`, `body_areas` (CheckinBodyArea: `id`, `code`, `name_en`, `name_ru`). No group name, no session id, no counts.
- **CheckinCreate** (`POST /checkin/{token}`): `energy` ([Energy](#energy)), `poor_sleep` (boolean), `discomfort` (body area ids, ≤ 10, default empty), `language` (`en`, `ru`). Unknown fields are refused.

## ErrorResponse

**ErrorResponse** has one field `error` (**ErrorBody**: `code`, `message`, `details`, `request_id`); `details` is a list of **ErrorDetail** (`location`, `message`). Meaning and codes: [errors](errors.md).

## Enumerations

### ExerciseMode
`dynamic`, `static`, `stato_dynamic`

### StartingPose
`seated`, `standing`, `balance`, `quadruped`, `downward_dog`, `supine`, `prone`, `kneeling`, `front_split`

### LoadLevel
`low`, `medium`, `high`

### VariationLevel
`same_level`, `easier`, `harder`

### ExerciseSort
`name`, `difficulty`

### PlanStatus
`draft`, `completed` (finished, warnings not confirmed yet), `reviewed`

### PlanDisplayStatus
`draft` (stored `draft` or `completed`), `ready` (reviewed, not locked), `locked`

### PlanSort
`recently_used`, `last_edited`, `title`, `duration`

### SessionStatus
`open`, `closed`, `reviewed`, `done`

### SessionDisplayStatus
`scheduled`, `checkin_open`, `checkin_closed`, `ready`, `completed`, `not_completed`

### RecommendationSet
`rules`, `ai`

### AgentRunStatus
`running`, `done`, `timeout`, `step_limit`, `error`, `outdated`

### SessionScope
`upcoming`, `past`

### Energy
`low`, `normal`, `high`

### Phase
`warm_up`, `main`, `cool_down`

### Side
`left`, `right`, `both`

### RecommendationForm
`alternative` (BR9, next to the original), `replacement` (BR10, for the whole group)

### CheckinFactor
`discomfort`, `low_energy`, `poor_sleep`

### Decision
`accepted`, `declined`
