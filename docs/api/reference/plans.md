# Reference: plans

The coach's training plans (US2.1, US2.2). This version only reads plans; creating and editing plans, the plan check (BR1–BR8) and duplicating come next ([changelog](../CHANGELOG.md)).

Base path: `/api/v1` · Authentication: **coach** (see [below](#authentication)) · All responses are JSON.

- [GET /api/v1/plans](#get-apiv1plans) — the coach's plans with search, status filter, sorting and pagination
- [GET /api/v1/plans/{plan_id}](#get-apiv1plansplan_id) — one plan with its items in class order

## Authentication

Plan endpoints are **coach endpoints**: the specification marks them with the `bearerAuth` scheme, and every request acts for one coach account. A coach only ever sees their own plans.

Until coach login is built, the backend uses a development stub: every coach request acts as the account named by the `DEV_COACH_ID` variable (in `.env`; `2` is the demo coach of the test data), and the `Authorization` header is not checked yet. When `DEV_COACH_ID` is empty, or names an account that is not an active coach, every coach endpoint answers `401 unauthorized`. In production the variable is refused, so there the coach endpoints answer `401` until login exists.

## Plan statuses

The database stores three statuses; the coach sees three **display statuses**:

| `display_status` | When | `status` values |
|---|---|---|
| `draft` | Not locked, not reviewed: being built, or finished with warnings not confirmed yet | `draft`, `completed` |
| `ready` | Not locked, reviewed: a session can use it | `reviewed` |
| `locked` | The check-in of a session that uses the plan is closed; the plan never changes again (duplicate it for a new version) | `reviewed` |

`is_locked` is calculated by the database (`plan_is_locked()`), not stored.

---

## GET /api/v1/plans

Lists the current coach's plans, one page at a time. Pagination: [strategy](../strategy.md#pagination).

### Query parameters

| Name | Type | Required | Rules | Description |
|---|---|---|---|---|
| `q` | string | no | 2–100 characters | Part of the title, case-insensitive |
| `display_status` | enum | no | `draft`, `ready`, `locked` | Only plans with this display status; empty = all |
| `sort` | enum | no | `recently_used` (default), `last_edited`, `title`, `duration` | See below |
| `limit` | integer | no | 1–100, default 20 | Page size |
| `offset` | integer | no | ≥ 0, default 0 | Number of plans to skip |

| `sort` | Order |
|---|---|
| `recently_used` | `last_used_at` newest first; plans never used come after them, last edited first |
| `last_edited` | `updated_at`, newest first |
| `title` | Title A–Z, case-insensitive |
| `duration` | Calculated duration, shortest first |

Every order ends with the plan id, so pages never overlap.

### Calculated fields

| Field | How it is calculated |
|---|---|
| `duration_sec` | Sum of the item durations: repetitions × repetition duration, × 2 for an asymmetric exercise on `both` sides in one item (the same formula as the BR8 check; not `target_duration_min`) |
| `item_count` | Number of items; a left/right pair counts as two |
| `used_count` | Sessions of the plan whose check-in is closed |
| `last_used_at` | Start of the latest session of the plan that is in the past; `null` if none |

### Example request

```bash
curl -s "http://localhost:8000/api/v1/plans?limit=2"
```

### Example response — 200 OK

```json
{
  "items": [
    {
      "id": 2,
      "title": "Back care",
      "status": "reviewed",
      "display_status": "locked",
      "is_locked": true,
      "target_duration_min": 22,
      "duration_sec": 1312,
      "item_count": 15,
      "used_count": 2,
      "last_used_at": "2026-12-12T20:00:00Z",
      "updated_at": "2026-12-15T14:15:10.200620Z"
    },
    {
      "id": 3,
      "title": "Full body flow",
      "status": "reviewed",
      "display_status": "locked",
      "is_locked": true,
      "target_duration_min": 20,
      "duration_sec": 1216,
      "item_count": 16,
      "used_count": 1,
      "last_used_at": "2026-12-08T17:00:00Z",
      "updated_at": "2026-12-15T14:15:10.200620Z"
    }
  ],
  "total": 7,
  "limit": 2,
  "offset": 0
}
```

### Status codes

| Code | When |
|---|---|
| 200 | A page of plans (also an empty page) |
| 401 | No current coach ([authentication](#authentication)) |
| 422 | Invalid parameter, e.g. `display_status=completed` (a stored status, not a display status) or `q` shorter than 2 characters |
| 503 | The database is not available |

---

## GET /api/v1/plans/{plan_id}

One plan of the current coach with all fields of the list, plus `notes`, `created_at` and the items.

### Path parameters

| Name | Type | Rules |
|---|---|---|
| `plan_id` | integer | > 0 |

The items come in class order: warm-up, main part, cool-down, and by `position` within each phase. An asymmetric exercise on both sides is either one item with `side: "both"` or two items `left` and `right`.

### Example request

```bash
curl -s "http://localhost:8000/api/v1/plans/6"
```

### Example response — 200 OK (shortened: 2 of 6 items)

```json
{
  "id": 6,
  "title": "Ankles and calves",
  "status": "reviewed",
  "display_status": "ready",
  "is_locked": false,
  "target_duration_min": 8,
  "duration_sec": 480,
  "item_count": 6,
  "used_count": 0,
  "last_used_at": null,
  "updated_at": "2026-12-15T14:15:10.200620Z",
  "notes": "Reviewed, not used by any session (not locked)",
  "created_at": "2026-12-15T14:15:10.200620Z",
  "items": [
    {
      "id": 601,
      "phase": "warm_up",
      "position": 1,
      "side": "both",
      "reps_count": 30,
      "duration_sec": 60,
      "exercise": {
        "id": 2,
        "name": "Ankle Circles – Seated",
        "mode": "dynamic",
        "difficulty": 1,
        "is_symmetric": true,
        "rep_duration_sec": 2,
        "is_active": true
      }
    },
    {
      "id": 605,
      "phase": "main",
      "position": 3,
      "side": "both",
      "reps_count": 4,
      "duration_sec": 60,
      "exercise": {
        "id": 7,
        "name": "Calf Stretch – Seated – Static",
        "mode": "static",
        "difficulty": 1,
        "is_symmetric": true,
        "rep_duration_sec": 15,
        "is_active": true
      }
    }
  ]
}
```

### Status codes

| Code | When |
|---|---|
| 200 | The plan |
| 401 | No current coach |
| 404 | No such plan, **or a plan of another coach**: the answer is the same, so a coach cannot find out which plan ids exist |
| 422 | `plan_id` is not a positive integer |
| 503 | The database is not available |
