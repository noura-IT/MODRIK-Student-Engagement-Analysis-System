# MODRIK Phase 8: testing, security and documentation, report

Status: complete and awaiting project-owner review. Phase 9 (deployment and hosting) has not started.

## What was done
1. **Security and quality review** of the whole system (dependency audit, manual static review, real-server checks, coverage, repeated test runs).
2. **Fixes for every finding**, each with a regression test, without changing any approved requirement (no conflict with an approved decision was found).
3. **Complete documentation**: installation and operation, user guide per role, technical documentation, methodology and limitations, security design and review, decision log, API reference and permission matrix (both generated from the code), and the final project report.

## Findings (full table in docs/05_SECURITY.md)
| ID | Severity | Finding | Status |
|---|---|---|---|
| F-01 | **High** | A failed database commit happened after the success response was sent, so a user could be told "saved" when nothing was saved (reproduced: API answered 200) | Fixed; tests prove a failed commit returns 500 and saves nothing |
| F-02 | Low | API documentation reachable without signing in | Fixed (hidden in production) |
| F-03 | Low | No request size limit | Fixed for declared lengths (1 MB); chunked bodies need a proxy limit |
| F-04 | Low | HSTS and Permissions-Policy headers missing | Fixed |
| F-05 | Low | `%` and `_` in search acted as wildcards | Fixed |
| F-06 | Low | Temporary password could rarely contain the username | Fixed |
| F-07 | Info | No `.gitignore` | Added |
| F-08 | Info | One test failure in the first of six coverage runs, not reproduced | **Open: cause unidentified.** Six later plain runs all passed |
| F-09 | Info | Access logs include search words in addresses | Accepted, documented |
| F-10 | Info | Bandit could not be installed for Python 3.15 | Manual review done instead; documented |

Dependency audit (`pip-audit`, pinned requirements): no known vulnerabilities on the review date. Server logs checked against the real password, a wrong password, the session token, a temporary password, a note and hash prefixes: none present.

## Test results
- **98 tests, 0 failures** (88 before the review plus 10 new); six consecutive full runs all passed (record in `phase8_review/stability_runs.txt`). Coverage of the application package: **92%** of statements.
- **Phase 3 engine record: 30 tests, 0 failures.**
- **Real-browser tests (Microsoft Edge), 174 checks, 0 failures** (168 earlier checks plus the new check that stored markup such as `<img onerror=…>` is shown as text and never runs).
- Approved inputs unchanged: dataset hash `2AE5CDD5…EB76E`, v1 scores hash `AF72F719…EF450`. `pip check`: no broken requirements. No test servers left running.

## Files
New: `docs/` (9 files), `tools/generate_reference_docs.py`, `modrik/services/util.py`, `tests/test_hardening.py`, `tests/test_reliability.py`, `.gitignore`, `phase8_review/` (this report, stability record, one screenshot).
Modified: `modrik/api/app.py` (docs hidden in production, size limit, headers), `modrik/api/deps.py` and every router (session committed before the response), `modrik/services/students.py` and `recommendations.py` (escaped search), `modrik/security/passwords.py`, `modrik/services/users.py` and `auth.py` (temporary passwords), `tests_browser/run_browser_tests.py`, `requirements-dev.txt` (coverage), `README.md`.

## Limitations
- The review was done by me, not an independent party; there was no penetration test, no accessibility audit with assistive technology, and browser tests ran in Edge only.
- The unexplained intermittent test failure (F-08) is open.
- Backups, hosting, HTTPS and scheduled backups are the operator's responsibility; Phase 9 is where they belong.
- The documentation describes what was measured on the sample dataset, which appears synthetic.
- Git is still not installed, so there is no version history; the `.gitignore` is ready for when it is.
- The real database still has no user accounts.
