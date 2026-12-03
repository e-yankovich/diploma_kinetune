#!/usr/bin/env bash
# Entrypoint wrapper of the "db" service. Runs BEFORE the official PostgreSQL
# entrypoint and refuses to start while any password still has the sample
# value from .env.example ("change_me..."): no default passwords in a real
# database. The check runs on every start, so a cluster is never even
# initialised with a sample password (an init script would be too late:
# after a failed init the next start skips initialisation).
set -euo pipefail

for name in POSTGRES_PASSWORD MIGRATOR_PASSWORD API_PASSWORD READER_PASSWORD ADMIN_PASSWORD; do
    case "${!name:-}" in
        change_me*)
            echo "ERROR: $name still has the sample value from .env.example; set a real password in .env" >&2
            exit 1
            ;;
    esac
done

# hand over to the official entrypoint (exec keeps PostgreSQL as PID 1,
# so it receives the stop signal directly)
exec docker-entrypoint.sh "$@"
