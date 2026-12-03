# Containers

The whole stack runs with Docker Compose from the repository root (`docker-compose.yml`). Every project component has its own Dockerfile; PostgreSQL uses the official image.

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

## Container architecture

```mermaid
flowchart LR
    browser([Browser]) -->|127.0.0.1:8080| fe
    dev([API client]) -->|127.0.0.1:8000| be
    subgraph web[network: web]
        fe[frontend<br/>nginx-unprivileged<br/>static SPA + /api proxy]
    end
    subgraph both[ ]
        be[backend<br/>FastAPI / uvicorn<br/>user api]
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

## Images

| Service | Image (tag = `APP_VERSION`) | Dockerfile | Purpose | Base | Size | User |
|---|---|---|---|---|---|---|
| `frontend` | `kinetune-frontend:0.1.0` | `frontend/Dockerfile` | Serves the built SPA, proxies `/api` to the backend | build: `node:22.12-alpine` → runtime: `nginxinc/nginx-unprivileged:1.28.2-alpine` | ~82 MB | `nginx` (101) |
| `backend` | `kinetune-backend:0.1.0` | `backend/Dockerfile` | REST API (FastAPI, uvicorn) | build: `python:3.12.16-slim` (venv) → runtime: `python:3.12.16-slim` | ~320 MB | `api` |
| `migrate`, `import-library` | `kinetune-db-tools:0.1.0` | `db/Dockerfile` | Alembic migrations; library import script | build: `python:3.12.16-slim` (venv) → runtime: `python:3.12.16-slim` | ~271 MB | `migrator` |
| `db`, `seed-test` | `postgres:18.7` (official) | — | Database; test data loader (psql) | — | — | `postgres` |

Build rules used in all Dockerfiles:
- **Pinned base images:** every base image has an exact version (`python:3.12.16-slim`, `node:22.12-alpine`, `nginx-unprivileged:1.28.2-alpine`, `postgres:18.7`), so a rebuild gives the same result; no floating or `latest` tags.
- **Layer order:** dependency files are copied and installed first, application code last, so code changes reuse the cached dependency layers.
- **Multi-stage:** frontend (Node only in the build stage), backend and db-tools (the venv is built in a separate stage and copied into the runtime stage); no compilers or dev tools in runtime images; pip runs with `PIP_NO_CACHE_DIR` and is removed from the venv after the install; the npm cache stays in the build stage.
- **No `COPY . .`:** each Dockerfile copies only the files it names (backend: `requirements.txt`, `app/`; frontend: `package*.json`, build config, `src/`; db: SQL files, `migrations/`, the import script, `checks/`).
- **Non-root:** every image ends with `USER`.
- **No secrets in images:** all settings come from environment variables at run time; `.env` is excluded by `.dockerignore`.
- **`.dockerignore`** in `backend/`, `frontend/` and `db/` (`.git`, caches, `node_modules`, build output, tests, docs, the Dockerfile itself, the library workbook).
- **Versioned tags:** images are tagged with `APP_VERSION` (default `0.1.0`), never `latest`.
- **Signals and exit codes:** the main process is PID 1 and gets the stop signal directly, so `docker stop` ends it cleanly with exit code 0. Backend: exec-form `CMD` (no shell), uvicorn finishes open requests on SIGTERM; the port comes from `UVICORN_PORT`, which uvicorn reads itself. Frontend: the base image stops nginx with SIGQUIT (graceful). db: the wrapper `exec`s the official entrypoint, so PostgreSQL is PID 1.
- **No default passwords:** the `db` service starts through `db/guard/check_passwords.sh`, which stops the container if any password still has the sample value `change_me...` from `.env.example`. The check runs before the cluster is initialised, so a database is never created with a sample password.
- **Healthchecks:** backend `GET /health` (also checks the database), frontend HTTP check of nginx, db `pg_isready`.
- **EXPOSE:** backend 8000, frontend 8080 (the unprivileged nginx does not bind ports below 1024).

## Containers

| Container | Role | Ports (host → container) | Volumes / mounts | Environment | Healthcheck | Limits (CPU / RAM) | Restart | Stop |
|---|---|---|---|---|---|---|---|---|
| `db` | PostgreSQL 18 database, schema `kinetune` | `127.0.0.1:${DB_PORT}` → 5432 | `pgdata` → `/var/lib/postgresql`; `./db/init` (ro); `./db/guard` (ro) | `POSTGRES_*`, `*_PASSWORD`, `TZ` | `pg_isready` over TCP, every 5 s, 10 retries | 1.0 / 512 MB (reserved 128 MB) | `unless-stopped` | SIGTERM (smart shutdown), grace 30 s |
| `migrate` | One-shot: `alembic upgrade head` as `kinetune_migrator` | — | — | `DB_HOST`, `DB_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | none: judged by exit code (`service_completed_successfully`) | 0.5 / 256 MB | `no` | exits by itself |
| `backend` | REST API (FastAPI, uvicorn) as `kinetune_api` | `127.0.0.1:${API_PORT}` → 8000 | — | `DB_*`, `LOG_LEVEL`, `UVICORN_PORT` (image) | `GET /health` (includes a database query), every 10 s, 5 retries | 1.0 / 512 MB (reserved 128 MB) | `unless-stopped` | SIGTERM, uvicorn finishes open requests (≤ 10 s), grace 15 s |
| `frontend` | nginx: built SPA + `/api` proxy to the backend | `127.0.0.1:${WEB_PORT}` → 8080 | — | `BACKEND_URL`, `NGINX_ENTRYPOINT_QUIET_LOGS` (image) | HTTP `GET /`, every 10 s, 5 retries | 0.5 / 128 MB (reserved 32 MB) | `unless-stopped` | SIGQUIT (graceful), grace 10 s |
| `import-library` | One-shot, profile `import`: library import as `kinetune_admin` | — | `./db/library` → `/data` (ro) | `PG*` (libpq) | none (exit code) | 0.5 / 512 MB | `no` | exits by itself |
| `seed-test` | One-shot, profile `test`: test data as `kinetune_migrator` | — | `./db/seed` → `/seed` (ro) | `PG*` (libpq) | none (exit code) | 0.5 / 256 MB | `no` | exits by itself |

Why these settings:
- **Limits** are about 5–8 times the measured idle use (backend ~67 MB, db ~38 MB, frontend ~4 MB), so a leak or a runaway query cannot take the whole host; the reservations make sure the main services get memory first. All limits together: 3.5 CPUs, 2.2 GB (only 2.5 CPUs and 1.4 GB for the default stack without the one-shot profiles).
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
| `LOG_LEVEL` | backend | `DEBUG`, `INFO` (default), `WARNING`, `ERROR` |
| `APP_VERSION` | all built images | Image tag (default `0.1.0`) |

Variables set inside `docker-compose.yml` (not in `.env`): backend `DB_HOST=db`, `DB_PORT=5432`, `DB_NAME`, `DB_USER=kinetune_api`, `DB_PASSWORD`; frontend `BACKEND_URL=http://backend:8000`. Set in the backend image: `UVICORN_PORT=8000` (port uvicorn listens on inside the container).

## Volumes and persistent data

| Volume / mount | Service | Content |
|---|---|---|
| `pgdata` (named volume) | db | All database data; survives `docker compose down`, deleted by `down -v` |
| `./db/init` (read-only) | db | Login-role scripts, run once on an empty volume |
| `./db/guard` (read-only) | db | Entrypoint wrapper that refuses sample passwords |
| `./db/library` (read-only) | import-library | The library workbook |
| `./db/seed` (read-only) | seed-test | Test data SQL |

The application stores no uploaded files.

## Privacy in the containers

Neither the backend nor nginx logs client IP addresses (NFR7): uvicorn runs with `--no-access-log` and the backend logs requests itself without the address; nginx uses its own `nginx.conf` (no access log with `$remote_addr` from the base image) with a JSON log format without the address, and keeps the error log at `crit` from the start. All ports are bound to `127.0.0.1`.

## Resource requirements

Measured idle with the imported library (`docker stats`): backend ~67 MB RAM, PostgreSQL ~38 MB, frontend ~4 MB; CPU near 0 % at rest. The memory limits of the default stack add up to 1.4 GB.

| | Minimum | Recommended |
|---|---|---|
| CPU | 1 core | 2 cores |
| RAM (containers) | 1 GB | 2 GB |
| Disk | 3 GB (images ~1 GB incl. postgres, build cache, data) | 5 GB |
| Software | Docker Engine 24+ with Compose v2 | — |
