#!/usr/bin/env bash
# Writes .env for a throw-away test stack in CI: the template .env.example
# with a new random password for every database role. The test databases
# live in tmpfs and are removed after the run, so no repository secret is
# needed. Refuses to overwrite an existing .env.
# Usage: scripts/ci/make-test-env.sh [target file, default .env]
set -euo pipefail

target="${1:-.env}"
cd "$(git rev-parse --show-toplevel 2>/dev/null || dirname "$0"/../..)"
[[ ! -e "$target" ]] || { echo "$target exists; not overwritten" >&2; exit 1; }

cp .env.example "$target"
for name in POSTGRES_PASSWORD MIGRATOR_PASSWORD API_PASSWORD READER_PASSWORD ADMIN_PASSWORD; do
    # portable in-place edit (GNU and BSD sed differ): write a new file
    sed "s/^${name}=.*/${name}=$(openssl rand -hex 16)/" "$target" > "$target.tmp"
    mv "$target.tmp" "$target"
done
echo "written $target with random passwords"
