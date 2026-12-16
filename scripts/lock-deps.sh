#!/usr/bin/env bash
# Lock files of the Python dependencies: every package, also the transitive
# ones, with its exact version and the hashes of its files (pip-compile).
# The Dockerfiles and CI install only from the lock files (--require-hashes),
# so every build gets exactly the versions the tests ran with.
#
# Usage: scripts/lock-deps.sh [--upgrade | --check]
#   (none)      update the lock files after a change of requirements*.txt;
#               the locked versions of all other packages are kept
#   --upgrade   move every package to the newest version allowed by
#               requirements*.txt (then run the tests before committing)
#   --check     fail if a lock file does not match its requirements file (CI)
#
# Inputs (edited by hand)            -> lock files (generated, committed)
#   backend/requirements.txt         -> backend/requirements.lock
#   backend/requirements-dev.txt     -> backend/requirements-dev.lock (runtime versions taken from requirements.lock)
#   db/requirements.txt              -> db/requirements.lock
# pip-compile runs in the same Python image as the application, so the
# result does not depend on the machine that runs this script.
set -euo pipefail

# the official Docker image through the AWS ECR Public mirror (same digest as
# Docker Hub): anonymous Docker Hub pulls from CI runners hit rate limits
IMAGE="public.ecr.aws/docker/library/python:3.12.16-slim"
PIP_TOOLS="pip-tools==7.7.0"
MODE="${1:-}"
case "$MODE" in ""|--upgrade|--check) ;; *) echo "usage: $0 [--upgrade | --check]" >&2; exit 2 ;; esac

cd "$(git rev-parse --show-toplevel 2>/dev/null || dirname "$0"/..)"

# --check compiles into a copy and compares; the other modes write in place
docker run --rm -v "$PWD:/repo:ro" -v "$PWD:/out" -e MODE="$MODE" -e PIP_TOOLS="$PIP_TOOLS" "$IMAGE" sh -euc '
    pip install --quiet --root-user-action=ignore --disable-pip-version-check "$PIP_TOOLS"
    # the command named in the header of every lock file
    export CUSTOM_COMPILE_COMMAND="scripts/lock-deps.sh"
    work=/tmp/work && mkdir -p "$work/backend" "$work/db"
    cp /repo/backend/requirements*.txt /repo/backend/requirements*.lock "$work/backend/" 2>/dev/null || true
    cp /repo/db/requirements.txt /repo/db/requirements.lock "$work/db/" 2>/dev/null || true
    upgrade=""; [ "$MODE" = "--upgrade" ] && upgrade="--upgrade"
    compile() {  # $1 = directory, $2 = input, $3 = output, more args passed on
        dir="$1"; in="$2"; out="$3"; shift 3
        (cd "$work/$dir" && pip-compile --quiet --generate-hashes --strip-extras --no-emit-index-url \
            --allow-unsafe $upgrade "$@" \
            --output-file "$out" "$in")
    }
    compile backend requirements.txt requirements.lock
    compile backend requirements-dev.txt requirements-dev.lock --constraint requirements.lock
    compile db requirements.txt requirements.lock
    if [ "$MODE" = "--check" ]; then
        status=0
        for f in backend/requirements.lock backend/requirements-dev.lock db/requirements.lock; do
            if ! diff -q "/repo/$f" "$work/$f" >/dev/null 2>&1; then
                echo "out of date: $f (run scripts/lock-deps.sh and commit the result)"; status=1
            fi
        done
        [ "$status" -eq 0 ] && echo "lock files are up to date"
        exit "$status"
    fi
    cp "$work/backend/requirements.lock" "$work/backend/requirements-dev.lock" /out/backend/
    cp "$work/db/requirements.lock" /out/db/
    echo "written backend/requirements.lock, backend/requirements-dev.lock, db/requirements.lock"
'
