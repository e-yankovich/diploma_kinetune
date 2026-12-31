# API changelog

All notable changes to the Kinetune API. Versions follow semantic versioning.

## 0.18.0 — 2026-12-30

Added (migration 0011, US4.4 and US4.5):
- `POST /sessions/{id}/agent`: asks the recommendation agent for its own set, with an optional wish of the coach; `GET` on the same path follows the run. Until a language model is configured, `POST` answers 503 `ai_unavailable`.
- `GET /sessions/{id}/recommendations?set=ai`: the AI set, with the difference from the Rules set and the answer to the wish. Without the parameter the answer is the Rules set as before; it has the new fields `set` and `agent`.
- `POST /sessions/{id}/finish-preparation`: `recommendation_set`, the set the class uses (default `rules`); the answers with a whole session (`GET /sessions/{id}` and others) name it in the new field `recommendation_set`.
- Error codes `nothing_to_recommend`, `agent_running`, `ai_set_missing` (409) and `ai_unavailable` (503); a limit of 10 runs in an hour per coach (429).

Changed:
- The class plan, the group history and the undecided count look only at the chosen set.
- A changed number of participants present deletes both sets.

Documentation (no change of behaviour):
- The specification has an example request and answer for every operation, a description of every operation, and `PUT` in the text of `403`.
- The answers of the API are compared with the specification in the tests (contract tests).

## 0.17.0 — 2026-12-29

Changed (migration 0010; no field added or removed):
- `GET /sessions/{id}/recommendations`: the candidate keeps the goal of the exercise and is a little easier, not the easiest one (BR11). The template `explanation` gives the reason in the same order: target muscle, difficulty, load on the reported body parts.
- `GET /exercises/{id}`: main `muscles` come in the order of the goals, the first is the main one (before: by name).

## 0.16.0 — 2026-12-28

Changed (migration 0008):
- **Breaking:** `side: both` of an asymmetric exercise means alternating sides. `reps_count` of the item (and `candidate_reps_count` of a recommendation) is the total of both sides, not per side, and `duration_sec` is no longer doubled. Existing plans were converted: 10 per side became 20 in total, the durations are the same.
- `POST` and `PATCH /plans/{id}/items`: an odd `reps_count` for alternating sides answers 422 at `body.reps_count`.
- `PATCH /plans/{id}/items/{item_id}` with only `side`: `both` to `left`/`right` gives each side half of the repetitions, `left`/`right` to `both` doubles them.
- Plan check BR5 (`GET /plans/{id}/check`, `POST /plans/{id}/finish`) and the recommendations: static exercises may be up to 65 % of the main part instead of 40 % (migration 0009).

Added:
- `GET /sessions/{id}/recommendations`: `is_symmetric` of the original and of the candidate.

## 0.15.0 — 2026-12-28

Added:
- `GET /api/v1/groups`: the coach's groups, the most recently used first, with the number of completed classes, the latest completed class and the next planned session; paginated.

## 0.14.0 — 2026-12-28

Added (group history, US6.2 without feedback ratings):
- `GET /api/v1/groups/summary`: completed classes of a group, participants per class, share of check-ins, and in how many of the latest 10 classes with check-ins each factor was reported.
- `GET /api/v1/groups/sessions`: the completed classes, latest first, with counts and accepted recommendations; paginated.

Changed:
- `GET /api/v1/sessions/groups` lists names that differ only in letter case or spaces once, as written in the latest session.

## 0.13.0 — 2026-12-18

Added (class view and "Finish class", US5.2):
- `GET /api/v1/sessions/{session_id}/plan`: the plan of the class with the coach's decisions (view `v_session_plan`), in any session status: an accepted replacement takes the place of its item (`replaced_exercise` names the original), accepted alternatives are listed next to the original with their repetitions and duration, an accepted warning sets `keep_in_mind`. No participant data.
- `POST /api/v1/sessions/{session_id}/finish`: "Finish class", `reviewed` → `done`, cannot be undone. A class without check-ins that is still open sends `participants_present` and goes `open` → `closed` → `reviewed` → `done` in one transaction. Errors `409 session_not_editable` (check-ins but the check-in open, preparation not finished, already completed), `422` for a missing or unneeded `participants_present`.

Changed:
- Reading the coach's sessions (`GET /sessions`, `GET /sessions/{id}` and the endpoints that return a session) first completes every `reviewed` session whose planned end was more than 15 minutes ago (`done`). Sessions still `open` or `closed` are never changed.

## 0.12.0 — 2026-12-18

Added (decisions and "Finish preparation", US5.1):
- `POST /api/v1/sessions/{session_id}/recommendations/{recommendation_id}/decision` (`accepted` / `declined`) and `DELETE` on the same path (Undo); both answer the whole list of recommendations. Errors `409 already_decided`, `409 session_not_editable` outside `closed`.
- `POST /api/v1/sessions/{session_id}/finish-preparation`: closed → reviewed when every recommendation has a decision (`409 recommendations_undecided`); the concrete session plan is checked by BR1–BR8 again and new warnings need `confirm_warnings: true`.

Changed:
- **Breaking:** `PATCH /api/v1/sessions/{session_id}` with a new `participants_present` answers `409 decisions_exist` when the coach has decided any recommendation, unless `confirm_recalculation: true` is sent.

## 0.11.0 — 2026-12-18

Added (recommendations, US4.1–US4.3):
- `GET /api/v1/sessions/{session_id}/recommendations`: the recommendations BR9–BR11 of a session in class order, with their factors, the candidate and its repetitions, the template explanation and the decision; `most_of_main_part_affected` for the notice.

Changed:
- `POST /api/v1/sessions/{session_id}/close` calculates and saves the recommendations in the same transaction.
- `PATCH /api/v1/sessions/{session_id}` with a new `participants_present` recalculates all recommendations; the old ones and their decisions are deleted.

Changed (no change of the specification):
- The development fallback `DEV_COACH_ID` is removed: a coach request without the session cookie answers `401` in every environment, the local one too. The frontend now has a login page.
- Plan check BR6 (`GET /plans/{id}/check`, `POST /plans/{id}/finish`): only "none follows" is reported now; a compensating exercise more than five items later is no longer a warning. The message reads `"…" needs a compensating exercise later in the class, but none follows. Options: ….` (rule texts updated by database migration 0007).

## 0.10.0 — 2026-12-16

Added (coach Settings and rate limits):
- `PATCH /api/v1/auth/me`: change the display name.
- `PUT /api/v1/auth/me/password`: change the password (current one required, 10–256 characters); other sessions are logged out, this browser gets a new cookie.
- Error `429 too_many_requests` with `Retry-After`: 120 coach requests per account a minute; 5 failed logins (or wrong current passwords) per e-mail in 15 minutes.

Changed:
- The token's `iat` has microseconds, so a session opened in the same second as a password change is also logged out.

## 0.9.0 — 2026-12-16

Added (coach login, NFR5):
- `POST /api/v1/auth/login`: e-mail and password; sets the `HttpOnly`, `SameSite=Strict` cookie `kinetune_session` (JWT, 7 days). Error `401 invalid_credentials` ("Wrong email or password").
- `POST /api/v1/auth/logout` (`204`, removes the cookie) and `GET /api/v1/auth/me` (the logged-in coach).
- Error `403 origin_not_allowed`: a `POST`, `PATCH` or `DELETE` sent by a page of another site.

Changed:
- **Breaking:** the security scheme `bearerAuth` is replaced by `cookieAuth`; the `Authorization` header is not used.
- **Breaking:** the exercise library (`/exercises`, `/exercises/{id}`, `/families`, `/body-areas`) needs a coach login.
- A token issued before the last password change, or of an inactive account, answers `401`.

## 0.8.0 — 2026-12-16

Added (plan picker of New session, US3.1):
- `GET /api/v1/plans`: query parameter `schedulable=true` lists only the plans a session can use (status `reviewed`, ready or locked).

## 0.7.0 — 2026-12-15

Added (public check-in, US3.2, US3.3):
- `GET /api/v1/checkin/{token}`: the participant's form (coach name, start, body parts in English and Russian, `open` or `closed`). Public.
- `POST /api/v1/checkin/{token}`: one anonymous check-in, `204`. At most 30 per session. Public.
- Error `409 checkin_full`; `409 checkin_closed` also for the public form (without the session id).

## 0.6.0 — 2026-12-15

Added (sessions, US3.1, US3.4, US3.5):
- `GET /api/v1/sessions` (`scope` upcoming / past, paginated), `GET /api/v1/sessions/{session_id}`, `GET /api/v1/sessions/groups` (group name suggestions).
- `POST /api/v1/sessions`, `PATCH` and `DELETE /api/v1/sessions/{session_id}`: create, change and delete a session, with the life cycle rules of migration 0006.
- `POST /api/v1/sessions/{session_id}/close`: close the check-in with the number of participants present.
- `GET /api/v1/sessions/{session_id}/checkins/count` (live counter) and `GET /api/v1/sessions/{session_id}/checkins/summary` (aggregated answers only).
- Errors `409 plan_not_ready`, `409 session_not_editable`, `409 session_date_fixed`, `409 session_has_checkins`, `409 checkin_closed`.

## 0.5.0 — 2026-12-15

Added (plan check, US2.2):
- `GET /api/v1/plans/{plan_id}/check`: the warnings of the training rules BR1–BR8, each with `rule_id`, a message for the coach and the items it is about. Read only.
- `POST /api/v1/plans/{plan_id}/finish`: runs the check; no warnings → ready (`reviewed`); warnings → `completed` until `confirm_warnings: true` ("Finish anyway").
- Error `409 target_duration_missing`.

## 0.4.0 — 2026-12-15

Added (plan builder, US2.1):
- `POST /api/v1/plans`, `PATCH /api/v1/plans/{plan_id}`: create a plan, change title, notes or target duration.
- `POST /api/v1/plans/{plan_id}/items`, `PATCH` and `DELETE /api/v1/plans/{plan_id}/items/{item_id}`: add, change (reps, side), move and remove items. One side of an asymmetric exercise adds the other side right after it. Every write answers with the whole plan.
- `POST /api/v1/plans/{plan_id}/copies`: copy a plan (also a locked one) into a new draft.
- Plan field `version`, the `ETag` header and optimistic locking with `If-Match` (`412 plan_changed`).
- Errors `409 plan_locked`, `409 conflict` (a database rule), `412 plan_changed`; `422` also for request bodies.

## 0.3.0 — 2026-12-15

Added:
- `GET /api/v1/plans`: the current coach's plans, paginated, with search (`q`), filter `display_status` (`draft`, `ready`, `locked`), sorting (`recently_used`, `last_edited`, `title`, `duration`) and calculated fields (`duration_sec`, `item_count`, `used_count`, `last_used_at`, `is_locked`).
- `GET /api/v1/plans/{plan_id}`: one plan with its items in class order; a plan of another coach answers `404`.
- Security scheme `bearerAuth` on every coach operation, and the error `401 unauthorized`. Until login is built, a development stub acts as the coach named by `DEV_COACH_ID` ([plans → authentication](reference/plans.md#authentication)).

## 0.2.0 — 2026-12-14

**Breaking** (allowed before 1.0.0, see [versioning](strategy.md#versioning)):
- `GET /api/v1/exercises` returns a page instead of an array: `{ "items": [...], "total": N, "limit": 20, "offset": 0 }`. Without `limit` it returns the first 20 exercises, not all of them. Clients read `items` and ask for more with `offset` ([pagination](strategy.md#pagination)).
- `exercise_count` in `GET /api/v1/families` counts only active exercises (it counted inactive ones too), so it matches the list that the family opens.

Added:
- `GET /api/v1/exercises`: parameters `limit`, `offset` and `body_area_id` (exercises that load a joint of the body area).
- `GET /api/v1/families`: field `first_exercises` (the first 3 active exercises by name).
- `GET /api/v1/body-areas`: the 10 body areas with their number of joints.

## 0.1.0 — 2026-11-25

Added:
- `GET /api/v1/exercises` with filters (`q`, `mode`, `starting_pose`, `difficulty`, `family_id`, `include_inactive`) and sorting.
- `GET /api/v1/exercises/{exercise_id}` with joints, muscles, compensations, variations (with level), regressions and progressions.
- `GET /api/v1/families`.
- `GET /health`.
- One error format for all errors; `X-Request-ID` header on every response.
