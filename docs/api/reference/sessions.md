# Reference: sessions

A session is one class: a date and time, a group name and one ready plan (US3.1). Each session has a participant link for the anonymous check-in (US3.2). The coach watches the number of check-ins, closes the check-in with the number of participants present (US3.5) and sees only aggregated answers (US3.4). Then the coach decides the recommendations (US4.1–US5.1), teaches from the class plan and finishes the class (US5.2). [Changelog](../CHANGELOG.md).

Base path: `/api/v1` · Authentication: **coach** (the same as [plans](plans.md#authentication)) · All responses are JSON.

- [GET /api/v1/sessions](#get-apiv1sessions) — upcoming or past sessions, paginated
- [GET /api/v1/sessions/groups](#get-apiv1sessionsgroups) — group names of earlier sessions
- [POST /api/v1/sessions](#post-apiv1sessions) — create a session
- [GET /api/v1/sessions/{session_id}](#get-apiv1sessionssession_id) — one session
- [PATCH /api/v1/sessions/{session_id}](#patch-apiv1sessionssession_id) — change plan, group, start or participants present
- [DELETE /api/v1/sessions/{session_id}](#delete-apiv1sessionssession_id) — delete a session
- [POST /api/v1/sessions/{session_id}/close](#post-apiv1sessionssession_idclose) — close the check-in
- [GET /api/v1/sessions/{session_id}/checkins/count](#get-apiv1sessionssession_idcheckinscount) — live counter
- [GET /api/v1/sessions/{session_id}/checkins/summary](#get-apiv1sessionssession_idcheckinssummary) — aggregated answers
- [GET /api/v1/sessions/{session_id}/recommendations](#get-apiv1sessionssession_idrecommendations) — recommendations BR9–BR11
- [POST / DELETE /api/v1/sessions/{session_id}/recommendations/{recommendation_id}/decision](#post--delete-apiv1sessionssession_idrecommendationsrecommendation_iddecision) — decide, Undo
- [GET / POST /api/v1/sessions/{session_id}/agent](#get--post-apiv1sessionssession_idagent) — the AI set: ask the agent, follow its run
- [POST /api/v1/sessions/{session_id}/finish-preparation](#post-apiv1sessionssession_idfinish-preparation) — the class starts
- [GET /api/v1/sessions/{session_id}/plan](#get-apiv1sessionssession_idplan) — the plan of the class (class view)
- [POST /api/v1/sessions/{session_id}/finish](#post-apiv1sessionssession_idfinish) — finish the class

## Life cycle

| `status` | Meaning | What can change |
|---|---|---|
| `open` | Created; the participant link `/c/{checkin_token}` works | Plan, group and start (after the first check-in the date is fixed: the time can move within the same day, studio time zone Europe/Vilnius); delete while nobody has checked in |
| `closed` | The coach closed the check-in and entered the participants present; the plan is now locked; the coach decides the recommendations | `participants_present` (recalculates the recommendations), decisions and Undo |
| `reviewed` | "Finish preparation": every recommendation has a decision and the session plan was checked again | Nothing (decisions and the number present are fixed) |
| `done` | The class is over: "Finish class", or by itself 15 minutes after the planned end | Nothing |

The check-in link works **from the creation of the session until the coach closes the check-in**. The database triggers check the same rules (migrations 0001, 0006); the service checks first, so the answer has a clear error code.

`display_status` is what the coach sees, calculated when the session is read:

| `display_status` | When |
|---|---|
| `scheduled` | `open`, on a later day |
| `checkin_open` | `open`, today |
| `checkin_closed` | `closed` |
| `ready` | `reviewed` (ready to teach) |
| `completed` | `done` |
| `not_completed` | `open` or `closed` after the planned end: the coach still has to close the check-in or decide; the platform never decides for the coach |

The **planned end** `ends_at` is the start plus the calculated duration of the plan (the same duration as in the plan check BR8).

**Automatic completion.** A `reviewed` session becomes `done` 15 minutes after its planned end. There is no scheduler: the backend applies it with one UPDATE when the coach's sessions are read (the list, one session, and every endpoint that answers with a session). Sessions still `open` or `closed` after the end are never changed (`not_completed`); the platform never decides for the coach.

---

## GET /api/v1/sessions

### Query parameters

| Name | Type | Required | Rules | Description |
|---|---|---|---|---|
| `scope` | enum | no | `upcoming` (default), `past` | `upcoming`: not `done` and the planned end still ahead, soonest first (the first one is the next session). `past`: `done` or the planned end has passed, latest first |
| `limit`, `offset` | integer | no | 1–100, ≥ 0 | [Pagination](../strategy.md#pagination) |

### Example

```http
GET /api/v1/sessions?limit=2
```

```json
{
  "items": [
    {
      "id": 2, "group_name": "Lunch break group",
      "starts_at": "2027-01-05T17:00:00Z", "ends_at": "2027-01-05T18:18:00Z",
      "status": "reviewed", "display_status": "ready", "checkin_count": 2,
      "plan": {"id": 1, "title": "Hips and hamstrings", "status": "reviewed", "display_status": "locked",
               "duration_sec": 4680, "item_count": 18}
    },
    {
      "id": 3, "group_name": "Back care group",
      "starts_at": "2027-01-05T18:30:00Z", "ends_at": "2027-01-05T19:08:18Z",
      "status": "closed", "display_status": "checkin_closed", "checkin_count": 7,
      "plan": {"id": 2, "title": "Back care", "status": "reviewed", "display_status": "locked",
               "duration_sec": 2298, "item_count": 15}
    }
  ],
  "total": 3, "limit": 2, "offset": 0
}
```

| Status | When |
|---|---|
| 200 | A page of sessions (possibly empty) |
| 401 | No current coach |
| 422 | Unknown `scope`, invalid `limit` or `offset` |

## GET /api/v1/sessions/groups

Suggestions for the group field of the session form: the coach's group names, the most recently planned first, at most 10. Names that differ only in letter case or spaces are listed once, as written in the latest session. The group stays free text (no group table in the MVP); its history: [groups](groups.md). Parameter `q` (1–80 characters) keeps only names that contain it.

```http
GET /api/v1/sessions/groups?q=group
```

```json
["Back care group", "Lunch break group"]
```

Errors: 422 (`q` empty or longer than 80 characters).

## POST /api/v1/sessions

### Body

| Field | Type | Required | Rules |
|---|---|---|---|
| `plan_id` | integer | yes | A plan of the coach with status `reviewed` (ready or locked) |
| `group_name` | string | yes | 1–80 characters after trimming |
| `starts_at` | date-time with offset | yes | Not on a past day (studio time zone), at most 366 days ahead; a time without offset is refused |

The answer is the new session ([SessionDetail](data-models.md#sessiondetail)) with a random `checkin_token` (43 characters, not linked to any person) and the `Location` header.

```http
POST /api/v1/sessions
Content-Type: application/json

{"plan_id": 6, "group_name": "Evening flow", "starts_at": "2027-01-07T18:00:00+02:00"}
```

```json
{
  "id": 8, "group_name": "Evening flow",
  "starts_at": "2027-01-07T16:00:00Z", "ends_at": "2027-01-07T16:15:30Z",
  "status": "open", "display_status": "scheduled", "checkin_count": 0,
  "plan": {"id": 6, "title": "Ankles and calves", "status": "reviewed", "display_status": "ready",
           "duration_sec": 930, "item_count": 6},
  "checkin_token": "YzW6HfzlJQIXblAEC3gQ6PF-_UJj0kJaIoICgH6jyqY",
  "checkin_closed_at": null, "participants_present": null, "recommendation_set": "rules",
  "created_at": "2027-01-05T18:40:33Z"
}
```

| Status | When |
|---|---|
| 201 | Created |
| 409 `plan_not_ready` | The plan is a draft: `{"error": {"code": "plan_not_ready", "message": "Plan 4 is not ready; finish the plan first", ...}}` |
| 422 | Invalid body; also an unknown plan (`body.plan_id`) and a past day: `{"location": "body.starts_at", "message": "The date must not be in the past"}` |

## GET /api/v1/sessions/{session_id}

One session ([SessionDetail](data-models.md#sessiondetail)): the summary fields plus `checkin_token`, `checkin_closed_at`, `participants_present`, `recommendation_set` (the set the class uses; `rules` until the preparation is finished) and `created_at`. A session of another coach answers `404`, like one that does not exist.

```http
GET /api/v1/sessions/8
```

```json
{
  "id": 8, "group_name": "Evening flow",
  "starts_at": "2027-01-07T16:00:00Z", "ends_at": "2027-01-07T16:15:30Z",
  "status": "open", "display_status": "scheduled", "checkin_count": 0,
  "plan": {"id": 6, "title": "Ankles and calves", "status": "reviewed", "display_status": "ready",
           "duration_sec": 930, "item_count": 6},
  "checkin_token": "YzW6HfzlJQIXblAEC3gQ6PF-_UJj0kJaIoICgH6jyqY",
  "checkin_closed_at": null, "participants_present": null, "recommendation_set": "rules",
  "created_at": "2027-01-05T18:40:33Z"
}
```

| Status | When |
|---|---|
| 200 | The session |
| 404 | Unknown session or another coach's |

## PATCH /api/v1/sessions/{session_id}

Only the fields sent change; `null` is refused (every field of a session is required). Sending nothing changes nothing.

| Field | When it can change |
|---|---|
| `plan_id` | While `open`; the new plan must be ready (`409 plan_not_ready`) |
| `group_name` | While `open` |
| `starts_at` | While `open`; not on a past day; after the first check-in only within the same day (`409 session_date_fixed`) |
| `participants_present` | Only while `closed` (1–200). A changed number recalculates all recommendations in the same transaction; the old ones and their decisions are deleted (T10). If the coach has decided any of them, the request needs `confirm_recalculation: true`, else 409 `decisions_exist`. The same number changes nothing |
| `confirm_recalculation` | Not stored: the coach confirmed that the decisions are deleted (default `false`) |

```http
PATCH /api/v1/sessions/8
Content-Type: application/json

{"starts_at": "2027-01-07T18:30:00+02:00"}
```

The answer is the whole session after the change (shortened):

```json
{"id": 8, "group_name": "Evening flow", "starts_at": "2027-01-07T16:30:00Z", "status": "open", "display_status": "scheduled", "checkin_count": 0}
```

The same change of session 4, which already has check-ins and is planned for another day:

```json
{"error": {"code": "session_date_fixed",
           "message": "Session 4 already has check-ins: its date is fixed, only the time on the same day can change",
           "request_id": "969b9b2241a247fb947354dcf7d17ee5"}}
```

| Status | When |
|---|---|
| 200 | The session after the change |
| 404 | Unknown session or another coach's |
| 409 | `session_not_editable` (the status does not allow the change), `session_date_fixed`, `plan_not_ready`, `decisions_exist` (a new number of people would delete the decisions; send `confirm_recalculation: true`) |
| 422 | Invalid value, `null`, unknown plan |

## DELETE /api/v1/sessions/{session_id}

Only while `open` and nobody has checked in. Later the session is class history (check-ins, recommendations, KPIs).

```http
DELETE /api/v1/sessions/8
```

| Status | When |
|---|---|
| 204 | Deleted (no body) |
| 404 | Unknown session or another coach's |
| 409 `session_has_checkins` | `Session 4 already has check-ins and cannot be deleted` |
| 409 `session_not_editable` | `Session 8 cannot be deleted: its check-in is closed (class history)` |

## POST /api/v1/sessions/{session_id}/close

Closes the check-in: `open` → `closed`, with the number of participants present (US3.5). From now on new check-ins are refused and the plan of the session is locked. The recommendations are calculated and saved in the same transaction (T2), so a closed session always has its recommendations ([GET …/recommendations](#get-apiv1sessionssession_idrecommendations)).

| Field | Type | Required | Rules |
|---|---|---|---|
| `participants_present` | integer | yes | 1–200. Fewer than the check-ins is allowed: the shares are then counted from the check-ins and the coach sees a warning ([summary](#get-apiv1sessionssession_idcheckinssummary)) |

```http
POST /api/v1/sessions/8/close
Content-Type: application/json

{"participants_present": 6}
```

The answer is the session after the change:

```json
{
  "id": 8, "group_name": "Evening flow",
  "starts_at": "2027-01-07T16:00:00Z", "ends_at": "2027-01-07T16:15:30Z",
  "status": "closed", "display_status": "checkin_closed", "checkin_count": 5,
  "plan": {"id": 6, "title": "Ankles and calves", "status": "reviewed", "display_status": "locked",
           "duration_sec": 930, "item_count": 6},
  "checkin_token": "YzW6HfzlJQIXblAEC3gQ6PF-_UJj0kJaIoICgH6jyqY",
  "checkin_closed_at": "2027-01-07T15:52:10Z", "participants_present": 6, "recommendation_set": "rules",
  "created_at": "2027-01-05T18:40:33Z"
}
```

| Status | When |
|---|---|
| 200 | Closed |
| 404 | Unknown session or another coach's |
| 409 `checkin_closed` | Already closed |
| 409 `plan_not_ready` | The plan was edited after the session was created and is not ready again: finish the plan first (also `completed` is refused) |
| 422 | Missing or out-of-range `participants_present` |

## GET /api/v1/sessions/{session_id}/checkins/count

The live counter of the session screen and the full-screen QR: only the number of check-ins and the status, never the answers.

```http
GET /api/v1/sessions/4/checkins/count
```

```json
{"count": 2, "status": "open"}
```

Errors: 404 `not_found` (unknown session or another coach's).

**Polling, not SSE or WebSocket**. The coach's screen asks every 5 seconds while it is open and the browser tab is visible, and stops when the status is no longer `open`; on a network error it keeps the last number and asks again. A class has at most 30 check-ins, so a 5-second delay is enough; polling works through every proxy, needs no open connection per screen and no extra server code. The per-coach rate limit (120 requests a minute, [authentication](auth.md#rate-limits)) leaves room for these 12 requests a minute.

## GET /api/v1/sessions/{session_id}/checkins/summary

Aggregated answers (US3.4): counts only, never a single check-in. Every body part of the check-in form is listed, also with 0. Errors: 404 `not_found`.

```http
GET /api/v1/sessions/3/checkins/summary
```

```json
{
  "session_id": 3, "status": "closed",
  "checkin_count": 7, "participants_present": 5,
  "base_count": 7, "checkins_exceed_present": true,
  "low_energy_count": 0, "poor_sleep_count": 0,
  "discomfort": [
    {"body_area_id": 1, "code": "head_neck", "name": "Head and neck", "count": 0},
    {"body_area_id": 2, "code": "shoulder_girdle", "name": "Shoulder girdle", "count": 0},
    {"body_area_id": 4, "code": "wrists_hands", "name": "Wrists and hands", "count": 0},
    {"body_area_id": 6, "code": "lower_back", "name": "Lower back", "count": 3},
    {"body_area_id": 8, "code": "pelvis_hips", "name": "Pelvis and hips", "count": 0},
    {"body_area_id": 9, "code": "knee", "name": "Knee", "count": 0},
    {"body_area_id": 10, "code": "ankle_foot", "name": "Ankle and foot", "count": 0}
  ]
}
```

`base_count` is the number the recommendations count shares from (BR9, BR10): the participants present, or the number of check-ins when it is higher (as here: 7 check-ins, 5 present, so `checkins_exceed_present` is true and the coach sees a warning) or when the number present is not entered yet. The counts come from the database views `v_checkin_summary` and `v_checkin_discomfort` (migration 0005).

## GET /api/v1/sessions/{session_id}/recommendations

The recommendations of the session (US4.1–US4.3), in class order. Query parameter `set`: `rules` (default) or `ai`, the set chosen by the agent ([below](#get--post-apiv1sessionssession_idagent)). A session without an AI set answers 404 for `set=ai`. They are calculated when the check-in is closed and again when the number of participants present changes; reading them never calculates anything. While the check-in is open, and after a class without check-ins, `items` is empty.

```http
GET /api/v1/sessions/3/recommendations
```

```json
{
  "session_id": 3, "set": "rules", "status": "closed", "base_count": 7, "checkin_count": 7,
  "most_of_main_part_affected": false,
  "items": [
    {
      "id": 8, "rule_id": 9, "form": "alternative", "is_warning": false,
      "place": {
        "plan_item_id": 209, "pair_plan_item_id": null, "phase": "main", "side": "both",
        "exercise": {"id": 66, "name": "Bow Pose – Prone – Dynamic", "is_symmetric": true},
        "reps_count": 10, "pair_reps_count": null
      },
      "candidate": {"id": 64, "name": "Thoracic Extension – Prone on Forearms – Dynamic", "is_symmetric": true},
      "candidate_reps_count": 10, "pair_candidate_reps_count": null,
      "affected_count": 3,
      "factors": [{"factor": "discomfort", "body_area_id": 6, "body_area_name": "Lower back", "count": 3}],
      "explanation": "3 of 7 participants (43%) reported discomfort in the lower back. \"Thoracic Extension – Prone on Forearms – Dynamic\" is offered next to \"Bow Pose – Prone – Dynamic\" for those who need it: no load on the lower back.",
      "explanation_source": "template",
      "decision": null
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `rule_id` | 9 = alternative (BR9, offered next to the original), 10 = replacement for the whole group (BR10), 11 = warning: no suitable candidate, general advice (BR11). The UI shows the meaning, not the code |
| `form` | `replacement` if any factor reaches 50 % of `base_count` with at least 2 people, else `alternative`; a warning keeps the form of its factors |
| `place` | One plan item, or a left/right pair of one exercise in one phase (`pair_plan_item_id`): one card and one decision for both sides |
| `candidate_reps_count` | The original's repetitions, or changed one at a time so the class stays within its target ±5 minutes for any set of decisions (both sides of a pair together, at least 1); an even number, changed two at a time, for a candidate that alternates sides |
| `factors` | All check-in factors that fire for this exercise, strongest first; `affected_count` is the highest |
| `most_of_main_part_affected` | More than half of the main-part places have a card: the coach sees a notice |
| `decision` | `accepted`, `declined` or `null` (undecided) |
| `same_as_rules`, `rules_candidate` | AI set only: whether the Rules set has the same exercise at this place, and if not, which one |
| `agent` | AI set only: `wish`, `wish_answer` (what the agent did for the wish, or that nothing allowed fits it) and `notes` (hints that change nothing) |

How a candidate is chosen (rules 9–11 of the database `rule` table, the source of truth): a direct neighbour in the library graphs (a family member, or a direct regression; never a harder version or a higher difficulty), active, sharing a main muscle, not already in the plan or proposed above, asymmetric for a one-side item or a pair. It is easier in everything that was reported: a lower load on the sore body part; with low energy or poor sleep no difficulty 3 and no balance pose. Of these the first in this order is taken: the goal (the first main muscle of the original, else the second, …), the difficulty (medium for a medium or hard original, easy only if there is no other), the same mode (for a static exercise only when an earlier exercise of the plan works this muscle dynamically, otherwise dynamic first), more shared main muscles, own family, symmetric for symmetric and one-sided for one-sided, the same starting pose (else the pose of the exercise planned right before it in the class), a lower load on the reported parts, fewer repetition changes, the name. The candidate keeps the plan rules BR2–BR6 whatever the coach decides on the other cards (alternatives are not counted for BR5) and never adds a factor the original does not trigger.

**Not paginated.** At most one card per place of the plan, so the list is bounded by the plan size (about 20 items); the pagination rule of the other lists is for lists that grow with use.

| Error | When |
|---|---|
| 404 `not_found` | The session does not exist or belongs to another coach |

## POST / DELETE /api/v1/sessions/{session_id}/recommendations/{recommendation_id}/decision

The coach's decision on one card (US5.1), only while the session is `closed`. Both answer `200` with the whole list of the set that the card belongs to ([GET …/recommendations](#get-apiv1sessionssession_idrecommendations)), as after any change.

```http
POST /api/v1/sessions/3/recommendations/8/decision
Content-Type: application/json

{"decision": "accepted"}
```

```json
{
  "session_id": 3, "set": "rules", "status": "closed", "base_count": 7,
  "items": [{"id": 8, "rule_id": 9, "form": "alternative", "decision": "accepted", "...": "RecommendationCard"}]
}
```

| `decision` | Card | Meaning |
|---|---|---|
| `accepted` | replacement, alternative | The concrete plan of the session uses the candidate (replacement) or shows it next to the original (alternative); the plan itself never changes |
| `accepted` | warning | "Remind in class": the class view shows the general advice at the exercise |
| `declined` | any | "Skip": the original stays |

`DELETE` on the same path is **Undo**: the card is undecided again. Without a decision it changes nothing. A decision is never changed in place: Undo, then decide again.

| Error | When |
|---|---|
| 404 `not_found` | Unknown session or a recommendation of another session |
| 409 `already_decided` | The card has a decision: undo it first |
| 409 `session_not_editable` | The session is not `closed`: the check-in is open, or the preparation is finished (decisions are final) |
| 422 | `decision` missing or unknown, or an unknown field |

## GET / POST /api/v1/sessions/{session_id}/agent

The recommendation agent (US4.4, US4.5): a second set of recommendations for the same places. The rules decide where a change is needed, in which form, and which exercises are allowed; the agent chooses among the allowed ones and writes the texts. The server checks its set with the same rules before it is saved. The language model gets only totals of the group, the exercises and the coach's wish.

`POST` starts a run in the background and answers `202` at once, with the same object as `GET` below (`status: "running"`, no steps yet):

```http
POST /api/v1/sessions/3/agent
Content-Type: application/json

{"wish": "Everyone stays on the mat", "confirm_replace": false}
```

| Field | Meaning |
|---|---|
| `wish` | Optional, at most 300 characters: what the agent should consider today. It is sent to an external service, so it must not name people or describe their health. It never overrides the rules |
| `confirm_replace` | A new set replaces the earlier AI set. `true`: the coach agrees to lose the decisions on it |

`GET` shows the state; the screen polls it every 2 seconds while the run is `running`:

```json
{
  "is_available": true,
  "has_set": false,
  "run": {
    "id": 5, "status": "running", "wish": "Everyone stays on the mat",
    "started_at": "2027-01-07T15:32:11Z", "finished_at": null,
    "steps": [{"tool": "get_group_report", "is_error": false}, {"tool": "get_class_plan", "is_error": false}]
  }
}
```

`is_available` is false when no language model is configured. `status`: `running`; `done` (read the set with `GET …/recommendations?set=ai`); `timeout`, `step_limit`, `error` (no new set, the Rules set works as before); `outdated` (the number present changed or the preparation was finished meanwhile).

| Error (POST) | When |
|---|---|
| 404 `not_found` | Unknown session or another coach's |
| 409 `session_not_editable` | The session is not `closed` |
| 409 `nothing_to_recommend` | The rules found no place that needs a change |
| 409 `agent_running` | A run is already working on this session |
| 409 `decisions_exist` | The present AI set has decisions; send `confirm_replace: true` |
| 422 | `wish` too long or with control characters, or an unknown field |
| 429 `too_many_requests` | More than 10 runs in an hour for one coach |
| 503 `ai_unavailable` | No language model is configured |

## POST /api/v1/sessions/{session_id}/finish-preparation

"Finish preparation" (the class starts): `closed` → `reviewed`. `recommendation_set` (`rules` by default, or `ai`) is the set the class uses. Every recommendation of this set needs a decision, warnings too; the other set does not count. Then the concrete plan of the session (the plan with the accepted replacements) is checked by BR1–BR8 once more, as a safety net. Both fields of the body are optional.

```http
POST /api/v1/sessions/3/finish-preparation
Content-Type: application/json

{"recommendation_set": "rules", "confirm_warnings": false}
```

```json
{
  "session": {"id": 3, "status": "reviewed", "...": "SessionDetail"},
  "warnings": []
}
```

`warnings` lists only what the plan itself did not have (the same rule for the same items counts as known: the coach saw it when finishing the plan). The candidates are chosen to keep the rules for any set of decisions, so the list is normally empty. With new warnings the session stays `closed` and the answer shows them; the same request with `confirm_warnings: true` ("Finish anyway") makes it `reviewed`. From then on the decisions and the number of participants present are fixed.

| Error | When |
|---|---|
| 404 `not_found` | Unknown session or another coach's |
| 409 `ai_set_missing` | `recommendation_set` is `ai`, but the session has no AI set |
| 409 `recommendations_undecided` | A card of the chosen set has no decision (`"2 recommendations have no decision yet"`) |
| 409 `session_not_editable` | The check-in is still open, or the preparation is already finished |

## GET /api/v1/sessions/{session_id}/plan

The plan of the class (US5.2) in class order: warm-up, main part, cool-down. It is the view `v_session_plan`: the plan items with the coach's accepted decisions. Opens in any session status; before the check-in is closed it is simply the plan. No participant data.

```http
GET /api/v1/sessions/3/plan
```

```json
{
  "session_id": 3,
  "status": "reviewed",
  "duration_sec": 4680,
  "items": [
    {
      "plan_item_id": 103,
      "phase": "warm_up",
      "position": 3,
      "side": "both",
      "exercise": {"id": 12, "name": "Ankle Circles – Standing", "is_symmetric": false},
      "reps_count": 20,
      "duration_sec": 120,
      "replaced_exercise": null,
      "alternatives": [
        {"exercise": {"id": 14, "name": "Ankle Flexion and Extension – Standing", "is_symmetric": true},
         "reps_count": 20, "duration_sec": 120}
      ],
      "keep_in_mind": false
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `exercise`, `reps_count`, `duration_sec` | What the class does: for an accepted replacement the candidate with its repetitions; the duration uses the done exercise |
| `replaced_exercise` | The plan's exercise when an accepted replacement took its place, else null (the UI shows no mark) |
| `alternatives` | Accepted alternatives, shown next to the original for the whole group; the duration on the item's side |
| `keep_in_mind` | An accepted warning: fewer repetitions, a smaller amplitude, a slower pace. For a left/right pair both items carry it |

`duration_sec` of the plan is the sum of the items (alternatives are done instead of, not after, the original). Errors: 404 `not_found`.

## POST /api/v1/sessions/{session_id}/finish

"Finish class" (US5.2): `reviewed` → `done`. It cannot be undone; the answer is the [SessionDetail](data-models.md#sessiondetail) with `display_status: completed`.

```http
POST /api/v1/sessions/2/finish
Content-Type: application/json

{}
```

```json
{"id": 2, "group_name": "Lunch break group", "status": "done", "display_status": "completed", "participants_present": 2, "...": "SessionDetail"}
```

A class **without check-ins** that is still `open` sends the number of people who came, `{"participants_present": 6}` (1–200): the session goes `open` → `closed` → `reviewed` → `done` in one transaction (no check-ins, so no recommendations to decide). The database trigger allows one step at a time, so these are three updates in the same transaction.

| Error | When |
|---|---|
| 404 `not_found` | Unknown session or another coach's |
| 409 `session_not_editable` | The check-in is open and people have checked in (close it and prepare first), the preparation is not finished (`closed`), or the class is already completed |
| 409 `plan_not_ready` | An open class without check-ins whose plan is not ready |
| 422 `validation_error` | `participants_present` missing for an open class without check-ins, or sent for a class that already has the number |
