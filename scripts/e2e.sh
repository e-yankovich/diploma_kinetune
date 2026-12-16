#!/usr/bin/env bash
# Runs the end-to-end tests (Playwright, e2e/) against the whole stack:
# database with the imported library and the test data (db/seed), migrations,
# backend and frontend.
#
# Usage: scripts/e2e.sh [--env-file FILE]
#
# Own Compose project "kinetune_e2e": an empty database in tmpfs, no host
# ports (docker-compose.test.yml), so it runs next to the main stack.
# Playwright runs in its official container on the stack's "web" network and
# opens http://frontend:8080, like a browser in front of nginx. Reports go to
# e2e/reports/ (JUnit, HTML, traces of failed tests). The project is removed
# at the end, also after a failure. Exit code 0 = all tests passed.
set -euo pipefail

PLAYWRIGHT_IMAGE="mcr.microsoft.com/playwright:v1.65.1-noble"   # = @playwright/test in e2e/package.json
PROJECT="kinetune_e2e"
ENV_FILE=".env"
if [ "${1:-}" = "--env-file" ]; then ENV_FILE="${2:?--env-file needs a file}"; fi

cd "$(git rev-parse --show-toplevel 2>/dev/null || dirname "$0"/..)"
[ -f "$ENV_FILE" ] || { echo "env file not found: $ENV_FILE" >&2; exit 2; }

compose() {
    docker compose --env-file "$ENV_FILE" -p "$PROJECT" \
        -f docker-compose.yml -f docker-compose.test.yml "$@"
}
cleanup() { compose --profile import down -v --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT

cleanup
echo "== start the stack (database, migrations, backend, frontend)"
compose up -d --build --wait db backend frontend
echo "== import the exercise library"
compose --profile import run --rm import-library >/dev/null
echo "== load the test data (coach accounts, plans in every status, sessions)"
# the tests log in as the demo coach (laura@kinetune.test) and need a locked plan
compose --profile test run --rm --no-deps seed-test >/dev/null

echo "== Playwright $PLAYWRIGHT_IMAGE"
rm -rf e2e/reports
# node_modules in an anonymous volume: the host folder stays clean
docker run --rm \
    --network "${PROJECT}_web" \
    -e CI="${CI:-}" \
    -e BASE_URL="http://frontend:8080" \
    -v "$PWD/e2e:/e2e" \
    -v /e2e/node_modules \
    -w /e2e \
    "$PLAYWRIGHT_IMAGE" \
    sh -c "npm ci --no-audit --no-fund --loglevel=error && npx playwright test"
