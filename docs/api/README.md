# Kinetune API documentation

Kinetune is a hybrid recommendation system that helps a coach of group stretching classes adapt a training plan to the group's condition. This folder documents its HTTP API.

> **Version 0.18.0.** Available: **coach login** (session cookie) and **account settings** (name, password; rate limits), the **exercise library** (read-only), the coach's **plans with the plan builder and the plan check BR1–BR8**, **sessions** (create, change, close the check-in, aggregated check-in counts, recommendations BR9–BR11 with the coach's decisions, a second set chosen by an agent, the class plan) and the **history of a group** (coach endpoints), and the participant's **anonymous check-in** (public). See the [changelog](CHANGELOG.md).

## Contents

| Section | What you find there |
|---|---|
| [Getting started](guides/getting-started.md) | Start the stack, log in, call the API for the first time |
| [Tutorial: find a gentler exercise](guides/tutorial-find-a-gentler-exercise.md) | Step-by-step integration: login → families → filtered list → exercise → easier variation |
| [Tutorial: from a plan to a finished class](guides/tutorial-one-class.md) | The main process: session → anonymous check-ins → recommendations → decisions → class |
| [Advice for client developers](guides/client-advice.md) | Errors, waiting, versions of a plan, long operations, privacy |
| [Reference: authentication](reference/auth.md) | Login, logout, Settings (name, password), the session cookie, the token rules, CSRF protection, rate limits |
| [Reference: exercise library](reference/exercises.md) | Every endpoint with parameters, examples and status codes |
| [Reference: plans](reference/plans.md) | The coach's plans: list, one plan, the builder (items, paired sides, copies), versions, the plan check BR1–BR8 and Finish |
| [Reference: sessions](reference/sessions.md) | Sessions: life cycle, create, change, delete, close the check-in, live counter (polling), aggregated answers, recommendations and decisions, the agent, the class plan |
| [Reference: groups](reference/groups.md) | The coach's groups; history of a group: totals, repeated factors, completed classes |
| [Reference: check-in](reference/checkin.md) | The public anonymous check-in form: privacy, limit of 30 answers, validation |
| [Reference: health](reference/health.md) | Service and database status |
| [Reference: data models](reference/data-models.md) | JSON objects and enumerations |
| [Reference: errors](reference/errors.md) | Error structure, codes, recovery steps |
| [Architecture overview](architecture.md) | System context, request flow, modules |
| [Documentation strategy](strategy.md) | Tools, standards, naming, versioning, pagination, repeated requests, known gaps |
| [Changelog](CHANGELOG.md) | API versions and changes |
| [Specification](schemas/openapi.json) | OpenAPI 3.1, generated from the code with an example for every operation, linted with Redocly CLI, compared with the real answers in the tests |
| [Examples](examples/requests.http) | Runnable requests (VS Code REST Client / JetBrains HTTP client) |

## Interactive documentation

When the backend runs, FastAPI serves the same specification as:

- Swagger UI: <http://localhost:8000/docs>
- ReDoc: <http://localhost:8000/redoc>
- raw JSON: <http://localhost:8000/openapi.json>

They are available only locally: the server publishes the application and `/api/`, nothing else.

## Basics

| | |
|---|---|
| Base URL | `http://localhost:8000/api/v1` (directly) or `http://localhost:8080/api/v1` (through the frontend) |
| Format | JSON (UTF-8) for every request and response, errors included |
| Authentication | Coach endpoints (library, plans, sessions, groups): session cookie from `POST /auth/login` (`cookieAuth`); check-in and health are public — see [authentication](reference/auth.md) |
| Versioning | Major version in the path (`/api/v1`); see [strategy](strategy.md#versioning) |
| Request id | Every response has an `X-Request-ID` header; send your own to correlate requests |
