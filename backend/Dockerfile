# syntax=docker/dockerfile:1
# Kinetune backend (FastAPI). Multi-stage on the project base image
# "python-base" (docker/python-base/Dockerfile, given by Compose as a build
# context): dependencies are installed in the build stage, the runtime stage
# gets only the ready virtual environment and the code, and runs as non-root.
# Build without Compose:
#   docker build --build-context python-base=docker-image://kinetune-python-base:0.1.0 backend
#
# Stages (Compose picks one with "target"):
#   build   - production dependencies in a venv
#   dev     - development and test image: dev dependencies (pytest, debugpy),
#             tests; used by docker-compose.dev.yml and docker-compose.test.yml
#   runtime - production image (default, last stage): venv + app/ only

# python-base is the named build context (docker/python-base, pinned there), not a registry image
# hadolint ignore=DL3006
FROM python-base AS build
WORKDIR /build
# the lock file pins every package (also the transitive ones) with its hashes
# (scripts/lock-deps.sh); --require-hashes refuses anything else
COPY requirements.lock .
# The pip download cache lives in a BuildKit cache mount: it is reused by the
# next build (no new downloads when requirements change a little) and never
# ends up in an image layer. pip is removed from the venv afterwards: the
# runtime never installs packages.
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m venv /opt/venv \
 && pip install --require-hashes -r requirements.lock \
 && pip uninstall -y pip

# python-base is the named build context (docker/python-base, pinned there), not a registry image
# hadolint ignore=DL3006
FROM python-base AS dev
WORKDIR /build
COPY requirements-dev.lock ./
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m venv /opt/venv \
 && pip install --require-hashes -r requirements-dev.lock
WORKDIR /app
# pytest settings, tests and code (in dev, app/ and tests/ are also mounted
# from the host, so a change is picked up without a rebuild)
COPY pyproject.toml ./
COPY tests ./tests
COPY app ./app
# the code is read-only for "app": coverage data and caches go to /tmp;
# PYDEVD_DISABLE_FILE_VALIDATION + -Xfrozen_modules=off: breakpoints work
# in the standard library too, without debugger warnings
ENV UVICORN_PORT=8000 \
    COVERAGE_FILE=/tmp/.coverage \
    PYTEST_ADDOPTS="-p no:cacheprovider" \
    PYDEVD_DISABLE_FILE_VALIDATION=1
USER app
EXPOSE 8000 5678
HEALTHCHECK --interval=10s --timeout=3s --retries=5 --start-period=30s --start-interval=1s \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"UVICORN_PORT\"]}/health', timeout=2)"]
# debugger (debugpy) on 5678 + auto-reload on code changes; development only
CMD ["python", "-Xfrozen_modules=off", "-m", "debugpy", "--listen", "0.0.0.0:5678", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--no-access-log", "--reload", "--reload-dir", "app"]

# python-base is the named build context (docker/python-base, pinned there), not a registry image
# hadolint ignore=DL3006
FROM python-base AS runtime
WORKDIR /app
# UVICORN_PORT is read by uvicorn itself, so the command needs no shell
ENV UVICORN_PORT=8000
COPY --from=build /opt/venv /opt/venv
# application code last: it changes most often (owned by root, read-only
# for the "app" user that runs it)
COPY app ./app
USER app
EXPOSE 8000
# start-interval: checked every second while starting (start-period), so
# the frontend waiting for "healthy" starts sooner; then every 10 s
HEALTHCHECK --interval=10s --timeout=3s --retries=5 --start-period=30s --start-interval=1s \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"UVICORN_PORT\"]}/health', timeout=2)"]
# Exec form: uvicorn is PID 1 and receives SIGTERM directly from
# "docker stop", so it finishes open requests (at most 10 s) and exits cleanly.
# --no-access-log: the uvicorn access log contains client IPs (NFR7)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--no-access-log", "--timeout-graceful-shutdown", "10"]

# labels last: a new version changes only this metadata, no cached layer above
ARG APP_VERSION=0.1.0
LABEL org.opencontainers.image.title="kinetune-backend" \
      org.opencontainers.image.description="Kinetune REST API (FastAPI)" \
      org.opencontainers.image.version="${APP_VERSION}" \
      kinetune.project="kinetune"
