# Documentation strategy

## Approach

- **Code-first specification.** The OpenAPI 3.1 document is generated from the FastAPI code (routers, Pydantic models, error models), so it cannot drift from the implementation. `backend/scripts/export_openapi.py` writes it to [`schemas/openapi.json`](schemas/openapi.json), which is version-controlled.
- **Linted.** The specification is checked with **Redocly CLI** (`recommended` rules, plus "every operation has a 4XX response" as an error). Accepted exceptions are listed with a reason in [`.redocly.lint-ignore.yaml`](.redocly.lint-ignore.yaml); rules that are switched off have their reason in [`redocly.yaml`](redocly.yaml).
- **Hand-written guides** (Markdown) add what a generated reference cannot: getting started, tutorials, the error taxonomy, architecture and the meaning of the domain fields.
- **The frontend uses the same document.** Its types are generated from the specification, and CI checks that they are up to date ([frontend, Types](../frontend/architecture.md#types)).
- **Real examples in the specification.** `backend/scripts/record_api_examples.py` calls the API on a stack with the test data and records one request and one answer per operation (`backend/app/api/examples.json`); the specification and Swagger UI show them. Only the two agent operations are written by hand, because they need a language model. More requests, also errors: [examples/requests.http](examples/requests.http).
- **Contract tests.** Every request of the API tests is compared with the specification: the operation, the status and the body (`backend/tests/contract.py`). An answer that is not documented fails the test. The recorded examples are checked in the same way.
- **Checked in CI.** The pipeline generates the specification again; a difference from the committed file stops it. Then Redocly checks the document.

## Tools

| Tool | Use |
|---|---|
| FastAPI | Generates the OpenAPI document; serves Swagger UI (`/docs`) and ReDoc (`/redoc`) |
| Redocly CLI 1.25 | Lints the specification |
| Markdown + Mermaid | Guides and diagrams (rendered by GitHub) |

Commands (from the repository root):

```bash
# record the examples again: only on a throw-away stack with fresh test data
python3 backend/scripts/record_api_examples.py http://localhost:8000
# regenerate the specification after an API change
docker run --rm -v "$PWD:/repo" -w /repo/backend <backend image> python scripts/export_openapi.py
# lint it
docker run --rm -v "$PWD/docs/api:/spec" -w /spec node:22-alpine npx --yes @redocly/cli@1.25.11 lint
```

## Conventions

| Topic | Rule |
|---|---|
| Paths | Plural nouns, lower case, no verbs: `/exercises`, `/exercises/{exercise_id}`, `/plans/{plan_id}/items`; an action that creates something is a sub-collection: `POST /plans/{plan_id}/copies`. Exception: `POST /plans/{plan_id}/finish`, an action with its own rules (check, then status steps) that is no resource of its own. The steps of a session work the same way: `POST /sessions/{session_id}/close`, `…/finish-preparation` and `…/finish` move it to its next status. `GET /plans/{plan_id}/check` reads the result of the check as a resource |
| Fields and parameters | `snake_case`, same names as the database columns where possible |
| Enumerations | Lower-case `snake_case` values, defined once in `app/schemas/` |
| Errors | One body for all errors; stable `code` values ([errors](reference/errors.md)) |
| Methods | `GET` reads (reading sessions also completes a class that has ended); `POST` creates (`201`, `Location` header); `PATCH` changes only the fields sent; `PUT` replaces the password; `DELETE` removes. Plan writes answer with the whole plan |
| Concurrency | Optimistic locking with `ETag` / `If-Match` (plan `version`); a stale version → `412` |
| Folder structure | `guides/` (tasks), `reference/` (endpoints, models, errors), `examples/` (runnable requests), `schemas/` (specification) |
| Identifiers | Integers. A check-in has a random token instead, and a group has no id: its name is a query parameter |
| Updates | A change of behaviour changes the code, the specification and the pages in the same commit |
| Files | Lower case with hyphens; English |
| Formatting | One H1 per page; tables for parameters and codes; JSON examples indented with 2 spaces; long answers are shortened |

## Versioning

- The major version is in the path: `/api/v1`. A breaking change (removing or renaming a field, changing a type or a status code) needs `/api/v2`; additions (new fields, endpoints, optional parameters) stay in v1.
- `info.version` in the specification follows semantic versioning; every change is recorded in the [changelog](CHANGELOG.md).
- **Before 1.0.0** the API has one client, the platform's own frontend, which is released together with the backend. As semantic versioning allows for 0.x versions, a breaking change can then stay in `/api/v1`: it raises the minor version and is marked **Breaking** in the changelog. From 1.0.0 on, the rule above applies without exceptions.

## Pagination

Every list that can grow returns one page and the total, in one format for all of them ([Page](reference/data-models.md#page)):

```json
{ "items": [ ... ], "total": 100, "limit": 20, "offset": 0 }
```

| Rule | Value |
|---|---|
| Parameters | `limit` (1–100, default 20) and `offset` (≥ 0, default 0); other values → `422 validation_error` |
| `total` | Counted after the filters, so a client knows how many items are left (`total - offset - items`) |
| Order | Always stable: the sort column, then the id, so pages never overlap or skip an item |
| After the last page | `200` with an empty `items` and the real `total` |
| Lists | `GET /exercises`, `GET /plans`, `GET /sessions`, `GET /groups` and `GET /groups/sessions` |

**Why offset and not a cursor.** The data is small (about 100 exercises; tens of plans and sessions per coach) and changes rarely (the library only through the import script). Offset pagination is simple to use and to explain, lets the client show "N left", and costs nothing at this size. A cursor (keyset) would only pay off for large tables that change while the client reads them; then it can be added as an option without breaking the format.

**Not paginated on purpose:** `/families` (about 20 rows) and `/body-areas` (10 rows) are reference data that a client needs whole, e.g. for filter options. Pages would only add requests.

The coach UI loads more with a "Show more" button (no infinite scroll, no page numbers).

## Repeated requests

A client sometimes sends a request twice, for example after a lost connection. There is no idempotency key; the API answers like this:

| Request | A second time |
|---|---|
| `GET` | Safe. (Reading sessions can complete a class that has ended; this happens once) |
| `PATCH`, `PUT` | Safe: the same values change nothing. The password change is refused, because the current password is no longer valid |
| `DELETE` of a session or a plan item | `404`: it is already gone |
| `DELETE` of a decision (Undo) | Safe: without a decision it changes nothing |
| `POST …/close` | `409 checkin_closed` |
| `POST …/decision` | `409 already_decided` |
| `POST …/finish-preparation`, `POST /sessions/{id}/finish` | `409 session_not_editable` |
| `POST /plans/{id}/finish` | Safe: a ready plan stays ready |
| `POST …/agent` | `409 agent_running` while a run works; later it starts a new run |
| `POST` that creates a plan, plan item, copy or session | **Creates a second object.** With `If-Match`, a repeated plan item answers `412`, so nothing is added twice |
| `POST /checkin/{token}` | **Counts as a second answer.** The server cannot recognise a person (privacy); the form prevents it with a flag in the browser, and a session takes at most 30 answers |

**Why no idempotency key.** The API has one client, and its forms disable the button while a request runs. The actions that must not happen twice are protected by the status of the session, checked in the same transaction.

## Known gaps

- **Guides and `requests.http` are not run automatically.** The author runs them after a change; only the specification, its examples and the answers of the API are checked in CI.
- **The interactive pages are only local.** Production publishes only the application and `/api/`, not Swagger UI and ReDoc. The Markdown pages can be read in the repository.
- **No documentation site with a search.** For one developer and one client the repository is enough.
