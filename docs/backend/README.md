# Backend

Report on the backend criteria (`back-requirements.md`). The backend is the FastAPI application in `backend/`. In the current prototype slice it serves the **exercise library** (US1.2) end to end and the coach's **plans** with the plan builder (US2.1) and the plan check BR1–BR8 (US2.2), the sessions with the anonymous check-in (US3.1–US3.5) the recommendations BR9–BR11 (US4.1–US4.3) the coach's decisions with "Finish preparation" (US5.1) and the class view with "Finish class" and the automatic completion (US5.2).

How to run it and its tests: [README → Quick start](../../README.md#quick-start), [README → Running the tests](../../README.md#running-the-tests). Related reports: [API](../api/README.md), [database](../database/README.md), [containers](../containers/README.md), [testing](../testing.md).

## Requirements overview

| Requirement | How it is met | Where |
|---|---|---|
| Modern framework | FastAPI 0.160 on uvicorn (ASGI) | `backend/requirements.txt`, `app/main.py` |
| Database for the data state | PostgreSQL 18, schema `kinetune` | [database report](../database/README.md) |
| ORM | SQLAlchemy 2.x (async) with the asyncpg driver | `app/models/`, `app/repositories/` |
| Layered architecture | routers → services → repositories → models | [Architecture](#architecture) |
| SOLID | examples from the code | [SOLID](#solid-principles) |
| API description | OpenAPI 3.1 generated from the code, Swagger UI at `/docs`, Markdown docs | [`docs/api/`](../api/README.md) |
| Global error handling | one JSON error body, correct status codes | `app/core/error_handlers.py`, [Errors](#global-error-handling) |
| Structured logging | JSON to stdout, request id, central collector | `app/core/logging.py`, [Logging](#logging) |
| Production deployment | Docker image, prod Compose file with secrets and hardening, automatic deployment by CD | [Deployment](#deployment) — **not yet reachable from the internet** |
| Test coverage ≥ 70 % | 731 tests, **99 %** with the database, 91 % without; the run fails below 80 % | [`docs/testing.md`](../testing.md) |

## Stack

| Component | Version | Licence | Why |
|---|---|---|---|
| Python | 3.12 (Alpine image) | PSF | the author's main language; mature data and LLM libraries for the next steps |
| FastAPI | 0.160.0 | MIT | typed request validation, OpenAPI generated from the code, async |
| Starlette | 1.10.0 (pinned) | BSD-3 | FastAPI's web layer; pinned after the image scan (fixed vulnerabilities) |
| uvicorn | 0.34.0 | BSD-3 | production ASGI server, graceful shutdown |
| SQLAlchemy | 2.1.9 (async) | MIT | standard Python ORM, typed models, eager loading control |
| asyncpg | 0.32.0 | Apache-2.0 | fast async PostgreSQL driver for SQLAlchemy |
| Pydantic / pydantic-settings | 2.10 / 2.7 | MIT | schemas, validation, settings from the environment |
| prometheus-client | 0.26.0 | Apache-2.0 | `/metrics` for Prometheus |

All dependencies are free and open source (no paid libraries).

**Pinned versions, also of the transitive dependencies.** `requirements.txt` and `requirements-dev.txt` list the direct dependencies (edited by hand); `scripts/lock-deps.sh` (pip-compile, pip-tools, BSD-3) generates `requirements.lock` and `requirements-dev.lock` with every package and the hashes of its files. The image and CI install only from the lock files with `--require-hashes`, so a build gets exactly the versions the tests ran with, and a changed or replaced package file is refused. CI checks that the lock files match the requirements files (`scripts/lock-deps.sh --check`). Why: on 4 Dec 2026 a new release of a transitive dependency (`opentelemetry-api` 1.46.0, pulled in by FastAPI without an upper bound) broke every request; the tests stopped the pipeline before an image was published, and the lock files now prevent such surprises. Updating dependencies is an explicit step: `scripts/lock-deps.sh --upgrade`, then the tests.

**Licences (LR7: permissive licences only):** every runtime dependency of the backend and of the database tools, including the transitive ones, is under MIT, BSD, Apache-2.0, PSF or MIT-0 (checked on 4 Dec 2026 from the package metadata). The PostgreSQL drivers were chosen for this: asyncpg (Apache-2.0) in the backend and pg8000 (BSD-3) in the migrations and the library import replaced psycopg, which is LGPL-3.0.

## Architecture

```mermaid
flowchart TB
    client([HTTP client / nginx]) --> mw
    subgraph app[backend/app]
        mw[Middleware<br/>core/logging.py: request log + request id<br/>core/metrics.py: Prometheus metrics]
        subgraph api[Presentation: api/]
            r[v1/exercises.py, v1/plans.py, v1/sessions.py, v1/groups.py, v1/checkin.py, health.py<br/>routes, query validation]
            d[deps.py<br/>composition root]
            au[auth.py<br/>CurrentCoach]
        end
        subgraph svc[Business logic: services/]
            s[exercise_service.py, plan_service.py, session_service.py,<br/>recommendation_service.py, ...]
            chk[plan_check.py<br/>BR1–BR8, pure functions]
            rec[recommendation_engine.py<br/>BR9–BR11, pure functions]
            ag[agent_service.py, recommendation_agent.py<br/>AI set over an LlmClient protocol]
        end
        subgraph data[Data access: repositories/, models/, db/]
            p[ExerciseRepository, PlanRepository, SessionRepository,<br/>RecommendationRepository, ...: Protocols]
            impl[SqlAlchemy*Repository]
            m[models/library.py, plan.py, session.py,<br/>recommendation.py: ORM models]
            ses[db/session.py<br/>engine, session per request]
        end
        core[core/: config, errors, error_handlers]
        sch[schemas/: Pydantic request/response models]
    end
    mw --> r
    r --> d --> s
    r --> au --> d
    s --> chk
    s --> rec
    rec --> chk
    s --> ag
    ag --> rec
    s --> p
    impl -. implements .-> p
    impl --> m
    impl --> ses
    ses --> db[(PostgreSQL)]
```

| Layer / module | Responsibility | Files |
|---|---|---|
| Presentation | HTTP routes, parameter validation, response models, status codes | `app/api/v1/auth.py`, `app/api/v1/exercises.py`, `app/api/v1/plans.py`, `app/api/v1/sessions.py`, `app/api/v1/groups.py`, `app/api/v1/checkin.py`, `app/api/health.py` |
| Current coach | one dependency, `CurrentCoach`, for every coach endpoint: checks the session cookie and the request origin ([Configuration](#configuration-secrets-and-security)) | `app/api/auth.py`, `app/services/auth_service.py`, `app/core/security.py` |
| Composition root | builds service → repository → session for each request | `app/api/deps.py` |
| Accounts | Settings (name, password) and the account script (create, reset password, deactivate, list) share one service and one password rule | `app/services/account_service.py`, `app/cli/accounts.py` |
| Rate limits | per coach account and per login e-mail, sliding window in process memory | `app/core/rate_limit.py` |
| Business logic | rules of the library read side (e.g. the level of a variation from the two graphs); the plan builder: positions without gaps, paired sides, lock and version checks, the display status, Finish; not-found handling (also for another coach's plan) | `app/services/exercise_service.py`, `app/services/plan_service.py` |
| Training rules | the plan check BR1–BR8 and the recommendations BR9–BR11 as pure functions over a list of items (no database, no framework); message texts from the `rule` table. The recommendations: triggers per factor, one card per place (item or left/right pair), candidates one graph step away, the choice of the candidate, the plan rules for any set of the coach's decisions, the candidate's repetitions for the ±5 min window, the ranking | `app/services/plan_check.py`, `app/services/recommendation_engine.py` |
| Recommendations in the life cycle | calculated and saved in the transaction that closes the check-in (T2), recalculated when the number present changes (T10, confirmed by the coach when decisions exist), read as cards in class order; decisions and Undo only while the session is closed (T4); "Finish preparation" checks the concrete session plan by BR1–BR8 again and reports only new warnings (T8) | `app/services/recommendation_service.py`, `app/repositories/recommendation_repository.py` |
| Recommendation agent | an optional second set (US4.4, US4.5): the model calls our tools (group totals, plan, allowed exercises, check, submit), the same rule functions check its set; works in the background with short transactions, limits of 30 s, 12 steps and 40 tool calls, a log of every call; the coach can add a wish, which the rules cannot read but the agent can. After any failure the Rules set stays as it was (NFR9). The provider is behind the protocol `LlmClient`; the adapter for OpenAI (Responses API, model `gpt-6.1-terra`) works only when a key is configured, otherwise the application offers no AI. OpenAI gets the group totals, the plan and the coach's wish, no personal data, and is asked not to store the conversation (`store: false`) | `app/services/recommendation_agent.py`, `app/services/agent_service.py`, `app/services/llm.py`, `app/services/llm_openai.py`, `app/repositories/agent_repository.py` |
| Class view and completion | the plan of the class from `v_session_plan` with the accepted replacements, alternatives and warnings, in any status; "Finish class" `reviewed` → `done`, a class without check-ins `open` → `done` in one transaction (three status steps, as the trigger allows one at a time); `reviewed` sessions become `done` 15 minutes after the planned end, applied with one UPDATE when the coach's sessions are read (no scheduler) (T6) | `app/services/session_service.py`, `app/repositories/session_repository.py` |
| Group history | completed classes of a group (a free text name, compared without case and repeated spaces): totals, the factors reported in the latest 10 classes with check-ins, the classes with accepted recommendations; reads the check-ins only through the aggregated views (US6.2 without feedback ratings) | `app/services/group_service.py`, `app/repositories/group_repository.py` |
| Data access | queries through the ORM, behind a protocol; plan queries always limited to one coach, calculated columns (duration, lock, last use) in one query | `app/repositories/` |
| Models | ORM mapping of the existing tables and views (the schema is owned by the migrations in `db/`) | `app/models/` |
| Session | async engine, one session (unit of work) per request | `app/db/session.py` |
| Schemas | API contract (Pydantic), error model | `app/schemas/` |
| Cross-cutting | settings, errors, global handlers, JSON logging, metrics | `app/core/` |

The schema is **database-first**: tables, constraints and triggers are created by Alembic migrations (`db/migrations/`), the ORM models map them. This keeps the business rules that the database guarantees (constraints, triggers) in one place. The backend connects as `kinetune_api` (group role `app_write`), never as a superuser or the migration owner; the library tables are read-only for it.

## SOLID principles

| Principle | In the code |
|---|---|
| **Single responsibility** | The router only translates HTTP to a service call (`api/v1/exercises.py`); the service holds the rules (`classify_variations` decides "easier / same / harder" from the two graphs); the repository only builds queries; error mapping lives in `core/error_handlers.py`, logging in `core/logging.py`, metrics in `core/metrics.py`. |
| **Open/closed** | A new error type is a new subclass of `AppError` with its own `status_code` and `code` (`core/errors.py`); the global handler does not change. New filters extend the `ExerciseFilter` dataclass without touching the routes of other resources. |
| **Liskov substitution** | `SqlAlchemyExerciseRepository` and the test `FakeExerciseRepository` (`tests/fakes.py`) both satisfy `ExerciseRepository`; the same `ExerciseService` and the same API tests run with either. |
| **Interface segregation** | `ExerciseRepository` declares only the seven read methods the service needs. Response schemas are split by use: `ExerciseSummary` for lists, `ExerciseDetail` for the card, `FamilyOut` for families, `BodyAreaOut` for the body-area filter — no "one big DTO". Lists that can grow are wrapped in one generic `Page[T]` (`app/schemas/pagination.py`); `limit` and `offset` are read by one shared dependency (`app/api/pagination.py`), so every list endpoint validates them the same way. |
| **Dependency inversion** | `ExerciseService` depends on the `ExerciseRepository` protocol, not on SQLAlchemy; the concrete class is chosen in one place, `api/deps.py`, through FastAPI dependencies (overridden in the tests). |

Other code rules: no magic strings (enums `ExerciseMode`, `StartingPose`, `ExerciseSort`, `VariationLevel`; constants `API_PREFIX`, `METRICS_PATH`); no duplication (shared helpers such as `_summary_fields`); docstrings and comments explain the *why*; `ruff check` and `ruff format` pass on the whole backend.

## API

REST over JSON, versioned under `/api/v1`; resources are nouns.

| Method | Path | What | Access |
|---|---|---|---|
| POST | `/api/v1/auth/login` | Log in with e-mail and password; sets the session cookie | public |
| POST | `/api/v1/auth/logout` | Remove the session cookie | public |
| GET | `/api/v1/auth/me` | The logged-in coach | coach |
| PATCH | `/api/v1/auth/me` | Settings: change the display name | coach |
| PUT | `/api/v1/auth/me/password` | Settings: change the password; other sessions are logged out | coach |
| GET | `/api/v1/exercises` | Exercise list: search, filters, sorting; paginated (`limit`, `offset`, `total`) | coach |
| GET | `/api/v1/exercises/{id}` | One exercise: joints, muscles, compensations, variations, regressions, progressions | coach |
| GET | `/api/v1/families` | Exercise families with the number of exercises (not paginated, about 20) | coach |
| GET | `/api/v1/body-areas` | Body areas for the body-part filter | coach |
| GET | `/api/v1/plans` | The coach's plans: search, status filter, sorting; paginated | coach |
| POST | `/api/v1/plans` | Create a plan (draft) | coach |
| GET | `/api/v1/plans/{id}` | One plan with its items in class order | coach |
| PATCH | `/api/v1/plans/{id}` | Change the title, notes or target duration | coach |
| POST | `/api/v1/plans/{id}/items` | Add an exercise (one side of an asymmetric exercise adds the other side) | coach |
| PATCH | `/api/v1/plans/{id}/items/{item_id}` | Change reps or side, move within or across phases | coach |
| DELETE | `/api/v1/plans/{id}/items/{item_id}` | Remove an item | coach |
| POST | `/api/v1/plans/{id}/copies` | Copy a plan (also a locked one) | coach |
| GET | `/api/v1/plans/{id}/check` | Plan check BR1–BR8 (read only) | coach |
| POST | `/api/v1/plans/{id}/finish` | Finish the plan: check, then ready ("Finish anyway" with warnings) | coach |
| GET | `/api/v1/sessions` | Upcoming (soonest first) or past sessions; paginated | coach |
| GET | `/api/v1/sessions/groups` | Group names of earlier sessions (suggestions) | coach |
| GET | `/api/v1/groups` | The coach's groups with completed classes, latest class and next session; paginated | coach |
| GET | `/api/v1/groups/summary` | History of a group: totals and repeated factors (counts only) | coach |
| GET | `/api/v1/groups/sessions` | Completed classes of a group with accepted recommendations; paginated | coach |
| POST | `/api/v1/sessions` | Create a session with a ready plan; random check-in token | coach |
| GET | `/api/v1/sessions/{id}` | One session with its check-in token | coach |
| PATCH | `/api/v1/sessions/{id}` | Change plan, group, start (while open) or participants present (while closed) | coach |
| DELETE | `/api/v1/sessions/{id}` | Delete a session (open, no check-ins) | coach |
| POST | `/api/v1/sessions/{id}/close` | Close the check-in with the number of participants present | coach |
| GET | `/api/v1/sessions/{id}/checkins/count` | Number of check-ins and status (live counter, polled every 5 s) | coach |
| GET | `/api/v1/sessions/{id}/checkins/summary` | Aggregated answers: counts per factor and body part | coach |
| GET, POST | `/api/v1/sessions/{id}/agent` | State of the recommendation agent; ask it for the AI set | coach |
| GET | `/api/v1/checkin/{token}` | The participant's form: coach name, start, body parts (EN, RU), open or closed | public |
| POST | `/api/v1/checkin/{token}` | One anonymous check-in (at most 30 per session) | public |
| GET | `/health` | Service and database status | public |
| GET | `/metrics` | Prometheus metrics (operational, hidden from the public API) | internal |

- The builder saves one action per request and every write answers with the whole plan; optimistic locking with `ETag` / `If-Match`. Coach endpoints take the coach from the `CurrentCoach` dependency (session cookie, [API → authentication](../api/reference/auth.md)).
- The OpenAPI 3.1 document is generated from the code, linted and compared with the answers of the API in the tests (`docs/api/schemas/openapi.json`); Swagger UI at `http://localhost:8000/docs`.
- Full documentation (guides, reference with examples, error taxonomy, strategy): [`docs/api/`](../api/README.md).

## Global error handling

All errors go through `app/core/error_handlers.py` and have one JSON body:

```json
{"error": {"code": "not_found", "message": "Exercise 999 does not exist", "request_id": "6e5bf0…"}}
```

| Situation | Status | `code` |
|---|---|---|
| Coach endpoint without a current coach (`UnauthorizedError`) | 401 | `unauthorized` |
| Unknown resource (service raises `NotFoundError`), a plan of another coach, or unknown URL | 404 | `not_found` |
| Change of a locked plan (`PlanLockedError`) | 409 | `plan_locked` |
| Finish without a target duration (`TargetDurationMissingError`) | 409 | `target_duration_missing` |
| Session with a plan that is not ready (`PlanNotReadyError`) | 409 | `plan_not_ready` |
| Session change the status does not allow (`SessionNotEditableError`), new day after check-ins (`SessionDateFixedError`), delete with check-ins (`SessionHasCheckinsError`), check-in already closed (`CheckinClosedError`), 30 check-ins reached (`CheckinFullError`) | 409 | `session_not_editable`, `session_date_fixed`, `session_has_checkins`, `checkin_closed`, `checkin_full` |
| A database rule refused a write (trigger, SQLSTATE `P0001`), duplicate or missing reference (`23505`, `23503`) | 409 | `conflict` (the trigger's message, never SQL) |
| `If-Match` does not match the plan version (`PreconditionFailedError`) | 412 | `plan_changed` |
| Wrong method | 405 | `http_error` |
| Invalid query or path parameter or body field (Pydantic), unknown body field, or a value a rule does not allow (`InvalidValueError`: inactive exercise, one side of a symmetric exercise), other constraint (`22xxx`, `23514`) | 422 | `validation_error` (+ `details` per field) |
| Deadlock, serialization failure, lock or statement timeout (`40P01`, `40001`, `55P03`, `57014`) | 503 | `service_unavailable` |
| Database not reachable (SQLAlchemy `OperationalError` / `InterfaceError`, or a network error of a new asyncpg connection: refused, host not found, timeout) | 503 | `service_unavailable` |
| Any other exception | 500 | `internal_error` — generic message to the client, stack trace only in the log |

The application never answers 200 to an error and never crashes on an exception; every status code is tested (`tests/integration/test_api.py`).

## Logging

- **Structured:** one JSON object per line on stdout (`app/core/logging.py`), including uvicorn's own start and stop messages. Fields: `time`, `level`, `logger`, `message`, and for requests `request_id`, `method`, `path`, `status`, `duration_ms`.
- **Key events:** every request (one line), database unavailability and unhandled errors with the stack trace (`kinetune.errors`).
- **Correlation id:** `X-Request-ID` is taken from the request (nginx creates one) or generated, returned to the client and written to the backend and nginx logs — one request can be followed through both.
- **Privacy (NFR7):** no client IP address anywhere — uvicorn's access log is off, the request log has no address. The check-in token in a path is logged as `***` (`mask_token`).
- **Available for analysis:** `docker compose logs backend | jq`; in the monitoring environment all services go to one Fluent Bit stream ([containers → centralized logging](../containers/README.md#centralized-logging-fluent-bit)).

## Configuration, secrets and security

- **No hard-coded configuration:** all settings come from environment variables (`app/core/config.py`, pydantic-settings); a missing required value or an empty database password stops the application with a clear validation error on the first database access (the healthcheck, so the container never becomes healthy).
- **Secrets:** the database password from `DB_PASSWORD` (local) or from a Docker secret file (`DB_PASSWORD_FILE`, production); the key that signs access tokens from `JWT_SECRET` or `JWT_SECRET_FILE` (at least 32 characters; required in production, in development an empty value means a random key per start); the optional key of the language model from `OPENAI_API_KEY` or `OPENAI_API_KEY_FILE` (empty = no AI); `.env` and `secrets/` are git-ignored. Details: [containers → secrets](../containers/README.md#secrets-management).
- **Input validation:** every query and path parameter has a type and limits (e.g. `difficulty` 1–3, `q` 2–100 characters, enums for `mode`, `sort`); invalid input → 422.
- **SQL injection:** queries are built with the ORM and bound parameters only (no string concatenation).
- **Login and the current coach (NFR5):** `POST /auth/login` checks the argon2id hash and sets the access token (JWT, HS256, 7 days, PyJWT) as an `HttpOnly`, `SameSite=Strict` cookie on `/api` (`Secure` in production). Every coach endpoint, the library included, takes the coach from one dependency, `CurrentCoach` (`app/api/auth.py`), which reads the account on every request: active, coach role, token issued after `password_changed_at`. The OpenAPI document marks these operations with the `cookieAuth` scheme and the public ones with `security: []`; a test walks all routes of the application and expects `401` without a valid cookie on every operation that is not listed as public (`tests/integration/test_auth_api.py`). A wrong e-mail and a wrong password give the same `401 invalid_credentials`, with the same hashing work. Why JWT and not a session table: [API → authentication](../api/reference/auth.md#how-it-works).
- **CSRF:** `SameSite=Strict`, plus an Origin check: a `POST`, `PATCH` or `DELETE` with an `Origin` of another host answers `403 origin_not_allowed` (nginx passes the `Host` header with the port).
- **Rate limits (per account, no IP addresses):** 120 coach requests per account a minute; 5 failed logins (or wrong current passwords in Settings) per e-mail in 15 minutes; over the limit `429 too_many_requests` with `Retry-After`. Reasoning (also the answer to the rate-limiting item of the AI criteria, decided 23 Nov 2026): IP addresses are personal data and must not be stored or logged (NFR7, LR1), so the keys are the coach account and the login e-mail; the public check-in is protected by its window and the 30 answers per session instead; the recommendation agent has its own, stricter limit: 10 runs in an hour per coach. Counters in process memory (one backend process); several instances would need a shared store. Details: [API → rate limits](../api/reference/auth.md#rate-limits).
- **No development shortcut:** every environment needs the login (the fallback `DEV_COACH_ID` was removed with the login page, plan step 6.3). The API tests log in with a signed test cookie (`client` fixture in `tests/conftest.py`).
- **Ownership:** every plan query is limited to the current coach; a plan of another coach answers `404`, like a missing one, so plan ids of other coaches cannot be discovered.
- **Passwords:** the database accepts only argon2id hashes in `app_user.password_hash` (CHECK constraint, migration 0004); the backend hashes and checks them with argon2-cffi and signs tokens with PyJWT (both MIT) — no own crypto, no home-made JWT.
- **Container:** non-root user, read-only root file system and no capabilities in production ([containers → prod](../containers/README.md#prod-ready-images-network-policy-hardening)).

## Account script

There is no sign-up and no "forgot password" (decided 10 Dec 2026). Coach accounts are created and passwords reset by a command-line script that runs **inside the backend container**, with the backend's settings and database role (`kinetune_api` has INSERT/UPDATE on `app_user` and INSERT on `user_role`), and with the same password rule as Settings (10–256 characters, not only spaces; argon2id):

```bash
docker compose exec backend python -m app.cli.accounts list
docker compose exec backend python -m app.cli.accounts create --email anna@example.com --name "Anna"
docker compose exec backend python -m app.cli.accounts reset-password --email anna@example.com
docker compose exec backend python -m app.cli.accounts deactivate --email anna@example.com
docker compose exec backend python -m app.cli.accounts activate --email anna@example.com
```

Production (on the runner): `docker compose -p kinetune_prod exec backend python -m app.cli.accounts …` from `~/kinetune-prod`. The first coach account of a new production database is created this way (production has no test data).

- The password is **never an argument** (it would stay in the shell history and the process list): the script asks twice on a terminal, or reads one line from standard input with `--password-stdin` (`docker compose exec -T backend … --password-stdin < file`).
- `reset-password` and `deactivate` log out every session of the account at its next request (`password_changed_at` moves; `is_active` is read on every request).
- E-mails are stored in lower case and must be unique; `list` shows id, e-mail, name, roles, active and last login. Exit codes: 0 done, 1 refused (rule, unknown or used e-mail), 2 wrong usage or no database.

Why the backend container and not the db-tools image with `kinetune_admin` (considered first): one password rule and one hashing code for Settings and the script, tests in the backend suite, and no extra dependencies in the db-tools image; the backend role already has exactly the grants this needs.

## Database access

- One session per request (`app/db/session.py`), `pool_pre_ping` against dropped connections; the engine is created on first use, so importing the app needs no database.
- **One transaction per business operation:** repositories never commit; a write service method commits once at the end. On any error nothing is committed and the session rolls back when it closes, so a request never leaves half a change (e.g. an item without its pair side).
- **Rules in two places:** the service checks the plan rules first (owner, lock, version, active exercise, symmetric side) and answers with a clear error; the database triggers stay the final guarantee (lock, status order, symmetric side). Write services lock the plan row `FOR UPDATE` first, so closing a check-in (which locks it `FOR SHARE`) cannot lock the plan in the middle of a change.
- **No N+1 queries:** related data is loaded with `selectinload` / `joinedload` in a fixed number of queries per request (list: 2 queries; card: one query per relation).
- The queries follow the indexes of the schema (e.g. `exercise_family_member(family_id)` for variations, the unique pair index of `exercise_relation` for progressions); see the [database report](../database/README.md).

## Running without Docker (development)

The backend can also run directly on the host, against the database of the running stack (`docker compose up -d db migrate`, library imported). From `backend/`:

```bash
python -m venv .venv && source .venv/bin/activate
pip install --require-hashes -r requirements-dev.lock
DB_HOST=localhost DB_PORT=5432 DB_NAME=kinetune DB_USER=kinetune_api \
DB_PASSWORD=<API_PASSWORD from .env> \
  uvicorn app.main:app --reload            # http://localhost:8000/docs
```

`DB_PORT` is the `DB_PORT` of `.env` (default 5432). Log in on the frontend's login page (test data: `laura@kinetune.test`, `Test-Only-2026!`). Without `JWT_SECRET` the tokens are signed with a random key, so a restart logs the coach out. Alternative inside Docker with auto-reload and a debugger: `docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d` ([containers → environments](../containers/README.md#environments-dev--test--prod)).

## Tests and code quality

- 731 tests: unit (the plan check rule by rule with the edge cases decided by the author, the recommendation engine (triggers, the choice of the candidate, pairs, repetitions for the class length, BR1–BR8 for any set of decisions), the recommendation agent with a fake language model, decisions with Undo, Finish preparation, the class view, Finish class and the automatic completion, the group history, services including the plan builder, Finish, the session rules and the public check-in, passwords, tokens and login, Settings, the account script and the rate limiter, plan display status, settings including the token key, logging, errors), API integration with fake repositories (NFR5 over every operation of the application, login, logout, the cookie flags, the origin check, Settings, password change logs out other sessions, 429 per coach and after failed logins, status codes including 401, 403, 409, 412, validation of bodies, error body, database errors translated, metrics, the security scheme in OpenAPI), tests on the real database with the imported library and the test data (repositories, the plan builder and Finish with the triggers, sessions with the life cycle triggers, check-ins up to the limit of 30, login with the test accounts and the password-change trigger, Settings and every account-script operation, the check of the test plans, the rule texts in the database, NFR2 timing; each test rolled back). Coverage **99 %** with the database, **90 %** without (threshold 80 %: the criteria ask 70 %, their maximum level 80 %).
- All suites run in containers with one command: `scripts/test-in-docker.sh`. Strategy and numbers: [`docs/testing.md`](../testing.md).
- Linters: `ruff check`, `ruff format --check` (no errors, no warnings in the test output).

## Dependencies and vulnerabilities

| Check | Result (checked again 18 Dec 2026) |
|---|---|
| `pip-audit` on `requirements.lock` (runtime) | no known vulnerabilities (also `db/requirements.lock`) |
| `pip-audit` on `requirements-dev.lock` | no known vulnerabilities (`pytest` updated to 9.0.3 for PYSEC-2026-1845) |
| In CI | the job "Dependency audit" runs these checks on every push |
| Trivy scan of the backend image | no fixable HIGH/CRITICAL issue; earlier findings fixed (FastAPI 0.115 → 0.160, Starlette 1.10, Alpine package updates) — [containers → scanning](../containers/README.md#vulnerability-scanning) |

## Deployment

- **Packaged:** multi-stage Docker image `kinetune-backend:<APP_VERSION>` on the project's Alpine base image; healthcheck `GET /health`, graceful shutdown, resource limits.
- **Production configuration ready:** `docker-compose.prod.yml` — ready images with an explicit version (optionally from a registry), Docker secrets, internal database network, read-only file system ([containers → environments](../containers/README.md#environments-dev--test--prod)).
- **Automatic deployment:** after every green CI run on `main` the Deploy workflow starts the tested images from GHCR on a self-hosted runner (Compose project `kinetune_prod`), runs the migrations, checks the stack and rolls back on failure ([CI/CD → Deployment](../cicd/README.md#deployment-cd)).
- **Status: deployed on 27 Dec 2026** on a server in the EU region (AWS Frankfurt, GDPR), reachable at <https://kinetune.live> since 28 Dec 2026 ([cloud guide](../cloud/README.md)).

## Maximum level: status

| Item | Status | Notes |
|---|---|---|
| CI/CD: build, test, image, registry, deploy | Done | GitHub Actions: checks, tests, images in GHCR, deployment with rollback — [CI/CD](../cicd/README.md) |
| Microservices | Not used | a modular monolith fits one developer, one coach and the deadline; the modules (api / services / repositories) are separated so a service could be split off later |
| Asynchronous communication (queues) | Not used | no long-running or cross-service work yet; the LLM call will be an optional, time-boxed step (≤ 5 s) inside the request |
| Caching | Not used | ~100 exercises, one coach: the database answers in milliseconds (p95 8 ms measured); a cache would add complexity without benefit |
| System monitoring | Done | Prometheus: request count, durations, errors, process and container metrics (`/metrics`, cAdvisor); graphs in the Prometheus UI (Grafana is AGPL, not used) — [Monitoring](../containers/README.md#monitoring) |
| Log management | Done | structured JSON logs, central Fluent Bit stream, filtering and search with `jq`; ELK and Loki not used (SSPL / AGPL licences) — [Centralized logging](../containers/README.md#centralized-logging-fluent-bit) |
| Request tracing (correlation id) | Done | `X-Request-ID` from nginx through the backend, in both logs and in every error body |
| Alerting | Partly | 5 Prometheus alert rules (backend down, error rate, slow requests, memory, log collector); notifications (Alertmanager) not set up |
| Quality gates in CI/CD | Done | linters, tests, coverage ≥ 80 % (backend), `pip-audit`, image scan, SonarCloud quality gate; required checks for `main` — [Quality gates](../cicd/README.md#quality-gates) |

## Common mistakes: how they are avoided

| Mistake | In this backend |
|---|---|
| Insecure hashing, plain-text secrets | argon2id only (database CHECK); secrets only in environment / Docker secrets |
| Missing input validation | typed parameters with limits; ORM with bound parameters |
| Missing error handling, wrong status codes | global handlers, one error body, 404/405/422/500/503 tested |
| Database inconsistency | ORM models map the migrated schema; repository tests run against the real database; the data dictionary documents every column |
| Missing API documentation | OpenAPI + `docs/api/` |
| Poor code quality, no modularity | layers and modules as above, docstrings, ruff |
| Inefficient queries | eager loading with `selectinload`, indexed lookups |
| Hard-coded configuration, magic strings | environment variables; enums for the stored statuses and decisions (`SessionStatus`, `PlanStatus`, `Decision`, also in the repository queries) and named constants |
| Code duplication | shared helpers and schemas |
| No test coverage | 99 % |
| Not following REST | resource URLs, `GET` for reads, versioned prefix, correct status codes |
| Stubs instead of a real API | every endpoint reads PostgreSQL through the repository; no static JSON |
