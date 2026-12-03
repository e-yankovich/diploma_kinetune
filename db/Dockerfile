# Database tools image: applies migrations (alembic upgrade head) and runs
# the library import. Multi-stage: pip runs only in the build stage, the
# runtime image gets the ready virtual environment and runs as non-root.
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
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
RUN useradd --system --no-create-home migrator

COPY alembic.ini \
     01_schema.sql 02_triggers.sql 03_reference_data.sql \
     04_roles_privileges.sql 05_password_policy.sql ./
COPY migrations ./migrations
# library import script; the workbook itself is mounted at run time (/data)
COPY library/import_library.py ./library/
# data quality checks, run by the import inside its transaction
COPY checks ./checks

USER migrator
CMD ["alembic", "upgrade", "head"]
