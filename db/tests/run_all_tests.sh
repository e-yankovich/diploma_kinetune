#!/usr/bin/env bash
# Runs the database tests in the test environment (docker-compose.test.yml,
# service "db-tests"), after migrations, library import and test data.
# Connection: PG* variables (superuser, as the README commands);
# READER_PASSWORD for the data-quality checks as kinetune_reader.
# Exit code 0 only if every test passed and no data-quality error is found.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== DDL smoke test (constraints and triggers, scratch database)"
out="$(tests/run_ddl_test.sh 2>&1)" || { echo "$out"; echo "FAILED: DDL smoke test" >&2; exit 1; }
echo "PASS: $(grep -c 'PASS  ' <<<"$out")"

echo "== Roles and privileges"
out="$(psql -q -v ON_ERROR_STOP=1 -f tests/privileges_test.sql 2>&1)" \
    || { echo "$out"; echo "FAILED: privileges test" >&2; exit 1; }
echo "PASS: $(grep -c 'PASS  ' <<<"$out")"

echo "== Data-quality checks (library + test data)"
out="$(PGUSER=kinetune_reader PGPASSWORD="$READER_PASSWORD" \
       psql -q -tA -F '|' -v ON_ERROR_STOP=1 -f checks/data_quality_checks.sql)"
errors="$(grep -c '|error|' <<<"$out" || true)"
warnings="$(grep -c '|warning|' <<<"$out" || true)"
echo "errors: $errors, warnings: $warnings"
if [ "$errors" -ne 0 ]; then
    grep '|error|' <<<"$out"
    echo "FAILED: data-quality errors" >&2
    exit 1
fi
echo "database tests passed"
