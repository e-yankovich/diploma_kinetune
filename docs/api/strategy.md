# Documentation strategy

## Approach

- **Code-first specification.** The OpenAPI 3.1 document is generated from the FastAPI code (routers, Pydantic models, error models), so it cannot drift from the implementation. `backend/scripts/export_openapi.py` writes it to [`schemas/openapi.json`](schemas/openapi.json), which is version-controlled.
- **Linted.** The specification is checked with **Redocly CLI** (`recommended` rules, plus "every operation has a 4XX response" as an error). Accepted exceptions are listed with a reason in [`.redocly.lint-ignore.yaml`](.redocly.lint-ignore.yaml).
- **Hand-written guides** (Markdown) add what a generated reference cannot: getting started, a tutorial, the error taxonomy, architecture and the meaning of the domain fields.
- **Real examples.** Example requests and responses are taken from the running API with the imported library ([examples/requests.http](examples/requests.http)).

## Tools

| Tool | Use |
|---|---|
| FastAPI | Generates the OpenAPI document; serves Swagger UI (`/docs`) and ReDoc (`/redoc`) |
| Redocly CLI 1.25 | Lints the specification |
| Markdown + Mermaid | Guides and diagrams (rendered by GitHub) |

Commands (from the repository root):

```bash
# regenerate the specification after an API change
docker run --rm -v "$PWD:/repo" -w /repo/backend <backend image> python scripts/export_openapi.py
# lint it
docker run --rm -v "$PWD/docs/api:/spec" -w /spec node:22-alpine npx --yes @redocly/cli@1.25.11 lint
```

## Conventions

| Topic | Rule |
|---|---|
| Paths | Plural nouns, lower case, no verbs: `/exercises`, `/exercises/{exercise_id}`, `/plans/{plan_id}/items`; an action that creates something is a sub-collection: `POST /plans/{plan_id}/copies`. Exception: `POST /plans/{plan_id}/finish`, an action with its own rules (check, then status steps) that is no resource of its own; `GET /plans/{plan_id}/check` reads the result of the check as a resource |
| Fields and parameters | `snake_case`, same names as the database columns where possible |
| Enumerations | Lower-case `snake_case` values, defined once in `app/schemas/` |
| Errors | One body for all errors; stable `code` values ([errors](reference/errors.md)) |
| Methods | `GET` reads and never changes data; `POST` creates (`201`, `Location` header); `PATCH` changes only the fields sent; `DELETE` removes. Plan writes answer with the whole plan |
| Concurrency | Optimistic locking with `ETag` / `If-Match` (plan `version`); a stale version → `412` |
| Folder structure | `guides/` (tasks), `reference/` (endpoints, models, errors), `examples/` (runnable requests), `schemas/` (specification) |
| Formatting | One H1 per page; tables for parameters and codes; JSON examples formatted with 2 spaces |

## Versioning

- The major version is in the path: `/api/v1`. A breaking change (removing or renaming a field, changing a type or a status code) needs `/api/v2`; additions (new fields, endpoints, optional parameters) stay in v1.
- `info.version` in the specification follows semantic versioning; every change is recorded in the [changelog](CHANGELOG.md).
- **Before 1.0.0** (the prototype, until the pilot) the API has one client, the platform's own frontend, which is released together with the backend. As semantic versioning allows for 0.x versions, a breaking change can then stay in `/api/v1`: it raises the minor version and is marked **Breaking** in the changelog. From 1.0.0 on, the rule above applies without exceptions.

## Pagination

Every list that can grow returns one page and the total, in one format for all of them ([Page](reference/data-models.md#page)):

```json
{ "items": [ ... ], "total": 98, "limit": 20, "offset": 0 }
```

| Rule | Value |
|---|---|
| Parameters | `limit` (1–100, default 20) and `offset` (≥ 0, default 0); other values → `422 validation_error` |
| `total` | Counted after the filters, so a client knows how many items are left (`total - offset - items`) |
| Order | Always stable: the sort column, then the id, so pages never overlap or skip an item |
| After the last page | `200` with an empty `items` and the real `total` |
| Lists | `GET /exercises`, `GET /plans` and `GET /sessions` |

**Why offset and not a cursor.** The data is small (about 100 exercises; tens of plans and sessions per coach) and changes rarely (the library only through the import script). Offset pagination is simple to use and to explain, lets the client show "N left", and costs nothing at this size. A cursor (keyset) would only pay off for large tables that change while the client reads them; then it can be added as an option without breaking the format.

**Not paginated on purpose:** `/families` (about 20 rows) and `/body-areas` (10 rows) are reference data that a client needs whole, e.g. for filter options. Pages would only add requests.

The coach UI loads more with a "Show more" button (no infinite scroll, no page numbers).

## Known gaps

- **Prototype slice only:** login is not implemented yet; coach endpoints use a development stub ([plans → authentication](reference/plans.md#authentication)). Recommendations are not implemented yet.
- **No rate limits yet:** planned per coach account, never per IP address. The public check-in has no limit per address on purpose (NFR7, LR1); it is protected by the random token, by accepting answers only while the check-in is open, by at most 30 answers per session and by input validation.
- The specification is regenerated by hand; a CI check that it matches the code is planned with the CI/CD pipeline.
