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

## ErrorResponse

See [errors](errors.md).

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
