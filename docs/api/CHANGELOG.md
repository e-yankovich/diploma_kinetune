# API changelog

All notable changes to the Kinetune API. Versions follow semantic versioning.

## 0.2.0 — 2026-12-14

**Breaking** (allowed before 1.0.0, see [versioning](strategy.md#versioning)):
- `GET /api/v1/exercises` returns a page instead of an array: `{ "items": [...], "total": N, "limit": 20, "offset": 0 }`. Without `limit` it returns the first 20 exercises, not all of them. Clients read `items` and ask for more with `offset` ([pagination](strategy.md#pagination)).
- `exercise_count` in `GET /api/v1/families` counts only active exercises (it counted inactive ones too), so it matches the list that the family opens.

Added:
- `GET /api/v1/exercises`: parameters `limit`, `offset` and `body_area_id` (exercises that load a joint of the body area).
- `GET /api/v1/families`: field `first_exercises` (the first 3 active exercises by name).
- `GET /api/v1/body-areas`: the 10 body areas with their number of joints.

## 0.1.0 — 2026-11-25

Added (prototype slice):
- `GET /api/v1/exercises` with filters (`q`, `mode`, `starting_pose`, `difficulty`, `family_id`, `include_inactive`) and sorting.
- `GET /api/v1/exercises/{exercise_id}` with joints, muscles, compensations, variations (with level), regressions and progressions.
- `GET /api/v1/families`.
- `GET /health`.
- One error format for all errors; `X-Request-ID` header on every response.
