# Kinetune backend (FastAPI). Multi-stage: dependencies are built in a
# separate stage, the runtime image has no build tools and runs as non-root.
# Base image pinned to an exact version (no floating tags).
FROM python:3.12.16-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY requirements.txt .
# pip is removed from the venv afterwards: the runtime never installs packages
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install -r requirements.txt \
 && /opt/venv/bin/pip uninstall -y pip

FROM python:3.12.16-slim AS runtime
# UVICORN_PORT is read by uvicorn itself, so the command needs no shell
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    UVICORN_PORT=8000
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
RUN useradd --system --no-create-home api
# application code last: it changes most often
COPY app ./app
USER api
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"UVICORN_PORT\"]}/health', timeout=2)"]
# Exec form: uvicorn is PID 1 and receives SIGTERM directly from
# "docker stop", so it finishes open requests (at most 10 s) and exits cleanly.
# --no-access-log: the uvicorn access log contains client IPs (NFR7)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--no-access-log", "--timeout-graceful-shutdown", "10"]
