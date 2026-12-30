# Containers

The whole stack runs with Docker Compose from the repository root (`docker-compose.yml`). Every project component has its own Dockerfile; PostgreSQL, Prometheus, cAdvisor and Fluent Bit use official images. The checklist "requirement → where → how to check" is in the [README](../../README.md#containerization-requirement--where--how-to-check).

**Contents** (the order of the presentation format of the containerization criteria):

| Presentation item | Section |
|---|---|
| Launch instructions | [Launch](#launch) |
| Compose files with comments, service interaction diagram | [Container architecture](#container-architecture), [Environments](#environments-dev--test--prod), files `docker-compose*.yml` |
| Build pipeline diagram | [Build pipeline](#build-pipeline) |
| Image descriptions: purpose, base and why, size, optimizations | [Images](#images) |
| Container descriptions: role, ports, volumes, variables, healthcheck, limits | [Containers](#containers) |
| Metrics: build time, sizes before/after, cold start, resource usage | [Metrics](#metrics) |
| Environment variables, volumes, resource requirements | [Environment variables](#environment-variables), [Volumes](#volumes-and-persistent-data), [Resource requirements](#resource-requirements) |
| Maximum level: caching, scanning, secrets, monitoring, logging | [Layer caching strategy](#layer-caching-strategy), [Vulnerability scanning](#vulnerability-scanning), [Secrets management](#secrets-management), [Monitoring](#monitoring), [Logging](#logging) |

## Launch

```bash
cp .env.example .env                 # set real passwords (see the variables below)
docker compose up -d --build         # db -> migrate -> backend -> frontend
docker compose --profile import run --rm import-library      # load the exercise library
docker compose ps                    # all long-running services should be "healthy"
```

| URL (this machine only) | Service |
|---|---|
| <http://localhost:8080> | Frontend (SPA); `/api` is proxied to the backend |
| <http://localhost:8000/docs> | Backend: Swagger UI; API under `/api/v1` |
| `localhost:5432` | PostgreSQL (for database clients) |

Stop: `docker compose down` (data kept in the volume). Delete everything including data: `docker compose down -v`.

Other environments (details in "Environments"):

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build    # dev: reload + debugger
scripts/test-in-docker.sh                                                      # test: all suites in containers
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d          # prod: ready images, hardened
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml up -d    # + Prometheus, cAdvisor, Fluent Bit
```

## Container architecture

```mermaid
flowchart LR
    browser([Browser]) -->|127.0.0.1:8080| fe
    dev([API client]) -->|127.0.0.1:8000| be
    subgraph web[network: web]
        fe[frontend<br/>nginx-unprivileged<br/>static SPA + /api proxy]
    end
    subgraph both[ ]
        be[backend<br/>FastAPI / uvicorn<br/>user app]
    end
    subgraph data[network: data]
        db[(db<br/>postgres:18.7)]
        mig[migrate<br/>one-shot: alembic upgrade head]
        imp[import-library<br/>profile import]
        seed[seed-test<br/>profile test]
    end
    fe -->|http://backend:8000| be
    be -->|kinetune_api| db
    mig -->|kinetune_migrator| db
    imp -->|kinetune_admin| db
    seed -->|kinetune_migrator| db
    db --- vol[(volume pgdata)]
```

`backend` is attached to both networks; the frontend cannot reach the database (separate network).

Start order (`depends_on`): `db` healthy → `migrate` completed successfully → `backend` healthy → `frontend`.

The optional monitoring services (`prometheus`, `cadvisor`, `fluent-bit`) run on a third network, `monitoring`, that the backend joins for `/metrics`; the database and the frontend are not on it — diagrams in [Monitoring](#monitoring) and [Centralized logging](#centralized-logging-fluent-bit). The test services are shown in [Test](#test-all-suites-in-containers).

## Images

| Service | Image (tag = `APP_VERSION`) | Dockerfile | Purpose | Base | Size | User |
|---|---|---|---|---|---|---|
| — (build only) | `kinetune-python-base:0.1.0` | `docker/python-base/Dockerfile` | Project base image of `backend` and `db-tools`: pinned Python + OS with current security updates, shared Python/pip settings, venv path, non-root user `app` | `python:3.12.16-alpine` | ~94 MB | (root; the final images switch to `app`) |
| `frontend` | `kinetune-frontend:0.1.0` | `frontend/Dockerfile` | Serves the built SPA, proxies `/api` to the backend | build: `node:22.12-alpine` → runtime: `nginxinc/nginx-unprivileged:1.30.6-alpine` | ~113 MB | `nginx` (101) |
| `backend` | `kinetune-backend:0.1.0` | `backend/Dockerfile` | REST API (FastAPI, uvicorn) | build and runtime: `kinetune-python-base` | ~205 MB | `app` (10001) |
| `migrate`, `import-library` | `kinetune-db-tools:0.1.0` | `db/Dockerfile` | Alembic migrations; library import script | build and runtime: `kinetune-python-base` | ~145 MB | `app` (10001) |
| `db`, `seed-test`, `db-tests` | `postgres:18.7` (official) | — | Database; test data loader and SQL tests (psql) | Debian 13 | ~701 MB | `postgres` |
| `prometheus` (monitoring) | `prom/prometheus:v3.16.0-distroless` (official) | — | Metrics database, alert rules, UI | distroless | ~366 MB | 65532 |
| `cadvisor` (monitoring) | `ghcr.io/google/cadvisor:v0.57.0` (official) | — | Container metrics | Alpine | ~93 MB | root (justified in [Monitoring](#monitoring)) |
| `fluent-bit` (monitoring) | `fluent/fluent-bit:5.1.5` (official) | — | Central log collector | distroless (Debian 13) | ~187 MB | `nobody` 65534 (set in Compose) |
| dev / test only | `kinetune-backend-dev:0.1.0` | `backend/Dockerfile`, stage `dev` | Backend with dev dependencies (pytest, ruff, debugpy) and tests; dev environment and `backend-tests` | `kinetune-python-base` | ~319 MB | `app` (10001) |
| test only | `kinetune-frontend-test:0.1.0` | `frontend/Dockerfile`, stage `test` | Node with all dependencies and sources; runs Vitest | `node:22.12-alpine` | ~404 MB | `node` |

The dev and test images are never deployed; the production stages (`runtime`) do not contain anything from them.

### Main optimizations per image

| Image | Main optimizations |
|---|---|
| `kinetune-python-base` | Alpine instead of Debian slim (79 MB vs 205 MB); `apk upgrade --no-cache` for security fixes (+15 MB, no package index kept); system pip removed; wheels only (`PIP_ONLY_BINARY=:all:`), so no compiler is ever installed; one non-root user for all Python images; shared layers for backend and db-tools |
| `kinetune-backend` | Two stages: the venv is built in `build`, only the venv and `app/` go to `runtime`; pip removed from the venv; pip download cache in a BuildKit cache mount; packages installed from `requirements.lock` with `--require-hashes` (every package, also the transitive ones, pinned with its hashes); only the lock file and `app/` copied (tests, scripts, dev requirements excluded); code in the last layer; exec-form `CMD` (no shell process) |
| `kinetune-db-tools` | Same two-stage pattern as the backend; only the SQL files, `migrations/`, the import script and `checks/` copied; the workbook is mounted at run time, never baked into the image |
| `kinetune-frontend` | Node only in the build stage, the runtime has only nginx and the static build (~200 KB of files); npm cache in a BuildKit cache mount; dependencies installed from `package-lock.json` (`npm ci`) in a layer cached until the lock file changes; own `nginx.conf` (2 workers, gzip, error log `crit`); `apk upgrade --no-cache` for security fixes of the base image packages |

### Image size before and after optimization

Measured with `docker image ls` (uncompressed size, linux/arm64).

| Image | Initial (Nov 2026) | After pinning, multi-stage db-tools, pip removed | After own Alpine base image | Current (security updates, `prometheus-client`, permissive drivers) | Change |
|---|---|---|---|---|---|
| `kinetune-backend` | 337 MB (`python:3.12-slim`) | 320 MB | 191 MB | **205 MB** | −39 % |
| `kinetune-db-tools` | 271 MB (`python:3.12-slim`, one stage) | 271 MB | 141 MB | **145 MB** | −46 % |
| `kinetune-frontend` | 76 MB (nginx 1.27) | 82 MB (nginx 1.28) | 82 MB | **113 MB** (nginx 1.30.6 + `apk upgrade`) | +49 % |
| Sum of the three images | 684 MB | 673 MB | 414 MB | **463 MB** | −32 % |

The last step trades size for security: the image scan (see "Vulnerability scanning") found HIGH and CRITICAL issues in the OS packages of the base images. `apk upgrade` installs the fixed packages, but the old files stay in the lower layer of the base image, so each image grows by the size of the updated packages (Python images +15 MB, frontend +23 MB). All images stay far below the limits (backend < 1 GB, frontend < 500 MB).

### Base images and why they were chosen

| Base | Used for | Why |
|---|---|---|
| `python:3.12.16-alpine` (via `kinetune-python-base`) | backend, db-tools | Smallest official Python image (79 MB against 205 MB for `slim`). Every dependency (`asyncpg`, `uvloop`, `httptools`, SQLAlchemy, openpyxl, pure-Python `pg8000`, …) ships a ready musllinux or universal wheel, so no compiler is needed (`PIP_ONLY_BINARY=:all:` enforces it). Checked: all 54 backend tests (with the database) pass inside this image. |
| own `kinetune-python-base` | backend, db-tools | One place for the Python version, the OS, the Python/pip settings and the non-root user; both images share its layers on disk and in the registry, and a Python update is one line. |
| `node:22.12-alpine` | frontend build stage | Node 22 LTS, small; used only to build, never shipped. |
| `nginxinc/nginx-unprivileged:1.30.6-alpine` | frontend runtime | nginx stable branch (1.30), runs as a non-root user out of the box (port 8080), Alpine 3.24, ~90 MB. |
| `postgres:18.7` (Debian) | db, seed-test, db-tests | Official image; the Debian variant is the reference build of PostgreSQL (glibc collation and locale behaviour stay the same as on usual servers). |
| `prom/prometheus:v3.16.0-distroless` | prometheus | Official image; the distroless variant has no shell or package manager (smaller attack surface); `promtool` in the image serves as the healthcheck. |
| `ghcr.io/google/cadvisor:v0.57.0` | cadvisor | The reference container-metrics exporter for Prometheus, newest release; the image from the project's own registry. |
| `fluent/fluent-bit:5.1.5` | fluent-bit | Official image, distroless; Fluent Bit needs ~15–25 MB RAM, far less than Fluentd, Logstash or Vector, and is Apache 2.0. |

Not chosen: **`python:3.12-slim`** (the previous base: backend 320 MB, db-tools 271 MB, with the same dependencies); **distroless** Python images (they ship a different Python version than the one the code is tested with, and have no shell, which the healthchecks and the nginx start-up use; the size gain over Alpine is small); **`postgres:18-alpine`** (musl collations differ from glibc ones, a risk for text sorting with no real benefit for one database container).

Build rules used in all Dockerfiles:
- **Pinned base images:** every base image has an exact version (`python:3.12.16-alpine`, `node:22.12-alpine`, `nginx-unprivileged:1.30.6-alpine`, `postgres:18.7`), so a rebuild gives the same result; no floating or `latest` tags.
- **Layer order:** dependency files are copied and installed first, application code last, so code changes reuse the cached dependency layers (see "Layer caching strategy").
- **Multi-stage:** frontend (Node only in the build stage), backend and db-tools (the venv is built in a separate stage and copied into the runtime stage); no compilers or dev tools in any image; pip is removed from the base image and from the venvs; the pip and npm download caches live in BuildKit cache mounts, never in a layer.
- **Labels:** every image has OCI labels (`org.opencontainers.image.title`, `.description`, `.version`) and `kinetune.project=kinetune` (used to find and clean up project images). The labels come last in each Dockerfile, so a new version does not invalidate any cached layer.
- **No `COPY . .`:** each Dockerfile copies only the files it names (backend: `requirements.lock`, `app/`; frontend: `package*.json`, build config, `src/`; db: SQL files, `migrations/`, the import script, `checks/`).
- **Non-root:** every image ends with `USER` (`app`, uid 10001, created once in the base image; `nginx`, uid 101). The application code is owned by root, so the running process cannot change it.
- **No secrets in images:** all settings come from environment variables at run time; `.env` is excluded by `.dockerignore`.
- **`.dockerignore`** in `docker/python-base/`, `backend/`, `frontend/` and `db/` (`.git`, caches, `node_modules`, build output, tests, docs, the Dockerfile itself, the library workbook).
- **Versioned tags:** images are tagged with `APP_VERSION` (default `0.1.0`), never `latest`.
- **Signals and exit codes:** the main process is PID 1 and gets the stop signal directly, so `docker stop` ends it cleanly with exit code 0. Backend: exec-form `CMD` (no shell), uvicorn finishes open requests on SIGTERM; the port comes from `UVICORN_PORT`, which uvicorn reads itself. Frontend: the base image stops nginx with SIGQUIT (graceful). db: the wrapper `exec`s the official entrypoint, so PostgreSQL is PID 1.
- **No default passwords:** the `db` service starts through `db/guard/check_passwords.sh`, which stops the container if any password still has the sample value `change_me...` from `.env.example`. The check runs before the cluster is initialised, so a database is never created with a sample password.
- **Healthchecks:** backend `GET /health` (also checks the database), frontend HTTP check of nginx, db `pg_isready`. While a container starts (`start_period`), the check runs every second (`start_interval: 1s`), afterwards every 5–10 s; this cut the cold start from 28.5 s to 6.4 s, because a dependent service no longer waits for the first regular check.
- **EXPOSE:** backend 8000, frontend 8080 (the unprivileged nginx does not bind ports below 1024).

## Layer caching strategy

The builds use BuildKit (the default builder of Docker Compose v2). Each Dockerfile is ordered from the content that changes least to the content that changes most, so a change rebuilds only the layers after it:

| Order | Layer | Changes when | Rebuilt then |
|---|---|---|---|
| 1 | Base image (`kinetune-python-base`, `node`, `nginx`) | the pinned version changes | everything |
| 2 | Dependency lock (`requirements.lock`, `package-lock.json`) | a dependency is added or updated | dependency install and all later layers |
| 3 | Dependency install (`pip install`, `npm ci`) | — (follows layer 2) | — |
| 4 | Static configuration (SQL files, nginx config) | rarely | the layers after it |
| 5 | Application code (`app/`, `src/`, `migrations/`) | almost every commit | only this layer (and the SPA build) |
| 6 | Labels (`APP_VERSION`) | each release | metadata only |

On top of the layer cache:
- **Cache mounts** (`RUN --mount=type=cache,target=/root/.cache/pip` and `target=/root/.npm`): when the dependency list changes, pip and npm take the packages from the local download cache instead of the network. The cache is not part of any image.
- **Small build contexts:** `.dockerignore` keeps tests, caches, `node_modules` and docs out of the context, so changing them never invalidates a `COPY` layer.
- **Shared base:** `backend` and `db-tools` start from the same `kinetune-python-base`; its layers are built once and shared.
- **Build order:** Compose builds `python-base` first, because the other builds name it as the build context `python-base: service:python-base`. Building only one service (`docker compose build migrate`) builds the base too when it is missing. Without Compose: `docker build --build-context python-base=docker-image://kinetune-python-base:0.1.0 backend`.

Measured on the development machine (Apple Silicon, base images already downloaded):

| Build | Time | What happens |
|---|---|---|
| All images, empty build cache | 23–29 s | everything is built (several runs) |
| All images, nothing changed | 2.6–3.1 s | every layer from the cache |
| Backend, only `app/` changed | 1.6 s | only `COPY app` is rebuilt; dependency layers `CACHED` |
| Backend, `requirements.lock` changed | 12 s | `pip install` runs again, but 0 packages downloaded (44 taken from the cache mount) |

## Build pipeline

`scripts/docker-build.sh` is the one build pipeline for local use and, later, for CI:

```mermaid
flowchart LR
    subgraph build[1. build - docker compose build]
        pb[python-base<br/>python:3.12.16-alpine<br/>+ apk upgrade, user app]
        be[backend<br/>venv build → runtime]
        dt[db-tools<br/>venv build → runtime]
        fe[frontend<br/>node build → nginx runtime]
        pb --> be
        pb --> dt
    end
    build --> sizes[2. sizes<br/>docker image ls<br/>label kinetune.project]
    sizes --> scan[3. scan --scan<br/>Trivy 0.76.2<br/>HIGH/CRITICAL with a fix]
    scan -->|project image fails| stop([exit 1])
    scan --> cold[4. cold start --cold-start<br/>separate project, empty volume<br/>time to healthy, docker stats, load]
    cold --> prune[5. clean-up --prune<br/>old tags, dangling layers<br/>--prune-cache: build cache > 7 days]
    prune --> ok([exit 0])
```

```bash
scripts/docker-build.sh                      # build + sizes
scripts/docker-build.sh --scan --cold-start  # + vulnerability scan + start-up metrics
scripts/docker-build.sh --prune              # + remove old Kinetune images (asks first)
scripts/docker-build.sh --no-build --scan    # scan images built elsewhere (CI builds them with buildx bake)
scripts/docker-build.sh --help               # all options
```

- **Tags:** images get the tag `APP_VERSION` (from the environment or `.env`); the script refuses `latest`.
- **Clean-up of old images:** `--prune` lists every Kinetune image whose tag is not the current `APP_VERSION` (labelled images and older unlabelled ones whose name starts with `kinetune`), asks, then removes them; images still used by a container are kept. Dangling layers of earlier builds are removed by label. `--prune-cache` also removes build cache older than 7 days (this affects the build cache of all projects on the machine).
- **Isolation:** the cold-start check runs in its own Compose project (`kinetune_coldstart`, ports 55432/58000/58080) and removes it, volume included, when the script ends — also after an error. The main project is never touched.
- **Exit codes:** the script stops with a non-zero code on any failed step (`set -euo pipefail`), so CI can use it as is.
- **In CI** (`.github/workflows/ci.yml`, job `images`): the images are built with `docker buildx bake` from the same `docker-compose.yml`, with the layer cache stored in GitHub Actions; then `scripts/docker-build.sh --no-build --scan` reports the sizes and runs the Trivy scan on exactly these images, and on `main` and version tags they are pushed to GHCR (`ghcr.io/e-yankovich/kinetune-*`, tags `sha-<commit>` or the version).

## Vulnerability scanning

`scripts/docker-build.sh --scan` scans every image with [Trivy](https://trivy.dev) (Apache 2.0), pinned to version 0.76.2 **and its digest** (Trivy release images were compromised in March 2026, so a tag alone is not trusted). The image is passed to Trivy as a tar file from `docker save`, so the scanner gets no access to the Docker socket. The vulnerability database is cached in the volume `kinetune-trivy-cache`.

| Rule | Value |
|---|---|
| Severities that count | HIGH, CRITICAL |
| Only issues with a published fix | yes (`--ignore-unfixed`): an issue without a fix cannot be acted on |
| Project images (`kinetune-backend`, `-db-tools`, `-frontend`) | any finding **fails** the pipeline |
| Official third-party images (`postgres:18.7`, `prom/prometheus`, `cadvisor`, `fluent-bit`) | reported as a warning; the fix is a newer upstream tag |
| Accepted findings | `docker/trivyignore.yaml`: each entry has a reason and an expiry date, after which the scan fails again |

Findings and what was done (first scan 3 Dec 2026, last scan 4 Dec 2026):

| Image | Finding | Action |
|---|---|---|
| backend, db-tools | Alpine packages (busybox, krb5, OpenSSL) older than the fixed versions | `apk upgrade --no-cache` in `kinetune-python-base` |
| backend | `starlette` 0.41.3 (pulled in by FastAPI 0.115.6): 3 HIGH issues; after a first upgrade to 0.49.3 the scan found 2 more, fixed only in Starlette 1.x | FastAPI 0.115.6 → 0.160.0, Starlette pinned to 1.10.0 in `backend/requirements.txt`; all tests pass, the generated OpenAPI document is unchanged |
| frontend | nginx 1.28.2 image on Alpine 3.23 with outdated packages (curl, libxml2, OpenSSL, musl, brotli, …) and nginx 1.28.2 itself, CRITICAL and HIGH | base image → `nginx-unprivileged:1.30.6-alpine` (Alpine 3.24) + `apk upgrade --no-cache` |
| frontend | 6 issues in nginx 1.30.6 itself, fixed in 1.30.7 (no unprivileged image yet) | accepted until 15 Jan 2027 in `docker/trivyignore.yaml`: they affect the mail proxy, HTTP/2, HTTP/3, TLS and the `resolver` directive, none of which the Kinetune configuration enables (plain HTTP/1.1 on port 8080) |
| postgres:18.7 (third-party) | `gosu` built with an old Go standard library (26); Debian packages without the latest fixes (8 on 4 Dec 2026, among them `zstd`) | accepted, reported on every scan: `gosu` runs only for a moment at container start to drop root privileges and then replaces itself with PostgreSQL (`exec`), its network and TLS code is never used; the Debian packages are fixed by the next upstream rebuild of the image |
| prom/prometheus, cadvisor, fluent-bit (third-party, monitoring only; 4 Dec 2026) | Prometheus: 1 HIGH in its Go binaries; cAdvisor v0.57.0 (the newest release): ~80 HIGH in Alpine packages and its Go binary; Fluent Bit 5.1.5: 59 HIGH in Debian 13.7 packages (5.2.0 has the same base and the same findings) | accepted, reported on every scan: all three run only in the optional monitoring environment, have no internet-facing port (Prometheus and the Fluent Bit input on 127.0.0.1 only, cAdvisor only on the `monitoring` network) and handle no personal data; updated when upstream publishes fixed images |

Result: **no fixable HIGH/CRITICAL vulnerability in the project images.** Dependencies of the application code (`pip-audit`, `npm audit`) are checked in the CI pipeline.

## Environments (dev / test / prod)

One base file and one override file per environment. Compose merges the files in the given order; the override changes only what differs (`!reset` removes a setting of the base file, `!override` replaces a list — Compose 2.24+).

| | Local (base) | Dev | Test | Prod |
|---|---|---|---|---|
| Files | `docker-compose.yml` | + `docker-compose.dev.yml` | + `docker-compose.test.yml` | + `docker-compose.prod.yml` |
| Start | `docker compose up -d --build` | `docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build` | `scripts/test-in-docker.sh` | `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d` |
| Compose project | `kinetune` | `kinetune` | `kinetune_test` (runs next to the main stack) | `kinetune` |
| Backend image | `runtime` stage | `dev` stage: dev dependencies, `--reload`, debugpy | `dev` stage, runs `pytest` | `runtime`, never built on the server |
| Code | in the image | `backend/app/` and `backend/tests/` mounted read-only from the host | in the image | in the image |
| Database data | volume `pgdata` | volume `pgdata` | tmpfs (empty on every run) | volume `pgdata` |
| Host ports (127.0.0.1) | db, backend, frontend | + debugger 5678 | none | frontend only |
| Network `data` | isolated | isolated | isolated | **internal**: no route to the internet or the host |
| Passwords | `.env` | `.env` | `.env` | **Docker secrets** (`secrets/*.txt` → `/run/secrets/`) |
| Logs | `LOG_LEVEL` from `.env` | `DEBUG` | `.env` | `INFO` |
| Hardening | non-root | non-root | non-root | + read-only root file system, all capabilities dropped, `no-new-privileges` |
| Monitoring | add `-f docker-compose.monitoring.yml` | add `-f docker-compose.monitoring.yml` | — | add `-f docker-compose.monitoring.yml` |

### Dev: debugging and auto-reload

The backend runs the `dev` stage of `backend/Dockerfile`: `python -m debugpy --listen 0.0.0.0:5678 -m uvicorn ... --reload`. A change in `backend/app/` restarts the server within a second (WatchFiles), without a rebuild. The debugger port is published on `127.0.0.1:${DEBUG_PORT:-5678}` only; the file must never be used on a server.

Attach from VS Code (`.vscode/launch.json`):

```json
{
  "name": "Attach to backend (Docker)",
  "type": "debugpy",
  "request": "attach",
  "connect": { "host": "127.0.0.1", "port": 5678 },
  "pathMappings": [{ "localRoot": "${workspaceFolder}/backend/app", "remoteRoot": "/app/app" }]
}
```

Any client of the Debug Adapter Protocol can attach the same way (host `127.0.0.1`, port 5678, path mapping `backend/app` → `/app/app`). PyCharm's own debug server uses a different protocol (pydevd), so with PyCharm use its Docker Compose interpreter instead.

Backend tests inside the dev container: `docker compose -f docker-compose.yml -f docker-compose.dev.yml exec backend pytest`. For hot reload of the SPA run `npm run dev` in `frontend/` on the host (Vite proxies `/api` to `localhost:8000`).

### Test: all suites in containers

`scripts/test-in-docker.sh` builds the images, starts the project `kinetune_test` and runs `docker compose run --rm tests`. Order (`depends_on` with `service_completed_successfully`):

```mermaid
flowchart LR
    db[(db<br/>tmpfs)] --> mig[migrate] --> imp[import-library] --> seed[seed-test]
    seed --> dbt[db-tests<br/>smoke, privileges,<br/>data quality]
    seed --> bt[backend-tests<br/>pytest, TEST_DATABASE=1]
    ft[frontend-tests<br/>Vitest, no network]
    dbt --> t[tests]
    bt --> t
    ft --> t
```

The script prints the report of every suite, removes the project (also after a failure) and exits with 0 only if all suites passed — ready for the CI pipeline. Measured: about 14 s with the images in the cache (DDL smoke 88 PASS, privileges 93 PASS, data quality 0 errors / 7 intended warnings, backend 54 passed / 99 %, frontend 33 passed / 94 %; no warnings).

### Prod: ready images, network policy, hardening

- **Images:** `build` is removed (`!reset`); the images come with an explicit version — `APP_VERSION` is required — from the local Docker or from a registry (`IMAGE_REGISTRY`, filled by the CI/CD pipeline). `python-base` and `seed-test` are disabled.
- **Network policy:** the network `data` is `internal: true`: db, migrate and the database side of the backend have no route outside the Docker host (checked: `wget http://example.com` from the `data` network → `bad address`). The backend can still reach the internet through `web` (needed later for the LLM API). No database or backend port on the host; only the frontend port, for the TLS reverse proxy.
- **Hardening:** backend, frontend, migrate and import-library run with a read-only root file system (`/tmp` and the rendered nginx config in tmpfs), `cap_drop: [ALL]` (checked: effective capabilities `0`) and `no-new-privileges`; db keeps the default capabilities (PostgreSQL switches to its user at start) but gets `no-new-privileges`.
- **Secrets:** passwords are Docker secrets (files in `secrets/`), not environment variables — see "Secrets management".

### Cloud: Caddy in front (`docker-compose.cloud.yml`)

On the AWS server ([cloud](../cloud/README.md)) a third file is added on top of prod: `docker-compose.yml` + `docker-compose.prod.yml` + `docker-compose.cloud.yml` (`scripts/deploy.sh` adds it when `.env` sets `SITE_ADDRESS`). It adds one service, `caddy` (official image, pinned by version and digest): the only service with public ports, 80 and 443; it gets and renews the Let's Encrypt certificate for `SITE_ADDRESS`, redirects HTTP to HTTPS, sets HSTS and passes every request to the frontend on the `web` network. No access log (no IP addresses, NFR7). Hardening as the other services: read-only root file system, all capabilities dropped except `NET_BIND_SERVICE`, `no-new-privileges`, 128 MB limit, healthcheck on its admin API (inside the container only). Certificates are kept in the volume `caddy_data`. Checked on 21 Dec 2026 in a separate project with `SITE_ADDRESS=localhost` (Caddy's local CA): HTTPS 200, HTTP → 308 to HTTPS, HSTS header, the `Host` header reaches nginx unchanged (the backend's Origin check needs it).

## Secrets management

| Environment | Where the passwords are | How a service gets them |
|---|---|---|
| local, dev, test | `.env` (git-ignored) | environment variables (`POSTGRES_PASSWORD`, `API_PASSWORD`, …) |
| prod | `secrets/*.txt` (git-ignored, directory `0700`), created by `scripts/generate-secrets.sh` | **Docker secrets**: each file is mounted read-only at `/run/secrets/<name>`; the service gets only the path in a `*_FILE` variable |

Every component accepts both forms, as the official PostgreSQL image does: `NAME` or `NAME_FILE` (a file with the value).

| Component | Variable | Reads the file in |
|---|---|---|
| `db` (PostgreSQL superuser) | `POSTGRES_PASSWORD_FILE` | official image |
| `db` (login roles, first start) | `MIGRATOR_/API_/READER_/ADMIN_PASSWORD_FILE` | `db/init/10_login_roles.sh` |
| `db` (start-up check) | all of the above | `db/guard/check_passwords.sh`: refuses an empty password or a `change_me…` value |
| `migrate` | `POSTGRES_PASSWORD_FILE` | `db/migrations/env.py` |
| `backend` | `DB_PASSWORD_FILE`, `JWT_SECRET_FILE` (key that signs the coach access tokens), `OPENAI_API_KEY_FILE` (key of the language model, may be an empty file) | `backend/app/core/config.py` (unit tests in `tests/unit/test_core.py`) |
| `import-library` | `PGPASSWORD_FILE` | `db/library/import_library.py` |

Least privilege: a container sees only its own secrets — `backend` only `api_password`, `jwt_secret` and `openai_api_key`, `migrate` only `migrator_password`, `import-library` only `admin_password`; only `db` gets the five passwords (it creates the login roles). `jwt_secret.txt` (48 characters) is created by `scripts/generate-secrets.sh`, random unless `.env` sets `JWT_SECRET`; the Deploy workflow creates it once on the runner and keeps it between deployments (a new key logs every coach out). On the AWS server all six values come from AWS Parameter Store instead (`scripts/fetch-ssm-secrets.sh`, created once by `deploy/aws/create-secrets.sh` in CloudShell); the files and their use by the containers stay the same ([cloud](../cloud/README.md)).

Checked (4 Dec 2026, prod stack with an env file that contains **no** password):

- all services healthy, migrations and library import run, API answers 200;
- `docker inspect` shows only `*_FILE` paths, no password value;
- a login over the network works with the secret and fails with the old `.env` password;
- a secret file with `change_me…` or an empty file stops `db` before the database is created.

```bash
scripts/generate-secrets.sh             # new random passwords (32 characters, A–Z a–z 0–9)
scripts/generate-secrets.sh --from-env  # same passwords as in .env (database already initialised)
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

Notes:
- The login-role passwords are set only when the database volume is initialised. For an existing database use `--from-env`, or change the passwords in PostgreSQL first (`ALTER ROLE … PASSWORD …`), then the files, then restart the services.
- Compose without Swarm mounts the secret files as they are (a bind mount, not encrypted). The files are `0644` because the services run as other users in the containers (`app` 10001, `postgres` 999); the `0700` directory keeps other users of the host out.
- Why not an external vault (HashiCorp Vault, a cloud secret manager): one server, one developer and five static database passwords do not justify another service to run and secure. Docker secrets keep the passwords out of the environment, `docker inspect`, the images and Git, which is the goal here. The `*_FILE` convention lets a vault agent write the same files later without code changes.
- Inside the `db` container, connections to `localhost` are trusted by the default `pg_hba.conf` of the official image; from other containers every role needs its password (SCRAM-SHA-256).

## Monitoring

`docker-compose.monitoring.yml` adds monitoring to any environment:

```bash
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml up -d
docker compose -f docker-compose.yml -f docker-compose.prod.yml -f docker-compose.monitoring.yml up -d
# Prometheus UI: http://127.0.0.1:9090  (Graph, Alerts, Status → Targets)
```

```mermaid
flowchart LR
    subgraph mon[network: monitoring]
        prom[prometheus<br/>v3.16.0 distroless<br/>7 days, volume promdata]
        cad[cadvisor<br/>v0.57.0]
        be[backend<br/>GET /metrics]
    end
    prom -->|scrape 15 s| be
    prom -->|scrape 15 s| cad
    cad -.->|read-only: cgroups, Docker and<br/>containerd sockets| host[(Docker host)]
    prom -->|scrape 15 s| fb[fluent-bit<br/>5.1.5]
    user([developer]) -->|127.0.0.1:9090| prom
```

| Source | Metrics | Examples |
|---|---|---|
| Backend `GET /metrics` (`backend/app/core/metrics.py`, `prometheus-client`) | requests by method, **route template** and status; request duration histogram (buckets up to the NFR targets 1 s / 3 s / 8 s); requests in progress; version; process CPU, memory, open files | `kinetune_http_requests_total{path="/api/v1/exercises/{exercise_id}",status="200"}` |
| cAdvisor | CPU, memory (working set and limit), network, file system of **every container** — the performance metrics of the containers | `container_memory_working_set_bytes{name="kinetune-backend-1"}` |
| Fluent Bit | records received and sent, errors, retries of the log collector | `fluentbit_input_records_total` |
| Prometheus | its own health and storage | `up{job="backend"}` |

Alert rules (5, `monitoring/prometheus/alerts.yml`, shown on the Prometheus "Alerts" page; no Alertmanager in the prototype):

| Alert | Condition |
|---|---|
| `BackendDown` | the backend does not answer `/metrics` for 1 minute (checked: fires after the backend is stopped) |
| `HighErrorRate` | more than 5 % of API requests end with 5xx for 5 minutes |
| `SlowRequests` | 95th percentile of the request duration above 3 s (the NFR target for recommendations) for 5 minutes |
| `ContainerMemoryNearLimit` | a Kinetune container uses more than 90 % of its memory limit for 5 minutes |
| `LogCollectorDown` | Fluent Bit does not answer for 1 minute |

Useful queries:

```promql
sum by (path, status) (rate(kinetune_http_requests_total[5m]))                       # requests per second
histogram_quantile(0.95, sum by (le) (rate(kinetune_http_request_duration_seconds_bucket[5m])))  # p95 latency
100 * container_memory_working_set_bytes{name=~"kinetune.+"} / (container_spec_memory_limit_bytes > 0)  # memory % of limit
100 * rate(container_cpu_usage_seconds_total{name=~"kinetune.+"}[1m])               # CPU %
```

Design decisions:
- **`/metrics` is not public:** it is hidden from the OpenAPI document and nginx proxies only `/api/`, so it is not reachable through the frontend; in prod the backend has no host port and Prometheus reads it inside the `monitoring` network. Labels contain no URL parameters and no client address (NFR7); unknown paths share the label `unmatched`, so random URLs cannot create new time series.
- **Licences (LR7):** Prometheus, cAdvisor, Fluent Bit and `prometheus-client` are Apache 2.0. Grafana is AGPL and therefore not used; the Prometheus UI shows graphs and alerts.
- **Security:** Prometheus runs as its non-root user with a read-only root file system, no capabilities and no shell (distroless; the healthcheck uses `promtool check healthy`). cAdvisor needs root and read-only access to the cgroups and the Docker/containerd sockets to see the containers; it has no published port and no `--privileged`, and only Prometheus can reach it. The database and the frontend are not on the `monitoring` network.
- **Cost:** measured at rest: Prometheus ~42 MB RAM, cAdvisor ~55 MB, Fluent Bit ~23 MB, all under 1 % CPU (limits 512, 256 and 128 MB).
- **Logs:** the same override sends the logs of all Kinetune containers to Fluent Bit — see "Centralized logging" in the Logging section.

## Containers

| Container | Role | Ports (host → container) | Volumes / mounts | Environment | Healthcheck | Limits (CPU / RAM) | Restart | Stop |
|---|---|---|---|---|---|---|---|---|
| `db` | PostgreSQL 18 database, schema `kinetune` | `127.0.0.1:${DB_PORT}` → 5432 | `pgdata` → `/var/lib/postgresql`; `./db/init` (ro); `./db/guard` (ro) | `POSTGRES_*`, `*_PASSWORD` (prod: `*_PASSWORD_FILE`), `TZ` | `pg_isready` over TCP, every 5 s (every 1 s during the first 60 s), 10 retries | 1.0 / 512 MB (reserved 128 MB) | `unless-stopped` | SIGTERM (smart shutdown), grace 30 s |
| `migrate` | One-shot: `alembic upgrade head` as `kinetune_migrator` | — | — | `DB_HOST`, `DB_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | none: judged by exit code (`service_completed_successfully`) | 0.5 / 256 MB | `no` | exits by itself |
| `backend` | REST API (FastAPI, uvicorn) as `kinetune_api` | `127.0.0.1:${API_PORT}` → 8000 | — | `DB_*` (prod: `DB_PASSWORD_FILE`), `LOG_LEVEL`, `JWT_SECRET` (prod: `JWT_SECRET_FILE`), `COOKIE_SECURE`, `APP_ENV` (prod: `production`), `UVICORN_PORT` (image) | `GET /health` (includes a database query), every 10 s (every 1 s during the first 30 s), 5 retries | 1.0 / 512 MB (reserved 128 MB) | `unless-stopped` | SIGTERM, uvicorn finishes open requests (≤ 10 s), grace 15 s |
| `frontend` | nginx: built SPA + `/api` proxy to the backend | `127.0.0.1:${WEB_PORT}` → 8080 | — | `BACKEND_URL`, `NGINX_ENTRYPOINT_QUIET_LOGS` (image) | HTTP `GET /`, every 10 s (every 1 s during the first 30 s), 5 retries | 0.5 / 128 MB (reserved 32 MB) | `unless-stopped` | SIGQUIT (graceful), grace 10 s |
| `import-library` | One-shot, profile `import`: library import as `kinetune_admin` | — | `./db/library` → `/data` (ro) | `PG*` (libpq) | none (exit code) | 0.5 / 512 MB | `no` | exits by itself |
| `seed-test` | One-shot, profile `test`: test data as `kinetune_migrator` | — | `./db/seed` → `/seed` (ro) | `PG*` (libpq) | none (exit code) | 0.5 / 256 MB | `no` | exits by itself |
| `prometheus` | Monitoring (`docker-compose.monitoring.yml`): collects and stores metrics, evaluates alert rules | `127.0.0.1:${PROMETHEUS_PORT}` → 9090 | `promdata` → `/prometheus`; `./monitoring/prometheus` (ro) | — | `promtool check healthy`, every 15 s (1 s while starting) | 0.5 / 512 MB | `unless-stopped` | SIGTERM, grace 30 s |
| `cadvisor` | Monitoring: CPU, memory, network, disk of every container | — | `/`, `/sys`, `/var/lib/docker`, Docker and containerd sockets (all ro) | — | image healthcheck (`/healthz`), every 30 s | 0.5 / 256 MB | `unless-stopped` | SIGTERM |
| `fluent-bit` | Monitoring: central log collector (forward input from the Docker daemon) | `127.0.0.1:${FLUENT_PORT}` → 24224; 2020 (metrics) inside `monitoring` | `./monitoring/fluent-bit` (ro) | — | none (distroless); Prometheus target `fluent-bit`, alert `LogCollectorDown` | 0.5 / 128 MB | `unless-stopped` | SIGTERM, flushes, grace 10 s |

| `db-tests` | Test only (`docker-compose.test.yml`): DDL smoke test, privileges, data-quality checks (`db/tests/run_all_tests.sh`) | — | `./db` (ro) | `PG*` (superuser), `READER_PASSWORD` | none (exit code) | 0.5 / 256 MB | `no` | exits by itself |
| `backend-tests` | Test only: pytest with the database (`TEST_DATABASE=1`), coverage | — | — | `DB_*`, `TEST_DATABASE` | none (exit code) | 1.0 / 512 MB (measured peak ~90 MB) | `no` | exits by itself |
| `frontend-tests` | Test only: Vitest with coverage, no network (`network_mode: none`) | — | — | — | none (exit code) | 2.0 / 1 GB (measured peak ~165 MB, 1.6 CPUs: parallel workers) | `no` | exits by itself |
| `tests` | Test only: waits for the three suites; its exit code is the result | — | — | — | none (exit code) | 0.1 / 32 MB | `no` | exits by itself |

`python-base` is a build-only service (`scale: 0`): Compose builds the base image from it, but never starts a container.

Why these settings:
- **Limits** are about 5–8 times the measured idle use (backend ~70 MB, db ~26–38 MB, frontend ~4 MB), so a leak or a runaway query cannot take the whole host; the reservations make sure the main services get memory first. Sum of the limits: default stack (db, migrate, backend, frontend) 3 CPUs / 1.4 GB; with import-library and seed-test 4 CPUs / 2.2 GB; monitoring adds 1.5 CPUs / 896 MB; the test services 3.6 CPUs / 1.8 GB (only during a test run). CPU limits are upper bounds, not reservations, so their sum may exceed the cores of the host.
- **Restart policy:** long-running services restart automatically after a crash or a host reboot (`unless-stopped`); a manual `docker compose stop` is respected. One-shot containers never restart: a failed migration must stop the start-up, not repeat.
- **Graceful shutdown:** each main process is PID 1 and handles its stop signal (see "Signals and exit codes"); `stop_grace_period` gives it time before Docker sends SIGKILL. Measured: `docker compose stop` of the whole stack takes < 1 s, all exit codes 0.
- **nginx workers:** 2 (`frontend/nginx/nginx.conf`), matching the 0.5 CPU limit (the base image default `auto` would start one worker per host core).

## Logging

All containers log to **stdout/stderr only**; nothing is written to log files inside a container. Docker stores the output with the `json-file` driver and **rotates** it (`max-size: 10m`, `max-file: 3` per container, anchor `x-logging` in `docker-compose.yml`). Read logs with `docker compose logs <service>`.

| Container | Format | Example fields |
|---|---|---|
| `backend` | JSON, one object per line — application logs, one line per request, and uvicorn's own start/stop messages (`app/core/logging.py`) | `time`, `level`, `logger`, `message`, `request_id`, `method`, `path`, `status`, `duration_ms` |
| `frontend` | JSON access log (`log_format kinetune_json escape=json`); the error log is at `crit` only; the start-up scripts are quiet | `time`, `level`, `logger`, `message`, `request_id`, `method`, `path`, `status`, `bytes`, `duration_s`, `upstream_s` |
| `db` | PostgreSQL text log on stderr | — |
| one-shot | plain output of Alembic / the import script / psql | — |

The backend and nginx use the same field names, and nginx passes its `request_id` to the backend in `X-Request-ID`, so one request can be followed through both logs:

```bash
docker compose logs --no-log-prefix frontend backend | jq -c 'select(.request_id=="<id>")'
```

PostgreSQL stays in text format on purpose: its JSON log (`log_destination = jsonlog`) needs the logging collector, which writes **files** inside the container — against the "logs to stdout" rule.

### Centralized logging (Fluent Bit)

In the monitoring environment (`docker-compose.monitoring.yml`) all Kinetune containers send their logs to one collector, [Fluent Bit](https://fluentbit.io) 5.1.5 (Apache 2.0):

```mermaid
flowchart LR
    db[db] & mig[migrate] & be[backend] & fe[frontend] -->|stdout/stderr| dd[Docker daemon<br/>log driver fluentd]
    dd -->|forward protocol<br/>127.0.0.1:24224| fb[fluent-bit<br/>parse JSON, drop address fields]
    dd -.->|local copy| dl[docker compose logs service]
    fb -->|one JSON stream| out[docker compose logs fluent-bit]
    fb -->|/api/v2/metrics/prometheus| prom[prometheus]
```

- The applications are unchanged: they still write to stdout/stderr. Only the override switches their Docker log driver to `fluentd` (`!override`, anchor `x-central-logging`); the monitoring containers keep `json-file`, so the collector never collects its own output.
- Fluent Bit (`monitoring/fluent-bit/fluent-bit.yaml`) parses the JSON lines of the backend and nginx into fields, keeps text lines (PostgreSQL, Alembic) in `log`, removes any client-address field should one ever appear (NFR7) and writes one JSON stream of all services. Every record carries `container_name`, `source` (stdout/stderr) and the tag `kinetune.<container>`.
- Read everything in one place, in time order:

```bash
M="docker compose -f docker-compose.yml -f docker-compose.monitoring.yml"
$M logs -f --no-log-prefix fluent-bit | jq -c '{container_name, level, message, path, status}'
$M logs --no-log-prefix fluent-bit | jq -c 'select(.request_id=="<id>")'          # one request, nginx + backend
$M logs --no-log-prefix fluent-bit | jq -c 'select(.level=="ERROR")'              # all errors
```

- **Reliability:** `fluentd-async: "true"` — a container starts and runs while the collector is down. Checked: with the collector stopped the API kept answering 200 and the backend restarted normally; after a short outage the buffered records were delivered as soon as the collector came back. Records of a container that is restarted during the outage are not delivered to the collector, but stay in the local copy (`docker compose logs <service>`). Prometheus scrapes the collector; the alert `LogCollectorDown` fires after one minute without an answer.
- **Storage:** the collector writes to its own stdout, which Docker keeps with rotation (3 × 10 MB). A long-term log store (for example OpenSearch, Apache 2.0) can be added later as one more Fluent Bit output; Loki and the ELK stack are not used (AGPL / SSPL licences, LR7, and more memory than the whole application).
- **Security:** the image is distroless and runs as `nobody` (65534) with a read-only root file system, no capabilities and `no-new-privileges`; the input port is published on 127.0.0.1 only (the Docker daemon connects to it), the metrics port only inside the `monitoring` network. No healthcheck is possible without a shell or curl; the Prometheus target replaces it.
- **Cost:** ~23 MB RAM, under 0.1 % CPU at rest (limit 128 MB).

## Environment variables

All values are read from `.env` (template: `.env.example`). `.env` is git-ignored.

| Variable | Used by | Description |
|---|---|---|
| `POSTGRES_DB` | db, migrate, backend, import, seed | Database name (`kinetune`) |
| `POSTGRES_USER`, `POSTGRES_PASSWORD` | db | Cluster superuser — bootstrap and maintenance only |
| `MIGRATOR_PASSWORD` | db (init), migrate, seed | Login role `kinetune_migrator` (owns the objects, runs migrations) |
| `API_PASSWORD` | db (init), backend | Login role `kinetune_api` used by the backend (`DB_PASSWORD`) |
| `READER_PASSWORD` | db (init) | Login role `kinetune_reader` (read-only reports) |
| `ADMIN_PASSWORD` | db (init), import-library | Login role `kinetune_admin` (library import) |
| `DB_PORT` | db | Host port of PostgreSQL (default 5432, bound to 127.0.0.1) |
| `API_PORT` | backend | Host port of the API (default 8000, bound to 127.0.0.1) |
| `WEB_PORT` | frontend | Host port of the frontend (default 8080, bound to 127.0.0.1) |
| `LOG_LEVEL` | backend | `DEBUG`, `INFO` (default), `WARNING`, `ERROR` (dev: always `DEBUG`, prod: always `INFO`) |
| `JWT_SECRET` | backend (local, dev, test) | Key that signs the coach access tokens, at least 32 characters; empty = a random key per start (coaches logged out on restart). Prod: the Docker secret `jwt_secret` (`JWT_SECRET_FILE`) |
| `RATE_LIMIT_COACH_PER_MINUTE` | backend (test stacks only) | Requests per coach account a minute (default 120); `docker-compose.test.yml` sets 2000, because the end-to-end tests run 12 flows in parallel as one coach; `scripts/docker-build.sh --cold-start` lifts it for its load sample (1000 requests as one coach); empty in the base and prod stacks |
| `OPENAI_API_KEY` | backend (local, dev) | Key of the OpenAI API for "Ask AI"; empty = no AI, only the rules. Test stacks always run without it. Prod: the Docker secret `openai_api_key` (`OPENAI_API_KEY_FILE`), an empty file = no AI |
| `OPENAI_MODEL`, `OPENAI_EFFORT` | backend | Model and reasoning effort; empty = `gpt-6.1-terra`, `low` |
| `COOKIE_SECURE` | backend | `Secure` flag of the session cookie; empty = off locally, on in prod |
| `POSTGRES_PASSWORD_FILE`, `MIGRATOR_PASSWORD_FILE`, `API_PASSWORD_FILE`, `READER_PASSWORD_FILE`, `ADMIN_PASSWORD_FILE` | db (prod) | Paths of the Docker secrets instead of the password variables (set in `docker-compose.prod.yml`) |
| `DB_PASSWORD_FILE`, `PGPASSWORD_FILE` | backend, migrate (`POSTGRES_PASSWORD_FILE`), import-library (prod) | Path of the service's own secret |
| `DEBUG_PORT` | backend (dev only) | Host port of the debugger (default 5678, bound to 127.0.0.1) |
| `PROMETHEUS_PORT` | prometheus (monitoring only) | Host port of the Prometheus UI (default 9090, bound to 127.0.0.1) |
| `FLUENT_PORT` | fluent-bit, log driver of all Kinetune containers (monitoring only) | Host port of the log input (default 24224, bound to 127.0.0.1) |
| `IMAGE_REGISTRY` | all images (prod only) | Registry prefix with a trailing slash, e.g. `ghcr.io/<owner>/`; empty = local images |
| `APP_VERSION` | all built images | Image tag (default `0.1.0`) |

Variables of `scripts/docker-build.sh` (optional, in the shell): `APP_VERSION` (overrides `.env`), `COLD_DB_PORT`, `COLD_API_PORT`, `COLD_WEB_PORT` (host ports of the cold-start project, default 55432/58000/58080), `LOAD_REQUESTS`, `LOAD_PARALLEL` (load sample, default 1000/10).

Variables set inside `docker-compose.yml` (not in `.env`): backend `DB_HOST=db`, `DB_PORT=5432`, `DB_NAME`, `DB_USER=kinetune_api`, `DB_PASSWORD`; in `docker-compose.prod.yml` backend `APP_ENV=production` (the settings then require the token key and set the `Secure` cookie flag) and `JWT_SECRET_FILE=/run/secrets/jwt_secret`; frontend `BACKEND_URL=http://backend:8000`. Set in the backend image: `UVICORN_PORT=8000` (port uvicorn listens on inside the container).

## Volumes and persistent data

| Volume / mount | Service | Content |
|---|---|---|
| `pgdata` (named volume) | db | All database data; survives `docker compose down`, deleted by `down -v` |
| `./db/init` (read-only) | db | Login-role scripts, run once on an empty volume |
| `./db/guard` (read-only) | db | Entrypoint wrapper that refuses sample passwords |
| `./db/library` (read-only) | import-library | The library workbook |
| `./db/seed` (read-only) | seed-test | Test data SQL |
| `promdata` (named volume, monitoring) | prometheus | Metrics database, kept 7 days |
| `./monitoring/fluent-bit` (read-only) | fluent-bit | `fluent-bit.yaml` (input, JSON parser, privacy filter, output) |
| `./monitoring/prometheus` (read-only) | prometheus | `prometheus.yml` (scrape targets) and `alerts.yml` (alert rules) |
| `./secrets/*.txt` → `/run/secrets/` (read-only, prod) | db, migrate, backend, import-library | Docker secrets (passwords); each service gets only its own |
| `kinetune-trivy-cache` (named volume) | Trivy (build script) | Vulnerability database cache of the image scan; safe to delete |

The application stores no uploaded files.

## Privacy in the containers

Neither the backend nor nginx logs client IP addresses (NFR7): uvicorn runs with `--no-access-log` and the backend logs requests itself without the address; nginx uses its own `nginx.conf` (no access log with `$remote_addr` from the base image) with a JSON log format without the address, and keeps the error log at `crit` from the start. The check-in token of a participant link (`/c/<token>`, `/api/v1/checkin/<token>`) is written as `***` by nginx and by the backend, so nobody who reads the logs can send answers to a session (checked on 15 Dec 2026 with 35 check-ins through nginx: no address and no token in either log). The Prometheus metrics have no URL parameters and no client address in their labels, and Fluent Bit removes address fields from the central log. All ports are bound to `127.0.0.1`.

## Metrics

Final measurement on 4 Dec 2026 with `scripts/docker-build.sh --no-cache --scan --cold-start` on the development machine (Apple Silicon, linux/arm64, Docker Engine 29, Compose 5; base images already downloaded). Earlier measurements during the work gave the same values within ±10 %.

**Build time**

| Build | Time |
|---|---|
| All project images, no layer cache (base, backend, db-tools, frontend) | 23 s (23–29 s over several runs) |
| All images, nothing changed | 3.0 s |
| Backend, only `app/` changed | 1.6 s |
| Backend, `requirements.lock` changed | 12 s (0 packages downloaded, all from the cache mount) |
| All test suites in containers (`scripts/test-in-docker.sh`, images cached) | ~14 s |

**Image sizes before and after optimization**

| Image | Before | After | Change |
|---|---|---|---|
| backend | 337 MB | 205 MB | −39 % |
| db-tools | 271 MB | 145 MB | −46 % |
| frontend | 76 MB | 113 MB | +49 % (newer nginx + security updates; details in [Images](#image-size-before-and-after-optimization)) |
| sum | 684 MB | 463 MB | −32 % |

**Cold start of the whole system** (from `docker compose up -d` until every service is healthy; images built)

| Start | db | backend | frontend = whole system |
|---|---|---|---|
| Cold start: empty volume, cluster initialised, login roles, migrations 0001–0005 | 1.4 s | 4.9 s | **6.4 s** |
| Warm start: volume kept, no new migrations | 1.6 s | 5.0 s | **6.5 s** |
| Cold start with monitoring (Prometheus, cAdvisor, Fluent Bit healthy or running) | — | — | **7.2 s** |
| Cold start before the healthcheck tuning (`start_interval`) | — | — | 28.5 s |

The cold and warm start take about the same time: initialising the small cluster and applying the four migrations takes about a second; most of the time is the start of the Python processes (migrate, backend) one after the other.

**Resource usage at run time** (`docker stats`, library imported)

| Container | At rest: CPU / RAM | Under load: CPU / RAM | Limit |
|---|---|---|---|
| `db` | 0–4 % / 26–33 MB | 27 % / 45 MB | 1 CPU / 512 MB |
| `backend` | 0.2 % / 71–74 MB | 100 % / 81 MB | 1 CPU / 512 MB |
| `frontend` | 0 % / 3.4 MB | 5 % / 4.2 MB | 0.5 CPU / 128 MB |
| `prometheus` | 0.5 % / 37–42 MB | — | 0.5 CPU / 512 MB |
| `cadvisor` | 0.1–0.6 % / 34–55 MB | — | 0.5 CPU / 256 MB |
| `fluent-bit` | 0.1 % / 12–23 MB | — | 0.5 CPU / 128 MB |

Load sample: 1000 requests `GET /api/v1/exercises?limit=100` (the full library, ~21 KB each) through nginx, 10 in parallel, as one logged-in coach (the script creates a throw-away coach in the cold-start project, logs in once and lifts the per-coach limit with `RATE_LIMIT_COACH_PER_MINUTE`) — all answered 200 in 5.2 s (~190 requests/s; 6.2 s on 18 Dec 2026). The backend reaches its CPU limit of one core; memory stays far below the limits. The pilot load (one coach, up to 30 check-ins per session) is several orders of magnitude lower. The same values are visible over time in Prometheus (cAdvisor metrics), see [Monitoring](#monitoring).

## Resource requirements

Measured with the imported library (see [Metrics](#metrics)): the default stack uses ~100–110 MB RAM at rest and ~130 MB under load; the monitoring adds ~80–120 MB. The memory limits add up to 1.4 GB (default stack) and 896 MB (monitoring).

| | Minimum | Recommended |
|---|---|---|
| CPU | 1 core | 2 cores |
| RAM (containers) | 1 GB (1.5 GB with monitoring and log collector) | 2 GB |
| Disk | 3 GB: images ~1.1 GB (postgres 0.7 GB + project images 0.4 GB), build cache, data | 6 GB: + monitoring images 0.65 GB, dev/test images 0.7 GB, Prometheus data |
| Software | Docker Engine 25+ (healthcheck `start_interval`) with Compose v2.24+ (`!reset` / `!override` in the override files) | — |
