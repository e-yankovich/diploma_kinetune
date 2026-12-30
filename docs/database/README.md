# Database

Report on the database criteria (`db-requirements.md`, transactional database, OLTP). PostgreSQL 18, one schema `kinetune`, structure created only by Alembic migrations 0001–0011. This page maps every requirement to the document or file that covers it; the details are in the documents of this folder.

How to start the database, import the library, load the test data and run the database tests: [README → Quick start](../../README.md#quick-start), [How a startup works](../../README.md#how-a-startup-works), [Running the tests](../../README.md#running-the-tests).

## Documents in this folder

| Document | Content |
|---|---|
| [`data_dictionary.md`](data_dictionary.md) | Layers and subject areas, why one DBMS, expected volumes, enumerated types, every table and column (type, null, keys, defaults, meaning), relationships and delete behaviour, data quality expectations (DQ rules), views and functions, KPI notes, normalisation (3NF), indexes |
| [`data_integrity_and_transactions.md`](data_integrity_and_transactions.md) | Integrity levels (constraints, triggers, application, check queries), the plan and session life cycle, transactions: isolation, key transactions step by step, concurrency, error handling, bulk operations |
| [`security_and_access.md`](security_and_access.md) | Login and group roles, privilege matrix for tables, views and functions, checklist for new objects, privilege tests |
| [`test_data.md`](test_data.md) | Reference data (migration 0002) and the test dataset: accounts, plans, sessions in every status, recommendations, edge cases, expected data-quality results |
| [`library_import.md`](library_import.md) | Import of the exercise library from the author's workbook: modes, sheet format, validation, graph derivation |
| [`kinetune_schema.dbml`](kinetune_schema.dbml) | Logical schema as code: all tables, keys, relationships, notes and six coloured subject-area groups (render at dbdiagram.io) |
| [`kinetune-logical-schema.png`](kinetune-logical-schema.png) | Logical schema image exported from the DBML at dbdiagram.io: all 24 tables of migrations 0001–0006 with columns, types, keys and relationships |

## Logical schema

![Logical schema of the kinetune database](kinetune-logical-schema.png)

Exported from [`kinetune_schema.dbml`](kinetune_schema.dbml); after a schema change, update the DBML and export the image again under the same name. Views (`v_*`) are not tables and are listed in [data dictionary §7](data_dictionary.md).

## Schema in numbers

| Object | Count | Where |
|---|---|---|
| Tables | 28 in 6 subject areas (reference, exercise library, access control, planning, sessions and participant input, recommendations) | `db/01_schema.sql`, [data dictionary §2, §4](data_dictionary.md) |
| Enumerated types | 15 | [data dictionary §3](data_dictionary.md) |
| Foreign keys / CHECK / UNIQUE | 38 / 55 / 14 | `db/01_schema.sql`, `db/08_recommendation_rules.sql`, `db/12_recommendation_sets.sql` |
| Explicit indexes (besides PK and UNIQUE constraints) | 14 (3 of them unique: one progression per exercise pair, one row per factor of a recommendation, one running agent per session) | `db/01_schema.sql`, `db/08_recommendation_rules.sql`, per table in the [data dictionary](data_dictionary.md) |
| Triggers / functions | 26 / 28 | `db/02_triggers.sql`, `db/06_reporting_views.sql`, `db/07_lifecycle_rules.sql`, `db/08_recommendation_rules.sql` (0007 replaces two trigger functions and the view `v_session_plan`), `db/09_alternating_sides.sql` (0008), `db/12_recommendation_sets.sql` (0011), [integrity §2.3](data_integrity_and_transactions.md) |
| Views | 9: plan items, concrete plan of a session, variation pairs (0001); check-in summary, discomfort per body part, KPIs per session and per coach, masked accounts (0005); recommendations of the chosen set (0011) | `db/02_triggers.sql`, `db/06_reporting_views.sql`, [data dictionary §7](data_dictionary.md) |
| Group roles | `app_read`, `app_write`, `app_admin` (+ 4 login roles) | `db/04_roles_privileges.sql`, `db/init/` |
| Data-quality rules with a check query | 17 (rules guaranteed by constraints have no query) | `db/checks/data_quality_checks.sql` |
| Comments on objects | 43 `COMMENT ON` + 13 in 0007 + 2 in 0008 + 10 in 0011 | `db/01_schema.sql`, `db/08_recommendation_rules.sql`, `db/09_alternating_sides.sql` |

Relationship types: 1:N (e.g. `session` → `checkin`), M:N through junction tables (`exercise_muscle`, `exercise_joint`, `exercise_family_member`, `exercise_compensation`, `role_permission`, `user_role`), 1:1 (`recommendation` → `recommendation_decision`, PK = FK), 1:N with an optional second link (`recommendation` → two items of a left/right pair), and a self-referencing directed graph (`exercise_relation`: exercise → harder exercise).

## Minimum requirements

| Requirement | Status | Where |
|---|---|---|
| **Documentation** | | |
| Data dictionary: layers, tables, columns, types, keys, data quality | Done | [`data_dictionary.md`](data_dictionary.md) §2 (layers), §3–4 (types, tables, columns, keys), §6 (data quality) |
| How integrity is maintained and transactions are handled | Done | [`data_integrity_and_transactions.md`](data_integrity_and_transactions.md) |
| ER diagram (optional) | Done | the logical schema image shows every table with its keys and the relationships with their cardinality |
| Logical schema: clear, main blocks and relationships, colour allowed | Done | [Logical schema](#logical-schema) image [`kinetune-logical-schema.png`](kinetune-logical-schema.png), exported from [`kinetune_schema.dbml`](kinetune_schema.dbml) (all tables, keys, relationships, notes, six subject-area groups) |
| DDL script | Done | `db/01_schema.sql` (types, tables, constraints, indexes, comments), `db/02_triggers.sql` (triggers, functions, views), `db/03`–`05` (reference data, roles, password policy), `db/06_reporting_views.sql` (reporting views, masking), `db/07`–`08` (life cycle rules, recommendation rules) |
| **Design** | | |
| Modern relational DBMS | Done | PostgreSQL 18 |
| Normalised to 3NF | Done | [data dictionary §9](data_dictionary.md): 1NF, 2NF and 3NF checked with examples; derived values are calculated, not stored |
| Enough tables and different relationship types | Done | 25 tables; 1:N, M:N, 1:1, self-referencing graph (above) |
| PK and FK, constraints, meaningful types for all tables | Done | every table in the [data dictionary §4](data_dictionary.md); `timestamptz` for times, `smallint`/`integer` with CHECK ranges, enums for fixed value sets, `varchar(254)` e-mail that is UNIQUE and stored in lower case (CHECK) |
| **Deployment** | | |
| Structure created by scripts or migrations, not by hand | Done | Alembic migrations 0001–0011 (`db/migrations/`), run by the one-shot `migrate` container on every start |
| Scripts and migrations in Git | Done | `db/` |
| **Test data** | | |
| Enough test records, edge cases | Done | `db/seed/test_data.sql`, [`test_data.md`](test_data.md) §2 (sessions in every status, rule edge cases) |
| Scripts for reference tables | Done | `db/03_reference_data.sql` (migration 0002); the exercise library by `db/library/import_library.py` |
| **Usage** | | |
| Roles: `app_read`, `app_write`, admin | Done | `app_read` ⊂ `app_write` ⊂ `app_admin`, [`security_and_access.md`](security_and_access.md) |
| The application does not run as superuser | Done | backend = `kinetune_api` (`app_write`); migrations = `kinetune_migrator` (owner, not superuser); import = `kinetune_admin` |
| Permissions checked when objects are added | Done | checklist in [`security_and_access.md`](security_and_access.md) §3.3; `db/tests/privileges_test.sql` (111 checks) fails if a new table has no explicit write grant or a new function is executable by `PUBLIC` |
| Passwords only hashed with a modern method | Done | `app_user.password_hash` must be an argon2id PHC string (CHECK, migration 0004); role passwords stored as SCRAM-SHA-256 |
| Integrity through constraints and transactions | Done | [`data_integrity_and_transactions.md`](data_integrity_and_transactions.md); `db/tests/ddl_smoke_test.sql` (150 checks: every constraint and trigger rejects bad data) |
| **Restrictions** | | |
| No plain-text passwords | Done | argon2id CHECK; secrets outside Git |
| No CSV/Excel as the only storage | Done | the workbook is only the input of the import; the data lives in PostgreSQL |
| No unstructured JSON without a model | Done | no JSON columns; every attribute is a typed column |
| Data integrity not ignored | Done | keys, 39 CHECKs, 24 triggers, transactions per use case |

## Maximum requirements

| Requirement | Status | Where |
|---|---|---|
| Several DBMS types, if the topic justifies it | Not needed | justified in [data dictionary §2](data_dictionary.md) ("One DBMS"): the transactional part, the graphs and the KPI reporting all fit PostgreSQL; a second store would add a copy of the data and a sync job for a few thousand rows a year |
| Data layers (raw → staging → mart), if needed | Not needed | [data dictionary §2](data_dictionary.md): one operational layer, KPIs from views |
| Structure versioning | Done | Alembic migrations in Git, version in `public.alembic_version`, applied migrations never edited — [README → Changing the schema / Versioning](../../README.md#changing-the-schema) |
| Indexes, justified | Done | [data dictionary §10](data_dictionary.md): 11 explicit indexes, each with the query it serves; why foreign keys without such a query have no index |
| Triggers, procedures, functions with business logic | Done | 25 triggers (plan lock, status transitions, session edit/delete rules, undo only while closed, owner checks, one replacement per recommendation, check-in only while the session is open, …), functions `duplicate_plan()`, `plan_is_locked()`, `item_duration_sec()`, `has_role()` — [integrity §2.3](data_integrity_and_transactions.md), [data dictionary §7](data_dictionary.md) |
| Views or materialized views | Done | 8 views ([data dictionary §7](data_dictionary.md)), among them the check-in summary (US3.4) and the KPIs K2–K4 per session and per coach (migration 0005); plain views, not materialized: the data is small and the numbers stay current without a refresh job |
| Masking / anonymisation of personal data | Done | check-ins and feedback are anonymous by design (no personal fields); the only personal data, the account e-mail, is hidden from `app_read` by column privileges and shown masked in `v_app_user_masked` (`mask_email()`: `c***@example.com`, `security_barrier`, migration 0005) |

## Tests of the database

| Test | What it proves | Result |
|---|---|---|
| `db/tests/ddl_smoke_test.sql` | a valid flow works; every constraint and trigger rejects bad data | 150 PASS |
| `db/tests/privileges_test.sql` | each role can do exactly what it should; the reporting views return the expected KPIs and masked e-mail | 121 PASS |
| `db/checks/data_quality_checks.sql` | data-quality rules on the library and the test data | 0 errors, 7 intended warnings ([test_data.md §2.6](test_data.md)) |

All three run in containers with `scripts/test-in-docker.sh` (service `db-tests`), also from the README commands.

## Open items

1. ~~The candidate search for the recommendations~~ — built (18 Dec 2026). The business rules decided on 17 Dec 2026 are in the rule texts (migration 0007); the search takes one graph step (family members and direct regressions), so it needs no `WITH RECURSIVE`; the recursion stays in the cycle check of the progression graph (DQ12). The concrete plan of a session is read from `v_session_plan` (the session check at "Finish preparation" and the class view).
