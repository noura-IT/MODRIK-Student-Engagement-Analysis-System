# MODRIK Phase 4: Database and Backend, design proposal

Status: **proposal for project-owner approval. No application code, database or environment has been created.** Phase 4 implementation starts only after the decisions in section 12 are approved.

## 1. What Phase 4 will deliver once approved

1. A database schema that holds students, the approved scores and levels, recommendations with their follow-up tracking, users and roles, the permission matrix, configuration versions and an audit log.
2. Backend services that reuse the Phase 3 engine unchanged (scoring, rules, tracking) and add persistence, recomputation, statistics and import.
3. A REST API (JSON) over those services, with input validation on every request and database constraints behind it.
4. A one-time import of the primary dataset into the database, verified against the known counts (5,000 students; levels 502 / 3,858 / 640).
5. Automated tests for schema constraints, services, API contracts, validation and the import.

Authentication (login, sessions, passwords) and the enforcement of permissions at the API boundary are Phase 5. Phase 4 builds the permission matrix and the data-scoping logic so that Phase 5 only has to connect a logged-in user to them.

## 2. What was inspected

**Current MODRIK folder.** Four phase folders of documents and scripts; no application code, no virtual environment, no version control. Python 3.15.2 is the system interpreter (a uv-managed CPython 3.14.4 also exists). Git, Node.js, Docker and PostgreSQL client tools are **not installed** on this machine.

**The earlier SEAS attempt (`D:\SEAS_Project_1`, read only, not modified).** It used FastAPI with a hand-written HTML/CSS/JavaScript interface, SQLite through the `sqlite3` module, a Streamlit dashboard, raw SQL schema with CHECK constraints, a versioned `student_records` table, an activity log and settings stored in the database. Its README records that it used Python 3.14 and pinned FastAPI 0.162 / pydantic 2.14. Nothing from it will be copied; it matters because it shows which stack you have already run on this machine and because MODRIK must not repeat its structure problems (one 80 KB dashboard file, two front ends sharing one database, a migration that SQLite could not do in place).

**Installability.** A dry run with pip on Python 3.15 resolved `fastapi`, `uvicorn`, `sqlalchemy`, `alembic`, `httpx`, `bcrypt`, `pyjwt` and `python-multipart` to binary wheels (the optional `uvicorn[standard]` speed-ups do not yet have 3.15 wheels and are not needed). If any later package lacks a 3.15 wheel, the fallback is the installed CPython 3.14.4.

## 3. Technology options

### 3.1 Backend framework

| Option | For | Against |
|---|---|---|
| **A. FastAPI + SQLAlchemy 2 + Pydantic (recommended)** | Request validation is declared once per schema and enforced automatically (the "secure data validation" requirement); automatic OpenAPI documentation for the API; small and explicit; you have run it before; works with any front end in Phase 6. | Fewer built-in batteries than Django (no admin UI, auth is assembled from parts in Phase 5). |
| B. Flask + SQLAlchemy | Very simple, widely taught. | Validation, serialization and API docs must be written by hand; easy to end up with inconsistent checks. |
| C. Django + Django REST Framework | Admin interface, ORM, migrations and user model included. | Heavier structure imposed on a small project; its built-in auth and permissions do not map directly onto the four-role matrix, so much of it would be overridden anyway. |

### 3.2 Database

| Option | For | Against |
|---|---|---|
| **A. SQLite file through SQLAlchemy, schema kept PostgreSQL-compatible (recommended)** | No server to install; one file to back up and to hand in with the project; more than adequate for 5,000 students and a handful of staff users; tests run against a throw-away file; portable to PostgreSQL for hosting because no SQLite-specific feature is used. | Single writer at a time (fine for this scale); altering columns in place is awkward, which Alembic handles by table rebuild. |
| B. PostgreSQL from the start | Production-grade concurrency and constraints; most hosts offer it. | Needs a local server or a hosted instance now; adds setup for anyone running the project; no benefit at this scale until Phase 9. |

### 3.3 Supporting choices (technical, proposed rather than decisions)

- **Migrations:** Alembic from the first table, so every schema change is a reviewable, reversible file (the SEAS attempt lacked this and paid for it).
- **Testing:** `unittest` with FastAPI's `TestClient` (as in Phase 3), each test on a fresh database file.
- **Server:** `uvicorn`, single worker.
- **Version control:** strongly recommended before application code starts. Git is not installed; installing Git for Windows is a one-time action on your side, after which `git init` in `D:\MODRIK` takes a minute. Without it there is no history of changes and no safe way to undo.
- **Environment:** a project virtual environment `D:\MODRIK\.venv` with a pinned `requirements.txt` (and `requirements-dev.txt` for tests).

## 4. Proposed project layout

```
D:\MODRIK\
  modrik\                      the application package
    core\                      scoring.py, rules.py, tracking.py  <- moved here from phase3, unchanged logic
    db\                        models.py (tables), session.py, migrations\ (Alembic)
    schemas\                   Pydantic request/response models and validation rules
    services\                  students, scoring, recommendations, statistics, configuration, users, import, audit
    api\                       FastAPI app and one router per resource
    security\                  permission matrix and scoping (Phase 4); authentication (Phase 5)
  tests\                       application tests (Phase 3 tests stay in their folder and keep passing)
  data\                        the SQLite database file (created by the import; never the original CSV)
  phase1_... phase2_... phase3_... phase4_...   the phase records, unchanged
  requirements.txt, requirements-dev.txt, README.md
```

The three Phase 3 modules move into `modrik/core/` so there is one implementation of the approved formula and rules. The files left in `phase3_recommendation_engine/` become one-line re-exports, so `dry_run.py` and `test_engine.py` run unchanged and the Phase 3 record stays valid.

## 5. Proposed data model

Only kept and display-only columns are stored. **The seven excluded columns (gender, age, extracurricular activities, parent education, family income, stress, sleep) are never imported**, so they cannot leak through any query.

| Table | Purpose | Main columns and constraints |
|---|---|---|
| `departments` | the four departments | id, name (unique) |
| `students` | current record per student | student_id (PK, text, pattern `S` + digits), department_id (FK), first_name, last_name, email, internet_access_at_home (display-only group); attendance, total_score, study_hours, midterm, final, assignments, quizzes, participation, projects, grade (kept group); is_active; created_at, updated_at. CHECK 0-100 on every score, 0-168 on study hours, grade in A-F. |
| `student_history` | every change to a student record | id, student_id, changed_at, changed_by (FK users), field, old_value, new_value, note. Written by the service on every edit; never updated. |
| `configurations` | versioned scoring and rule settings | id (version), created_at, created_by, is_active, note, settings (JSON: weights 0.40/0.40/0.20, study reference 30, level cutoffs 60/80, rule thresholds 60/60/60, WATCH margin 5, POSITIVE on, escalation 2, follow-up 14 days, role routing). Version 1 is seeded with the approved values; exactly one version is active. |
| `engagement_scores` | current scores and level per student | student_id (PK/FK), attendance_score, academic_score, study_commitment_score, engagement_score (2 dp), level, configuration_id (FK), computed_at. Recomputed by the service whenever a student's inputs or the active configuration change. |
| `recommendations` | one row per tracked recommendation (the Phase 3 tracker record) | id, student_id, rule_id, dimension, priority, gap, reason, reason_restricted, action, target_roles (JSON), evidence (JSON), status (open, acknowledged, in_progress, resolved, dismissed, cleared), created_at, last_confirmed_at, due_at, closed_at, assigned_to (FK users), supersedes (FK self), configuration_id. Unique active record per (student, rule) enforced by a partial unique index. |
| `recommendation_events` | the status history | id, recommendation_id, status, actor (FK users or 'system'), at, note |
| `users` | staff accounts | id, username (unique, case-insensitive), full_name, email, role (one of the four), department_id (required for Department Coordinator), is_active, password_hash (set in Phase 5), created_at, created_by, updated_at, last_login_at |
| `role_permissions` | the permission matrix, editable by the Administrator | role, permission (text key), allowed, scope ('all', 'assigned', 'department', 'none'), updated_at, updated_by. Seeded from section 6; **anything absent is denied**. |
| `user_permission_grants` | explicit per-user grants beyond the role, e.g. an Instructor allowed to edit grades | user_id, permission, granted_by, granted_at, expires_at (nullable), note |
| `staff_student_assignments` | which students an Instructor or Academic Advisor may see | user_id, student_id, assigned_by, assigned_at, (unique pair) |
| `audit_log` | important actions | id, at, user_id (nullable for system), action, entity, entity_id, details (JSON), request_id. Append-only. |
| `system_settings` | non-scoring settings | key, value (JSON), updated_at, updated_by (e.g. institution name, session timeout for Phase 5) |

Decisions embedded here and listed in section 12: no import of excluded columns; students have a change history; configurations are versioned; recommendations are the tracker records; permissions live in the database with per-user grants.

## 6. Permission matrix (initial policy, from your role definitions)

Scope words: **all** = every student; **assigned** = students assigned to that user; **department** = aggregates for the user's own department only; a dash means denied. Everything not listed is denied.

| Permission | Administrator | Instructor | Academic Advisor | Department Coordinator |
|---|---|---|---|---|
| View student identity and directory (names, e-mail, internet access) | all | assigned | assigned | – |
| Search and filter student records | all | assigned | assigned | – |
| View grades and academic performance (Total_Score, components, Grade) | all | assigned | assigned | – |
| View attendance | all | assigned | – (default) | – |
| View study hours / Study Commitment | all | – (proposed, see decision 7) | assigned | – |
| View individual Engagement Score and Level | all | assigned | assigned | – |
| View individual recommendations | all | assigned, attendance and academic rules | assigned, academic, study and overall rules, restricted texts | – |
| Act on recommendations (acknowledge, progress, resolve, dismiss) | all | assigned, own routed rules | assigned, own routed rules | – |
| Edit student attendance or grades | all (audited) | only with an explicit grant | – | – |
| Department aggregated statistics (counts and shares of levels, average scores, attendance and academic averages, recommendation counts) | all departments | – | – | own department |
| Department trends and comparisons across departments | all | – | – | only if granted (decision 8) |
| University-wide statistics | yes | – | – | – |
| Create, edit, deactivate accounts; assign roles and departments | yes | – | – | – |
| Assign students to staff | yes | – | – | – |
| Manage configuration (weights, thresholds, rules, follow-up period) | yes | – | – | – |
| Manage role permissions and per-user grants | yes | – | – | – |
| View audit log | yes | – | – | – |
| Import data, export scores | yes | – | – | – |

Implementation rule for the services: every read of student data goes through one function that receives the acting user and returns only the permitted rows and only the permitted columns. Aggregates for a Department Coordinator are computed server-side and the API never returns a student row to that role.

## 7. Proposed API surface (JSON over HTTP, versioned under `/api/v1`)

| Resource | Operations | Notes |
|---|---|---|
| `/students` | list with search, filter (department, level, has-recommendation), sort, paging; get one | rows and columns scoped by role |
| `/students/{id}` | update kept fields (grant required), history | every change writes `student_history` and `audit_log`, then recomputes score, level and recommendations in one transaction |
| `/students/{id}/score` | current scores and level | |
| `/students/{id}/recommendations` | list; transition (acknowledge, in_progress, resolve, dismiss with note); assign | role-filtered texts |
| `/departments/{id}/statistics` | level counts and shares, averages, recommendation counts by rule and priority | coordinator scope |
| `/statistics/university` | the same, university-wide, plus per-department comparison | administrator |
| `/configurations` | list versions; create a new version (validates weights sum to 1, cutoffs ordered, thresholds in range); activate (recomputes all) | administrator |
| `/users`, `/users/{id}` | create, edit, deactivate; role and department | administrator; passwords in Phase 5 |
| `/assignments` | assign or remove students for a staff user | administrator |
| `/permissions` | view and edit the matrix and per-user grants | administrator |
| `/audit` | paged, filterable audit log | administrator |
| `/import/dataset` | one-time import from the primary CSV with a verification report | administrator; refuses to run twice unless explicitly reset |
| `/export/scores.csv` | the current scores and levels for all students | administrator; this is how the "v2 scores file" can be produced (section 9) |
| `/health` | liveness | public |

## 8. Validation and safety rules (built in Phase 4)

- Every request body and query parameter is validated by a Pydantic schema: types, ranges (scores 0-100, study hours 0-168), string length limits, enumerations for role, level, status and department, Student_ID pattern, and **unknown fields rejected**.
- The database repeats the critical rules as CHECK and UNIQUE constraints, so no code path can store an invalid value.
- All queries go through the ORM with bound parameters; no SQL is built from strings.
- Errors return a uniform JSON shape with a request id; stack traces and SQL never reach the client.
- Writes that must stay consistent (edit student, recompute score, regenerate recommendations, write history and audit) run in one transaction.
- The import validates every row before writing anything, reports counts and rejects the file if any row fails; it verifies afterwards that the level counts equal 502 / 3,858 / 640 and that the per-student scores equal the in-memory scoring of the same rows.
- Recommendation texts never contain names or e-mail; identity is joined only at display time for roles allowed to see it.

## 9. The "v2 scores file" question

Proposal: the database table `engagement_scores` becomes the official store of the approved 40/40/20 scores and levels, recomputed deterministically from the student rows and the active configuration. The administrator export (`/export/scores.csv`) produces a file identical in layout to v1 whenever one is needed. The v1 file stays in `stage2_engagement_scores/` as the record of the equal-weights version and is never overwritten. This closes the open item without creating a second hand-maintained file.

## 10. Import plan for the primary dataset

1. Read `Students Performance Dataset.csv` read-only; verify its SHA-256 against the recorded value before importing.
2. Copy only: Student_ID, Department, First_Name, Last_Name, Email, Internet_Access_at_Home, Attendance (%), the six components, Total_Score, Grade, Study_Hours_per_Week. Participation stays 0-100 as stored.
3. Validate every row; import in one transaction; seed departments, configuration version 1 and the permission matrix.
4. Compute scores and levels for all students; generate recommendations under the approved C1 defaults and open their tracking records (expected from Phase 3: 5,596 records; 502 Low students each with LEVEL_LOW).
5. Write a verification report (counts, level distribution, hash) to the audit log and to a file in `phase4_database_backend/`.

## 11. Tests planned for Phase 4

Schema constraints (invalid values rejected by the database), configuration validation, score recomputation equals `modrik.core.scoring` for every student, recommendation sync equals the Phase 3 engine, scoping functions return only permitted rows and columns for each role, API contract tests for every endpoint (valid, invalid and unknown-field requests), import idempotency and refusal to re-import, audit entries written for every state-changing call, and the Phase 3 suite still passing from its folder.

## 12. Decisions for the project owner

1. Backend: FastAPI + SQLAlchemy + Pydantic (recommended), Flask, or Django.
2. Database: SQLite with a PostgreSQL-compatible schema (recommended), or PostgreSQL now.
3. Version control: install Git for Windows so the project can be put under `git init` before code starts (recommended), or proceed without.
4. Project layout as in section 4, including moving the Phase 3 engine into `modrik/core/` with re-exports left behind.
5. Data model as in section 5, in particular: excluded columns never imported; student change history; versioned configurations; recommendations as tracker records; permissions and per-user grants stored in the database.
6. Permission matrix as in section 6 as the initial policy.
7. Study hours visibility for Instructors: denied (proposed, since it is not in their responsibilities) or allowed for assigned students.
8. Cross-department comparisons for Department Coordinators: denied by default and grantable (proposed), or allowed.
9. Who may edit student attendance and grades: Administrator always (audited), Instructors only with an explicit grant (proposed).
10. API surface as in section 7, or changes to it.
11. The v2 scores question resolved as in section 9.
12. Python version: continue on 3.15.2 (verified wheels) or pin to 3.14.4 to match the earlier project.

## 13. What was not done

No environment, package, database, code or data file was created or changed in this step. The dataset, v1 scores and all phase records are unchanged.
