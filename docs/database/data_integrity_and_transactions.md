# Kinetune — Data Integrity and Transactions

DBMS: PostgreSQL 18 · Backend: FastAPI + SQLAlchemy · Migrations: Alembic

Rule IDs (DQ01–DQ42) refer to §6 of the data dictionary.

---

## 1. Principles

1. **The database protects its own data.** Every rule that can be written as a constraint or trigger lives in the database, not only in the API. Bad data is then rejected even if it comes from a bug, a manual SQL session or a seed script.
2. **Defence in depth.** The same rule is often checked twice: in the API first (to give the user a clear message) and in the database (as the final guarantee).
3. **Short transactions.** A transaction contains only database work. Slow external calls (the LLM) are never made while a transaction is open.
4. **All or nothing.** A business operation that touches several rows (e.g. a check-in with its discomfort areas) is one transaction: either all rows are saved or none.

---

## 2. Data integrity

### 2.1 Levels and mechanisms

| Integrity type | What it guarantees | Mechanism in Kinetune | Examples |
|---|---|---|---|
| **Entity** | Every row is uniquely identifiable | `PRIMARY KEY` on every table: identity surrogate keys, or composite keys in junction tables | `exercise.id`; (`exercise_id`, `muscle_id`) in `exercise_muscle` |
| **Domain** | Each value is of the right type and in the allowed range | Data types, `NOT NULL`, `CHECK`, PostgreSQL `ENUM` types | `energy_level` and `phase` enums; `rating BETWEEN 1 AND 5`; `email = lower(email)` |
| **Uniqueness** | No duplicates where the business forbids them | `UNIQUE` constraints and unique indexes | `exercise.name`; `session.checkin_token`; (`plan_id`, `phase`, `position`) |
| **Referential** | No reference points to a missing row | `FOREIGN KEY` with an explicit `ON DELETE` rule (`RESTRICT`, `CASCADE`, `SET NULL`) | A check-in cannot reference a non-existent session; deleting a session cascades to its check-ins |
| **Row-level business rules** | Columns of one row agree with each other | Multi-column `CHECK` | `is_warning = (candidate_exercise_id IS NULL)`; `(status = 'open') = (checkin_closed_at IS NULL)` |
| **Cross-table business rules** | Rows in different tables agree | Triggers (`BEFORE INSERT/UPDATE`), which raise an error and roll back the statement | A recommendation's plan item belongs to the session's plan (DQ01) |
| **Library / seed quality** | Reference data is complete and sensible | Check queries run after every import and in tests; the import fails if any returns rows | Every body area has a muscle or joint (DQ10); no progression cycles (DQ12) |

### 2.2 Constraints (declarative)

Declared in `db/01_schema.sql` (migration 0001) plus the password-hash check (`05_password_policy.sql`, migration 0004); the full list per column is in the data dictionary (§4). Every constraint has an explicit name (`pk_`, `fk_`, `uq_`, `ck_` prefix), so error messages say which rule was broken. Summary (counted in the database catalog at migration 0004):

| Constraint type | Count (approx.) | Notes |
|---|---|---|
| PRIMARY KEY | 24 | One per table |
| FOREIGN KEY | 31 | Every FK has `ON DELETE` set explicitly (dictionary §5). No FK is left with the implicit default. |
| UNIQUE | 10 + 1 unique index | Names, codes, e-mail, family name, check-in token, plan item position; unique index `uq_exercise_relation_pair_type`: at most one edge of each type per pair, so no progressions in both directions (DQ36) |
| CHECK | 30 | Ranges (1–5, 1–3, `> 0`), formats (regex on codes, argon2id hash), cross-column rules |
| NOT NULL | most columns | NULL is allowed only where "unknown / not applicable" is a real state (e.g. `participants_present` while the check-in is open, `target_duration_min` of a draft plan) |

**Deferrable uniqueness.** The constraint UQ (`plan_id`, `phase`, `position`) is declared `DEFERRABLE INITIALLY DEFERRED`. Reordering exercises (swapping positions 2 and 3) would otherwise violate it in the middle of the transaction. With a deferred constraint, uniqueness is checked once, at `COMMIT`.

**Soft delete instead of delete.** Exercises and users are deactivated (`is_active = false`), not deleted, because plans, sessions and recommendations refer to them. `ON DELETE RESTRICT` makes this the only option: an attempt to delete a referenced exercise fails.

### 2.3 Triggers (procedural)

Rules that need data from another table, or from the row's previous state, cannot be written as `CHECK`. They are triggers written in PL/pgSQL (`db/02_triggers.sql`: 18 triggers, plus the helper functions `has_role(user_id, role_code)` and `plan_is_locked(plan_id)`; `db/07_lifecycle_rules.sql`, migration 0006: 6 more triggers and the new plan lock). Every trigger raises an exception with a clear message and SQLSTATE `P0001` (or `23514` for check-like violations), so the API can map it to an HTTP 409/422 answer.

| Trigger (table, timing) | Rule | DQ |
|---|---|---|
| `trg_checkin_session_open`, `trg_checkin_discomfort_session_open` (BEFORE INSERT) | Accept only while the session is `open`. Takes a `FOR SHARE` lock on the session row (see §3.4). | DQ03 |
| `trg_feedback_session_closed` (`feedback`; BEFORE INSERT) | Accept only when the session is `closed` or `done` | — |
| `trg_session_status` (`session`; BEFORE INSERT/UPDATE) | A new session starts as `open`; only forward transitions open → closed → reviewed → done. `reviewed` only when every recommendation of the chosen set has a decision (0011), and with the AI set only if there is one. Sets `checkin_closed_at` when the session is closed. (`participants_present` from `closed` on is a CHECK, DQ05.) | DQ04, DQ32 |
| `trg_session_plan_reviewed` (`session`; BEFORE INSERT/UPDATE of `plan_id`) | A session is created only from a `reviewed` plan. Locks the plan row `FOR SHARE` (§3.4). | DQ30 |
| `trg_session_owner` (`session`; BEFORE INSERT/UPDATE) | The session's coach owns the plan and holds the `coach` role | DQ08, DQ21 |
| `trg_plan_owner` (`plan`; BEFORE INSERT/UPDATE) | The plan's owner holds the `coach` role | DQ21 |
| `trg_plan_status` (`plan`; BEFORE INSERT/UPDATE) | A new plan starts as `draft`; draft → completed → reviewed, or back to `draft`; any changed field (title, notes, target, owner) moves the plan back to `draft`; a locked plan (a closed check-in, 0006) cannot change at all (`updated_at` alone is not a change) | DQ29, DQ31 |
| `trg_plan_item_guard` (`plan_item`; BEFORE INSERT/UPDATE/DELETE) | Rejects any item change of a locked plan; otherwise moves a completed/reviewed plan back to `draft`. Locks the plan row `FOR UPDATE` (§3.4). | DQ29, DQ31 |
| `trg_session_close_plan_reviewed` (`session`; BEFORE UPDATE of `status`, open → closed; 0006) | The check-in is closed only while the plan is `reviewed`. Locks the plan row `FOR SHARE` (§3.4). | DQ37 |
| `trg_session_edit_guard` (`session`; BEFORE UPDATE of `plan_id`, `group_name`, `starts_at`, `participants_present`; 0006) | Plan, group, date and time change only while `open`; after the first check-in the date is fixed (same day, Europe/Vilnius). `participants_present` is entered when the check-in is closed and changes only while `closed`. | DQ38, DQ39 |
| `trg_session_delete_guard` (`session`; BEFORE DELETE; 0006) | Only an `open` session without check-ins can be deleted | DQ40 |
| `trg_recommendation_delete_guard` (`recommendation`), `trg_decision_delete_guard` (`recommendation_decision`) (BEFORE DELETE; 0006) | Delete (Undo, recalculation) only while the session is `closed`. Locks the session row `FOR SHARE` (§3.4). | DQ41 |
| `trg_app_user_password_changed` (`app_user`; BEFORE INSERT/UPDATE of `password_hash`, `password_changed_at`; 0006) | Sets `password_changed_at` on insert and on every password change; ignores a value written directly | DQ42 |
| `trg_plan_item_side` (`plan_item`; BEFORE INSERT/UPDATE) | A symmetric exercise has `side = 'both'`; alternating sides have an even number of repetitions (0008) | DQ25, DQ45 |
| `trg_recommendation_alternating_reps` (`recommendation`; BEFORE INSERT/UPDATE, 0008) | A candidate that alternates sides has an even number of repetitions | DQ45 |
| `trg_session_recommendation_set` (`session`; BEFORE INSERT/UPDATE of `recommendation_set`, 0011) | The chosen set changes only while the session is `closed` | DQ46 |
| `trg_plan_set_updated_at` (`plan`; BEFORE UPDATE), `trg_plan_touch_from_item` (`plan_item`; AFTER INSERT/UPDATE/DELETE) | Keep `plan.updated_at` current | — |
| `trg_recommendation_consistency` (`recommendation`; BEFORE INSERT) | The plan item belongs to the session's plan; the candidate differs from the original exercise | DQ01, DQ02 |
| `trg_decision_time` (`recommendation_decision`; BEFORE INSERT) | `decided_at` ≥ the recommendation's `created_at` | DQ07 |
| `trg_decision_single_replacement` (`recommendation_decision`; BEFORE INSERT/UPDATE) | At most one accepted replacement per plan item and session within a set (0011). Locks the plan item row (§3.4). | DQ33 |
| `trg_last_admin_role` (`user_role`; BEFORE DELETE), `trg_last_admin_deactivate` (`app_user`; BEFORE UPDATE of `is_active`) | The last active admin cannot lose the role or be deactivated | DQ22 |
| `trg_granted_by_admin` (`user_role`; BEFORE INSERT) | `granted_by` (if set) holds the `admin` role | DQ23 |

### 2.4 Application-level validation

The API (Pydantic models) validates every request before it reaches the database: types, ranges, e-mail format, required fields. This gives the user a clear message early. The rules that exist **only** in the application are the ones that depend on a workflow, not on stored data:

- New plan items and candidates use active exercises only (DQ16).
- Recommendations are created only after the check-in is closed (DQ06). This is guaranteed by the order of steps in one transaction (§3.3).
- Positions in a phase are kept continuous (DQ13). The API renumbers them when an item is removed.
- The plan checks BR1–BR8 produce **warnings** for the coach, not errors (thesis 2.5: the coach decides). They are therefore not database constraints. The database only enforces that the check happens in the right order (plan status, session status; §2.7).
- The BR1–BR8 check is one backend function over a list of items. It runs on the blueprint (`v_plan_item`) before the plan becomes `reviewed`, and on the concrete plan of a session (`v_session_plan`) before the session becomes `reviewed`.

### 2.5 Check queries

The rules that concern the library or the data as a whole (DQ09–DQ17, DQ24, DQ26–DQ28, DQ34, DQ35, and the data check of DQ37) are SQL queries stored in `db/checks/`. Each query returns the rows that **violate** the rule, so an empty result means the rule holds. They run:

- at the end of every library/seed import, **inside the import transaction**: if any error-level check returns rows, the whole import is rolled back (§3.6);
- in the automated tests (CI);
- before the pilot, as part of the release checklist.

Warning-level checks (DQ11, DQ13, DQ15, DQ16, DQ17, DQ28, DQ35) are reported but do not fail the import. The expected result on the test data is listed in `test_data.md` §2.6.

### 2.6 Integrity of personal data

- Passwords are stored only as argon2id hashes (`app_user.password_hash`).
- Participants are anonymous: no table has a column for their name, contact, IP address or device id (DQ20). A test scans column names in `information_schema` for forbidden patterns (`ip`, `phone`, `device`, …).
- Deleting a session deletes all data collected for it in one statement (cascade to `checkin`, `checkin_discomfort`, `feedback`, `recommendation`, `recommendation_decision`). Since 0006 only an `open` session without check-ins can be deleted (DQ40): a class that took place stays in the history, and its check-ins carry no personal data.
- A password change sets `app_user.password_changed_at` (DQ42); login tokens issued earlier are rejected by the backend.

### 2.7 Plan and session model

**Blueprint and concrete plan.** A *plan* is a blueprint built by the coach. A *session* is the concrete plan of one class: the blueprint, plus the coach's decisions on this session's recommendations, plus metadata (time, group, check-ins, attendance). Nothing from the plan is copied into the session. The concrete plan is calculated by the view `v_session_plan`:

| Recommendation (accepted) | Effect on the concrete plan |
|---|---|
| Replacement (BR10) | The item's exercise is swapped for the candidate |
| Alternative (BR9) | Shown next to the original; the item keeps its exercise |
| Warning (BR11) | No change (general advice only) |

Declined and undecided recommendations change nothing. At most one replacement per item and session can be accepted (DQ33), so every item has exactly one effective exercise. Durations come from one function, `item_duration_sec()`, for both lists.

**The same check runs twice.** The BR1–BR8 check is run on the blueprint (plan review) and again on the concrete plan after the decisions (session review). The statuses record these two reviews:

```text
plan:     draft ──► completed ──► reviewed           (any change ──► draft)
                                     │
                                     ▼  session created (the plan can still be edited)
session:  open ──► closed ──► reviewed ──► done
                    │            ▲
                    │            └ every recommendation decided (DQ32)
                    └ plan reviewed (DQ37), plan now locked (DQ31),
                      recommendations generated (T2)
```

**Protection of past sessions (plan lock).** If a session's plan could still change, the concrete plan of that session would change afterwards: its items, durations and the targets of its recommendations. Therefore:

1. A session can be created only from a `reviewed` plan (DQ30).
2. While the check-in is open, the coach may still edit the plan (it goes back to `draft`). Open and future sessions use the latest version. The check-in can be closed only when the plan is `reviewed` again (DQ37).
3. When the check-in of any session that uses the plan is closed, the plan is **locked** (DQ31) for ever: no item can be inserted, changed or deleted, and no plan field (title, notes, target duration, status) can change. Recommendations are calculated from it at that moment, so their targets stay valid.
4. To change a locked plan, the coach duplicates it (`duplicate_plan()`, T9) and edits the copy, which starts as a new `draft`. New sessions can still use the locked plan or the copy.

The lock is calculated (`plan_is_locked()` = a session of the plan has left `open`), not stored, so it cannot get out of step with the sessions. Before migration 0006 any session locked its plan; the decision of 10 Dec 2026 moved the lock to the closed check-in.

**Sessions after the check-in** (0006). From `closed` on, the plan, group, date and time of a session are fixed (DQ38), and a session with check-ins cannot be deleted (DQ40). While `closed` the coach may change the number of participants present (DQ39) and undo decisions (DQ41); from `reviewed` on ("Finish preparation") both are final.

**What is not protected (by design).** The concrete plan reads exercise data (`rep_duration_sec`, `is_symmetric`, `mode`) from the current library. If the author edits an exercise, the calculated values of old plans and sessions follow. The library is the single source of exercise data.

---

## 3. Transactions

### 3.1 General settings

| Setting | Value | Reason |
|---|---|---|
| Isolation level | `READ COMMITTED` (PostgreSQL default) | Enough for this workload. The few places where two users can conflict are protected by explicit row locks or by constraints (§3.4). `SERIALIZABLE` would add retry handling to every request with no benefit at this scale. |
| Transaction scope | One transaction per API request (unit of work). Repositories never commit; the service commits once at the end of the business operation. On any exception nothing is committed and the session rolls back when it closes. | A request is one business operation, so it is atomic |
| Autocommit | Off in the application | Prevents half-finished multi-row writes |
| `statement_timeout` | 5 s for the application role | No runaway query can hold locks for long |
| `idle_in_transaction_session_timeout` | 10 s | A forgotten open transaction cannot block others |
| `lock_timeout` | 2 s | A request waiting for a lock fails fast with a clear error instead of hanging |
| Durability | `synchronous_commit = on` (default) | A committed check-in or decision survives a server crash (WAL) |
| Retries | Not automatic in the prototype: `40001` (serialization failure) and `40P01` (deadlock) answer `503` "try again", and the client repeats the request | The transaction is rolled back completely, so repeating is safe; with one coach these errors are very unlikely |

**Lock order.** Every transaction that locks several rows locks them in the same order: `session` → `plan` → `plan_item` → `recommendation`. This prevents deadlocks.

### 3.2 Key transactions

Each operation below is one transaction (`BEGIN … COMMIT`). If any statement fails, everything is rolled back.

#### T1 — Participant submits a check-in (US3.3)

```sql
BEGIN;
  -- trigger trg_checkin_session_open:
  --   SELECT status FROM session WHERE id = :sid FOR SHARE;  -- must be 'open'
  INSERT INTO checkin (session_id, energy, poor_sleep, language)
  VALUES (:sid, :energy, :poor_sleep, :lang)
  RETURNING id;
  INSERT INTO checkin_discomfort (checkin_id, body_area_id)
  VALUES (:cid, :area1), (:cid, :area2);
COMMIT;
```

- Atomicity: a check-in is never saved without its discomfort areas, or the other way round.
- The session is found by `checkin_token`. An unknown token returns 404 before the transaction starts.

#### T2 — Coach closes the check-in and recommendations are generated (US3.2, US4.1)

```sql
BEGIN;
  UPDATE session
     SET status = 'closed',                -- trigger sets checkin_closed_at
         participants_present = :present   -- required to close (DQ05)
   WHERE id = :sid AND status = 'open'
  RETURNING id;                            -- 0 rows -> already closed: stop, return current state
  -- trigger trg_session_close_plan_reviewed: plan must be 'reviewed' (DQ37),
  --   locks the plan row FOR SHARE; from now on the plan is locked (DQ31)
  -- read check-in aggregates (now stable: no new check-ins can arrive, §3.4)
  -- run rules BR9–BR11 in the backend: one graph step from the original
  INSERT INTO recommendation (...) VALUES (...), (...);  -- template explanations
  INSERT INTO recommendation_factor (...) VALUES (...);  -- the factors of each (0007)
COMMIT;
```

- **Idempotent.** The `WHERE status = 'open'` condition makes a second click (or a second browser tab) a no-op: it updates 0 rows and the API returns the existing recommendations.
- **Consistent snapshot.** Recommendations are calculated from exactly the set of check-ins that existed when the status changed.
- **Base of the shares.** The coach enters the number of participants present when closing; it is the base for BR9/BR10 (if there are more check-ins than participants present, the number of check-ins is the base and the coach sees a warning).
- **The LLM is not called here.** Every recommendation is first saved with its template explanation (`explanation_source = 'template'`), so the coach always gets a complete, rule-based result (NFR9).

#### T3 — The AI set (after T2, only when the coach asks)

The recommendation agent works for up to 30 s, so the run is three kinds of short transactions and none is open while the model thinks.

```sql
BEGIN;                                                     -- 1. start
  SELECT ... FROM session WHERE id = :sid AND coach_id = :coach FOR UPDATE;   -- not closed -> 409
  INSERT INTO agent_run (session_id, model, wish) VALUES (...);
COMMIT;

INSERT INTO agent_tool_call (...);                         -- 2. after every tool call

BEGIN;                                                     -- 3. finish
  SELECT ... FROM session WHERE id = :sid FOR UPDATE;      -- still closed, same number present?
  UPDATE agent_run SET status = 'done', ... WHERE id = :run AND status = 'running';
  DELETE FROM recommendation WHERE session_id = :sid AND agent_run_id IS NOT NULL;
  INSERT INTO recommendation (..., agent_run_id) ...;  INSERT INTO agent_note ...;
COMMIT;
```

- The Rules set is never touched. After an error, the time limit or too many steps only the status of the run is written (NFR9), and an earlier AI set stays.
- If the coach changed the number present or finished the preparation meanwhile, the run becomes `outdated` and its set is not saved.
- Two clicks at once: the session row is locked, and a unique partial index allows one `running` run per session.
- A run whose process was lost (a restart) counts as failed after 90 s; the next start closes it.

#### T4 — Coach accepts or declines a recommendation (US5.1)

```sql
BEGIN;
  INSERT INTO recommendation_decision (recommendation_id, decision)
  VALUES (:rid, :decision)
  ON CONFLICT (recommendation_id) DO NOTHING
  RETURNING recommendation_id;             -- 0 rows -> already decided: return 409
COMMIT;
```

- The primary key on `recommendation_id` guarantees at most one decision, even if two requests arrive at the same moment.
- **Nothing else is written.** There is no session copy of the plan: the concrete plan (`v_session_plan`) is calculated from the decisions, so the decision and the change of the concrete plan can never get out of step.
- Accepting a replacement: the trigger `trg_decision_single_replacement` locks the plan item row and rejects a second accepted replacement for the same item and session (DQ33). Two concurrent accepts for the same item wait for each other; the second one fails with `P0001` → 409.
- Warnings are decided in the same way (`accepted` = the coach applies the advice).
- The backend first locks the session row `FOR UPDATE` and checks that it is `closed`, so the decisions of one session, Undo and "Finish preparation" (T8) wait for each other. `POST /sessions/{id}/recommendations/{rid}/decision`, Undo = `DELETE` on the same path.

**Undo** (0006). While the session is `closed`, the coach can undo a decision:

```sql
DELETE FROM recommendation_decision WHERE recommendation_id = :rid;
-- trigger: P0001 (DQ41) unless the session is 'closed'; locks the session row FOR SHARE
```

The recommendation is undecided again; the coach decides once more with T4. A decision is never updated in place.

#### T5 — Coach changes a plan (US2.1, US2.2)

The builder saves automatically: every action of the coach is one short transaction (decided 15 Dec 2026), not one "save the whole plan" request. Example: add an asymmetric exercise on the left side at position 2 of the main part.

```sql
BEGIN;
  SELECT ... FROM plan WHERE id = :pid AND coach_id = :coach FOR UPDATE;   -- owner; lock the plan row first
  SELECT plan_is_locked(:pid);          -- true -> 409 plan_locked, nothing written
  -- updated_at <> If-Match version     -> 412 plan_changed, nothing written
  INSERT INTO plan_item (... position 2, side 'left' ...);
  INSERT INTO plan_item (... position 3, side 'right' ...);   -- paired side, same transaction
  UPDATE plan_item SET position = position + 2 WHERE ...;     -- only the items that move
  -- triggers: locked plan -> P0001 (DQ31); any change -> 'draft', updated_at = now()
COMMIT;   -- deferred UNIQUE (plan_id, phase, position) checked here
```

- **One action, one transaction.** Add, change, move or delete an item, or change a field of the plan. The service works out the new positions (1..n in each phase, no gaps) and writes only the rows that change; a request that changes nothing writes nothing, so a ready plan stays ready. The answer is the whole plan with the recalculated durations.
- **Optimistic locking.** `plan.updated_at` changes with every change of the plan or its items (triggers). The API sends it as the plan `version` (`ETag`); the client sends it back in `If-Match`. If the plan was changed meanwhile (e.g. in another tab), the request is refused with `412` and the coach reloads, so no change is silently overwritten.
- **Locked plan.** A plan whose check-in is closed in any session cannot change (DQ31). The API checks `plan_is_locked()` after locking the plan row and offers a copy (T9); the trigger is the final guarantee. The plan of an open session can change; it goes back to `draft`.
- **Status.** A change moves the plan back to `draft`. Finishing the plan is a short transaction of its own (`POST /plans/{id}/finish`): lock the plan row, run the BR1–BR8 check, then `draft` → `completed` and, without warnings or after "Finish anyway", → `reviewed`, one step per `UPDATE` as the trigger requires. A target duration is required (DQ29).

#### T6 — The class is done ("Finish class", automatic completion; US5.2)

"Finish class" (`POST /sessions/{id}/finish`):

```sql
BEGIN;
  SELECT ... FROM session WHERE id = :sid AND coach_id = :coach FOR UPDATE;   -- status, check-ins
  UPDATE session SET status = 'done' WHERE id = :sid;                         -- from 'reviewed'
COMMIT;
```

A class **without check-ins** that is still `open` is finished with the number of people who came. The status trigger allows one step per `UPDATE` (DQ04), so the same transaction makes three:

```sql
BEGIN;
  SELECT ... FROM session WHERE id = :sid AND coach_id = :coach FOR UPDATE;   -- open, no check-ins
  UPDATE session SET status = 'closed', participants_present = :n WHERE id = :sid;  -- plan must be reviewed (DQ30)
  UPDATE session SET status = 'reviewed' WHERE id = :sid;   -- no check-ins, no recommendations (DQ32)
  UPDATE session SET status = 'done'     WHERE id = :sid;
COMMIT;
```

The row lock makes a late check-in wait (it locks the session `FOR SHARE`), so "no check-ins" cannot change meanwhile; after the commit the check-in link answers "closed". Any failure rolls back all three steps.

**Automatic completion** (decided 10 Dec 2026): a `reviewed` session becomes `done` 15 minutes after its planned end (start + calculated plan duration). There is no scheduler; when the coach's sessions are read, the backend first runs one statement and commits it:

```sql
UPDATE session SET status = 'done'
 WHERE id IN (SELECT s.id FROM session s ... WHERE s.coach_id = :coach
                AND s.status = 'reviewed' AND s.starts_at + <plan duration> < :now - interval '15 minutes');
```

It is atomic by itself and changes only `reviewed` sessions, so it never races with the coach's decisions (those need `closed`). Two requests at the same moment both try the update; the second finds nothing left to change. `participants_present` was entered when the check-in was closed (T2) and could be changed while the session was `closed` (T10); from `reviewed` on it is fixed (DQ39). The CHECK constraint keeps it not NULL from `closed` on (DQ05).

#### T7 — Admin revokes a role or deactivates a user

```sql
BEGIN;
  -- trg_last_admin_role:
  --   SELECT ... FROM user_role ur JOIN role r ON r.id = ur.role_id
  --    WHERE r.code = 'admin' FOR UPDATE;       -- lock all admin assignments
  --   if this is the last active admin -> RAISE EXCEPTION
  DELETE FROM user_role WHERE user_id = :uid AND role_id = :admin_role;
COMMIT;
```

The trigger also fires on cascaded deletes, so deleting the last admin's account is blocked as well. The `FOR UPDATE` lock on all admin rows makes two simultaneous revocations wait for each other. Without the lock, two admins could each remove the other and leave no admin (DQ22).

#### T8 — Coach finishes the session review (US5.1, US5.2)

```sql
BEGIN;
  SELECT ... FROM session WHERE id = :sid AND coach_id = :coach FOR UPDATE;  -- not closed -> 409
  SELECT count(*) ... undecided recommendations of the chosen set;   -- > 0 -> 409 recommendations_undecided
  -- the backend runs BR1–BR8 on v_session_plan and on v_plan_item; warnings the plan
  -- itself did not have are new -> without "Finish anyway" the answer lists them and
  -- nothing is written (the session stays 'closed')
  UPDATE session SET recommendation_set = :set WHERE id = :sid;   -- before the check: it chooses the plan
  UPDATE session SET status = 'reviewed' WHERE id = :sid;
  -- trigger: P0001 (DQ32) if any recommendation has no decision -> 409
COMMIT;
```

- The session row is locked first: decisions (T4, Undo) lock it too, so they wait, and the checked plan is the plan that becomes `reviewed`. The trigger counts undecided recommendations again inside the statement, the final guarantee.
- The session check is a safety net (`POST /sessions/{id}/finish-preparation`): the candidates are already valid for any set of decisions, so it normally finds nothing new. A warning is "new" when the plan's own check has no warning of the same rule for the same items (the coach saw those when finishing the plan).
- A session with no recommendations can be reviewed at once.

#### T9 — Coach duplicates a plan

```sql
BEGIN;
  SELECT duplicate_plan(:pid, :title);   -- returns the new plan id
COMMIT;
```

- The new plan and all its items are inserted in one transaction: there is never a copy without its items.
- The copy is a `draft` without sessions, so it is not locked and the coach can edit it (T5).
- The API checks that the caller owns `:pid` before calling the function (the function runs with the caller's rights, `kinetune_api`).

#### T10 — Coach changes the number of participants present (0006)

```sql
BEGIN;
  UPDATE session SET participants_present = :n
   WHERE id = :sid AND status = 'closed'
  RETURNING id;                    -- 0 rows -> not closed: 409 (DQ39 also rejects it)
  DELETE FROM recommendation WHERE session_id = :sid;   -- decisions cascade (DQ41)
  -- run rules BR9–BR11 again with the new base
  INSERT INTO recommendation (...) VALUES (...), (...);
COMMIT;
```

- One transaction: the coach never sees the new number with the old recommendations.
- When decisions exist, the API refuses the change (409 `decisions_exist`) unless the request confirms it (`confirm_recalculation: true`); the database only allows the delete while the session is `closed`. The same number changes nothing and keeps the decisions.

#### T11 — Coach edits or deletes a session (0006)

```sql
UPDATE session SET plan_id = :pid, group_name = :g, starts_at = :t WHERE id = :sid;
-- triggers: only while 'open' (DQ38); after the first check-in the date is fixed;
--           a new plan must be 'reviewed' (DQ30)
DELETE FROM session WHERE id = :sid;
-- trigger: only while 'open' and without check-ins (DQ40)
```

### 3.3 Order of operations inside T2

DQ06 ("recommendations only after the check-in is closed") is not a trigger, because the guarantee comes from the order of steps inside T2. The status change is the first statement, and recommendations are inserted after it, in the same transaction. If inserting a recommendation fails, the status change is rolled back too, and the session stays `open`.

### 3.4 Concurrency scenarios

| Scenario | Risk | How it is prevented |
|---|---|---|
| A participant submits a check-in at the moment the coach closes it | Under READ COMMITTED, the check-in trigger could read `open` just before T2 commits. The check-in would then be saved but missed by the recommendations. | The trigger reads the session with `FOR SHARE`, and T2's `UPDATE` needs an exclusive row lock, so the two wait for each other. If the check-in comes first, T2 waits and then sees it. If T2 comes first, the trigger waits, then reads `closed` and rejects the check-in. |
| The coach clicks "Close check-in" twice | Duplicate recommendations | `UPDATE … WHERE status = 'open'` changes the row only once (T2) |
| Two decisions for one recommendation | Conflicting decisions; wrong K3 | Primary key on `recommendation_decision.recommendation_id` + `ON CONFLICT DO NOTHING` (T4) |
| The plan is edited in two tabs | Lost update | Optimistic lock: `If-Match` with the plan version (`updated_at`); a stale version → `412` (T5) |
| A plan item is edited while a session is being created from the same plan | The session would start from a plan that is no longer the reviewed one | The item trigger locks the plan row `FOR UPDATE`; the session trigger locks it `FOR SHARE`. If the edit comes first, the plan becomes `draft` and the session is rejected (DQ30). If the session comes first, the edit waits and then goes through: the new session is open, so the plan is not locked; it becomes `draft` again. |
| A plan item is edited while the coach closes the check-in of a session with that plan | Recommendations from a plan that is changing; a locked plan that still changes | Closing locks the plan row `FOR SHARE` (DQ37), the item trigger `FOR UPDATE`. If the edit comes first, the plan becomes `draft` and closing is rejected (DQ37). If closing comes first, the edit waits and is then rejected as locked (DQ31). |
| The coach undoes a decision while "Finish preparation" runs | A `reviewed` session with an undecided recommendation | The delete trigger locks the session row `FOR SHARE`; the status change needs a stronger lock. If the undo comes first, the review then counts the undecided recommendation and fails (DQ32). If the review comes first, the undo waits and is rejected (DQ41). |
| The coach moves a session to another day while a participant checks in | A date change after the first check-in | The check-in trigger locks the session row `FOR SHARE`; the `UPDATE` needs a stronger lock, so the edit trigger sees the check-in (DQ38). The same holds for deleting the session (DQ40). |
| Two replacements for the same item are accepted at the same moment | Two effective exercises for one item | The decision trigger locks the plan item row (`FOR NO KEY UPDATE`); the second accept waits, then sees the first and fails (DQ33) |
| Two admins revoke each other's admin role | No admin left | `FOR UPDATE` on admin rows in `trg_last_admin_role` (T7) |
| The agent finishes after the coach changed the number present or finished the preparation | An AI set for another class situation | T3 locks the session row and compares status and number; the run becomes `outdated` |
| The KPI report is read while check-ins are being written | Inconsistent numbers | Each report query is a single statement, and PostgreSQL gives every statement a consistent snapshot (MVCC). Readers never block writers. |

### 3.5 Error handling

| SQLSTATE | Cause | API response |
|---|---|---|
| `23505` unique_violation | Duplicate name, e-mail, position | 409 Conflict ("The value is already used") |
| `23503` foreign_key_violation | Deleting a referenced row (`RESTRICT`) or referencing a missing one | 409 Conflict ("The record is referenced or does not exist") |
| `23514` check_violation, `23502` not_null_violation | Invalid value | 422 Unprocessable Entity |
| `P0001` raised by a trigger | Business rule broken (e.g. check-in after close, locked plan) | 409 Conflict with the trigger's message |
| `P0002` raised by `duplicate_plan()` | The plan does not exist | 404 Not Found (the API checks the owner first, so this is not reached) |
| `40001`, `40P01` | Serialization failure, deadlock | 503 "try again" (the client repeats; not retried automatically) |
| `55P03` lock_not_available | `lock_timeout` reached | 503, "please try again" |
| `57014` query_canceled | `statement_timeout` reached | 503 |

In every case the transaction is rolled back completely; the API never commits a partial result. The translation is one global handler in the backend (`backend/app/core/error_handlers.py`); the SQL text never reaches the client. The services check the rules first, so most of these are a last line of defence.

### 3.6 Bulk operations: library import and migrations

**Library import** (spreadsheet export → `exercise`, `exercise_muscle`, `exercise_joint`, `exercise_family`, `exercise_family_member`, `exercise_compensation`, `exercise_relation`):

```text
BEGIN;
  validate all rows  ->  insert into library tables  ->  derive graph edges
  run error-level check queries (DQ09, DQ10, DQ12, DQ14, DQ26, DQ27, DQ34)
  any violation -> ROLLBACK (the library stays as it was) and print the failing rows
COMMIT;
```

The import is all or nothing, so a half-loaded library can never be used by the recommendation engine. Sheet format, validation and graph derivation: `library_import.md`.

**Schema migrations.** PostgreSQL supports transactional DDL, so Alembic runs each migration in a transaction. A migration that fails halfway (e.g. a new CHECK that existing data violates) is rolled back completely, and the schema stays at the previous version. The current version is stored in `alembic_version`.

---
