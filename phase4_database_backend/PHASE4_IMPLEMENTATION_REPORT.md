# MODRIK Phase 4: Database and Backend, implementation report

Status: implemented and tested; awaiting project-owner review. Authentication and enforcement at login are Phase 5; no frontend exists yet.

## Built (as approved in the design proposal)
- Stack: FastAPI 0.163, SQLAlchemy 2.1, Alembic 1.20, Pydantic 2.14, SQLite (PostgreSQL-compatible schema), Python 3.15, project venv `D:\MODRIK\.venv`.
- Package `modrik/`: `core/` (Phase 3 engine moved unchanged; `phase3_recommendation_engine/` keeps re-exports), `db/` (12 tables + Alembic migration `0001`), `services/` (students, scoring/recomputation, recommendations, statistics, configuration, users, assignments, permissions admin, import/export, audit), `security/` (permission matrix, scoping), `schemas/` (Pydantic, unknown fields rejected), `api/` (routers under `/api/v1`), `cli.py`.
- Permission matrix stored in `role_permissions` (34 seeded rows, deny by default) plus per-user grants; row scope (all / assigned / department) and column groups enforced in the services, so a restricted field never leaves the service layer.
- Versioned configuration (version 1 = approved values), recomputation of every score, level and recommendation on activation or edit, student change history, append-only audit log.
- Import of the primary dataset: SHA-256 checked, every row validated, one transaction, verified against an independent in-memory evaluation. Excluded columns are never read.

## Actual results
- Tests: `python -m unittest discover -s tests -t .` gave 28 tests, 0 failures (schema constraints, migration equals models, permission matrix and grants, scoping, role views, transitions, configuration validation, API contracts, import). Phase 3 suite via its re-exports: 30 tests, 0 failures.
- Real import (`IMPORT_VERIFICATION_REPORT.json`): 5,000 students, 4 departments, levels Low 502 / Medium 3,858 / High 640 (equal to Phase 2 and to the in-memory recomputation), 5,596 recommendations created (equal to the Phase 3 dry run).
- Database file `data/modrik.db` (5.7 MB). Dataset hash `2AE5CDD5…EB76E` and v1 scores hash `AF72F719…EF450` unchanged.

## Open items and limits
- No login: protected endpoints return 401 unless the development-only `X-Dev-User` mode is enabled (Phase 5).
- Git is still not installed, so there is no version history of the project.
- The `httpx` test client prints a Starlette deprecation warning (it prefers `httpx2`); harmless.
- A pre-existing real database in `data/` has no users yet; create the first administrator with `create-user`.
- My ad hoc table-count query at the end of the session failed on shell quoting; counts above come from the import report and the tests.
