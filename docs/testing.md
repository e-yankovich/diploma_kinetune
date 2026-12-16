# Testing strategy

Automated tests of the prototype slice (exercise library, plans, the plan builder and the plan check): backend, frontend and database. All tests are fast, independent and repeatable (FIRST): no test depends on another, the unit and API tests need no database or network, and the data comes from fixtures taken from the real library.

## Test types

| Layer | Type | What is checked | Tool | Location |
|---|---|---|---|---|
| Backend | Unit | The plan check BR1–BR8 (`test_plan_check.py`, pure function): a plan that keeps every rule has no warnings (US2.2 AC3); BR1 empty plan and missing phases; BR2 static and stato-dynamic in the warm-up named (US2.2 AC1); BR3 in warm-up and cool-down; BR4 main body parts of the static exercise, secondary parts of the dynamic one count, earlier in the same phase counts, later does not, stato-dynamic does not count, relaxation exercises not checked, one warning for a pair; BR5 40 % allowed, 43 % warned, a pair counts once, stato-dynamic not static; BR6 any option, none follows, before does not count, 5 items fine, 6 warned, counted from the second item of a pair; BR7 one side only, `both`, unequal counts; BR8 ±5 min (US2.2 AC2) and skipped without target; 20 exercises in well under 10 ms. Service logic (variation levels from the two graphs, not-found, sorting of joints/muscles, filters and page passed on, page with total/limit/offset, empty page after the end, families with their first exercises, body areas; plan display status, plan page, plan items in class order, another coach's plan not found; the plan builder with a fake repository that behaves like the triggers: insert at the end and in the middle, positions without gaps, a change makes a ready plan a draft and recalculates the duration (US2.1 AC1), one side of an asymmetric exercise adds the other side, `both` → `left` adds the pair, other side changes touch no other item, symmetric exercise only `both`, inactive or missing exercise refused, moves within and across phases, delete keeps the pair item, unchanged values write nothing, locked plan refused, stale version refused, copy of a locked plan; check read only and on a locked plan, Finish: ready in one step without warnings, completed with warnings until confirmed, no change on a ready plan, target required, locked and stale refused), the session service with a fixed clock (display status by status, studio day and planned end, also a moment that is another day in UTC; create needs a ready plan, a random 43-character token, not a past day, at most 366 days ahead; only the fields sent change, `null` refused; after the first check-in only the time on the same day; details only while open, participants present only while closed; delete only open without check-ins; close once, fewer present than check-ins allowed, a `completed` plan refused; another coach's session → not found), the public check-in (the form with the coach name and no group, in both languages, closed or full shown as closed, answers stored without duplicates and with the session locked, only body parts of the form, closed and full refused without the session id), settings from the environment (also the development coach: empty value, refused in production), JSON log format, error classes | pytest | `backend/tests/unit/` |
| Backend | Integration (API) | HTTP layer with the service and the global error handlers: status codes (200, 401, 404, 405, 422, 500, 503), error body, query validation (including `limit`, `offset`, `body_area_id`, `display_status`, plan `sort`), page format, request id, OpenAPI error model; the check and Finish endpoints (warnings with their items, Finish then Finish anyway, 409 `target_duration_missing`, unknown field 422); the plan builder endpoints (201 with `Location` and `ETag`, whole plan in every answer, `If-Match` → 412 `plan_changed`, locked → 409 `plan_locked`, 13 invalid bodies → 422 with the field, another coach → 404), database errors translated (trigger rule → 409 with its message, duplicate → 409, check → 422, deadlock → 503, no SQL in the message); the current-coach stub (401 on every plan endpoint without a development coach or for an inactive one, the token not checked yet, plan operations marked `bearerAuth` and library operations public in OpenAPI), another coach's plan → 404; the session endpoints (401 on each of the 9 without a coach, all marked `bearerAuth`; upcoming by default and `past`, display statuses, the token only in the detail, `/sessions/groups` not taken for an id, 201 with `Location`, 7 invalid bodies → 422 with the field (time without offset, past day, unknown plan), draft plan → 409 `plan_not_ready`, `session_date_fixed`, `session_not_editable`, `session_has_checkins`, 204 on delete, close → `checkin_closed` on the second time, the summary has only counts); the public check-in (works without a coach and is public in OpenAPI, the form, unknown token 404, malformed 422, 204 without a body, 7 invalid answers → 422 including an unknown field `name`, closed and full → 409, the token logged as `***`); Prometheus metrics (route-template labels, `unmatched` for unknown paths, `/metrics` hidden from OpenAPI, no client address). The repositories are replaced by in-memory fakes through FastAPI dependency overrides. | pytest + FastAPI TestClient | `backend/tests/integration/test_api.py`, `test_plans_api.py`, `test_sessions_api.py`, `test_checkin_api.py`, `test_metrics.py` |
| Backend | Integration (database) | SQLAlchemy repository on PostgreSQL with the imported library: filters, sorting, pages that cover the library once in a stable order, body-area filter through main and secondary joints (US1.2 AC1: knee + static; abdomen finds nothing), family counts and first exercises, variations and regressions of a real exercise; plans on the test data: only the coach's own plans, display-status filters that split the plans into three groups, search, the four sorts and pages, calculated columns (duration, items, used count, last use only in the past, lock), items in class order with a left/right pair and a doubled `both` duration; the current coach is an active account with the coach role (not the deactivated coach, not the admin); the plan builder with the real triggers, each test in a transaction that is rolled back (build a plan with paired sides, moves and deletes, deferred position uniqueness checked with `SET CONSTRAINTS ALL IMMEDIATE`, durations from the database formula, a change makes a ready plan a draft, copy of a locked plan, a locked plan refused by the service and by the trigger with SQLSTATE `P0001`; the rule texts in the database equal the test templates; the check results of the test plans; Finish through the statuses the trigger allows; NFR2: the check of a 20-item plan within 1 s); sessions on the test data (upcoming and past split and order, another coach's session hidden, count, summary with more check-ins than present, every check-in body part listed, group suggestions; create → close locks the plan → participants changed → delete refused; date fixed after check-ins and the same refusals by the triggers with `P0001` when the service is bypassed); check-in on the test data (the form, an answer appears in the coach's summary, a closed session refused, the 31st answer refused) | pytest | `backend/tests/integration/test_repository_db.py`, `test_plan_repository_db.py`, `test_plan_builder_db.py`, `test_sessions_db.py`, `test_checkin_db.py` (run only with `TEST_DATABASE=1`) |
| Frontend | Unit | API client (query building, error mapping, network errors, status messages), global state reducer (library and plans filters kept apart), form validation rules, plan builder helpers (drag-and-drop announcements with exercise names and places, move within and across phases without gaps, target state ±5 min, reps 1–200, clock times), plan texts (minutes, "Tue, 15 Dec", "edited today / yesterday / N days ago" counted in the studio time zone, "2 classes", "never used", the mobile line, the locked plan line and item lines) | Vitest | `frontend/src/**/*.test.ts` |
| Frontend | Component | Filter bar (filters apply at once, body parts without joints hidden, chosen filter marked, search applied after a 300 ms pause, one-character search refused with an error), sortable table, error boundary, buttons and chips, the shell (sections in the top navigation and the tab bar, active section, no tab bar and a Back button on inner screens, Back target) | Vitest + Testing Library | `frontend/src/components/*.test.tsx` |
| Frontend | Integration | Pages with hooks, API client and global state, `fetch` stubbed: loading skeleton → data, request with `limit`/`offset`, "Show more" appends the next page, a failed next page keeps the list, a filter loads the first page again, "Reset filters", sorting request, empty state, 503 → error state + toast, plan builder (phases, reps, sides and times; reps change saved with `If-Match` of the loaded version and the check run again; invalid reps refused without a request; side, remove and target as one request each, every write based on the version the previous one returned; add from the picker with 10 reps to the chosen phase; side panels on wide screens; "Show in plan" highlights the items; Finish with warnings only after "Finish anyway"; no target → error and focus; 412 → message and reload; a new plan created by the first action, "Untitled plan" when an exercise comes first; locked plan read only by phase (facts line, "12 reps × 15 s · Left", phase times, removed exercise marked, nothing to edit, no plan check) → "Duplicate to edit" with a toast; unknown or invalid plan → "Plan not found"), plans list (status, usage and Continue per row, status filter, search, one-letter search refused, sort, "Reset filters" keeps the sort, "Show more", Duplicate from the row menu with a toast and a reload, menu closed by Escape with the focus back on its button, a failed copy shows the API message, "No plans yet" / "No plans match" / error state), exercise card (main facts, muscles by role, joint load in words, easier and same-level versions as links, a variation listed once, family chip opens the list, card without description or links, inactive notice), families (size, first exercises, "+ N more", search by name, a card opens the list), 404 → "not found", routing and navigation (`/` → Sessions, placeholders, plans list → a plan in the builder → Back → New plan, gear → Settings → About (text without a version number), library tabs, old library addresses redirect) | Vitest + Testing Library | `frontend/src/pages/*.test.tsx`, `frontend/src/App.test.tsx` |
| Database | Smoke + privileges + data quality | Constraints and triggers, role privileges, data-quality rules | SQL scripts | `db/tests/`, `db/checks/` (see README) |
| Whole stack | End-to-end | Five coach flows in a real browser against the running stack (PostgreSQL with the imported library and the test data, backend, nginx frontend), no stubs: open the app on Sessions, go to the library through the main navigation, "Show more", search an exercise and open its card (muscles and joints), open an easier version, open the family list from a family chip; US1.2 AC1: body part Knee + mode Static leaves only static exercises, "Reset filters"; an old address redirects, filter by difficulty, open the Families tab, search a family and open its list; US2.1, US2.2: New plan → the name creates the plan → three exercises from the library (side panel on desktop, full-screen picker on the phone) with 10 reps → reps changed → reordered with the keyboard (the screen reader announcements are checked) → the plan check names the missing main part, no BR codes → order and reps kept after a reload → target set → Finish with warnings → "Finish anyway" → Ready in the list; a locked plan (filter Locked) opens read only and "Duplicate to edit" opens a new draft in the builder. Each flow on a desktop and a phone layout (Pixel 7) | Playwright (`@playwright/test`, Apache-2.0) | `e2e/tests/library.spec.ts`, `e2e/tests/plans.spec.ts`, run by `scripts/e2e.sh` |

Naming: backend `test_*.py` in `tests/unit` and `tests/integration`, test functions named after the behaviour (`test_unknown_id_gives_404_error_body`); frontend `*.test.ts(x)` next to the tested file, `describe` = unit under test, `it` = behaviour.

## Coverage (15 Dec 2026)

| Suite | Tests | Coverage (lines) |
|---|---|---|
| Backend without database | 284 passed, 24 skipped | **90 %** |
| Backend with database (`TEST_DATABASE=1`) | 308 passed | **99 %** |
| Frontend | 89 passed | **92 %** statements, 94 % lines, 85 % branches |

The frontend coverage run fails below 70 % (thresholds in `frontend/vite.config.ts`). The backend report is printed by `pytest-cov` (`--cov=app --cov-report=term-missing`).

## Running the tests locally

Backend (Python 3.12):

```bash
cd backend
pip install --require-hashes -r requirements-dev.lock
pytest                                   # unit + API tests with coverage
```

With the database tests (stack running, library imported):

```bash
TEST_DATABASE=1 DB_HOST=localhost DB_PORT=5432 DB_NAME=kinetune \
DB_USER=kinetune_api DB_PASSWORD=... pytest
```

Frontend (Node 22):

```bash
cd frontend
npm ci
npm test                 # all tests
npm run test:coverage    # with coverage report (text + coverage/index.html)
```

## End-to-end tests

```bash
scripts/e2e.sh
```

Starts the stack in its own Compose project (`kinetune_e2e`: database in tmpfs, migrations, library import, test data (the coach of `DEV_COACH_ID` and the locked plan 1), backend, frontend; no host ports), runs Playwright in its official container on the stack's Docker network against `http://frontend:8080`, and removes the project at the end. Reports in `e2e/reports/`: JUnit, an HTML report and, for a failed test, a trace and a screenshot. In CI the job `test-e2e` runs the same script and keeps the reports as an artifact. The first local run downloads the Playwright image (about 2 GB, browsers included).

## Running all tests in containers

```bash
scripts/test-in-docker.sh
```

Uses `docker-compose.test.yml` in its own Compose project (`kinetune_test`): an empty database in tmpfs, migrations, library import and test data, then the database tests (`db/tests/run_all_tests.sh`: DDL smoke test, privileges, data-quality checks), the backend tests with `TEST_DATABASE=1` and the frontend tests. Every report is printed; the exit code is 0 only if all suites passed. The runs are free of warnings: the frontend uses React Router 7 and silences the intended error of the error-boundary test, and the backend test client uses `httpx2`, the HTTP client Starlette 1.x expects. `ruff check` and `ruff format --check` pass on the whole backend, `npm run lint` and `npm run format:check` on the frontend. Details: [`docs/containers/README.md`](containers/README.md#test-all-suites-in-containers).

## Tests in CI

Every push and pull request runs all suites in GitHub Actions ([CI/CD → Stages](cicd/README.md#stages-what-is-automated-and-why)): backend and frontend tests with the coverage threshold of 70 %, the integration run `scripts/test-in-docker.sh` and the end-to-end tests `scripts/e2e.sh`. Each job writes the number of tests and the coverage to its summary and keeps the JUnit and coverage reports as artifacts; SonarCloud reads the coverage reports. A failing test or a coverage below the threshold stops the pipeline: no image is published and nothing is deployed.

## Known gaps

- The repository tests need a database and are skipped without it; the uncovered lines are listed by `pytest-cov`.
- No performance tests yet (NFR: plan check ≤ 1 s, recommendations ≤ 3 s) — they belong to the recommendation engine, which is not built yet.
