#!/usr/bin/env bash
# Daily backup of the production database to S3 (cloud deployment).
# Started by the systemd timer kinetune-backup.timer on the server
# (deploy/aws/kinetune.yaml); scripts/deploy.sh copies this file to the
# deployment directory. Can be run by hand: ~/kinetune-prod/backup-db.sh
#
# pg_dump in the custom format, inside the running db container (no password
# needed: local socket), streamed to a temporary file, then uploaded with the
# server's role (it may only write to db/ of the bucket). Old dumps expire by
# the bucket's lifecycle rule. Restore: docs/cloud/README.md.
set -euo pipefail

# shellcheck disable=SC1091
[ -f /etc/kinetune.env ] && . /etc/kinetune.env
: "${AWS_REGION:?AWS_REGION is not set}" "${BACKUP_BUCKET:?BACKUP_BUCKET is not set}"
export AWS_REGION
PROJECT="${PROJECT:-kinetune_prod}"

container="$(docker ps -q --filter "label=com.docker.compose.project=$PROJECT" \
    --filter "label=com.docker.compose.service=db" --filter status=running)"
[ -n "$container" ] || { echo "the db container of $PROJECT is not running" >&2; exit 1; }

tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
# the variables are expanded inside the db container (single quotes on purpose)
# shellcheck disable=SC2016
docker exec "$container" sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' > "$tmp"
[ -s "$tmp" ] || { echo "pg_dump wrote nothing" >&2; exit 1; }

key="db/kinetune-$(date -u +%Y-%m-%dT%H%M%SZ).dump"
aws s3 cp "$tmp" "s3://$BACKUP_BUCKET/$key" --only-show-errors
echo "backup written: s3://$BACKUP_BUCKET/$key ($(wc -c < "$tmp") bytes)"
