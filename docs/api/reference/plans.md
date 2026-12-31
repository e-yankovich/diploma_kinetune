# Reference: plans

The coach's training plans, the plan builder (US2.1) and the plan check BR1–BR8 with finishing a plan (US2.2) ([changelog](../CHANGELOG.md)).

Base path: `/api/v1` · Authentication: **coach** (see [below](#authentication)) · All responses are JSON.

- [GET /api/v1/plans](#get-apiv1plans) — the coach's plans with search, status filter, sorting and pagination
- [POST /api/v1/plans](#post-apiv1plans) — create a plan
- [GET /api/v1/plans/{plan_id}](#get-apiv1plansplan_id) — one plan with its items in class order
- [PATCH /api/v1/plans/{plan_id}](#patch-apiv1plansplan_id) — change title, notes or target duration
- [POST /api/v1/plans/{plan_id}/items](#post-apiv1plansplan_iditems) — add an exercise
- [PATCH /api/v1/plans/{plan_id}/items/{item_id}](#patch-apiv1plansplan_iditemsitem_id) — change reps or side, move an item
- [DELETE /api/v1/plans/{plan_id}/items/{item_id}](#delete-apiv1plansplan_iditemsitem_id) — remove an item
- [POST /api/v1/plans/{plan_id}/copies](#post-apiv1plansplan_idcopies) — copy a plan
- [GET /api/v1/plans/{plan_id}/check](#get-apiv1plansplan_idcheck) — the plan check BR1–BR8 (read only)
- [POST /api/v1/plans/{plan_id}/finish](#post-apiv1plansplan_idfinish) — finish the plan: check, then Ready

## Authentication

Plan endpoints are **coach endpoints**: the specification marks them with the `cookieAuth` scheme, and every request acts for the logged-in coach (session cookie from `POST /api/v1/auth/login`; without it `401 unauthorized`). A coach only ever sees their own plans; another coach's plan answers `404`. Details: [authentication](auth.md). The examples send the cookie file of the login: `-b cookies.txt`.

## Plan statuses

The database stores three statuses; the coach sees three **display statuses**:

| `display_status` | When | `status` values |
|---|---|---|
| `draft` | Not locked, not reviewed: being built, or finished with warnings not confirmed yet | `draft`, `completed` |
| `ready` | Not locked, reviewed: a session can use it | `reviewed` |
| `locked` | The check-in of a session that uses the plan is closed; the plan never changes again (duplicate it for a new version) | `reviewed` |

`is_locked` is calculated by the database (`plan_is_locked()`), not stored.

## How the builder saves

The builder has no "Save" button. Each action of the coach is one short request: add, change, move or delete an item, or change a field of the plan. Every such request:

- answers with the **whole plan**, so the client shows the recalculated durations at once (US2.1 AC1: the coach can change the target duration of the plan with `PATCH /plans/{id}`; the duration of an item follows from its reps, and the total is recalculated);
- moves a ready plan back to `draft` if something really changed (a request that changes nothing writes nothing);
- is refused with `409 plan_locked` on a locked plan: copy it instead ([copies](#post-apiv1plansplan_idcopies));
- takes the plan **version** in `If-Match` (optional): the `version` field of the plan, also sent as the `ETag` header of every plan response. If the plan was changed meanwhile, e.g. in another tab, the answer is `412 plan_changed` and the client reloads the plan. Without `If-Match` the change is applied without this check.

Positions are 1, 2, 3 … in each phase, without gaps: inserting moves the following items down, moving or deleting closes the gap.

**Paired sides.** An asymmetric exercise (`is_symmetric: false`) is added as one item with `side: both` by default: **alternating sides** (right, left, right, left). `reps_count` is then the total of both sides, so it must be even (else 422 at `body.reps_count`). Choosing `left` — when adding, or by changing `both` to `left` — also adds the same exercise on `right` right after it, with the same reps (and the other way round for `right`). An item with side `left` or `right` counts its own side: changing `both` to `left` without `reps_count` gives each side half of the total, and changing `left` to `both` doubles the number. The two items are then independent: each can be moved, changed or deleted alone. A symmetric exercise is always `both`.

---

## GET /api/v1/plans

Lists the current coach's plans, one page at a time. Pagination: [strategy](../strategy.md#pagination).

### Query parameters

| Name | Type | Required | Rules | Description |
|---|---|---|---|---|
| `q` | string | no | 2–100 characters | Part of the title, case-insensitive |
| `display_status` | enum | no | `draft`, `ready`, `locked` | Only plans with this display status; empty = all |
| `schedulable` | boolean | no | default `false` | `true` = only plans a session can use (`reviewed`: ready and locked); used by the plan picker of New session |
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
| `duration_sec` | Sum of the item durations: repetitions × repetition duration; with alternating sides (`both`) the repetitions are already the total of both sides (the same formula as the BR8 check; not `target_duration_min`) |
| `item_count` | Number of items; a left/right pair counts as two |
| `used_count` | Sessions of the plan whose check-in is closed |
| `last_used_at` | Start of the latest session of the plan that is in the past; `null` if none |

### Example request

```bash
curl -s -b cookies.txt "http://localhost:8000/api/v1/plans?limit=2"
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
      "target_duration_min": 38,
      "duration_sec": 2298,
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
      "target_duration_min": 38,
      "duration_sec": 2304,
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

## POST /api/v1/plans

Creates an empty plan with status `draft`.

| Field | Type | Required | Rules |
|---|---|---|---|
| `title` | string | yes | 1–120 characters after trimming spaces |
| `notes` | string \| null | no | up to 2000 characters |
| `target_duration_min` | integer \| null | no | 1–240; may stay empty while the plan is a draft |

Unknown fields are refused (`422`).

```bash
curl -s -b cookies.txt -X POST http://localhost:8000/api/v1/plans \
  -H 'Content-Type: application/json' \
  -d '{"title": "Morning flow", "target_duration_min": 30}'
```

Answer: `201 Created`, the [plan](#get-apiv1plansplan_id) with `items: []`, headers `Location: /api/v1/plans/{id}` and `ETag` (shortened):

```json
{
  "id": 9, "title": "Morning flow", "status": "draft", "display_status": "draft", "is_locked": false,
  "target_duration_min": 30, "duration_sec": 0, "item_count": 0, "version": "1798719645565244",
  "items": []
}
```

---

## GET /api/v1/plans/{plan_id}

One plan of the current coach with all fields of the list, plus `notes`, `created_at` and the items.

### Path parameters

| Name | Type | Rules |
|---|---|---|
| `plan_id` | integer | > 0 |

The items come in class order: warm-up, main part, cool-down, and by `position` within each phase. An asymmetric exercise is either one item with `side: "both"` (alternating) or two items `left` and `right`.

### Example request

```bash
curl -s -b cookies.txt "http://localhost:8000/api/v1/plans/6"
```

### Example response — 200 OK (shortened: 2 of 6 items)

```json
{
  "id": 6,
  "title": "Ankles and calves",
  "status": "reviewed",
  "display_status": "ready",
  "is_locked": false,
  "target_duration_min": 16,
  "duration_sec": 930,
  "item_count": 6,
  "used_count": 0,
  "last_used_at": null,
  "updated_at": "2026-12-15T14:15:10.200620Z",
  "notes": "Reviewed, not used by any session (not locked)",
  "created_at": "2026-12-15T14:15:10.200620Z",
  "version": "1797344110200620",
  "items": [
    {
      "id": 601,
      "phase": "warm_up",
      "position": 1,
      "side": "both",
      "reps_count": 30,
      "duration_sec": 180,
      "exercise": {
        "id": 2,
        "name": "Ankle Circles – Seated",
        "mode": "dynamic",
        "difficulty": 1,
        "is_symmetric": true,
        "rep_duration_sec": 6,
        "is_active": true
      }
    },
    {
      "id": 605,
      "phase": "main",
      "position": 3,
      "side": "both",
      "reps_count": 2,
      "duration_sec": 60,
      "exercise": {
        "id": 7,
        "name": "Calf Stretch – Seated – Static",
        "mode": "static",
        "difficulty": 1,
        "is_symmetric": true,
        "rep_duration_sec": 30,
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

---

## PATCH /api/v1/plans/{plan_id}

Changes the fields sent; the others stay. `null` clears `notes` or `target_duration_min`; `title` cannot be `null`. An empty body is refused.

```bash
curl -s -b cookies.txt -X PATCH http://localhost:8000/api/v1/plans/4 \
  -H 'Content-Type: application/json' -H 'If-Match: "1797344110200620"' \
  -d '{"target_duration_min": 35}'
```

Answer: `200`, the whole plan (shortened):

```json
{
  "id": 9, "title": "Morning flow", "status": "draft", "display_status": "draft", "is_locked": false,
  "target_duration_min": 35, "duration_sec": 60, "item_count": 1, "version": "1798719645604368",
  "items": [{"id": 806, "phase": "warm_up", "position": 1, "side": "both", "reps_count": 10, "duration_sec": 60,
             "exercise": {"id": 2, "name": "Ankle Circles – Seated", "...": "PlanExercise"}}]
}
```

Send `If-Match` with the `version` of the plan ([how the builder saves](#how-the-builder-saves)). Errors: [status codes of the write operations](#status-codes-of-the-write-operations).

---

## POST /api/v1/plans/{plan_id}/items

Adds an exercise of the library to a phase.

| Field | Type | Required | Rules |
|---|---|---|---|
| `exercise_id` | integer | yes | an **active** exercise |
| `phase` | enum | yes | `warm_up`, `main`, `cool_down` |
| `position` | integer | no | 1 … (items in the phase + 1); empty = at the end of the phase |
| `side` | enum | no | `both` (default); `left` or `right` only for an asymmetric exercise, and then the other side is added right after it |
| `reps_count` | integer | yes | 1–200, the total of the item; even for an asymmetric exercise with side `both` (alternating sides) |

```bash
curl -s -b cookies.txt -X POST http://localhost:8000/api/v1/plans/9/items \
  -H 'Content-Type: application/json' \
  -d '{"exercise_id": 58, "phase": "main", "side": "left", "reps_count": 3}'
```

Answer: `201 Created`, the whole plan. Main part of the example plan afterwards (ids depend on the imported library):

```json
[
  {"id": 902, "phase": "main", "position": 1, "side": "left",  "reps_count": 3, "duration_sec": 90, "exercise": {"id": 58, "name": "Half Split Hamstring Stretch – Static", "...": "..."}},
  {"id": 903, "phase": "main", "position": 2, "side": "right", "reps_count": 3, "duration_sec": 90, "exercise": {"id": 58, "name": "Half Split Hamstring Stretch – Static", "...": "..."}}
]
```

Send `If-Match` with the `version` of the plan ([how the builder saves](#how-the-builder-saves)). Errors: [status codes of the write operations](#status-codes-of-the-write-operations).

---

## PATCH /api/v1/plans/{plan_id}/items/{item_id}

Changes one item. Send at least one field; `null` is not allowed.

| Field | Effect |
|---|---|
| `reps_count` | New reps (1–200); the duration of the item follows |
| `side` | `both` → `left` adds `right` right after it (and the other way round). `left` → `both` or `left` → `right` changes only this item: the pair item stays |
| `phase`, `position` | Moves the item: to `position` in `phase` (default: the current phase; empty position = end of the phase) |

```bash
curl -s -b cookies.txt -X PATCH http://localhost:8000/api/v1/plans/9/items/806 \
  -H 'Content-Type: application/json' -d '{"reps_count": 12}'
```

Answer: `200`, the whole plan (shortened):

```json
{
  "id": 9, "title": "Morning flow", "status": "draft", "display_status": "draft", "is_locked": false,
  "target_duration_min": 35, "duration_sec": 72, "item_count": 1, "version": "1798719645595545",
  "items": [{"id": 806, "phase": "warm_up", "position": 1, "side": "both", "reps_count": 12, "duration_sec": 72,
             "exercise": {"id": 2, "name": "Ankle Circles – Seated", "...": "PlanExercise"}}]
}
```

Send `If-Match` with the `version` of the plan ([how the builder saves](#how-the-builder-saves)). Errors: [status codes of the write operations](#status-codes-of-the-write-operations).

---

## DELETE /api/v1/plans/{plan_id}/items/{item_id}

Removes the item; the items after it move up. The other item of a left/right pair stays. Answer: `200`, the whole plan (not `204`, so the client gets the new durations and version in the same request).

```bash
curl -s -b cookies.txt -X DELETE http://localhost:8000/api/v1/plans/9/items/806
```

```json
{
  "id": 9, "title": "Morning flow", "status": "draft", "display_status": "draft", "is_locked": false,
  "target_duration_min": 35, "duration_sec": 0, "item_count": 0, "version": "1798719645640074",
  "items": []
}
```

Send `If-Match` with the `version` of the plan ([how the builder saves](#how-the-builder-saves)). Errors: [status codes of the write operations](#status-codes-of-the-write-operations).

---

## POST /api/v1/plans/{plan_id}/copies

Copies a plan with all its items into a new `draft` that is not locked. Any plan of the coach can be copied; this is how a locked plan gets a new version. Body optional: `{"title": "..."}`; without it the title gets ` (copy)` at the end.

```bash
curl -s -b cookies.txt -X POST http://localhost:8000/api/v1/plans/1/copies \
  -H 'Content-Type: application/json' -d '{"title": "Hips and hamstrings v2"}'
```

Answer: `201 Created`, the new plan, header `Location: /api/v1/plans/{new_id}` (shortened, without the 18 items):

```json
{"id": 10, "title": "Hips and hamstrings v2", "status": "draft", "display_status": "draft", "is_locked": false, "target_duration_min": 78, "duration_sec": 4680, "item_count": 18}
```

---

## GET /api/v1/plans/{plan_id}/check

Checks the plan against the training rules BR1–BR8 and returns the warnings. Read only: the plan does not change, and a locked plan can be checked too. The builder calls it after every change and shows the warnings live. All results are **warnings**: the coach decides, nothing is blocked.

```bash
curl -s -b cookies.txt http://localhost:8000/api/v1/plans/5/check
```

### Example response — 200 OK (plan 5 of the test data, shortened)

```json
{
  "plan_id": 5,
  "version": "1797344110200620",
  "warnings": [
    {
      "rule_id": 5,
      "message": "Static exercises make up 67% of the main part (limit 65%).",
      "item_ids": [503, 504, 506]
    },
    {
      "rule_id": 8,
      "message": "The plan lasts 13 min; the target is 45 min (allowed difference: 5 min).",
      "item_ids": []
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `rule_id` | BR1–BR8. For the API and the logs; the UI does not show rule codes, the message names the rule by its meaning |
| `message` | The text for the coach: the rule's template (`rule.explanation` in the database) with the exercise names filled in |
| `item_ids` | The plan items the warning is about, for highlighting; empty when it is about the whole plan (BR1, BR8). A left/right pair gives one warning with both items |
| `warnings: []` | "No issues found" (US2.2 AC3) |

### What each rule checks

The rules are those of the `rule` table; the table adds the details.

| Rule | Warning when | Details |
|---|---|---|
| BR1 | A phase is empty | An empty plan gets only this warning; otherwise the missing phases are named and the other rules run on the rest. The order of the phases is given by the `phase` of each item |
| BR2 | A static or stato-dynamic exercise is in the warm-up | One warning per exercise |
| BR3 | A difficulty-3 exercise is in the warm-up or the cool-down | |
| BR4 | No earlier dynamic exercise for the body part of a static exercise | The body parts of the static exercise's **main** joints and muscles; at least one earlier dynamic exercise (earlier phase, or earlier in the same phase) must involve one of them with any of its joints or muscles. Stato-dynamic does not count as dynamic. Exercises of the family "relaxation" are not checked (also when they belong to other families): a resting pose needs no warming up |
| BR5 | Static exercises are more than 65 % of the main part | A left/right pair counts as one exercise; stato-dynamic is not static |
| BR6 | No compensating exercise follows | Any one of the exercise's compensating exercises satisfies the rule, however far it comes; for a left/right pair it must follow the second item. The message lists the options |
| BR7 | An asymmetric exercise is only on the left (or only on the right) side in a phase | `both` satisfies the rule by itself; reps and the number of items are not compared |
| BR8 | The calculated duration differs from the target by more than 5 minutes | Skipped while the target is empty |

Performance (NFR2, ≤ 1 s for 20 exercises): the check reads the plan in a fixed number of queries; about 5–10 ms on the test data, tested.

---

## POST /api/v1/plans/{plan_id}/finish

"Finish plan" in the builder. Runs the check, then moves the plan forward: `draft` → `completed` → `reviewed`.

| Request | Result |
|---|---|
| No warnings | `reviewed` (Ready) at once |
| Warnings, `confirm_warnings` false or no body | `completed` (shown as Draft); the answer lists the warnings |
| Warnings, `confirm_warnings: true` ("Finish anyway") | `reviewed` (Ready) |

Body (optional): `{"confirm_warnings": true}`. Send `If-Match` with the version the coach saw the warnings for: if the plan changed meanwhile, the answer is `412` and the coach sees the new warnings first. The plan needs a target duration: without it the answer is `409 target_duration_missing`. A locked plan answers `409 plan_locked`. Any later change moves the plan back to `draft`.

```bash
curl -s -b cookies.txt -X POST http://localhost:8000/api/v1/plans/5/finish \
  -H 'Content-Type: application/json' -H 'If-Match: "1797344110200620"' \
  -d '{"confirm_warnings": true}'
```

Answer: `200` with the `ETag` of the plan (shortened):

```json
{
  "plan": {"id": 5, "status": "reviewed", "display_status": "ready", "...": "PlanDetail"},
  "warnings": [
    {"rule_id": 8, "message": "The plan lasts 13 min; the target is 45 min (allowed difference: 5 min).", "item_ids": []}
  ]
}
```

---

## Status codes of the write operations

| Code | `code` | When |
|---|---|---|
| 200 / 201 | — | The whole plan after the change |
| 401 | `unauthorized` | No current coach |
| 404 | `not_found` | No such plan or item, or a plan of another coach |
| 409 | `plan_locked` | The plan is locked (a session that uses it has its check-in closed); copy it |
| 409 | `target_duration_missing` | Finish without a target duration |
| 409 | `conflict` | A rule of the database refused the change (should not happen: the API checks first) |
| 412 | `plan_changed` | `If-Match` does not match the current version; reload the plan |
| 422 | `validation_error` | Invalid body: a value out of range, an unknown field, an inactive or missing exercise (`body.exercise_id`), one side for a symmetric exercise (`body.side`), a position after the end (`body.position`) |
| 503 | `service_unavailable` | The database is not available or busy; try again |
