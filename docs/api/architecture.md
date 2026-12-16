# Architecture overview

## System context

```mermaid
flowchart LR
    coach([Coach<br/>browser]) -->|HTTPS| fe[Frontend SPA<br/>React, served by nginx]
    participant([Participant<br/>phone, anonymous]) -.->|planned: check-in| fe
    fe -->|/api/v1 JSON| api[Backend API<br/>FastAPI]
    api -->|SQL as kinetune_api| db[(PostgreSQL 18<br/>schema kinetune)]
    xlsx[[Library spreadsheet]] -->|import script<br/>as kinetune_admin| db
    api -.->|planned: explanations| llm[(External LLM)]
```

The library is written only by the import script; the API reads it. Dashed arrows are planned parts.

## Request flow

```mermaid
sequenceDiagram
    participant C as Client
    participant M as RequestLogMiddleware
    participant R as Router (api/v1/exercises.py)
    participant S as ExerciseService
    participant P as SqlAlchemyExerciseRepository
    participant D as PostgreSQL
    C->>M: GET /api/v1/exercises/1
    M->>R: request (request id assigned)
    R->>R: validate path/query (Pydantic)
    R->>S: get_exercise(1)
    S->>P: get_exercise, list_variations, list_regressions, list_progressions
    P->>D: SELECT ... (bound parameters)
    D-->>P: rows
    P-->>S: ORM objects
    S->>S: classify variations (same_level / easier / harder)
    S-->>R: ExerciseDetail
    R-->>M: 200 JSON
    M-->>C: response + X-Request-ID, one JSON log line
    Note over S,M: NotFoundError -> 404, validation -> 422,<br/>database down -> 503, other -> 500 (global handlers)
```

## Modules (backend)

| Module | Responsibility |
|---|---|
| `app/api/` | HTTP layer: routers, parameter validation, dependency wiring (`deps.py`), the current coach of a request (`auth.py`: the session cookie checked by one dependency for every coach endpoint, plus the same-origin check) |
| `app/services/` | Business logic (e.g. variation levels from the two graphs) |
| `app/repositories/` | Data access; the service depends on a protocol, so tests use an in-memory fake |
| `app/models/` | SQLAlchemy ORM models over the existing schema (created by Alembic migrations in `db/`) |
| `app/schemas/` | Pydantic request/response models and enumerations; the OpenAPI schemas come from here |
| `app/core/` | Settings from environment variables, passwords and access tokens (`security.py`: argon2id, JWT through libraries), JSON logging, Prometheus metrics (`metrics.py`: `GET /metrics`, an operational endpoint hidden from the OpenAPI document and not proxied by nginx), error classes and global handlers |

## Resources

| Resource | Endpoints | Notes |
|---|---|---|
| Coach account | `/api/v1/auth/login`, `/api/v1/auth/logout`, `/api/v1/auth/me`, `/api/v1/auth/me/password` | Login sets the session cookie; login and logout are public; Settings change the name and the password |
| Exercise | `/api/v1/exercises`, `/api/v1/exercises/{id}` | Read-only, coach only |
| Plan | `/api/v1/plans`, `/api/v1/plans/{id}`, `/api/v1/plans/{id}/items/{item_id}`, `/api/v1/plans/{id}/copies`, `/api/v1/plans/{id}/check`, `/api/v1/plans/{id}/finish` | Coach only; the builder saves one action per request; the check BR1–BR8 is read only |
| Family | `/api/v1/families` | Read-only; families are the hubs of the variation graph |
| Body area | `/api/v1/body-areas` | Read-only reference data for the body-area filter |
| Health | `/health` | Outside the versioned API |
