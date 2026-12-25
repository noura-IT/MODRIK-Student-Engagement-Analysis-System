# MODRIK: security design and Phase 8 review

## 1. What MODRIK protects, and from whom

Student records (names, e-mail, grades, attendance, study hours), staff accounts, and the integrity of scores and recommendations. The main risks considered: a staff member seeing more than their role allows; someone without an account reaching data; a stolen or guessed password or session; a malicious web page making a signed-in user act; data being altered without trace; data being lost.

## 2. Controls

| Area | Control | Verified by |
|---|---|---|
| Authorization | Four roles only (checked by the database). Permission matrix stored in the database, **deny by default**, per-user grants that can expire. Row scope (assigned students, own department) and column groups enforced in the services, not only in the interface. Records outside a role's scope answer "not found" | Authorization matrix test (every route × four roles × anonymous), coverage test (a new route cannot ship without a case), mutation check, ~40 scanned responses per role in the integration journeys, browser checks of displayed text |
| Role boundaries (owner's rules, Nov 2026) | Administrator: full access fixed in code, independent of the permission table, so it cannot be removed or restricted by a table edit or a grant. Instructor: Engagement Percentage, grades, attendance and Study Commitment of assigned students. Advisor: grades of assigned students only. One Coordinator for the whole university: aggregated statistics and comparisons across all departments, never student records or identities. Fixed role limits (`FORBIDDEN`) cannot be lifted by the matrix or by grants. Recommendations and PDF reports are visible only for assigned students, only to the responsible role, and only when that role may also see the data behind them | same |
| Authentication | Server-side sessions; random token in an HttpOnly, SameSite=Strict cookie, Secure over HTTPS; only the token's SHA-256 is stored. bcrypt (cost 12). 12-character minimum, common-password and username checks. Lockout after 5 failures (15 minutes); generic failure message; per-address login rate limit. Idle timeout 30 minutes, absolute 8 hours. Sessions revoked on logout, password change, reset and deactivation | tests in `test_auth.py`, raw database file searched for plaintext passwords and tokens |
| Temporary passwords | One-time, 16 random characters, never stored in plaintext, must be changed before anything else is usable | journey and browser tests |
| CSRF | SameSite=Strict plus a required `X-Requested-With: modrik` header on every state-changing call; no CORS | tests |
| Browser hardening | Content-Security-Policy with no inline code, no external hosts, `frame-ancestors 'none'`; `X-Frame-Options`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, HSTS over HTTPS, `Cache-Control: no-store` on API responses. The interface builds pages only with `textContent`; a test fails if the code uses `innerHTML` and similar | static tests; browser test stores `<img onerror=…>` as a name and confirms it is shown as text and never runs |
| Input validation | Pydantic schemas with ranges, lengths and enumerations; unknown fields rejected (mass assignment impossible); database CHECK and UNIQUE constraints repeat the key rules; ORM with bound parameters (no SQL built from user input); search wildcards escaped; request bodies over 1 MB refused | hardening tests (injection strings, oversized and malformed bodies, mass assignment) |
| Error handling | Uniform JSON errors with a request id; internals and stack traces are never sent to the client; a failed database commit now produces a 500 instead of a false success | reliability tests |
| Traceability | Append-only audit log (sign-ins, failures, lockouts, password and permission changes, student edits, configuration changes, recomputation, exports); per-field student history; recommendation event history | journeys |
| Data protection | Excluded sensitive attributes are never stored; passwords and tokens never logged (checked against real server logs); CSV export contains no names | log check, tests |
| Production safety | `MODRIK_ENV` defaults to production; the development login header cannot be enabled there (the server refuses to start); API documentation hidden in production | tests, manual run |
| Recoverability | Verified backup and restore with safety copy | 13 tests and a drill on a copy of the real database |

## 3. Phase 8 review: method

1. **Dependency audit** with `pip-audit` on the pinned `requirements.txt` (and its dependencies): *no known vulnerabilities found* on the review date. This sends package names and versions, no project data, to the public vulnerability database.
2. **Manual static review** of the application code for dangerous patterns (`eval`, `exec`, `pickle`, `yaml.load`, `shell=True`, `os.system`, subprocesses, weak hashes, `random` for secrets, `innerHTML`, string-built SQL, hard-coded secrets). Only two uses of f-string SQL exist: constant table names in the backup counter and constant values in a migration. The automated scanner Bandit could not be installed for Python 3.15 (no compatible release), so this review is manual and the result is not a substitute for a scanner run on a supported interpreter.
3. **Dynamic checks** with real HTTP: server logs searched for the real password, a wrong password, the session token, a temporary password, a note text and password-hash prefixes (none found); a keep-alive client checking that a write is visible to the next request.
4. **Tests added** for every finding (102 tests in total now: the review added 10 and the deployment work 4).
5. **Coverage measurement** of the 102 tests over `modrik/` (92% of statements).

## 4. Findings

| ID | Severity | Finding | Status |
|---|---|---|---|
| F-01 | **High (reliability, integrity)** | The database session committed *after* the response had already been sent. If the commit failed, the client was told "success" while the change was lost. Reproduced with a failing commit: the API answered 200 | **Fixed**: the session now commits before the response is sent (`scope="function"`); regression tests prove a failed commit returns 500 and saves nothing |
| F-02 | Low | Interactive API documentation and the OpenAPI schema were reachable without signing in, describing every endpoint | **Fixed**: hidden unless `MODRIK_ENV` is `development` or `test` |
| F-03 | Low | No limit on request body size | **Fixed for requests that declare a length** (limit 1 MB, answer 413). Requests sent in chunks without a length are not limited by MODRIK; put a size limit in the reverse proxy |
| F-04 | Low | `Strict-Transport-Security` and `Permissions-Policy` headers missing | **Fixed** (HSTS sent only over HTTPS) |
| F-05 | Low | `%` and `_` typed into a search box acted as wildcards | **Fixed**: escaped, so they match literally (scope rules were never bypassed) |
| F-06 | Low | A generated temporary password could, rarely, contain the username (a short username makes this likelier) and then be rejected by the password rules | **Fixed**: the generator excludes it |
| F-07 | Info | No `.gitignore`, so a future repository could include databases, backups or the dataset | **Fixed**: added |
| F-08 | Info | The test suite failed once in the first of six runs under coverage measurement; it did not reproduce in the five following runs (see section 6) | **Open**: cause not identified |
| F-09 | Info | Access logs contain request addresses, which include search words (for example a student's name) | **Accepted, documented**: protect logs like the database |
| F-10 | Info | Bandit unavailable for this Python version | **Accepted, documented** (section 3) |

## 5. Residual risks and limitations

- **No independent penetration test** and no formal accessibility audit were carried out.
- **Rate limiting only protects sign-in** (and the failure counters of change-password). Other endpoints are protected by authentication and authorization, not by throttling. The limiter and lockout counters live in one process, so run one worker.
- **No multi-factor authentication, no e-mail password reset** (an Administrator resets passwords).
- **The session cookie is persistent for up to 8 hours** in the browser; the server enforces idle and absolute expiry regardless.
- **SQLite file protection depends on the operating system.** Anyone who can read `data\modrik.db` or a backup can read password hashes and student details. Restrict folder permissions.
- **Backups are not encrypted.**
- **A restore also rewinds the audit log**, so the restore itself appears only in the command output and the safety copy.
- **Chunked request bodies are not size-limited** by MODRIK (F-03).
- **The password blocklist is short** and not a breach database.
- The browser tests were run in Microsoft Edge only.

## 6. Test stability

A full run of the suite failed once (one test) while measuring coverage, immediately after installing the measurement tool, and the failing test's name was not captured. It was not reproduced in five further runs under coverage. After the review's fixes, six consecutive plain runs were made: **all six passed (98 tests each)**; the record is in `phase8_review/stability_runs.txt`. The suite uses real clocks and real threads (the test client runs the server in a thread), so a timing-dependent test is the most likely explanation; this is a hypothesis, not a finding.

## 7. Hardening checklist for hosting

See section 7 of 01_INSTALLATION_AND_OPERATION.md.




