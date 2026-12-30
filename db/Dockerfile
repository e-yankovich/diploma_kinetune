# syntax=docker/dockerfile:1
# Database tools image: applies migrations (alembic upgrade head) and runs
# the library import. Multi-stage on the project base image "python-base"
# (docker/python-base/Dockerfile, given by Compose as a build context): pip
# runs only in the build stage, the runtime stage gets the ready virtual
# environment and runs as non-root.
# Build without Compose:
#   docker build --build-context python-base=docker-image://kinetune-python-base:0.1.0 db

# python-base is the named build context (docker/python-base, pinned there), not a registry image
# hadolint ignore=DL3006
FROM python-base AS build
WORKDIR /build
# every package pinned with its hashes (scripts/lock-deps.sh)
COPY requirements.lock .
# pip download cache in a BuildKit cache mount (reused, never in a layer);
# pip is removed from the venv afterwards
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m venv /opt/venv \
 && pip install --require-hashes -r requirements.lock \
 && pip uninstall -y pip

# python-base is the named build context (docker/python-base, pinned there), not a registry image
# hadolint ignore=DL3006
FROM python-base AS runtime
WORKDIR /app
COPY --from=build /opt/venv /opt/venv

COPY alembic.ini \
     01_schema.sql 02_triggers.sql 03_reference_data.sql \
     04_roles_privileges.sql 05_password_policy.sql 06_reporting_views.sql \
     07_lifecycle_rules.sql 07_lifecycle_rules_down.sql \
     08_recommendation_rules.sql 08_recommendation_rules_down.sql \
     09_alternating_sides.sql 09_alternating_sides_down.sql \
     10_static_share.sql 10_static_share_down.sql \
     11_target_order.sql 11_target_order_down.sql \
     12_recommendation_sets.sql 12_recommendation_sets_down.sql ./
COPY migrations ./migrations
# library import script; the workbook itself is mounted at run time (/data)
COPY library/import_library.py ./library/
# data quality checks, run by the import inside its transaction
COPY checks ./checks

USER app
CMD ["alembic", "upgrade", "head"]

# labels last: a new version changes only this metadata, no cached layer above
ARG APP_VERSION=0.1.0
LABEL org.opencontainers.image.title="kinetune-db-tools" \
      org.opencontainers.image.description="Kinetune database migrations and library import" \
      org.opencontainers.image.version="${APP_VERSION}" \
      kinetune.project="kinetune"
