#!/usr/bin/env bash
# Entrypoint wrapper of the "db" service. Runs BEFORE the official PostgreSQL
# entrypoint and refuses to start while any password is empty or still has
# the sample value from .env.example ("change_me..."): no default passwords
# in a real database. The check runs on every start, so a cluster is never
# even initialised with a sample password (an init script would be too late:
# after a failed init the next start skips initialisation).
#
# Each password comes from NAME (local/dev: .env) or from the file named by
# NAME_FILE (prod: a Docker secret in /run/secrets), as in the official image.
set -euo pipefail

for name in POSTGRES_PASSWORD MIGRATOR_PASSWORD API_PASSWORD READER_PASSWORD ADMIN_PASSWORD; do
    file_var="${name}_FILE"
    if [ -n "${!file_var:-}" ]; then
        [ -r "${!file_var}" ] || { echo "ERROR: $file_var: cannot read ${!file_var}" >&2; exit 1; }
        value="$(cat "${!file_var}")"
        source="$file_var"
    else
        value="${!name:-}"
        source="$name"
    fi
    case "$value" in
        "")
            echo "ERROR: $source is empty; set $name in .env or ${name}_FILE (Docker secret)" >&2
            exit 1
            ;;
        change_me*)
            echo "ERROR: $source still has the sample value from .env.example; set a real password" >&2
            exit 1
            ;;
    esac
done

# hand over to the official entrypoint (exec keeps PostgreSQL as PID 1,
# so it receives the stop signal directly)
exec docker-entrypoint.sh "$@"
