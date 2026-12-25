# MODRIK technical documentation

## 1. Architecture

```
Browser (static HTML + CSS + JavaScript modules, hand-written SVG charts)
   |  HTTPS (recommended) / HTTP on localhost;  cookie session + X-Requested-With header
   v
FastAPI application (modrik.api)  --  security middleware: body-size limit, CSRF header, CSP, security headers
   |   routers: thin; validate with Pydantic (unknown fields rejected), resolve the acting user, call a service
   v
Services (modrik.services)  --  every read/write receives the acting user; enforce the permission matrix, row scope
   |                            and column visibility; write history and audit entries; run in one transaction
   +--> modrik.core  (framework-free, approved logic):  scoring.py  rules.py  tracking.py
   +--> modrik.security: permission matrix and scoping, password hashing and rules
   v
SQLAlchemy 2 ORM  -->  SQLite file (PostgreSQL-compatible schema), migrations with Alembic
```

Design rules that shaped the code:

1. **One implementation of the approved logic.** The Engagement Percentage, the levels and the recommendation rules exist once, in `modrik/core`, as plain Python with no web or database code. The services only persist what the core computes, and the Phase 3 tests still run against the same code.
2. **The backend decides, the screens only display.** Permissions are enforced in the services; the interface merely hides what it knows the server would refuse. A hidden record answers "not found", not "forbidden", so its existence is not revealed.
3. **Deny by default.** A permission that is not granted is denied. Column visibility is expressed as field groups, each guarded by one permission, so a field a role may not see never leaves the service layer.
4. **Everything important is recorded.** Student edits keep their old and new values; recommendation changes keep an event history; sign-ins, account, permission and configuration changes and exports go to an append-only audit log.
5. **No data leaves in markup.** The interface builds pages with `textContent`, never from HTML strings, under a Content-Security-Policy that forbids inline code and external hosts (enforced by tests).

## 2. Project layout

| Path | Content |
|---|---|
| `modrik/core/` | `scoring.py` (formula, rounding, levels), `rules.py` (recommendation rules and wording), `tracking.py` (the Phase 3 follow-up prototype; no longer used by the running system, which has no follow-up workflow) |
| `modrik/db/` | `models.py` (tables), `base.py` (UTC date type), `session.py`, `migrations/` (Alembic, revisions 0001 to 0003) |
| `modrik/services/` | `students`, `engagement` (recompute), `recommendations`, `reports` (PDF), `statistics`, `configuration`, `users`, `assignments`, `permissions_admin`, `auth`, `importer`, `about`, `audit`, `seed`, `util` |
| `modrik/security/` | `permissions.py` (matrix, scoping), `passwords.py`, `principal.py` |
| `modrik/api/` | `app.py` (factory, middleware), `deps.py`, `routers/` (one file per resource group) |
| `modrik/schemas/` | Pydantic request and response models |
| `modrik/web/` | The interface: `index.html`, `css/app.css`, `js/` (`app.js`, `api.js`, `ui.js`, `charts.js`, `views/`) |
| `modrik/backup.py`, `modrik/cli.py` | Backup, restore and the command line |
| `tests/` | 102 automated tests; `tests_browser/` real-browser tests (optional) |
| `docs/` | This documentation |
| `stage2_engagement_scores/`, `phase1…phase8_*` | The project record: analysis scripts, reports, screenshots |

## 3. Data model

Only the kept and display-only dataset columns exist in the database. The seven excluded columns (gender, age, extracurricular activities, parent education level, family income level, stress level, sleep hours) have no column and are never imported.

| Table | Purpose |
|---|---|
| `departments` | The four departments |
| `students` | One row per student: identity group (first name, last name, e-mail, internet access), kept group (attendance, total score, the six components, grade, study hours), `is_active`. CHECK constraints keep every score within its range |
| `student_history` | Every changed field with old value, new value, who, when and a note |
| `configurations` | Versioned settings (weights, reference hours, cutoffs, rule thresholds, switches, routing). Exactly one is active (enforced by a partial unique index). Version 1 holds the approved values |
| `engagement_scores` | Current dimension scores, Engagement Percentage (two decimals) and level per student, with the configuration used |
| `recommendations` | One current concern per student and rule (unique index): reason, restricted reason, action, target roles, evidence, priority. No status, dates, assignee or history: a row exists while the concern holds and is deleted when it no longer applies |
| `users` | Accounts: username, name, role (one of four, checked by the database), department (not used by the single university-wide Coordinator; at most one active Coordinator, enforced by the service), bcrypt hash, lockout fields |
| `sessions` | Login sessions: SHA-256 of the token, timestamps, revocation |
| `role_permissions`, `user_permission_grants` | The permission matrix and expiring individual grants |
| `staff_student_assignments` | Which students an instructor or advisor is responsible for (their "My Students"). Plain pairs: no dates, terms or history |
| `audit_log` | Append-only record of important actions |
| `system_settings` | Reserved for future settings |

Dates are stored as UTC and displayed in the viewer's local time.

## 4. The approved method (summary; details in 04_METHODOLOGY_AND_LIMITATIONS.md)

```
Study Commitment  = min(Study_Hours_per_Week / 30 * 100, 100)
Engagement Percentage  = 0.40 * Attendance + 0.40 * Total_Score + 0.20 * Study Commitment   (full precision, then rounded half-up to 2 decimals)
Level             = Low if score < 60.00; Medium if 60.00 <= score < 80.00; High if score >= 80.00
```

All numbers are settings in the active configuration, changeable only by an Administrator as a new version. No machine-learning model takes part in assigning levels.

## 5. Recommendation rules

A dimension is a *concern* when its 0 to 100 score is strictly below its threshold (default 60 for all three).

| Rule | Fires when | Default target roles | Visible only to roles that may also view |
|---|---|---|---|
| `ATT_LOW` | attendance below threshold | Instructor | attendance |
| `ACA_LOW` | Total Grade below threshold; names the weakest component | Academic Advisor | grades |
| `STUDY_LOW` | Study Commitment below threshold | Academic Advisor | study hours |
| `LEVEL_LOW` | level is Low (always) | Academic Advisor | Engagement Percentage |
| `MULTI` | two or more concerns; raises priority one step | Academic Advisor, Instructor | Engagement Percentage |
| `WATCH` | Medium, no concern, within 5 points of the Low cutoff | Academic Advisor | Engagement Percentage |
| `POSITIVE` | High with no concern | Instructor, Academic Advisor | Engagement Percentage |

A role sees a recommendation only if it is a target of the rule **and** may view the data behind it. With the default permissions, an Instructor therefore sees only `ATT_LOW` and `ACA_LOW`, an Academic Advisor only `ACA_LOW`, and the Administrator everything. Priority: Low level 1 (urgent), Medium 2, High 3; two or more concerns move the student one step up; `POSITIVE` is 4 (informational).

**No life cycle:** recommendations have no statuses, deadlines or assignees (the old Open/Acknowledge/In progress/Resolve/Dismiss workflow was removed in migration 0004). `recommendations.sync` runs after every import, edit and settings change: it updates a student's concerns in place, creates a new one when a concern appears and deletes it when the condition no longer holds. It is idempotent, so it never duplicates. Only the four concern types (`ATT_LOW`, `ACA_LOW`, `STUDY_LOW`, `LEVEL_LOW`) are stored; `MULTI` only raises priority, and `WATCH` and `POSITIVE` are not concerns. Responsibility is fixed (`configuration.RESPONSIBILITY`): academic to the Academic Advisor, the rest to the Instructor. PDF reports (`services/reports.py`, ReportLab) are generated on demand from a visible recommendation, contain only what the requesting role may see, are never stored and are written to the audit log (`report.generate`).

## 6. Authentication and sessions

Server-side sessions: a random token in an HttpOnly, SameSite=Strict cookie (Secure over HTTPS); the database stores only its SHA-256. Idle timeout 30 minutes, absolute 8 hours. bcrypt (cost 12) for passwords; minimum 12 characters, maximum 72 bytes, with a common-password and username check. Five failures lock an account for 15 minutes; failures give one generic message; a per-address limit of 20 login attempts per five minutes applies. Sessions are revoked on logout, password change, password reset and deactivation. New and reset accounts get a one-time temporary password and must change it before using anything else. State-changing API calls must carry `X-Requested-With: modrik`.

## 7. API

See `API_REFERENCE.md` (generated from the code) and `PERMISSION_MATRIX.md` (default policy, generated from the code). Regenerate both with `python tools\generate_reference_docs.py`.

## 8. Testing strategy

| Layer | What | Count / result |
|---|---|---|
| Unit | scoring, rules, tracking, passwords, backup, helpers | included below |
| Service and schema | constraints, scoping, role views, fixed administrator access and role limits, configuration validation, user, coordinator and assignment rules, PDF content, migrations equal models | |
| API contract | every endpoint with valid, invalid and unknown-field input | |
| **Authorization matrix** | every route called as each of the four roles and anonymously, compared with the approved boundaries; a coverage test fails if a route has no case | |
| **Integration journeys** | first run, recommendations, PDF reports and role visibility, data correction, settings change, boundaries across ~40 responses per role, deactivation and lockout, integrity, restart, backup and restore at full size | |
| Hardening and reliability | injection strings, oversized bodies, wildcard search, mass assignment, documentation hidden in production, failed commit reported | |
| **Whole suite** | `python -m unittest discover -s tests -t .` | 131 tests |
| Phase 3 engine record | `phase3_recommendation_engine` | 30 tests |
| Real browser (Edge, Playwright) | all four roles at desktop and phone width: screens, role boundaries in displayed text, forms, forced password change, settings preview, markup shown as text, console errors, overflow, labelled controls | 174 checks |
| Coverage of `modrik/` (measured before the Nov 2026 role and recommendation changes) by the then 102 tests | measured with `coverage` | about 92% of statements (`core/tracking.py` is covered by the separate Phase 3 suite) |

A mutation check confirmed the authorization tests detect weakened policy: after deliberately granting a coordinator student access, an advisor attendance access and an instructor user management in memory, the suite failed.

## 9. Extending MODRIK

- **A new rule:** add it to `modrik/core/rules.py` (condition, wording, target roles), add its required permission to `REQUIRED_PERMISSION` in `services/recommendations.py`, add it to `configuration.RESPONSIBILITY` and `RULE_IDS` (and to `CONCERN_RULES` if it should be stored), and add tests.
- **A new permission:** add it to `PERMISSIONS` and `DEFAULT_MATRIX`, guard the service functions with `require(...)`, add an authorization-matrix case (the coverage test will remind you), and add a migration if existing databases need the new row.
- **A schema change:** change `models.py`, run `alembic revision --autogenerate`, review the file, and add a test; the migration test fails if models and migrations differ.
- **PostgreSQL:** set `MODRIK_DATABASE_URL`; the schema uses no SQLite-specific features. The backup commands are SQLite-only; use `pg_dump`.


