# MODRIK Phase 5: Authentication and the Four User Roles, implementation report

Status: implemented and tested; awaiting project-owner review. Phase 6 (frontend and dashboards) has not started.

## Decisions implemented (all eight approved as recommended)
Server-side sessions in an HttpOnly cookie; bcrypt (cost 12); passwords of at least 12 characters with a common/predictable check (also max 72 bytes, no username inside); lockout after 5 failures for 15 minutes with one generic error for every failure type and a per-address login rate limit (20 per 5 minutes); sessions expire after 30 minutes idle or 8 hours absolute; first administrator and every new account get a one-time temporary password and must change it at first login; no e-mail reset, Administrator reset only; the development header is impossible in production.

## Your six security requirements
1. **Secure cookie flag over HTTPS:** set when the request is HTTPS, when `MODRIK_COOKIE_SECURE=always`, or when a trusted proxy reports HTTPS (`MODRIK_TRUST_PROXY=1`); not set (and the proxy header ignored) otherwise. Tested for all four cases.
2. **Sessions revoked on deactivation and password change:** also on administrator reset and logout. Tested with two simultaneous sessions; replaying an old token returns 401.
3. **No plaintext passwords or tokens stored:** passwords as bcrypt hashes; sessions as SHA-256 of the token. A test reads the raw database file and finds neither the password nor the token. Temporary passwords are returned once and never stored or logged.
4. **Backend authorization tests for all four roles and every endpoint group:** `tests/test_authorization_matrix.py` calls every API route as each role and anonymously and compares with the approved boundaries, including row scope (assigned students), column rules (advisor sees no attendance, instructor no study hours) and department scope. A coverage test fails if any route in the OpenAPI document lacks a case. A mutation check (weakening three permissions in memory) made the suite fail, so the tests do detect broken boundaries.
5. **Development header impossible in production:** `MODRIK_ENV` defaults to production; `Settings` raises for `dev_header` unless the environment is development or test, so the server will not start (verified by running `serve` with `MODRIK_AUTH_MODE=dev_header`). In session mode the header is ignored (401).
6. **Approved requirements preserved:** exactly four roles (a fifth is rejected with 422), the Phase 4 permission matrix unchanged, deny by default, Coordinators receive aggregates of their own department only, Advisors get no attendance by default.

## Added beyond the six (standard hardening)
CSRF defence (SameSite=Strict plus required `X-Requested-With: modrik` header on every state-changing API call), no CORS, security headers (`nosniff`, `X-Frame-Options: DENY`, `no-store`, `no-referrer`), `/me` returning the role's permissions and menu entries for the Phase 6 frontend (empty menu while a password change is pending), audit entries for login success, failure, lockout, logout, password change and reset.

## Files
New: `modrik/security/passwords.py`, `modrik/services/auth.py`, `modrik/api/routers/auth.py`, `modrik/schemas/auth.py`, migration `0002`, `tests/test_auth.py`, `tests/test_authorization_matrix.py`, this report.
Modified: `modrik/config.py` (environment, cookie settings, production guard), `modrik/db/models.py` (sessions table, login fields), `modrik/api/deps.py`, `modrik/api/app.py`, `modrik/api/routers/health.py`, `modrik/api/routers/users.py`, `modrik/schemas/admin.py`, `modrik/services/users.py`, `modrik/services/errors.py`, `modrik/cli.py`, `tests/support.py`, `tests/__init__.py`, `tests/test_api_and_import.py`, `requirements.txt`, `README.md`.

## Actual results
- Full suite: **57 tests, 0 failures** (28 from Phase 4, 29 new: login, cookies, lockout, rate limit, expiry, revocation, password rules, first-login flow, CSRF, production guard, role matrix). Phase 3 suite through its re-exports still passes.
- Live smoke test over real HTTP on a copy of the real database (production defaults): anonymous 401; dev header ignored 401; login with temporary password sets `HttpOnly; SameSite=strict` cookie and flags must-change; students blocked with 403 until the change; weak password 422; change revokes the session; new login shows the administrator menu; 5,000 students and levels 502 / 3,858 / 640 with 5,596 recommendations served; request without CSRF header 403; logout invalidates the session.
- The real database `data/modrik.db` was migrated to revision 0002 (backup `data/modrik.pre-phase5.db`); integrity ok, 5,000 students intact. **It contains no user accounts**: create the first administrator with `python -m modrik.cli create-user <name> administrator "<full name>"` (the smoke test used a copy).

## Limitations
- The rate limiter and lockout counters live in one server process (fine for the single-worker design; a multi-worker or multi-server deployment needs a shared store).
- No e-mail reset, no multi-factor authentication, no per-user session list, and no automatic purge of expired session rows (they are harmless but accumulate).
- Passwords are checked against a short built-in blocklist, not a breach database.
- The Secure flag needs HTTPS to matter; HTTPS itself is arranged at hosting time (Phase 9). Until then, use MODRIK only on a trusted machine.
- Git is still not installed, so there is no version history of the project.
- Temporary password is returned by the API to the administrator and printed by the CLI; the administrator must pass it to the user over a safe channel.
- Interactive screens (login page, dashboards) do not exist yet; they belong to Phase 6.
