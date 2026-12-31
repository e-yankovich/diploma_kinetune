# Kinetune

[![CI](https://github.com/e-yankovich/diploma_kinetune/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/e-yankovich/diploma_kinetune/actions/workflows/ci.yml)

Hybrid recommendation system for adapting group training plans (diploma project).
This repository contains the database layer and a prototype slice of the application: a FastAPI backend and a React frontend for the exercise library, all in one Docker Compose stack ([containers](docs/containers/README.md)). Every push is checked, built and tested by a CI/CD pipeline in GitHub Actions, which also deploys the tested images ([CI/CD](docs/cicd/README.md)).

## Diploma criteria: where they are implemented

The prototype slice covers one feature end to end — the **exercise library** (US1.2): list with filters, sorting and pagination, exercise card with muscles, joint load, easier and harder versions, compensations and families; families with search. The backend also serves the coach's plans: list with search, status filter and sorting, the plan builder API (add, change, move and delete items, paired sides, copies, optimistic locking) and the plan check BR1–BR8 with Finish; the plan screens come next. Each criterion has its own report; this README keeps the commands to start, test and change the system.

| Criterion | Where | What is done |
|---|---|---|
| **Database** | `db/`, report [`docs/database/`](docs/database/README.md) | PostgreSQL 18, schema `kinetune`, 28 tables in 6 subject areas normalised to 3NF (1:N, M:N, 1:1, a self-referencing exercise graph); keys, 55 CHECK constraints, 26 triggers and 28 functions with business rules (plan lock, status transitions, session edit/delete rules, undo of decisions, left/right pairs in recommendations), 9 views (incl. check-in summary and KPIs K2–K4), e-mail masking for reports; structure only through Alembic migrations 0001–0011; roles `app_read` ⊂ `app_write` ⊂ `app_admin`, the application never connects as superuser; argon2id-only password hashes; reference data, library import with validation and graph derivation, test data with edge cases; tests: DDL smoke 150 PASS, privileges 121 PASS, data-quality checks. Docs: data dictionary, integrity and transactions, security and access, test data, DBML schema. |
| **Backend** | `backend/`, report [`docs/backend/`](docs/backend/README.md) | FastAPI with layered architecture (routers → services → repositories behind a protocol), async SQLAlchemy 2.x ORM (asyncpg driver) over the existing schema, Pydantic validation, settings only from environment variables (the database password also from a Docker secret file, `DB_PASSWORD_FILE`), global error handling (one JSON error body, correct status codes 401/404/405/409/412/422/500/503, database errors translated), structured JSON logs without client IP addresses (uvicorn messages included), `/health`, Prometheus metrics at `/metrics`. Coach login and Settings (`/api/v1/auth/login`, `/auth/logout`, `/auth/me`, `/auth/me/password`: argon2id, JWT in an `HttpOnly`, `SameSite=Strict` cookie, Origin check; NFR5 tested over every operation), rate limits per coach account and per login e-mail (no IP addresses), an account script for coach accounts. Coach endpoints: the library `GET /api/v1/exercises` (filters, sorting, offset pagination), `GET /api/v1/exercises/{id}`, `GET /api/v1/families`, `GET /api/v1/body-areas`; plans (`/api/v1/plans`, `/plans/{id}`, `/plans/{id}/items/{item_id}`, `/plans/{id}/copies`, `/plans/{id}/check`, `/plans/{id}/finish`) and sessions (`/api/v1/sessions`, `/sessions/{id}`, `/sessions/{id}/close`, `/sessions/{id}/checkins/count`, `/sessions/{id}/checkins/summary`, `/sessions/{id}/recommendations`, `/sessions/{id}/recommendations/{rid}/decision`, `/sessions/{id}/finish-preparation`, `/sessions/{id}/plan`, `/sessions/{id}/finish`) through one `CurrentCoach` dependency; the recommendations BR9–BR11 as pure functions, calculated in the transaction that closes the check-in; the class plan with the decisions, "Finish class" and the automatic completion 15 minutes after the planned end; the public anonymous check-in (`/api/v1/checkin/{token}`, at most 30 answers per session, token masked in the logs). Unit, API and database tests: 522 tests, 99 % coverage ([`docs/testing.md`](docs/testing.md)). |
| **API documentation** | [`docs/api/`](docs/api/README.md) | OpenAPI 3.1 generated from the code ([`schemas/openapi.json`](docs/api/schemas/openapi.json)), linted with Redocly CLI and compared with the real answers in the tests; Swagger UI at `/docs`. Getting started guide, two step-by-step tutorials, advice for client developers, reference with real request/response examples and status codes, data models, error taxonomy, architecture diagrams, documentation strategy, versioning, changelog, runnable examples. |
| **Frontend** | `frontend/`, [`docs/frontend/architecture.md`](docs/frontend/architecture.md) | React 18 + TypeScript SPA built with Vite; coach UI shell (top navigation on desktop, bottom tab bar on mobile, Back on inner screens); 15 screens and the 404 page, each loaded on demand (`/login` (coach login; every coach screen needs it and returns there after a 401), `/c/:token` (participant check-in in English and Russian: energy, discomfort by body part or "No discomfort", poor sleep; closed / already checked in / thanks; browser flag, no account), `/sessions` (next session, Upcoming / Past, New session with a plan picker), `/sessions/:id` (live check-in counter, QR code and link, Close check-in with the number present, check-in summary with group counts only, edit, delete; then Prepare for class: recommendation cards in the class plan, Accept / Decline, Undo, Finish preparation with the safety check), `/sessions/:id/class` (class view: the plan with the decisions, Finish class, Class completed), `/sessions/:id/qr` (full-screen QR), `/plans` (plans list: search, status filter, sort, "Show more", Duplicate), `/plans/new` and `/plans/:id` (plan builder: autosave, exercise picker with "In plan" marks, drag-and-drop with dnd-kit, live plan check, Finish with warnings; a locked plan opens read only with "Duplicate to edit" and "Schedule a session"), `/library/exercises`, `/library/exercises/:id`, `/library/families`, `/rules` (the training rules in plain words), `/settings` (name, read-only e-mail, Change password, Log out), `/about` (also without login), 404; old library addresses redirect); pages / reusable components / hooks / centralised API client; types generated from the OpenAPI document; global state (library and plans filters, notifications) with Context + useReducer, auth state from `GET /auth/me` (HttpOnly cookie, never read by scripts); search with validation, reps and plan name validation, instant filter pills (mode, difficulty, family, body part, starting pose), sortable table (a "Sort" pill on phones), "Show more" pagination; error boundary, toasts, 401/403/404/500 handling, skeleton loading; responsive layout (phone/tablet/desktop, 44 px touch targets, WCAG AA contrast); ESLint + Prettier; Vitest + Testing Library tests: 196 tests, 92 % coverage; Playwright end-to-end tests with a real login. Docs: architecture and user-flow diagrams, approach, stack justification. |
| **Containerization** | `backend/Dockerfile`, `frontend/Dockerfile`, `db/Dockerfile`, `docker/python-base/`, `docker-compose.yml` + `docker-compose.{dev,test,prod,monitoring}.yml`, `scripts/` (build, tests, secrets), `monitoring/`, [`docs/containers/`](docs/containers/README.md) | One Dockerfile per service, own Python base image (Alpine) shared by backend and db-tools, multi-stage builds, BuildKit cache mounts, pinned base images, OCI labels, build script with vulnerability scan (Trivy), start-up metrics and clean-up of old images, dev/test/prod override files (debugger, tests in containers, internal database network and hardening in prod), Docker secrets for all passwords in prod, monitoring with Prometheus (API metrics, alert rules) and cAdvisor (container metrics), centralized logging with Fluent Bit, non-root users, `.dockerignore`, versioned image tags, healthchecks, graceful shutdown, resource limits, restart policies, JSON logs with rotation; Compose with start order db → migrate → backend → frontend, isolated networks, volume for the database, settings from `.env` (`.env.example`). Docs: images (purpose, base and why, size, optimizations, sizes before/after), containers, variables, container diagram, layer caching strategy, build pipeline diagram, vulnerability scan results, logging, metrics (build time, sizes, cold start, resource usage), resource requirements. Checklist with commands: [below](#containerization-requirement--where--how-to-check). |
| **CI/CD** | `.github/workflows/`, `scripts/deploy.sh`, `scripts/ci/`, `sonar-project.properties`, report [`docs/cicd/`](docs/cicd/README.md) | GitHub Actions. CI on every push and pull request in 13 jobs: lint and format (ruff, ESLint, Prettier, tsc, shellcheck, hadolint, compose, actionlint), OpenAPI up to date, dependency audit (pip-audit, npm audit), build, unit and API tests with coverage ≥ 70 %, integration tests in containers, e2e tests (Playwright), SonarCloud quality gate, images built with cache, scanned (Trivy) and published to GHCR with immutable tags. CD on a self-hosted runner on an AWS server, after a manual approval: Docker Compose deployment with automatic migrations, checks, HTTPS check and rollback ([cloud](docs/cloud/README.md)). Ruleset for `main` with required checks. Maximum directions: advanced CD, containerization, quality gates. Checklist: [below](#cicd-requirement--where--how-to-check). |

### Containerization: requirement → where → how to check

Commands run from the repository root with the stack started (`docker compose up -d --build`). Details: [`docs/containers/README.md`](docs/containers/README.md).

| Requirement | Where it is implemented | How to check |
|---|---|---|
| **Minimum — images** | | |
| Separate Dockerfile per service | `backend/Dockerfile`, `frontend/Dockerfile`, `db/Dockerfile` (migrate, import-library), `docker/python-base/Dockerfile` (base image); PostgreSQL: official image | `ls */Dockerfile docker/*/Dockerfile` |
| Correct layer order | all Dockerfiles: base → dependency list → install → code → labels; [Layer caching strategy](docs/containers/README.md#layer-caching-strategy) | change a file in `backend/app/`, run `docker compose build --progress=plain backend`: the dependency layers are `CACHED`, only `COPY app` runs |
| `.dockerignore` | `backend/`, `frontend/`, `db/`, `docker/python-base/` | `ls */.dockerignore docker/*/.dockerignore` |
| Settings only from environment variables | `docker-compose.yml` (`${VAR}` from `.env`), `backend/app/core/config.py`, `frontend/nginx/default.conf.template` (`${BACKEND_URL}`) | `docker compose config --no-interpolate \| grep '\${'` lists the variables; no host, port or password is written in the code |
| Volumes for persistent data | `docker-compose.yml`: named volume `pgdata` | `docker volume ls \| grep pgdata`; `docker compose down && docker compose up -d`: the data is still there |
| `EXPOSE` | backend 8000, frontend 8080 | `docker inspect -f '{{.Config.ExposedPorts}}' kinetune-backend:0.1.0 kinetune-frontend:0.1.0` |
| Reasonable image size (< 1 GB backend, < 500 MB frontend) | backend 205 MB, frontend 113 MB, db-tools 145 MB; [sizes before/after](docs/containers/README.md#image-size-before-and-after-optimization) | `docker image ls --filter label=kinetune.project=kinetune` |
| Package manager cache removed | pip/npm caches only in BuildKit cache mounts; pip removed from the base image and the venvs | `docker run --rm --user root --entrypoint sh kinetune-backend:0.1.0 -c 'ls -A /root/.cache \| wc -l; python -m pip --version'` → `0`, `No module named pip` |
| No compilers or dev tools | wheels only (`PIP_ONLY_BINARY=:all:` in the base image); Node only in the frontend build stage | `docker run --rm --entrypoint sh kinetune-backend:0.1.0 -c 'command -v gcc cc make \|\| echo "no compiler"'` |
| Multi-stage build | backend, db-tools, frontend: stages `build` → `runtime` | `grep -n '^FROM' backend/Dockerfile db/Dockerfile frontend/Dockerfile` |
| No secrets in images | settings at run time only; `.env` in every `.dockerignore`; `.env` git-ignored | `docker history --no-trunc kinetune-backend:0.1.0 \| grep -ciE 'password\|secret\|token'` → `0` |
| Non-root user | `USER app` (uid 10001, from the base image), `USER 101` (nginx) | `docker compose exec backend id` → `uid=10001(app)` |
| Versioned images, no `latest` | tag `APP_VERSION` (`.env`), pinned base images (`python:3.12.16-alpine`, `node:22.12-alpine`, `nginx-unprivileged:1.30.6-alpine`, `postgres:18.7`) | `docker compose images`; `grep -nE ':latest\b' docker-compose.yml */Dockerfile docker/*/Dockerfile` → nothing |
| No default passwords | `db/guard/check_passwords.sh` (db entrypoint wrapper) | copy `.env` to `.env.try` with `API_PASSWORD=change_me_api`, run `docker compose -p kinetune_try --env-file .env.try up db` → `ERROR: API_PASSWORD still has the sample value`; then `docker compose -p kinetune_try down -v` |
| **Minimum — Compose** | | |
| `docker-compose.yml`, everything starts with `up` | `docker-compose.yml` (commented) | `docker compose up -d --build && docker compose ps` → db, backend, frontend `healthy`, migrate `exited (0)` |
| Dependencies between services | `depends_on` with conditions: db `service_healthy` → migrate `service_completed_successfully` → backend `service_healthy` → frontend | start order in the output of `docker compose up -d` |
| Isolated networks | networks `data` (db, migrate, backend, one-shot tools) and `web` (backend, frontend) | `docker compose exec frontend wget -q -T 2 -O /dev/null http://db:5432` → `bad address 'db:5432'` (the frontend cannot even resolve the database) |
| Volumes for the database and uploaded files | `pgdata`; the application stores no uploaded files | `docker compose config --volumes` |
| Environment variables through `.env`, `.env.example` | `.env.example` (sample values, refused by the db guard); `.env` git-ignored | `git check-ignore .env`; `cat .env.example` |
| **Minimum — documentation** | | |
| Launch instructions | this README ([Quick start](#quick-start)), [Launch](docs/containers/README.md#launch) | follow the commands on a clean clone |
| Description of each image | [Images](docs/containers/README.md#images): purpose, base and why, size, optimizations | — |
| List of environment variables | [Environment variables](docs/containers/README.md#environment-variables) | compare with `.env.example` |
| Container architecture diagram | [Container architecture](docs/containers/README.md#container-architecture) (Mermaid) | renders on GitHub |
| Resource requirements | [Resource requirements](docs/containers/README.md#resource-requirements) | `docker stats --no-stream` |
| **Maximum — advanced optimization** | | |
| Custom base image | `docker/python-base/Dockerfile` → `kinetune-python-base`, used by backend and db-tools | `docker image inspect -f '{{.Config.Labels}}' kinetune-python-base:0.1.0` |
| Caching without rebuild when code is unchanged | layer order + BuildKit cache mounts | `docker compose build` twice: the second run takes ~3 s, all layers `CACHED` |
| Build pipeline with clean-up of old images | `scripts/docker-build.sh`: build → sizes → `--scan` → `--cold-start` → `--prune` / `--prune-cache`; [Build pipeline](docs/containers/README.md#build-pipeline) (diagram) | `scripts/docker-build.sh --prune` lists the Kinetune images with another tag than `APP_VERSION` and asks before removing them |
| Distroless or Alpine base images where possible | Alpine: backend, db-tools (via the base image), frontend build and runtime, cAdvisor; distroless: Prometheus, Fluent Bit; PostgreSQL stays on Debian (reason in the docs) | `docker run --rm --entrypoint cat kinetune-backend:0.1.0 /etc/alpine-release` |
| Layer caching strategy documented | [Layer caching strategy](docs/containers/README.md#layer-caching-strategy) | — |
| **Maximum — production-ready features** | | |
| Healthcheck for each container | db, backend, frontend, prometheus, cadvisor (every 1 s while starting, then every 5–30 s); one-shot and test containers are judged by their exit code; fluent-bit (distroless, no shell) is checked by its Prometheus target and the alert `LogCollectorDown` | `docker compose ps` |
| Resource limits | `deploy.resources` for every service, including monitoring and test services | `docker stats --no-stream` (column `MEM USAGE / LIMIT`) |
| Graceful shutdown with signal handling | exec-form `CMD`, PID 1 handles SIGTERM/SIGQUIT, `stop_grace_period` | `docker compose stop backend; docker compose logs backend \| tail -2` → `Application shutdown complete`; `docker inspect -f '{{.State.ExitCode}}' kinetune-backend-1` → `0` |
| Automatic restart on failure | `restart: unless-stopped` (long-running), `"no"` (one-shot) | `docker inspect -f '{{.HostConfig.RestartPolicy.Name}}' kinetune-backend-1` |
| Structured (JSON) logs | backend `app/core/logging.py`; nginx `log_format kinetune_json`; rotation `x-logging` | `docker compose logs --no-log-prefix backend frontend \| jq -c .` |
| **Maximum — extended configuration** | | |
| Separate compose files for dev/test/prod | `docker-compose.dev.yml`, `docker-compose.test.yml`, `docker-compose.prod.yml` on top of `docker-compose.yml`; [Environments](docs/containers/README.md#environments-dev--test--prod) | `docker compose -f docker-compose.yml -f docker-compose.prod.yml config --services` |
| Override files for different configurations | the three files change only what differs (`!reset`, `!override`); dev/test stages in `backend/Dockerfile` (`dev`) and `frontend/Dockerfile` (`test`) | `docker compose -f docker-compose.yml -f docker-compose.dev.yml config \| grep -A3 'target:'` → `dev` |
| Secrets management (Docker secrets) | prod: `secrets:` in `docker-compose.prod.yml`, files from `scripts/generate-secrets.sh` (git-ignored `secrets/`); `*_FILE` support in `db/guard`, `db/init`, `db/migrations/env.py`, `backend/app/core/config.py`, `import_library.py`; [Secrets management](docs/containers/README.md#secrets-management) | with the prod stack running: `docker inspect -f '{{.Config.Env}}' kinetune-backend-1` → only `DB_PASSWORD_FILE=/run/secrets/api_password`; `docker compose exec backend ls /run/secrets` → `api_password` |
| Network policies for additional isolation | prod: network `data` is `internal: true`; only the frontend port published; read-only root FS, `cap_drop: [ALL]`, `no-new-privileges` | with the prod stack running: `docker run --rm --network kinetune_data busybox:1.37.0 wget -T 3 http://example.com` → `bad address`; `docker compose exec backend grep CapEff /proc/1/status` → `0000000000000000` |
| **Maximum — monitoring and debugging** | | |
| Integration with Prometheus | backend `GET /metrics` (`backend/app/core/metrics.py`); `docker-compose.monitoring.yml` with Prometheus, `monitoring/prometheus/` (targets, alert rules); [Monitoring](docs/containers/README.md#monitoring) | `docker compose -f docker-compose.yml -f docker-compose.monitoring.yml up -d`, open <http://127.0.0.1:9090> → Status → Targets: `backend`, `cadvisor`, `prometheus` are `UP` |
| Centralized logging | Fluent Bit in `docker-compose.monitoring.yml` (log driver `fluentd` for all Kinetune containers), `monitoring/fluent-bit/fluent-bit.yaml`; [Centralized logging](docs/containers/README.md#centralized-logging-fluent-bit) | with the monitoring stack running: `docker compose -f docker-compose.yml -f docker-compose.monitoring.yml logs --no-log-prefix fluent-bit \| jq -r .container_name \| sort \| uniq -c` → records of db, migrate, backend, frontend |
| Debug mode with debugger connection | dev: debugpy on `127.0.0.1:5678`, `--reload`, code mounted; VS Code `launch.json` in the docs | `docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build`, attach the debugger, set a breakpoint in `backend/app/api/v1/exercises.py`, open `/api/v1/exercises` |
| Performance metrics for containers | cAdvisor in `docker-compose.monitoring.yml` | Prometheus → Graph: `100 * rate(container_cpu_usage_seconds_total{name=~"kinetune.+"}[1m])` |
| **Additional** | | |
| Tests in containers | `docker-compose.test.yml`, `scripts/test-in-docker.sh`, `db/tests/run_all_tests.sh` | `scripts/test-in-docker.sh` → `RESULT: all test suites passed` |
| **Presentation format** | | |
| Full docker-compose.yml with comments; build pipeline and service interaction diagrams | `docker-compose.yml` and the four override files, all commented; [Build pipeline](docs/containers/README.md#build-pipeline), [Container architecture](docs/containers/README.md#container-architecture), [Monitoring](docs/containers/README.md#monitoring), [Test](docs/containers/README.md#test-all-suites-in-containers) (Mermaid) | open the files; diagrams render on GitHub |
| Image descriptions: purpose, base and why, final size, main optimizations | [Images](docs/containers/README.md#images) (project and third-party images) | compare the sizes with `docker image ls` |
| Container descriptions: role, ports, volumes, variables, healthcheck, limits | [Containers](docs/containers/README.md#containers) (all services incl. monitoring and test) | compare with `docker compose config` |
| Metrics: build time, sizes before/after, cold start, resource usage | [Metrics](docs/containers/README.md#metrics) | `scripts/docker-build.sh --no-cache --cold-start` prints build time, sizes, cold and warm start per service, `docker stats` at rest and under load |
| **Restrictions (what you must not do)** | | |
| No secrets in Dockerfiles, images or commits | settings at run time; `.env`, `secrets/` git-ignored and in every `.dockerignore`; prod passwords as Docker secrets | `git ls-files \| grep -E '(^\|/)\.env$\|^secrets/'` → nothing; `docker history --no-trunc kinetune-backend:0.1.0 \| grep -ci password` → `0` |
| No `--privileged`; no `latest` tag | nothing privileged (cAdvisor reads with read-only mounts instead); every image and base image has an exact version | `grep -nE 'privileged: *true\|:latest\b' docker-compose*.yml */Dockerfile docker/*/Dockerfile` → nothing |
| No default passwords | `db/guard/check_passwords.sh` refuses empty and `change_me…` passwords before the database is created | see "No default passwords" above |
| No private images in public registries | CI publishes the images to GHCR as public packages on purpose: the code is open source and the images contain no secrets (settings and passwords only at run time) | `docker history --no-trunc ghcr.io/e-yankovich/kinetune-backend:sha-<commit> \| grep -ci password` → `0` |
| No root without justification | all project images run as `app`/`nginx`; Fluent Bit forced to `nobody`; only cAdvisor runs as root (reads the host cgroups; justified in the docs and in `docker-compose.monitoring.yml`) | `docker compose exec backend id` |
| No hard-coded paths, URLs, configuration | hosts, ports, credentials and versions from variables (`.env`, Compose); nginx gets `BACKEND_URL` from the environment | `grep -rn 'localhost' backend/app frontend/nginx` → nothing |
| No stateful containers without volumes | database in `pgdata`, Prometheus data in `promdata`; all other containers are stateless | `docker compose -f docker-compose.yml -f docker-compose.monitoring.yml config --volumes` |
| No fat container, no several processes without a supervisor | one service and one main process (PID 1) per container | `docker top kinetune-backend-1` |
| No `node_modules`, venv, `.git` in images; no `COPY . .` | `.dockerignore` + explicit `COPY` lists | `docker run --rm --entrypoint ls kinetune-backend:0.1.0 /app` → `app` only |
| Correct layer order; no package installs at run time; package cache cleared | dependencies before code; all installs at build time, pip removed from the runtime images; caches only in BuildKit cache mounts | see "Correct layer order" and "Package manager cache removed" above |
| No images with known vulnerabilities | Trivy scan in the pipeline: project images fail on any fixable HIGH/CRITICAL issue; accepted, non-exploitable findings with reason and expiry in `docker/trivyignore.yaml`; [Vulnerability scanning](docs/containers/README.md#vulnerability-scanning) | `scripts/docker-build.sh --scan` → `project images: no fixable HIGH/CRITICAL vulnerabilities` |
| No missing `.dockerignore` | one per build context | see "`.dockerignore`" above |
| Exit codes and OS signals handled | exec-form `CMD`, PID 1, `stop_grace_period`; one-shot containers gate the start-up by exit code; scripts use `set -euo pipefail` | see "Graceful shutdown with signal handling" above |
| Logs to stdout/stderr, not files | all services; PostgreSQL text log on stderr; the central collector writes to stdout | `docker compose logs <service>` |

### CI/CD: requirement → where → how to check

Workflows: `.github/workflows/ci.yml` (CI), `.github/workflows/deploy.yml` (CD). Runs: repository → Actions. Details: [`docs/cicd/README.md`](docs/cicd/README.md).

| Requirement | Where it is implemented | How to check |
|---|---|---|
| **Minimum — documentation** | | |
| Pipeline diagram (build → tests → artifacts → deploy) | [Pipeline](docs/cicd/README.md#pipeline) (Mermaid) | renders on GitHub |
| Description of the tool | [Tool: GitHub Actions](docs/cicd/README.md#tool-github-actions) | — |
| What is automated and why | [Stages](docs/cicd/README.md#stages-what-is-automated-and-why): every job, why, when it fails | — |
| List of artifacts | [Artifacts](docs/cicd/README.md#artifacts) | Actions → a run → Artifacts; repository → Packages |
| Environments (dev / test / prod) | [Environments](docs/cicd/README.md#environments) | — |
| **Minimum — pipeline** | | |
| Code checks: lint and format | jobs `Lint backend` (ruff check, ruff format), `Lint frontend` (ESLint, Prettier, tsc, API types up to date), `Lint infrastructure` (shellcheck, hadolint, compose, actionlint), `API specification` | Actions → CI → a run: the jobs and their summaries |
| Build | job `Build frontend` (`vite build`), job `Docker images` (`docker buildx bake`) | the same run |
| Unit tests; integration and e2e | jobs `Backend tests`, `Frontend tests`, `Integration tests in containers`, `End-to-end tests` | the same run: test counts and coverage in the summaries |
| CD | `deploy.yml` on the self-hosted runner on the AWS server: images from GHCR started with Docker Compose (`scripts/deploy.sh`), after approval in the environment `production` | Actions → Deploy: a run after every green CI run on `main`; the stack answers on its public HTTPS address ([cloud](docs/cloud/README.md)) |
| **Minimum — implementation** | | |
| Starts on push, pull request, manually | `on: push / pull_request / workflow_dispatch` (CI); `workflow_run` + `workflow_dispatch` (Deploy) | `head -20 .github/workflows/ci.yml`; Actions → CI → Run workflow |
| Dependency caching | pip and npm caches (keys: lock files), Docker layer cache `type=gha` | job logs: "Cache restored", `CACHED` build steps |
| Artifacts: build output, Docker image | `frontend-dist`, test reports, scan report; images `ghcr.io/e-yankovich/kinetune-*` with tag `sha-<commit>` | Actions → a run → Artifacts; Packages |
| Deployment | Docker Compose project `kinetune_prod` on the runner machine | `docker compose -p kinetune_prod ps` on that machine |
| **Minimum — quality and errors** | | |
| Fails on build or test errors | each step fails its job; `needs:` stops later jobs | a failing test makes the run red and no image is published |
| Readable logs; test count and linter results in reports | named steps, one job per check, job summaries (`scripts/ci/test-summary.py`), ruff annotations | open any job summary |
| Deployment cancelled on a failed build | Deploy runs only after a successful CI run | a red CI run on `main`: the Deploy run is `skipped` |
| Check that the containers started | `scripts/deploy.sh`: services healthy, image tags, frontend and API answer; rollback otherwise | Deploy → Run workflow with "simulate failure": the job fails and the previous version keeps running |
| **Minimum — security** | | |
| Secrets in secure storage, none in code or YAML | production passwords in AWS Parameter Store, `SONAR_TOKEN` (repository secret), `GITHUB_TOKEN`; random passwords in test stacks | `git grep -nE 'PASSWORD=[^$]' .github` → nothing |
| Static security analysis | job `Dependency audit` (pip-audit, npm audit), Trivy in `Docker images`, SonarCloud | the job summaries |
| **Maximum — direction 1: advanced CD** | | |
| Automatic database migration in CD | service `migrate` runs before the backend in every deployment | Deploy job log: `migrate` exited 0 before `backend` started |
| Rollback mechanism | automatic rollback to `last-good-version`; manual deploy of any published version | Deploy → Run workflow with an older `sha-…` version or "simulate failure" |
| **Maximum — direction 2: containerization** | | |
| Multi-stage builds, Compose with several services | Dockerfiles, `docker-compose*.yml`; images built and published by CI | [containers checklist](#containerization-requirement--where--how-to-check) |
| **Maximum — direction 4: quality gates** | | |
| SonarCloud analysis (bugs, vulnerabilities, code smells) | job `Code quality (SonarCloud quality gate)`, `sonar-project.properties` | the job summary links the dashboard |
| Test coverage > 70 % | `backend/pyproject.toml` (`fail_under = 80`), `frontend/vite.config.ts` (thresholds 70 %) | test job summaries: backend 91 %, frontend 92 % |
| PR rules: successful pipeline, code review | ruleset for `main`: pull request required, 12 required status checks; 0 approvals because of one developer ([reason](docs/cicd/README.md#quality-gates)); PR template | Settings → Rules → Rulesets |
| **Restrictions** | | |
| No manual upload of artifacts | all artifacts and images come from the pipeline | — |
| No secrets in the repository | `.env` and `secrets/` git-ignored | `git ls-files \| grep -E '(^\|/)\.env$\|^secrets/'` → nothing |
| Not "one command inside one job" | 13 CI jobs plus the deploy job | Actions → a run |
| Tests and documentation present | see above | — |
| Not fully manual deployment | automatic after every green CI run on `main` | Actions → Deploy |

## Quick start

Requirements: Docker with Docker Compose v2. All commands run from the repository root
(`docker-compose.yml` and `.env` live there).

**Run order:** database + migrations → library import → (optional) test data → checks.

```bash
# 0. get the code
git clone https://github.com/e-yankovich/diploma_kinetune.git
cd diploma_kinetune

# 1. secrets
cp .env.example .env          # then set real passwords (see "Secrets" below)

# 2. database, migrations 0001–0011, backend and frontend
docker compose up -d --build  # db -> migrate -> backend -> frontend
docker compose logs migrate   # "Running upgrade ... -> 0011, Two sets of recommendations ..."

# 3. exercise library from the author's spreadsheet (db/library/kinetune_library.xlsx)
docker compose --profile import run --rm import-library /data/kinetune_library.xlsx --dry-run
docker compose --profile import run --rm import-library

# 4. optional: test/demo data on top of the imported library
docker compose --profile test run --rm seed-test
```

- The **library import** runs in one transaction and reports all problems together with
  sheet, row, column and value; it connects as `kinetune_admin`. A changed sheet is applied
  to an existing library with `--update`. Details:
  [`docs/database/library_import.md`](docs/database/library_import.md).
- The **test data** (accounts, plans and sessions in every status, check-ins,
  recommendations and decisions, the rule edge cases) references the imported exercises by
  name. It refuses to run if the database already has users or if the library is empty.
  Contents: [`docs/database/test_data.md`](docs/database/test_data.md) §2.
- **Coach endpoints** (library, plans, sessions) need a login (`POST /api/v1/auth/login`,
  test accounts: password `Test-Only-2026!`, [API → authentication](docs/api/reference/auth.md)).
  Real coach accounts are created with the account script:
  `docker compose exec backend python -m app.cli.accounts create --email <e-mail> --name "<name>"`
  ([backend → account script](docs/backend/README.md#account-script)).
  The app opens its login page first; with the test data log in as `laura@kinetune.test`.
- Then run the checks and tests ("Running the tests" below).
- Open the app at <http://localhost:8080> and the API docs at <http://localhost:8000/docs>
  ([API documentation](docs/api/README.md), [frontend](docs/frontend/architecture.md)).

Connect with any client on `localhost:${DB_PORT}` (default 5432; reachable only from
this machine), database `kinetune`, schema `kinetune`. The superuser is for
maintenance; day-to-day access uses the login roles (see "Roles and access"):

```bash
docker compose exec db psql -U postgres -d kinetune -c '\dt kinetune.*'
```

## How a startup works

The database structure is **never created by hand**. 

On **every** start, `db/guard/check_passwords.sh` runs before the PostgreSQL entrypoint
and stops the container if any password in `.env` still has the sample value
`change_me...` from `.env.example`.

On the **first** `docker compose up` (empty data volume):

1. The `db` container initialises PostgreSQL and, from `db/init/`, runs
   `10_login_roles.sh` **once** to create the non-superuser login roles
   (`kinetune_migrator`, `kinetune_api`, `kinetune_reader`, `kinetune_admin`) with passwords from `.env`,
   and transfers ownership of the database to `kinetune_migrator`.
2. `db` reports healthy (`pg_isready` over TCP).
3. `migrate` (one-shot container) connects **as `kinetune_migrator`** and runs
   `alembic upgrade head`, so every object is owned by that role.
4. `migrate` exits 0. The backend will start only after that
   (`service_completed_successfully`).

On **later** starts the login roles already exist (init scripts don't re-run) and
`migrate` applies only the new migrations (history in `public.alembic_version`).
Each migration runs in one transaction: if it fails, nothing is changed.

Migrations applied:

| Rev | Contents                                                                                                                                                                                           |
|---|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 0001 | schema: types, tables, constraints, indexes (`01`); triggers, plan lock, `duplicate_plan()`, views `v_plan_item` / `v_session_plan` / `v_exercise_variation` (`02`)                                 |
| 0002 | reference data: roles, permissions, body areas, muscles, joints, rules BR1–BR11 (`03`)                                                                                                             |
| 0003 | group roles `app_read`/`app_write`/`app_admin`, privileges, SECURITY DEFINER triggers (`04`)                                                                                                       |
| 0004 | password policy: `app_user.password_hash` must be an argon2id PHC string (`05`)                                                                                                                   |
| 0005 | reporting views: check-in summary, discomfort per body part, KPIs K2–K4 per session and per coach, accounts with masked e-mail (`06`) |
| 0006 | life cycle rules: plan locked when a check-in is closed, closing needs a reviewed plan, session edit and delete rules, participants present only while closed, undo of decisions, `app_user.password_changed_at` (`07`; downgrade `07_…_down`) |
| 0007 | recommendation rules: rule texts with the decided details (BR6 without the distance), a left/right pair as one recommendation (`pair_plan_item_id`), the candidate's repetitions, `recommendation_factor`, `v_session_plan` with the candidate's repetitions, DQ43 (`08`; downgrade `08_…_down`) |
| 0008 | alternating sides: repetitions of an asymmetric exercise with side `both` are the total (existing plans converted, same durations), an even number (DQ45), no doubled duration, rule texts 7, 8, 11 (`09`; downgrade `09_…_down`) |
| 0009 | static share of the main part (BR5): at most 65 % instead of 40 %, rule texts only (`10`; downgrade `10_…_down`) |
| 0010 | order of the target muscles (`exercise_muscle.target_order`), BR11: a candidate keeps the goal and is a little easier, not the easiest (`11`; downgrade `11_…_down`) |
| 0011 | two sets of recommendations, Rules and AI (`recommendation.agent_run_id`, `session.recommendation_set`, DQ46), the runs of the recommendation agent with the coach's wish, tool calls and notes, `v_used_recommendation`; DQ32, DQ33, `v_session_plan` and K3 look at the chosen set (`12`; downgrade `12_…_down`: the AI sets are lost) |

Useful commands (run from the repository root):

| Task | Command |
|---|---|
| Show the current schema version | `docker compose run --rm migrate alembic current` |
| Show migration history | `docker compose run --rm migrate alembic history` |
| Print the SQL without running it | `docker compose run --rm migrate alembic upgrade head --sql` |
| Roll back the last migration | `docker compose run --rm migrate alembic downgrade -1` |
| Delete everything (data too) | `docker compose down -v` |

## Roles and access

The cluster **superuser** (`POSTGRES_USER`, e.g. `postgres`) is used only to bootstrap
and for maintenance — never by the application or by migrations. Four **login roles**
carry no privileges directly; they inherit from NOLOGIN **group roles**:

| Login role | Group | Used by | Access |
|---|---|---|---|
| `kinetune_migrator` | owns all objects | migrations | DDL + full DML on its objects (not a superuser) |
| `kinetune_api` | `app_write` | FastAPI backend | writes operational data; reference data & library are read-only |
| `kinetune_reader` | `app_read` | reports / analysis | read-only; cannot read `app_user.email` or `password_hash` |
| `kinetune_admin` | `app_admin` | library import, reference data | library and reference data writable; no DDL |

`app_admin ⊃ app_write ⊃ app_read`. `app_admin` additionally maintains reference data and
the exercise library (no DDL). New tables are readable by `app_read` automatically via
default privileges; **write access is never automatic** and must be granted explicitly in
the migration that creates the table (`db/tests/privileges_test.sql` enforces this).
The full privilege matrix and the checklist for new objects are in
[`docs/database/security_and_access.md`](docs/database/security_and_access.md).

## Repository layout

```text
docker-compose.yml           db, migrate, backend, frontend; import-library (profile "import"); seed-test (profile "test")
docker-compose.dev.yml       dev override: backend with reload + debugger
docker-compose.test.yml      test override: all test suites in containers
docker-compose.prod.yml      prod override: ready images, internal db network, hardening
docker-compose.cloud.yml     cloud override: Caddy with HTTPS on ports 80/443
deploy/aws/                  CloudFormation template, password and runner scripts (docs/cloud/)
deploy/caddy/                Caddyfile
docker-compose.monitoring.yml  monitoring override: Prometheus + cAdvisor + Fluent Bit
.github/workflows/ci.yml     CI pipeline (checks, build, tests, quality gate, images)
.github/workflows/deploy.yml CD pipeline (deploy on the self-hosted runner, rollback)
.github/pull_request_template.md  pull request checklist
sonar-project.properties     SonarCloud analysis settings
monitoring/prometheus/       Prometheus configuration and alert rules
monitoring/fluent-bit/       Fluent Bit configuration (central log collector)
docker/python-base/          Dockerfile of the project Python base image (backend, db-tools)
docker/trivyignore.yaml      accepted image-scan findings (reason + expiry)
scripts/docker-build.sh      image build pipeline: build, sizes, scan, cold start, clean-up
scripts/test-in-docker.sh    runs all test suites in containers
scripts/e2e.sh               end-to-end tests (Playwright) against the whole stack
scripts/lock-deps.sh         lock files of the Python dependencies (versions and hashes)
scripts/deploy.sh            production deployment: pull, start, check, roll back
scripts/backup-db.sh         daily database backup to S3 (cloud server)
scripts/fetch-ssm-secrets.sh Docker secret files from AWS Parameter Store
scripts/prod-compose.sh      Compose for the running prod stack (compose.sh on the server)
scripts/ci/                  CI helpers: test report summary, .env with random passwords
e2e/                         Playwright tests and configuration
scripts/generate-secrets.sh  creates the prod Docker secrets in secrets/ (git-ignored)
backend/                     FastAPI app, tests, Dockerfile
frontend/                    React SPA, tests, Dockerfile (nginx)
.env.example                 template for secrets (.env is git-ignored)
db/
  01_schema.sql              DDL: types, tables, constraints, indexes, comments
  02_triggers.sql            DDL: triggers (cross-table rules), plan lock, duplicate_plan, views
  03_reference_data.sql      reference data (roles, permissions, areas, rules ...)
  04_roles_privileges.sql    group roles, grants, SECURITY DEFINER triggers
  05_password_policy.sql     argon2id password-hash constraint
  06_reporting_views.sql     reporting views (check-in summary, KPIs) and e-mail masking
  07_lifecycle_rules.sql     plan lock, session edit/delete, undo, password change time
  07_lifecycle_rules_down.sql  its downgrade (restores the 0005 state)
  08_recommendation_rules.sql  rule texts, left/right pairs, candidate repetitions, factors
  08_recommendation_rules_down.sql  its downgrade (restores the 0006 state)
  09_alternating_sides.sql   total repetitions for alternating sides, even number (DQ45)
  09_alternating_sides_down.sql  its downgrade (restores the 0007 state)
  10_static_share.sql        BR5 limit 65 % (rule texts)
  10_static_share_down.sql   its downgrade (40 % again)
  11_target_order.sql        order of the target muscles, rule text of BR11
  11_target_order_down.sql   its downgrade
  12_recommendation_sets.sql two sets of recommendations (Rules, AI), log of the agent
  12_recommendation_sets_down.sql  its downgrade
  alembic.ini                migration tool configuration
  migrations/
    env.py                   connection from environment variables
    versions/0001..0011      one migration per SQL file above (0001 uses 01 + 02)
  init/                      run once on an empty volume (first start only)
    10_login_roles.sh        creates login roles with passwords from .env
    login_roles.psql         the role DDL it executes (passwords, never in Git)
  guard/
    check_passwords.sh       db entrypoint wrapper: refuses the sample passwords
  seed/
    test_data.sql            test/demo dataset on top of the imported library (seed-test service)
  library/
    import_library.py        library import: validates the sheet, derives the graphs
    kinetune_library.xlsx    the author's library workbook (input of the import)
  checks/
    data_quality_checks.sql  queries that return rows violating DQ rules
  tests/
    ddl_smoke_test.sql       valid flow + every constraint/trigger rejects bad data
    privileges_test.sql      each role can do exactly what it should, nothing more
    run_ddl_test.sh          runs the smoke test on a scratch database
  Dockerfile, requirements.txt, requirements.lock   image of the "migrate" and "import-library" services (direct dependencies; lock file with all versions and hashes)
docs/
  backend/README.md          backend report (architecture, SOLID, errors, logging, deployment)
  cloud/README.md            AWS deployment: architecture, decisions, cost, setup, operations
  api/                       API documentation and OpenAPI specification
  frontend/                  frontend architecture
  containers/                images, variables, container diagram, resources
  cicd/                      CI/CD report: pipeline, stages, artifacts, environments
  testing.md                 testing strategy and coverage
  database/
    README.md                database report: requirement → document map, open items
    kinetune_schema.dbml     logical schema (render at dbdiagram.io)
    kinetune-logical-schema.png  logical schema image exported from the DBML
    data_dictionary.md       tables, columns, types, keys, data quality rules
    data_integrity_and_transactions.md  how integrity and transactions are handled
    security_and_access.md   database roles, privilege matrix, checklist for new objects
    library_import.md        library sheet format, validation, graph derivation
    test_data.md             reference data and the test dataset (edge cases, expected warnings)
  requirements/              thesis and course requirements (local only, git-ignored)
  business-rules.md          training rules notes (local only, git-ignored)
```

## Running the tests

With the stack running, from the repository root (the smoke test creates and drops its own
scratch database, so it connects as the **superuser**):

```bash
# DDL: constraints and triggers  (expected: 150 lines PASS, no FAIL)
PGHOST=localhost PGPORT=${DB_PORT} PGUSER=postgres PGPASSWORD=... db/tests/run_ddl_test.sh

# Roles and privileges  (run after the migrations; own fixture rows; expected: 121 PASS, no FAIL)
psql "host=localhost port=${DB_PORT} user=postgres dbname=kinetune" \
     -v ON_ERROR_STOP=1 -f db/tests/privileges_test.sql

# Data quality: each row is a rule violation; no 'error' rows = data is valid
# (after import + test data: 0 errors, 7 intended warnings)
psql "host=localhost port=${DB_PORT} user=kinetune_reader dbname=kinetune" \
     -f db/checks/data_quality_checks.sql
```

The privileges test uses `SET ROLE` to switch into each login role and rolls everything
back; it needs a superuser connection. The data-quality checks run with any `app_read`
role: an empty result means every rule holds; `warning` rows are reported but accepted
(the test dataset intentionally produces seven, listed in `test_data.md` §2.6), while any
`error` row must be fixed.

### Backend and frontend tests

```bash
cd backend && pip install --require-hashes -r requirements-dev.lock && pytest   # unit + API tests, coverage
cd frontend && npm ci && npm run test:coverage                    # unit, component, integration
```

### All tests in containers

```bash
scripts/test-in-docker.sh     # database (SQL), backend (with the database) and frontend suites
scripts/e2e.sh                # end-to-end: Playwright in a browser against the whole stack
```

Runs in its own Compose project on a throw-away database (no host ports), next to the
main stack; prints every report and exits with 0 only if all suites passed.

The same suites run in CI on every push and pull request ([CI/CD → Stages](docs/cicd/README.md#stages-what-is-automated-and-why)).

Strategy, coverage numbers and the database tests of the backend: [`docs/testing.md`](docs/testing.md).

## Changing dependencies

Python: edit the direct dependencies in `backend/requirements.txt`, `backend/requirements-dev.txt` or `db/requirements.txt`, then

```bash
scripts/lock-deps.sh            # update the lock files (all other versions stay as they are)
scripts/lock-deps.sh --upgrade  # or: move every package to the newest allowed version
```

and commit the requirements file together with its `.lock` file. The images and CI install only from the lock files (`--require-hashes`); CI fails if a lock file does not match its requirements file. Frontend and e2e: `npm install <package>@<version>` updates `package-lock.json`.

## Changing the schema

1. Add a new migration in `db/migrations/versions/` (e.g. `0012_add_x.py`, with
   `revision = "0012"`, `down_revision = "0011"`), with both `upgrade()` and `downgrade()`.
   Locally: `pip install --require-hashes -r db/requirements.lock && cd db && alembic revision -m "add x"`.
2. If the migration reads a new `*.sql` file, **add that file to the `COPY` in `db/Dockerfile`**
   so the image ships it.
3. If it creates a table the backend writes to, **grant the needed write access explicitly**
   in the same migration (SELECT for `app_read` is automatic). `privileges_test.sql` checks this.
   A new function needs `REVOKE EXECUTE … FROM PUBLIC`; a trigger function is created
   `SECURITY DEFINER SET search_path = kinetune, pg_temp` (see `07_lifecycle_rules.sql`).
   If the DDL smoke test needs the new file, add it to `db/tests/run_ddl_test.sh`.
4. Rebuild the image: `docker compose build migrate`.
5. Update `docs/database/` (DBML, data dictionary) in the same commit.
6. `docker compose up migrate` applies it.

### Versioning

Every schema change is a migration in Git; the database records its version in
`public.alembic_version`. **From the first real deployment on, an applied migration is
never edited**; every change is a new migration. Before that deployment, two changes were
made in place: the structure was consolidated into the baseline migrations 0001–0004
(November 2026; no database had been deployed from the earlier migrations), and in
December 2026 their driver call was changed from psycopg to pg8000 (permissive licence,
LR7) — the SQL they apply did not change. Migration 0005 (reporting views) is the first
one added on top of the baseline; 0006 (life cycle rules) replaces three functions of the
baseline with `CREATE OR REPLACE`, and its downgrade restores them, so 0001–0005 stay untouched;
0007 (recommendation rules) does the same for two more functions and the view `v_session_plan`; 0008 (alternating sides) for one more function.

## Secrets

- `.env` is git-ignored; only `.env.example` with placeholders is committed. It holds:
  - `POSTGRES_USER` / `POSTGRES_PASSWORD` — the cluster superuser (bootstrap/maintenance).
  - `MIGRATOR_PASSWORD`, `API_PASSWORD`, `READER_PASSWORD`, `ADMIN_PASSWORD` — the four login roles.
- No application role is a superuser or can bypass RLS; the `migrate` container runs as a
  non-root OS user and connects as the non-superuser owner `kinetune_migrator`.
- Role passwords are stored as SCRAM-SHA-256 verifiers; user passwords as argon2id (enforced
  by a CHECK constraint).
- The database port is bound to `127.0.0.1`, not to all interfaces.