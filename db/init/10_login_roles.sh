#!/usr/bin/env bash
# Runs once, when the PostgreSQL container initialises an empty data volume
# (/docker-entrypoint-initdb.d). Creates the non-superuser login roles with
# passwords from .env (NAME) or from Docker secrets (NAME_FILE, production).
# The superuser (POSTGRES_USER) is used only here and for maintenance —
# never by the application or by migrations.
set -euo pipefail

# secret NAME: prints the value of NAME, or the content of the file named by
# NAME_FILE (without the trailing newline); fails if both are empty
secret() {
    local file_var="${1}_FILE"
    if [ -n "${!file_var:-}" ]; then
        tr -d '\r\n' < "${!file_var}"
    else
        printf '%s' "${!1:?$1 or ${1}_FILE is not set}"
    fi
}

# separate assignments, so "set -e" stops the script if a secret is missing
migrator_pw="$(secret MIGRATOR_PASSWORD)"
api_pw="$(secret API_PASSWORD)"
reader_pw="$(secret READER_PASSWORD)"
admin_pw="$(secret ADMIN_PASSWORD)"

psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v db="$POSTGRES_DB" \
     -v migrator_pw="$migrator_pw" \
     -v api_pw="$api_pw" \
     -v reader_pw="$reader_pw" \
     -v admin_pw="$admin_pw" \
     -f /docker-entrypoint-initdb.d/login_roles.psql
