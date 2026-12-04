#!/usr/bin/env bash
# Runs every automated test suite in containers (docker-compose.test.yml):
# database (SQL), backend (pytest, with the database) and frontend (Vitest).
#
# Usage: scripts/test-in-docker.sh [--env-file FILE]
#
# Own Compose project "kinetune_test" with a throw-away database (tmpfs) and
# no host ports, so it can run next to the main stack. The project is
# removed at the end, also after a failure. Exit code 0 = all suites passed.
set -euo pipefail

ENV_FILE=".env"
if [ "${1:-}" = "--env-file" ]; then ENV_FILE="${2:?--env-file needs a file}"; fi

cd "$(git rev-parse --show-toplevel 2>/dev/null || dirname "$0"/..)"
[ -f "$ENV_FILE" ] || { echo "env file not found: $ENV_FILE" >&2; exit 2; }

compose() {
    docker compose --env-file "$ENV_FILE" -p kinetune_test \
        -f docker-compose.yml -f docker-compose.test.yml --profile test "$@"
}
cleanup() { compose down -v --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT

cleanup
compose build
rc=0
compose run --rm tests || rc=$?

# the reports of the suites (also when one of them failed)
for suite in db-tests backend-tests frontend-tests; do
    printf '\n==================== %s ====================\n' "$suite"
    compose logs --no-log-prefix --no-color "$suite" || true
done

printf '\n'
if [ "$rc" -eq 0 ]; then echo "RESULT: all test suites passed"; else echo "RESULT: a test suite failed (exit $rc)" >&2; fi
exit "$rc"
