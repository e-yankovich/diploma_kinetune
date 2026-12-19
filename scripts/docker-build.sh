#!/usr/bin/env bash
# Kinetune image build pipeline: build -> sizes -> (scan) -> (cold start) -> (prune).
#
# Usage (from anywhere in the repository):
#   scripts/docker-build.sh [options]
#
# Options:
#   --no-cache          build without the layer cache (measures a cold build)
#   --no-build          use the images that already exist with tag APP_VERSION
#                       (CI builds them with buildx bake and its layer cache)
#   --scan              scan the images for known vulnerabilities (Trivy);
#                       fails on HIGH/CRITICAL issues that have a fix, except
#                       the accepted ones in docker/trivyignore.yaml
#   --cold-start        start the stack in a separate Compose project on an
#                       empty volume, measure the time until every service is
#                       healthy, the warm restart and the resource usage, then
#                       remove that project again
#   --prune             remove old Kinetune images (tag other than APP_VERSION)
#                       and dangling Kinetune layers; asks first
#   --prune-cache       also remove build cache older than 7 days
#   --yes               do not ask before removing images
#   --env-file FILE     Compose env file (default: .env); APP_VERSION is read
#                       from the environment or from this file
#   -h, --help          show this help
#
# Exit code: 0 = all steps passed; 1 = a build, scan or start-up step failed.
# Nothing here touches the main Compose project's containers or volumes.
set -euo pipefail

# ---------------------------------------------------------------- settings
TRIVY_IMAGE="aquasec/trivy:0.76.2@sha256:8f6bb947dbc528902e11f2f5be52f7b519f6a39d5d148f41166f2040499768fb"
TRIVY_CACHE_VOLUME="kinetune-trivy-cache"
# official third-party images: scanned and reported (warning only), see --scan
THIRD_PARTY_IMAGES="postgres:18.7 prom/prometheus:v3.16.0-distroless ghcr.io/google/cadvisor:v0.57.0 fluent/fluent-bit:5.1.5"
COLD_PROJECT="kinetune_coldstart"
COLD_DB_PORT="${COLD_DB_PORT:-55432}"
COLD_API_PORT="${COLD_API_PORT:-58000}"
COLD_WEB_PORT="${COLD_WEB_PORT:-58080}"
LOAD_REQUESTS="${LOAD_REQUESTS:-1000}"       # requests of the load sample
LOAD_PARALLEL="${LOAD_PARALLEL:-10}"

NO_CACHE="" NO_BUILD=0 SCAN=0 COLD=0 PRUNE=0 PRUNE_CACHE=0 YES=0 ENV_FILE=".env"

# prints the comment block at the top of this file
usage() { awk 'NR > 1 && !/^#/ { exit } NR > 1 { sub(/^# ?/, ""); print }' "$0"; }

while [ $# -gt 0 ]; do
    case "$1" in
        --no-cache)    NO_CACHE="--no-cache" ;;
        --no-build)    NO_BUILD=1 ;;
        --scan)        SCAN=1 ;;
        --cold-start)  COLD=1 ;;
        --prune)       PRUNE=1 ;;
        --prune-cache) PRUNE_CACHE=1 ;;
        --yes)         YES=1 ;;
        --env-file)    shift; ENV_FILE="${1:?--env-file needs a file}" ;;
        -h|--help)     usage; exit 0 ;;
        *) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
    esac
    shift
done

cd "$(git rev-parse --show-toplevel 2>/dev/null || dirname "$0"/..)"
[ -f "$ENV_FILE" ] || { echo "env file not found: $ENV_FILE (cp .env.example .env)" >&2; exit 2; }

if [ -z "${APP_VERSION:-}" ]; then
    APP_VERSION="$(sed -n 's/^APP_VERSION=//p' "$ENV_FILE" | tail -1)"
    APP_VERSION="${APP_VERSION:-0.1.0}"
fi
export APP_VERSION
[ "$APP_VERSION" != "latest" ] || { echo "APP_VERSION must not be 'latest'" >&2; exit 2; }

compose() { docker compose --env-file "$ENV_FILE" "$@"; }

# milliseconds since the epoch (portable: macOS date has no %N)
now_ms() { perl -MTime::HiRes=time -e 'printf "%.0f\n", time*1000'; }
secs() { awk -v ms="$1" 'BEGIN { printf "%.1f", ms/1000 }'; }

section() { printf '\n== %s\n' "$1"; }

project_images() {
    docker image ls --filter label=kinetune.project=kinetune \
        --format '{{.Repository}}:{{.Tag}}' | grep -E ":${APP_VERSION}\$" | sort
}

confirm() {
    [ "$YES" -eq 1 ] && return 0
    printf '%s [y/N] ' "$1"
    read -r answer
    [ "$answer" = "y" ] || [ "$answer" = "Y" ]
}

TMP_DIR=""
cleanup() {
    [ -n "$TMP_DIR" ] && rm -rf "$TMP_DIR"
    if [ "$COLD" -eq 1 ]; then
        docker compose --env-file "$ENV_FILE" -p "$COLD_PROJECT" --profile import \
            down -v --remove-orphans >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT

# ---------------------------------------------------------------- 1. build
if [ "$NO_BUILD" -eq 1 ]; then
    section "Build skipped (--no-build): using the existing images with tag $APP_VERSION"
    [ -n "$(project_images)" ] || { echo "no Kinetune images with tag $APP_VERSION" >&2; exit 1; }
else
    section "Build (APP_VERSION=$APP_VERSION ${NO_CACHE:+, no cache})"
    start=$(now_ms)
    compose --profile import build $NO_CACHE
    build_ms=$(( $(now_ms) - start ))
    echo "build time: $(secs "$build_ms") s"
fi

# ---------------------------------------------------------------- 2. sizes
section "Images"
printf '| Image | Size |\n|---|---|\n'
for image in $(project_images); do
    printf '| %s | %s |\n' "$image" "$(docker image ls --format '{{.Size}}' "$image")"
done

# ---------------------------------------------------------------- 3. scan
if [ "$SCAN" -eq 1 ]; then
    section "Vulnerability scan (Trivy, HIGH/CRITICAL with a fix)"
    TMP_DIR="$(mktemp -d)"
    scan() {
        # the image goes to Trivy as a tar file: no Docker socket in the scanner
        docker image inspect "$1" >/dev/null 2>&1 || docker pull -q "$1" >/dev/null
        docker save "$1" -o "$TMP_DIR/image.tar"
        local rc=0
        docker run --rm \
            -v "$TMP_DIR:/scan:ro" \
            -v "$PWD/docker/trivyignore.yaml:/config/trivyignore.yaml:ro" \
            -v "$TRIVY_CACHE_VOLUME:/root/.cache/trivy" \
            "$TRIVY_IMAGE" image --input /scan/image.tar --quiet \
            --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed \
            --ignorefile /config/trivyignore.yaml \
            --exit-code 1 --format table || rc=$?
        rm -f "$TMP_DIR/image.tar"
        return "$rc"
    }
    # project images: any fixable HIGH/CRITICAL issue fails the pipeline
    # (the base image is covered by the backend and db-tools scans)
    failed=""
    for image in $(project_images | grep -v python-base); do
        echo "-- $image"
        scan "$image" || failed="$failed $image"
    done
    # official third-party images: reported only; the fix is a newer tag
    # from upstream, the decision is documented in docs/containers/README.md
    warned=""
    for image in $THIRD_PARTY_IMAGES; do
        echo "-- $image (third-party, report only)"
        scan "$image" || warned="$warned $image"
    done
    [ -z "$warned" ] || echo "WARNING: third-party images with fixable issues:$warned"
    if [ -n "$failed" ]; then
        echo "project images with fixable HIGH/CRITICAL vulnerabilities:$failed" >&2
        exit 1
    fi
    echo "project images: no fixable HIGH/CRITICAL vulnerabilities"
fi

# ---------------------------------------------------------------- 4. cold start
wait_healthy() {
    # Waits until db, backend and frontend are healthy. Prints one line:
    # "<total ms> <db ms> <backend ms> <frontend ms>" (time since $1).
    local t0="$1" deadline
    deadline=$(( $(now_ms) + 180000 ))
    local db="" backend="" frontend="" states now
    while :; do
        states="$(docker compose --env-file "$ENV_FILE" -p "$COLD_PROJECT" ps \
                  --format '{{.Service}}={{.Health}}' 2>/dev/null | tr '\n' ' ')"
        now=$(( $(now_ms) - t0 ))
        case "$states" in *db=healthy*)       [ -n "$db" ]       || db=$now ;; esac
        case "$states" in *backend=healthy*)  [ -n "$backend" ]  || backend=$now ;; esac
        case "$states" in *frontend=healthy*) [ -n "$frontend" ] || frontend=$now ;; esac
        if [ -n "$db" ] && [ -n "$backend" ] && [ -n "$frontend" ]; then
            echo "$now $db $backend $frontend"
            return 0
        fi
        [ "$(now_ms)" -lt "$deadline" ] || { echo "timeout: $states" >&2; return 1; }
        sleep 0.2
    done
}

report_start() {
    # $1 = label, $2 = output of wait_healthy (split into its numbers)
    # shellcheck disable=SC2086
    set -- "$1" $2
    echo "$1: $(secs "$2") s until all healthy (db $(secs "$3") s, backend $(secs "$4") s, frontend $(secs "$5") s)"
}

stats() {
    # one argument per container id: word splitting is intended here
    # shellcheck disable=SC2046
    docker stats --no-stream \
        --format '| {{.Name}} | {{.CPUPerc}} | {{.MemUsage}} |' \
        $(docker ps -q --filter "label=com.docker.compose.project=$COLD_PROJECT")
}

if [ "$COLD" -eq 1 ]; then
    section "Cold start (project $COLD_PROJECT, empty volume, images already built)"
    cold() {
        # the load sample is one coach: lift the per-coach limit of 120/min
        DB_PORT="$COLD_DB_PORT" API_PORT="$COLD_API_PORT" WEB_PORT="$COLD_WEB_PORT" \
            RATE_LIMIT_COACH_PER_MINUTE=1000000 docker compose --env-file "$ENV_FILE" -p "$COLD_PROJECT" "$@"
    }
    cold --profile import down -v --remove-orphans >/dev/null 2>&1 || true

    # "up -d" itself waits for the healthy dependencies, so it runs in the
    # background while wait_healthy watches every service
    t0=$(now_ms)
    cold up -d --no-build --quiet-pull >/dev/null 2>&1 &
    report_start "cold start (empty volume: database initialised, all migrations)" \
        "$(wait_healthy "$t0")"
    wait $! || { echo "docker compose up failed" >&2; exit 1; }

    cold --profile import run --rm import-library >/dev/null 2>&1 \
        || { echo "library import failed" >&2; exit 1; }
    echo "library imported"

    cold down >/dev/null 2>&1          # keeps the volume
    t0=$(now_ms)
    cold up -d --no-build >/dev/null 2>&1 &
    report_start "warm start (volume kept, no new migrations)" "$(wait_healthy "$t0")"
    wait $! || { echo "docker compose up failed" >&2; exit 1; }

    section "Resource usage at rest"
    printf '| Container | CPU | Memory / limit |\n|---|---|---|\n'
    stats

    section "Resource usage under load ($LOAD_REQUESTS requests, $LOAD_PARALLEL in parallel)"
    # the library needs a login: a throw-away coach of this project logs in once
    web="http://127.0.0.1:$COLD_WEB_PORT"
    jar="${TMPDIR:-/tmp}/kinetune_load_cookies.$$"
    password="$(head -c 24 /dev/urandom | base64 | tr -d '/+=\n')"
    printf '%s\n' "$password" | cold exec -T backend python -m app.cli.accounts create \
        --email load@kinetune.test --name "Load sample" --password-stdin >/dev/null \
        || { echo "load sample: coach account not created" >&2; exit 1; }
    curl -fsS -o /dev/null -c "$jar" -H "Origin: $web" -H 'Content-Type: application/json' \
        -d "{\"email\":\"load@kinetune.test\",\"password\":\"$password\"}" "$web/api/v1/auth/login" \
        || { echo "load sample: login failed" >&2; exit 1; }
    url="$web/api/v1/exercises?limit=100"
    t0=$(now_ms)
    seq "$LOAD_REQUESTS" | xargs -P "$LOAD_PARALLEL" -I{} \
        curl -s -o /dev/null -b "$jar" -w '%{http_code}\n' "$url" > "${TMPDIR:-/tmp}/kinetune_load.$$" &
    load_pid=$!
    sleep 1
    printf '| Container | CPU | Memory / limit |\n|---|---|---|\n'
    stats
    wait "$load_pid"
    load_ms=$(( $(now_ms) - t0 ))
    ok=$(grep -c '^200$' "${TMPDIR:-/tmp}/kinetune_load.$$" || true)
    rm -f "${TMPDIR:-/tmp}/kinetune_load.$$" "$jar"
    echo "load: $ok/$LOAD_REQUESTS answered 200 in $(secs "$load_ms") s"
fi

# ---------------------------------------------------------------- 5. prune
if [ "$PRUNE" -eq 1 ]; then
    section "Old Kinetune images"
    # labelled project images with another tag, and older unlabelled images
    # whose repository starts with "kinetune" (built before the labels existed)
    old="$(docker image ls --format '{{.Repository}}:{{.Tag}}' \
           | grep -E '^kinetune[-_]' | grep -vE ":${APP_VERSION}\$" | grep -v ':<none>$' || true)"
    if [ -z "$old" ]; then
        echo "none"
    else
        echo "$old"
        if confirm "remove these images?"; then
            for image in $old; do
                docker image rm "$image" >/dev/null 2>&1 \
                    && echo "removed $image" \
                    || echo "kept $image (used by a container)"
            done
        fi
    fi
    # untagged layers left by earlier builds of the project images
    docker image prune -f --filter label=kinetune.project=kinetune
fi

if [ "$PRUNE_CACHE" -eq 1 ]; then
    section "Build cache older than 7 days"
    docker builder prune -f --filter until=168h
fi

section "Done"
