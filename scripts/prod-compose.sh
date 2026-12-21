#!/usr/bin/env bash
# Docker Compose for the running production stack, with the same files,
# settings and version as the last deployment. scripts/deploy.sh copies it to
# the deployment directory as compose.sh. Examples (on the server):
#
#   ~/kinetune-prod/compose.sh ps
#   ~/kinetune-prod/compose.sh logs --tail 100 backend
#   ~/kinetune-prod/compose.sh exec backend python -m app.cli.accounts list
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT="${PROJECT:-kinetune_prod}"
VERSION="$(cat "$DIR/last-good-version" 2>/dev/null || true)"
[ -n "$VERSION" ] || { echo "no deployed version in $DIR/last-good-version" >&2; exit 1; }
files=(-f docker-compose.yml -f docker-compose.prod.yml)
if grep -q '^SITE_ADDRESS=.' "$DIR/.env"; then files+=(-f docker-compose.cloud.yml); fi
cd "$DIR"
APP_VERSION="$VERSION" exec docker compose -p "$PROJECT" --env-file .env "${files[@]}" "$@"
