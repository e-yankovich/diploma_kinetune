# syntax=docker/dockerfile:1
# Kinetune Python base image: shared by the backend and the db-tools image
# (both their build and runtime stages). It pins the Python version and the
# OS, and holds the settings both images need, so they are defined once:
#   - Python 3.12 on Alpine (small, musl; all dependencies have musllinux wheels)
#   - Python and pip settings (no .pyc files, unbuffered output, wheels only)
#   - the virtual-environment path on PATH
#   - one non-root user "app" (uid/gid 10001) for the runtime stages
# Compose builds it first (service "python-base") and passes it to the other
# Dockerfiles as the build context "python-base".
FROM python:3.12.16-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore \
    # binary wheels only: no compiler is ever needed or installed
    PIP_ONLY_BINARY=:all: \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# apk upgrade: security fixes of the Alpine packages published after the
# Python image was built (found by the image scan); --no-cache keeps no
# package index in the layer.
# The system pip is not needed: "python -m venv" bootstraps pip from the
# standard library (ensurepip) in the build stages, and runtime stages never
# install packages. Removing it also removes its files from every image.
RUN apk upgrade --no-cache \
 && python -m pip uninstall -y pip \
 && addgroup -S -g 10001 app \
 && adduser -S -D -H -u 10001 -G app app

WORKDIR /app

ARG APP_VERSION=0.1.0
LABEL org.opencontainers.image.title="kinetune-python-base" \
      org.opencontainers.image.description="Python 3.12 Alpine base of the Kinetune backend and db-tools images" \
      org.opencontainers.image.version="${APP_VERSION}" \
      kinetune.project="kinetune"
