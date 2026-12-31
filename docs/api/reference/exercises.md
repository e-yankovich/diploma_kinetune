# Reference: exercise library

Read-only endpoints over the coach's exercise library (US1.2). The library is loaded from a spreadsheet by the import script; the API never changes it.

Base path: `/api/v1` · Authentication: **coach** ([session cookie](auth.md); without it `401`) · All responses are JSON. The examples send the cookie file of the login (`-b cookies.txt`). Every operation also answers `401` without a login and `429` over the [rate limit](auth.md#rate-limits).

- [GET /api/v1/exercises](#get-apiv1exercises) — list exercises with filters, sorting and pagination
- [GET /api/v1/exercises/{exercise_id}](#get-apiv1exercisesexercise_id) — one exercise with joints, muscles and graphs
- [GET /api/v1/families](#get-apiv1families) — exercise families with their first exercises
- [GET /api/v1/body-areas](#get-apiv1body-areas) — body areas for the body-area filter

---

## GET /api/v1/exercises

Lists exercises, one page at a time. Without parameters: the first 20 **active** exercises sorted by name, and the number of all of them in `total`. Pagination: [strategy](../strategy.md#pagination).

### Query parameters

| Name | Type | Required | Rules | Description |
|---|---|---|---|---|
| `q` | string | no | 2–100 characters | Part of the name, case-insensitive |
| `mode` | enum | no | `dynamic`, `static`, `stato_dynamic` | Execution mode |
| `starting_pose` | enum | no | see [data models](data-models.md#startingpose) | Starting position |
| `difficulty` | integer | no | 1–3 | Exact difficulty |
| `family_id` | integer | no | > 0 | Only members of this family |
| `body_area_id` | integer | no | > 0 | Only exercises that load a joint of this body area (main or secondary joint, any load level); ids from [`/body-areas`](#get-apiv1body-areas) |
| `include_inactive` | boolean | no | default `false` | Also return deactivated exercises |
| `sort` | enum | no | `name` (default), `difficulty` | `difficulty` sorts by difficulty, then name |
| `limit` | integer | no | 1–100, default 20 | Page size |
| `offset` | integer | no | ≥ 0, default 0 | Number of exercises to skip |

Filters combine with AND; `total` counts the exercises that match the filters on all pages. An unknown family or body area id returns an empty page (not an error). The order is stable (name or difficulty, then id), so the pages never overlap.

### Example request

Static exercises that load the knee (US1.2, AC1: "joint: knee" and "type: static"), first two:

```bash
curl -s -b cookies.txt "http://localhost:8000/api/v1/exercises?body_area_id=9&mode=static&limit=2"
```

### Example response — 200 OK

```json
{
  "items": [
    {
      "id": 22,
      "name": "Calf Stretch – Standing Forward Fold – Static (Single-Leg)",
      "mode": "static",
      "starting_pose": "standing",
      "difficulty": 1,
      "is_symmetric": false,
      "rep_duration_sec": 30,
      "is_active": true,
      "families": ["calf flexibility", "forward fold"]
    },
    {
      "id": 91,
      "name": "Child's Pose – Static",
      "mode": "static",
      "starting_pose": "kneeling",
      "difficulty": 1,
      "is_symmetric": true,
      "rep_duration_sec": 30,
      "is_active": true,
      "families": ["relaxation", "spinal flexion"]
    }
  ],
  "total": 23,
  "limit": 2,
  "offset": 0
}
```

Object: [Page](data-models.md#page) of [ExerciseSummary](data-models.md#exercisesummary). The next page: `offset=2`; the last page is reached when `offset + limit >= total`.

### Edge cases

| Request | Result |
|---|---|
| `?q=zzzz` (no match) | `200` with `"items": []`, `"total": 0` |
| `?offset=500` (after the last page) | `200` with `"items": []` and the real `total` |
| `?body_area_id=7` (abdomen: no joints) | `200` with `"items": []`, `"total": 0` |
| `?q=a` (too short) | `422 validation_error`, `location: query.q` |
| `?limit=0`, `?limit=101` | `422 validation_error`, `location: query.limit` |
| `?offset=-1` | `422 validation_error`, `location: query.offset` |
| `?difficulty=7` | `422 validation_error`, `location: query.difficulty` |
| `?mode=yoga` | `422 validation_error`, `location: query.mode` |

### Status codes

| Code | When |
|---|---|
| 200 | Page returned (may be empty) |
| 422 | A query parameter is invalid ([errors](errors.md)) |
| 503 | The database is not available |

---

## GET /api/v1/exercises/{exercise_id}

One exercise with everything the coach needs to judge it: joints with load level, muscles, compensating exercises and the two graphs.

### Path parameters

| Name | Type | Rules |
|---|---|---|
| `exercise_id` | integer | > 0 |

### Example request

```bash
curl -s -b cookies.txt http://localhost:8000/api/v1/exercises/1
```

### Example response — 200 OK (lists shortened)

```json
{
  "id": 1,
  "name": "Ankle Circles – Standing",
  "mode": "dynamic",
  "starting_pose": "balance",
  "difficulty": 1,
  "is_symmetric": false,
  "rep_duration_sec": 6,
  "is_active": true,
  "families": ["ankle mobility"],
  "description": "Rotation of foot in circular motions from the ankle joint standing on one leg.",
  "joints": [
    {"joint": "ankle", "is_primary": true, "load_level": "medium"}
  ],
  "muscles": [
    {"muscle": "calves", "is_primary": true},
    {"muscle": "peroneals", "is_primary": true}
  ],
  "compensations": [],
  "variations": [
    {"id": 2, "name": "Ankle Circles – Seated", "difficulty": 1, "level": "easier"},
    {"id": 4, "name": "Ankle Flexion and Extension – Standing", "difficulty": 1, "level": "same_level"},
    {"id": 9, "name": "Calf Stretch – Quadruped – Dynamic", "difficulty": 2, "level": "same_level"}
  ],
  "regressions": [
    {"id": 2, "name": "Ankle Circles – Seated", "difficulty": 1},
    {"id": 3, "name": "Ankle Flexion and Extension – Seated", "difficulty": 1}
  ],
  "progressions": []
}
```

Object: [ExerciseDetail](data-models.md#exercisedetail).

How the lists are built:

| Field | Source | Order |
|---|---|---|
| `joints`, `muscles` | Library links; `is_primary` = main joint / main (stretched) muscle | Main first; joints by name, main muscles in the order of the goals (the first is the main goal) |
| `compensations` | BR6: any one of them should follow the exercise in a plan | By name |
| `variations` | Members of the exercise's families (one hop through the family) | By name |
| `variations[].level` | `easier` if also a regression, `harder` if also a progression, otherwise `same_level` | — |
| `regressions` / `progressions` | Progression edges, one step backwards / forwards | By name |

### Example response — 404 Not Found

```bash
curl -s -b cookies.txt http://localhost:8000/api/v1/exercises/9999
```

```json
{
  "error": {
    "code": "not_found",
    "message": "Exercise 9999 does not exist",
    "request_id": "38741f2e947b462ab0fb71445179200a"
  }
}
```

### Status codes

| Code | When |
|---|---|
| 200 | Exercise returned (inactive exercises too) |
| 404 | No exercise with this id |
| 422 | `exercise_id` is not a positive integer (e.g. `/exercises/0`, `/exercises/abc`) |
| 503 | The database is not available |

---

## GET /api/v1/families

Lists exercise families with the number of their active exercises and the first three of them (by name), for the family cards. Use the `id` as the `family_id` filter: the list it opens has exactly `exercise_count` exercises. Not paginated: about 20 rows of reference data ([strategy](../strategy.md#pagination)).

### Example request

```bash
curl -s -b cookies.txt http://localhost:8000/api/v1/families
```

### Example response — 200 OK (shortened)

```json
[
  {
    "id": 1,
    "name": "ankle mobility",
    "exercise_count": 13,
    "first_exercises": [
      "Ankle Circles – Seated",
      "Ankle Circles – Standing",
      "Ankle Flexion and Extension – Seated"
    ]
  },
  {
    "id": 3,
    "name": "calf flexibility",
    "exercise_count": 17,
    "first_exercises": [
      "Calf Stretch – Quadruped – Dynamic",
      "Calf Stretch – Quadruped – Static",
      "Calf Stretch – Quadruped – Static-Dynamic"
    ]
  }
]
```

Items: [FamilyOut](data-models.md#familyout). A family with one exercise is allowed (its member has no variations through it).

### Status codes

| Code | When |
|---|---|
| 200 | List returned, sorted by name |
| 503 | The database is not available |

---

## GET /api/v1/body-areas

Lists the 10 body areas, from head to foot: the options of the body-area filter. `joint_count` tells how many joints an area has; the filter works through joints (the same way the recommendations read discomfort), so an area without joints finds nothing — the coach UI shows only areas with `joint_count > 0`. Not paginated: reference data.

### Example request

```bash
curl -s -b cookies.txt http://localhost:8000/api/v1/body-areas
```

### Example response — 200 OK (shortened)

```json
[
  {"id": 1, "code": "head_neck", "name": "Head and neck", "joint_count": 1},
  {"id": 7, "code": "abdomen", "name": "Abdomen", "joint_count": 0},
  {"id": 9, "code": "knee", "name": "Knee", "joint_count": 1},
  {"id": 10, "code": "ankle_foot", "name": "Ankle and foot", "joint_count": 2}
]
```

Items: [BodyAreaOut](data-models.md#bodyareaout).

### Status codes

| Code | When |
|---|---|
| 200 | List returned |
| 503 | The database is not available |
