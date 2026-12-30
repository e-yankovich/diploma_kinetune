#!/usr/bin/env bash
# Recreates a scratch database, applies the DDL and runs the smoke test.
# 03 (reference data) and 05 (password policy) are left out: the test
# inserts its own reference rows and short placeholder hashes. 08 to 11
# update rule rows only when they exist, so they run on the empty rule table too.
# Usage: PGHOST=... PGPORT=... PGUSER=... tests/run_ddl_test.sh
set -euo pipefail
cd "$(dirname "$0")/.."
DB=kinetune_ddl_test
psql -q -d postgres -c "DROP DATABASE IF EXISTS $DB" -c "CREATE DATABASE $DB"
psql -q -d $DB -v ON_ERROR_STOP=1 --single-transaction -f 01_schema.sql
psql -q -d $DB -v ON_ERROR_STOP=1 --single-transaction -f 02_triggers.sql
PGOPTIONS="-c client_min_messages=warning" psql -q -d $DB -v ON_ERROR_STOP=1 --single-transaction -f 04_roles_privileges.sql
psql -q -d $DB -v ON_ERROR_STOP=1 --single-transaction -f 06_reporting_views.sql
psql -q -d $DB -v ON_ERROR_STOP=1 --single-transaction -f 07_lifecycle_rules.sql
psql -q -d $DB -v ON_ERROR_STOP=1 --single-transaction -f 08_recommendation_rules.sql
psql -q -d $DB -v ON_ERROR_STOP=1 --single-transaction -f 09_alternating_sides.sql
psql -q -d $DB -v ON_ERROR_STOP=1 --single-transaction -f 10_static_share.sql
psql -q -d $DB -v ON_ERROR_STOP=1 --single-transaction -f 11_target_order.sql
psql -q -d $DB -v ON_ERROR_STOP=1 --single-transaction -f 12_recommendation_sets.sql
psql -q -d $DB -v ON_ERROR_STOP=1 -o /dev/null -f tests/ddl_smoke_test.sql 2>&1 | sed 's/^psql:[^ ]* //'
psql -q -d postgres -c "DROP DATABASE $DB"
