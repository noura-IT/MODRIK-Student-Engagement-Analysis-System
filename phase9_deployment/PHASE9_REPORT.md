# MODRIK Phase 9: deployment and hosting, report

Status: complete for the approved scope (a local deployment, scripts, documentation and a rehearsal); awaiting project-owner review. This is the last planned phase.

## Approved plan (as recommended)
Option A (local demonstration on this machine), scripts and documents, a fresh-install rehearsal on a temporary copy, SQLite, and scheduled tasks **only if** a backup folder and retention period were supplied. They were not, so **no scheduled task was registered and nothing on Windows outside the project folder was changed.**

## Delivered
| Item | Purpose | Tested? |
|---|---|---|
| `deploy/start_modrik.ps1`, `stop_modrik.ps1` | Start (foreground or hidden background) after checking database, schema, integrity and settings; refuse a second copy and the development login mode in production; rotate logs | Yes |
| `deploy/healthcheck.ps1` | PASS/FAIL for database, backup age, server answer, disk space; exit code = number of failures | Yes |
| `deploy/run_backup.ps1` | Backup, verify, prune old backups (newest 3 always kept), log; non-zero exit on failure | Yes |
| `deploy/register_tasks.ps1`, `unregister_tasks.ps1` | Daily backup task and optional start-at-sign-in | Dry run and argument checks only; **not registered** |
| `modrik.cli status` and `prune-backups` | The read-only health report and retention used by the scripts | Yes: 4 new automated tests |
| `deploy/production.env.example` | Settings template | Read by the scripts (tested with a test file) |
| `deploy/Caddyfile.example`, `nginx.conf.example` | HTTPS reverse-proxy examples with body limit, sign-in throttle, forwarded scheme, log rotation | **Written, not tested** |
| `tools/fresh_install_rehearsal.ps1` + `tools/rehearsal_http.py` | Rebuild everything from zero on a temporary copy and use it | Yes |
| `docs/07_DEPLOYMENT.md` | Local service, backups, logs and privacy, network checklist, other databases and hosts, go-live checklist, incident steps | Documentation |
| `.gitignore` additions | Runtime logs, pid file and `deploy/production.env` never committed | |

## Fresh-install rehearsal: result
Ten steps on a clean copy: venv and install; `init-db`; import (5,000 students, 502 / 3,858 / 640, 5,596 recommendations, verified); first administrator; start with the deploy script; HTTP use (interface page with strict CSP, anonymous refused, API docs hidden in production, temporary-password login, forced change, old session ended, statistics, student list, How MODRIK works, sign-out); backup script and health check; stop and a restore drill (database damaged, restore, compared); and the whole test suite (**102 tests, OK**). **10 of 10 steps passed** on the final run; the full log is `phase9_deployment/rehearsal_log.txt`.

## Problems the rehearsal and testing found, and fixed
1. **`$PSScriptRoot` default parameters failed in Windows PowerShell 5.1.** `start_modrik.ps1`, `healthcheck.ps1` and `run_backup.ps1` crashed when `-EnvFile` was not given (my first tests always passed it). Fixed: the default is now computed inside the script. A fresh rehearsal run caught this; without it, the scripts would have failed on first real use.
2. **A background-started server kept the caller's pipe open**, so a calling script could hang until the server ended. Fixed: the hidden background process is started through the shell; the stop script ends the whole process tree.
3. **The rehearsal script itself** treated normal progress text from native tools as errors and did not check the exit codes of the scripts it called; both fixed so it can neither fail falsely nor pass falsely.

## Test results
- **102 tests, 0 failures** (98 plus 4 for `status` and `prune-backups`); coverage 92% of statements; Phase 3 engine record 30 tests, 0 failures.
- Real-browser tests (174 checks) were not re-run, because no interface or API code changed in this phase.
- Approved inputs unchanged: dataset hash `2AE5CDD5…EB76E`, v1 scores hash `AF72F719…EF450`. The real database was only read (backup-related checks on copies). No test servers left running; temporary rehearsal folders deleted.

## Files
New: `deploy/` (10 files), `tools/fresh_install_rehearsal.ps1`, `tools/rehearsal_http.py`, `tests/test_deploy_commands.py`, `docs/07_DEPLOYMENT.md`, `phase9_deployment/` (this report and the rehearsal log).
Modified: `modrik/backup.py` (newest backup, pruning), `modrik/cli.py` (`status`, `prune-backups`), `.gitignore`, `README.md`, `docs/01_INSTALLATION_AND_OPERATION.md`, `03`, `05`, `06`, `FINAL_PROJECT_REPORT.md` (counts and references).

## Limitations
- **Nothing is hosted.** The system runs locally; no network, cloud or university server was involved, and the HTTPS proxy files are untested examples.
- **No scheduled task exists.** Until you give me a folder and a retention period (or register it yourself), backups are manual. The scripts are ready.
- **Start-at-sign-in and the daily task run only while a user is signed in**, by design (no stored password); unattended servers need a service account arrangement that was not tested.
- **PostgreSQL, containers and cloud were not tested.**
- The scripts were tested on Windows PowerShell 5.1 on one machine.
- Still: Git is not installed, the real database has no user accounts, and the unexplained intermittent test failure from Phase 8 (F-08) has not recurred but is not explained.
- The data is synthetic and the score is not a validated measure of engagement; deployment does not change that.
