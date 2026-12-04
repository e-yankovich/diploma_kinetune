# syntax=docker/dockerfile:1
# Kinetune backend (FastAPI). Multi-stage on the project base image
# "python-base" (docker/python-base/Dockerfile, given by Compose as a build
# context): dependencies are installed in the build stage, the runtime stage
# gets only the ready virtual environment and the code, and runs as non-root.
# Build without Compose:
#   docker build --build-context python-base=docker-image://kinetune-python-base:0.1.0 backend

FROM python-base AS build
WORKDIR /build
COPY requirements.txt .
# The pip download cache lives in a BuildKit cache mount: it is reused by the
# next build (no new downloads when requirements change a little) and never
# ends up in an image layer. pip is removed from the venv afterwards: the
# runtime never installs packages.
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m venv /opt/venv \
 && pip install -r requirements.txt \
 && pip uninstall -y pip

FROM python-base AS runtime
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
