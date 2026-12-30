#!/usr/bin/env bash
# Creates the Docker secrets of the prod environment (docker-compose.prod.yml):
# one file per password in ./secrets/ (git-ignored), and the key that signs
# the coach access tokens (jwt_secret.txt, 48 characters).
#
# Usage:
#   scripts/generate-secrets.sh              # new random passwords
#   scripts/generate-secrets.sh --from-env   # take the passwords from .env
#                                            # (for a database that was already
#                                            # initialised with them)
#   add --force to overwrite existing files
#
# The login-role passwords are set only when the database volume is first
# initialised. For an existing database, use --from-env (or change the
# passwords in PostgreSQL first); new random passwords would not match it.
#
# Permissions: the directory is 0700 (only the owner on the host); the files
# are 0644, because Compose mounts them unchanged and the services run as
# other users inside the containers (app 10001, postgres 999).
set -euo pipefail

FROM_ENV=0 FORCE=0
for arg in "$@"; do
    case "$arg" in
        --from-env) FROM_ENV=1 ;;
        --force)    FORCE=1 ;;
        -h|--help)  awk 'NR > 1 && !/^#/ { exit } NR > 1 { sub(/^# ?/, ""); print }' "$0"; exit 0 ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

cd "$(git rev-parse --show-toplevel 2>/dev/null || dirname "$0"/..)"
umask 077
mkdir -p secrets
chmod 700 secrets

# secret file name -> variable in .env
pairs="postgres_password:POSTGRES_PASSWORD migrator_password:MIGRATOR_PASSWORD
api_password:API_PASSWORD reader_password:READER_PASSWORD admin_password:ADMIN_PASSWORD
jwt_secret:JWT_SECRET"

for pair in $pairs; do
    name="${pair%%:*}" var="${pair##*:}" file="secrets/${pair%%:*}.txt"
    if [ -e "$file" ] && [ "$FORCE" -eq 0 ]; then
        echo "kept     $file (exists; --force to overwrite)"
        continue
    fi
    # the token key is not a database password: random unless .env sets it
    length=32; [ "$name" = "jwt_secret" ] && length=48
    value=""
    if [ "$FROM_ENV" -eq 1 ]; then
        [ -f .env ] || { echo ".env not found" >&2; exit 1; }
        value="$(sed -n "s/^${var}=//p" .env | tail -1)"
        if [ -z "$value" ] && [ "$name" != "jwt_secret" ]; then echo "$var is empty in .env" >&2; exit 1; fi
    fi
    if [ -z "$value" ]; then
        # characters from [A-Za-z0-9]: no quoting problems anywhere
        # (head reads a fixed amount, so no process is cut off by SIGPIPE)
        while [ "${#value}" -lt "$length" ]; do
            value="$value$(head -c 256 /dev/urandom | LC_ALL=C tr -dc 'A-Za-z0-9')"
        done
        value="${value:0:$length}"
    fi
    case "$value" in change_me*) echo "$var still has the sample value; set a real password" >&2; exit 1 ;; esac
    printf '%s' "$value" > "$file"
    chmod 644 "$file"
    echo "written  $file ($name)"
done

# the key of the language model comes from its provider and is optional: an
# empty file = no AI, only the recommendations of the rules
file="secrets/openai_api_key.txt"
if [ -e "$file" ] && [ "$FORCE" -eq 0 ]; then
    echo "kept     $file (exists; --force to overwrite)"
else
    value=""
    if [ "$FROM_ENV" -eq 1 ]; then value="$(sed -n "s/^OPENAI_API_KEY=//p" .env | tail -1)"; fi
    printf '%s' "$value" > "$file"
    chmod 644 "$file"
    if [ -n "$value" ]; then echo "written  $file"; else echo "written  $file (empty: no AI)"; fi
fi
