# Database

Report on the database criteria (`db-requirements.md`, transactional database, OLTP). PostgreSQL 18, one schema `kinetune`, structure created only by Alembic migrations 0001–0004. This page maps every requirement to the document or file that covers it; the details are in the documents of this folder.

How to start the database, import the library, load the test data and run the database tests: [README → Quick start](../../README.md#quick-start), [How a startup works](../../README.md#how-a-startup-works), [Running the tests](../../README.md#running-the-tests).

## Documents in this folder

| Document | Content |
|---|---|
| [`data_dictionary.md`](data_dictionary.md) | Layers and subject areas, expected volumes, enumerated types, every table and column (type, null, keys, defaults, meaning), relationships and delete behaviour, data quality expectations (DQ rules), views and functions, KPI notes |
| [`data_integrity_and_transactions.md`](data_integrity_and_transactions.md) | Integrity levels (constraints, triggers, application, check queries), the plan and session life cycle, transactions: isolation, key transactions step by step, concurrency, error handling, bulk operations |
| [`security_and_access.md`](security_and_access.md) | Login and group roles, privilege matrix for tables, views and functions, checklist for new objects, privilege tests |
| [`test_data.md`](test_data.md) | Reference data (migration 0002) and the test dataset: accounts, plans, sessions in every status, recommendations, edge cases, expected data-quality results |
| [`library_import.md`](library_import.md) | Import of the exercise library from the author's workbook: modes, sheet format, validation, graph derivation |
| [`kinetune_schema.dbml`](kinetune_schema.dbml) | Logical schema as code (render at dbdiagram.io) |
| [`kinetune-er-diagram.png`](kinetune-er-diagram.png) | ER diagram (image; **outdated**, to be redrawn from the DBML) |

## Schema in numbers

| Object | Count | Where |
|---|---|---|
| Tables | 24 in 6 subject areas (reference, exercise library, access control, planning, sessions and participant input, recommendations) | `db/01_schema.sql`, [data dictionary §2, §4](data_dictionary.md) |
| Enumerated types | 12 | [data dictionary §3](data_dictionary.md) |
| Foreign keys / CHECK / UNIQUE | 31 / 39 / 13 | `db/01_schema.sql` |
| Explicit indexes (besides PK and UNIQUE constraints) | 11 (1 of them unique: one progression per exercise pair) | `db/01_schema.sql`, per table in the [data dictionary](data_dictionary.md) |
| Triggers / functions | 18 / 20 | `db/02_triggers.sql`, [integrity §2.3](data_integrity_and_transactions.md) |
| Views | 3: `v_plan_item`, `v_session_plan`, `v_exercise_variation` | `db/02_triggers.sql`, [data dictionary §7](data_dictionary.md) |
| Group roles | `app_read`, `app_write`, `app_admin` (+ 4 login roles) | `db/04_roles_privileges.sql`, `db/init/` |
| Data-quality rules with a check query | 16 (rules guaranteed by constraints have no query) | `db/checks/data_quality_checks.sql` |
| Comments on objects | 43 `COMMENT ON` | `db/01_schema.sql` |

Relationship types: 1:N (e.g. `session` → `checkin`), M:N through junction tables (`exercise_muscle`, `exercise_joint`, `exercise_family_member`, `exercise_compensation`, `role_permission`, `user_role`), 1:1 (`recommendation` → `recommendation_decision`, PK = FK), and a self-referencing directed graph (`exercise_relation`: exercise → harder exercise).

## Minimum requirements

| Requirement | Status | Where |
|---|---|---|
| **Documentation** | | |
| Data dictionary: layers, tables, columns, types, keys, data quality | Done | [`data_dictionary.md`](data_dictionary.md) §2 (layers), §3–4 (types, tables, columns, keys), §6 (data quality) |
| How integrity is maintained and transactions are handled | Done | [`data_integrity_and_transactions.md`](data_integrity_and_transactions.md) |
| ER diagram (optional) | Outdated | [`kinetune-er-diagram.png`](kinetune-er-diagram.png) — to be redrawn from the DBML |
| Logical schema: clear, main blocks and relationships, colour allowed | Partly | [`kinetune_schema.dbml`](kinetune_schema.dbml) has all tables, keys, relationships and notes; an image with coloured subject-area groups is still to be made |
| DDL script | Done | `db/01_schema.sql` (types, tables, constraints, indexes, comments), `db/02_triggers.sql` (triggers, functions, views), `db/03`–`05` (reference data, roles, password policy) |
| **Design** | | |
| Modern relational DBMS | Done | PostgreSQL 18 |
| Normalised to 3NF | Done | stated and applied in the [data dictionary](data_dictionary.md) (header, §4.4, §7): derived values (item duration, plan duration, counts) are calculated, not stored; a separate 3NF walk-through is still to be written |
| Enough tables and different relationship types | Done | 24 tables; 1:N, M:N, 1:1, self-referencing graph (above) |
| PK and FK, constraints, meaningful types for all tables | Done | every table in the [data dictionary §4](data_dictionary.md); `timestamptz` for times, `smallint`/`integer` with CHECK ranges, enums for fixed value sets, `varchar(254)` e-mail that is UNIQUE and stored in lower case (CHECK) |
| **Deployment** | | |
| Structure created by scripts or migrations, not by hand | Done | Alembic migrations 0001–0004 (`db/migrations/`), run by the one-shot `migrate` container on every start |
| Scripts and migrations in Git | Done | `db/` |
| **Test data** | | |
| Enough test records, edge cases | Done | `db/seed/test_data.sql`, [`test_data.md`](test_data.md) §2 (sessions in every status, rule edge cases) |
| Scripts for reference tables | Done | `db/03_reference_data.sql` (migration 0002); the exercise library by `db/library/import_library.py` |
| **Usage** | | |
| Roles: `app_read`, `app_write`, admin | Done | `app_read` ⊂ `app_write` ⊂ `app_admin`, [`security_and_access.md`](security_and_access.md) |
| The application does not run as superuser | Done | backend = `kinetune_api` (`app_write`); migrations = `kinetune_migrator` (owner, not superuser); import = `kinetune_admin` |
| Permissions checked when objects are added | Done | checklist in [`security_and_access.md`](security_and_access.md) §3.3; `db/tests/privileges_test.sql` (81 checks) fails if a new table has no explicit write grant |
| Passwords only hashed with a modern method | Done | `app_user.password_hash` must be an argon2id PHC string (CHECK, migration 0004); role passwords stored as SCRAM-SHA-256 |
| Integrity through constraints and transactions | Done | [`data_integrity_and_transactions.md`](data_integrity_and_transactions.md); `db/tests/ddl_smoke_test.sql` (88 checks: every constraint and trigger rejects bad data) |
| **Restrictions** | | |
| No plain-text passwords | Done | argon2id CHECK; secrets outside Git |
| No CSV/Excel as the only storage | Done | the workbook is only the input of the import; the data lives in PostgreSQL |
| No unstructured JSON without a model | Done | no JSON columns; every attribute is a typed column |
| Data integrity not ignored | Done | keys, 39 CHECKs, 18 triggers, transactions per use case |

## Maximum requirements

| Requirement | Status | Where |
|---|---|---|
| Several DBMS types, if the topic justifies it | Not needed | one coach, ~100 exercises, a few hundred sessions a year: PostgreSQL alone covers the transactional part and the KPI queries ([data dictionary §2](data_dictionary.md)); a short explicit "why one DBMS" paragraph is still to be added |
| Data layers (raw → staging → mart), if needed | Not needed | [data dictionary §2](data_dictionary.md): one operational layer, KPIs from views |
| Structure versioning | Done | Alembic migrations in Git, version in `public.alembic_version`, applied migrations never edited — [README → Changing the schema / Versioning](../../README.md#changing-the-schema) |
| Indexes, justified | Partly | 11 explicit indexes, each with its purpose next to its table in the [data dictionary](data_dictionary.md) (e.g. `exercise_family_member(family_id)` for the candidate search, `session(starts_at)` for KPIs per period); a single index overview section is still to be written |
| Triggers, procedures, functions with business logic | Done | 18 triggers (plan lock, status transitions, owner checks, one replacement per recommendation, check-in only while the session is open, …), functions `duplicate_plan()`, `plan_is_locked()`, `item_duration_sec()`, `has_role()` — [integrity §2.3](data_integrity_and_transactions.md), [data dictionary §7](data_dictionary.md) |
| Views or materialized views | Partly | 3 views (plan items with durations, the concrete plan of a session, the variation graph); a check-in summary view and a KPI (materialized) view are still to be built |
| Masking / anonymisation of personal data | Open | check-ins and feedback are anonymous by design (no personal fields); the only personal data is the coach e-mail (`app_user.email`), hidden from `app_read` by column privileges; a masked accounts view is still to be built |

## Tests of the database

| Test | What it proves | Result |
|---|---|---|
| `db/tests/ddl_smoke_test.sql` | a valid flow works; every constraint and trigger rejects bad data | 88 PASS |
| `db/tests/privileges_test.sql` | each role can do exactly what it should | 81 PASS |
| `db/checks/data_quality_checks.sql` | data-quality rules on the library and the test data | 0 errors, 7 intended warnings ([test_data.md §2.6](test_data.md)) |

All three run in containers with `scripts/test-in-docker.sh` (service `db-tests`), also from the README commands.

## Open items

From the table above, still to do for the database criteria:

1. Logical schema image with coloured subject-area groups (from the DBML) and the redrawn ER image — by the author.
2. A 3NF walk-through section and an index overview section in the data dictionary.
3. A short justification of a single DBMS.
4. A check-in summary view and a KPI (materialized) view.
5. A masked accounts view for personal data.
6. `get_candidates()` with `WITH RECURSIVE` (candidate search for the recommendations).
