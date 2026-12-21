#!/usr/bin/env bash
# Deploys a published version of Kinetune (images from GHCR) as the
# production stack and checks it; rolls back to the last good version when
# the check fails. Used by .github/workflows/deploy.yml on the self-hosted
# runner; can also be run by hand on the deployment machine.
#
# Usage: scripts/deploy.sh --version sha-1234abc [options]
#
# Options:
#   --version V          image tag to deploy (sha-<commit> or a release, never latest)
#   --deploy-dir DIR     deployment directory (default: $HOME/kinetune-prod); it must
#                        contain .env (settings) and secrets/*.txt (Docker secrets)
#   --project NAME       Compose project name (default: kinetune_prod)
#   --simulate-failure   make the check of the NEW version fail on purpose, to
#                        demonstrate the rollback (the previous version is restored)
#   -h, --help           show this help
#
# Steps: copy the Compose files and the mounted files of this commit into the
# deployment directory -> pull the images (nothing is changed if a pull
# fails) -> start the stack; the "migrate" service applies new migrations
# before the backend starts -> import the exercise library if it is empty ->
# check: every service healthy or completed, the running images have the new
# version, the frontend and the API answer (and the public HTTPS address, when
# .env sets SITE_ADDRESS) -> remember the version as good -> remove older
# images (the new and the previous good version stay, for a rollback).
# On a failed check: start the last good version again, check it, exit 1.
#
# Cloud deployment (docs/cloud/README.md): when .env sets SITE_ADDRESS, the
# stack also uses docker-compose.cloud.yml (Caddy with HTTPS on ports 80/443).
# Exit code 0 = the new version runs and passed the check.
set -euo pipefail

VERSION="" DEPLOY_DIR="${HOME}/kinetune-prod" PROJECT="kinetune_prod" SIMULATE_FAILURE=0
while [ $# -gt 0 ]; do
    case "$1" in
        --version)          shift; VERSION="${1:?--version needs a value}" ;;
        --deploy-dir)       shift; DEPLOY_DIR="${1:?--deploy-dir needs a value}" ;;
        --project)          shift; PROJECT="${1:?--project needs a value}" ;;
        --simulate-failure) SIMULATE_FAILURE=1 ;;
        -h|--help) awk 'NR > 1 && !/^#/ { exit } NR > 1 { sub(/^# ?/, ""); print }' "$0"; exit 0 ;;
        *) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
    esac
    shift
done
[ -n "$VERSION" ] || { echo "--version is required" >&2; exit 2; }
[ "$VERSION" != "latest" ] || { echo "refusing to deploy 'latest'" >&2; exit 2; }

REPO="$(cd "$(dirname "$0")/.." && pwd)"
[ -f "$DEPLOY_DIR/.env" ] || { echo "missing $DEPLOY_DIR/.env" >&2; exit 2; }
[ -d "$DEPLOY_DIR/secrets" ] || { echo "missing $DEPLOY_DIR/secrets/" >&2; exit 2; }
GOOD_FILE="$DEPLOY_DIR/last-good-version"
WEB_PORT="$(sed -n 's/^WEB_PORT=//p' "$DEPLOY_DIR/.env" | tail -1)"
WEB_PORT="${WEB_PORT:-8080}"
SITE_ADDRESS="$(sed -n 's/^SITE_ADDRESS=//p' "$DEPLOY_DIR/.env" | tail -1)"
COMPOSE_FILES=(-f docker-compose.yml -f docker-compose.prod.yml)
[ -z "$SITE_ADDRESS" ] || COMPOSE_FILES+=(-f docker-compose.cloud.yml)

log() { printf '\n== %s\n' "$*"; }

# Compose with the version to run; the files are the copies in DEPLOY_DIR
compose() {
    local version="$1"; shift
    (cd "$DEPLOY_DIR" && APP_VERSION="$version" docker compose -p "$PROJECT" --env-file .env \
        "${COMPOSE_FILES[@]}" "$@")
}

check() {
    # $1 = version that must be running; returns non-zero on the first failed check
    local version="$1" service image
    for service in backend frontend; do
        image="$(compose "$version" ps --format '{{.Image}}' "$service")"
        case "$image" in
            *":$version") echo "ok   $service runs $image" ;;
            *) echo "FAIL $service runs '$image', expected tag $version"; return 1 ;;
        esac
    done
    if ! curl -fsS -o /dev/null "http://127.0.0.1:$WEB_PORT/"; then
        echo "FAIL frontend does not answer on port $WEB_PORT"; return 1
    fi
    echo "ok   frontend answers on port $WEB_PORT"
    # every coach endpoint needs a login: without a session the API must answer
    # 401 (the backend healthcheck has already checked the database)
    local code
    code="$(curl -sS -o /dev/null -w '%{http_code}' "http://127.0.0.1:$WEB_PORT/api/v1/auth/me" || true)"
    if [ "$code" != "401" ]; then
        echo "FAIL API through the frontend: GET /api/v1/auth/me answered '$code', expected 401"; return 1
    fi
    echo "ok   API answers through the frontend (401 without a session)"
    [ -n "$SITE_ADDRESS" ] || return 0
    # the public address from this server: DNS, firewall, certificate, Caddy.
    # The first certificate can take a minute, so the check waits for it.
    local attempt
    for attempt in $(seq 1 18); do
        code="$(curl -sS -o /dev/null -w '%{http_code}' "https://$SITE_ADDRESS/api/v1/auth/me" || true)"
        if [ "$code" = "401" ]; then
            echo "ok   https://$SITE_ADDRESS answers with a valid certificate"; return 0
        fi
        [ "$attempt" -lt 18 ] && sleep 5
    done
    echo "FAIL https://$SITE_ADDRESS answered '$code', expected 401 (DNS, port 443 or certificate?)"
    return 1
}

prune_images() {
    # keeps the running version and the previous good one (rollback); removes
    # only this project's images pulled from the registry (never local builds
    # on a developer machine), so the disk does not fill up
    local keep_a="$1" keep_b="$2" registry image
    registry="$(sed -n 's/^IMAGE_REGISTRY=//p' "$DEPLOY_DIR/.env" | tail -1)"
    [ -n "$registry" ] || return 0
    docker image ls --format '{{.Repository}}:{{.Tag}}' | { grep -F "${registry}kinetune-" || true; } |
    while read -r image; do
        case "$image" in
            *":$keep_a"|*":$keep_b") ;;
            *) if docker image rm "$image" >/dev/null 2>&1; then echo "removed old image $image"; fi ;;
        esac
    done
}

start() {
    # $1 = version; starts it and waits until every service is healthy or completed
    compose "$1" up -d --wait --wait-timeout 180 --remove-orphans
}

log "Prepare $DEPLOY_DIR for version $VERSION"
mkdir -p "$DEPLOY_DIR/db" "$DEPLOY_DIR/monitoring" "$DEPLOY_DIR/db/library"
cp "$REPO"/docker-compose.yml "$REPO"/docker-compose.prod.yml "$REPO"/docker-compose.monitoring.yml \
    "$REPO"/docker-compose.cloud.yml "$DEPLOY_DIR/"
mkdir -p "$DEPLOY_DIR/deploy"
rsync -a --delete "$REPO/deploy/caddy/" "$DEPLOY_DIR/deploy/caddy/"
cp "$REPO/scripts/backup-db.sh" "$DEPLOY_DIR/"
cp "$REPO/scripts/prod-compose.sh" "$DEPLOY_DIR/compose.sh"
rsync -a --delete "$REPO/db/init/" "$DEPLOY_DIR/db/init/"
rsync -a --delete "$REPO/db/guard/" "$DEPLOY_DIR/db/guard/"
rsync -a --delete "$REPO/monitoring/" "$DEPLOY_DIR/monitoring/"
cp "$REPO/db/library/kinetune_library.xlsx" "$DEPLOY_DIR/db/library/"
PREVIOUS="$(cat "$GOOD_FILE" 2>/dev/null || true)"
echo "last good version: ${PREVIOUS:-none}"

log "Pull the images of $VERSION"
compose "$VERSION" pull --quiet db migrate backend frontend
[ -z "$SITE_ADDRESS" ] || compose "$VERSION" pull --quiet caddy
compose "$VERSION" --profile import pull --quiet import-library

log "Start $VERSION (migrations run before the backend)"
deployed=1
start "$VERSION" || deployed=0

if [ "$deployed" -eq 1 ]; then
    # the variables are expanded inside the db container (single quotes on purpose)
    # shellcheck disable=SC2016
    count="$(compose "$VERSION" exec -T db sh -c \
        'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "SELECT count(*) FROM kinetune.exercise"')"
    if [ "$count" = "0" ]; then
        log "Import the exercise library (the library is empty)"
        compose "$VERSION" --profile import run --rm import-library >/dev/null || deployed=0
    fi
fi

log "Check $VERSION"
if [ "$deployed" -eq 1 ] && [ "$SIMULATE_FAILURE" -eq 1 ]; then
    echo "FAIL simulated failure (--simulate-failure)"
    deployed=0
fi
if [ "$deployed" -eq 1 ] && check "$VERSION"; then
    echo "$VERSION" > "$GOOD_FILE"
    log "Remove older images"
    prune_images "$VERSION" "${PREVIOUS:-$VERSION}"
    log "Deployed $VERSION: ${SITE_ADDRESS:+https://$SITE_ADDRESS }(http://127.0.0.1:$WEB_PORT on the server)"
    exit 0
fi

log "Deployment of $VERSION failed"
compose "$VERSION" ps -a || true
if [ -z "$PREVIOUS" ] || [ "$PREVIOUS" = "$VERSION" ]; then
    echo "no earlier good version to roll back to" >&2
    exit 1
fi
log "Roll back to $PREVIOUS"
if start "$PREVIOUS" && check "$PREVIOUS"; then
    log "Rolled back: $PREVIOUS runs again; $VERSION was not kept"
else
    log "ROLLBACK FAILED: check the stack by hand (docker compose -p $PROJECT ps)"
fi
exit 1
