# MODRIK: deployment and hosting

This guide covers running MODRIK somewhere other than a developer's command line. It separates clearly what was **tested** on the build machine from what is **written but untested**.

## 1. What was tested and what was not

| Item | Status |
|---|---|
| Fresh installation from zero on a clean copy (`tools\fresh_install_rehearsal.ps1`): venv, install, init, import, first administrator, start, HTTP use, backup, health check, restore drill, stop, full test suite | **Tested**: 10 of 10 steps passed, 102 tests in the clean copy |
| `deploy\start_modrik.ps1`, `stop_modrik.ps1`, `healthcheck.ps1`, `run_backup.ps1` | **Tested** on this machine (background start, duplicate-start refusal, stop, failing health check after stop, production guard, backup with verification and pruning, bad arguments refused) |
| `modrik.cli status`, `prune-backups` | **Tested** (automated tests) |
| `deploy\register_tasks.ps1` (scheduled tasks) | **Dry run and argument checks tested. Never actually registered**: the project owner did not provide a backup folder and retention period, so no scheduled task exists on the build machine |
| `deploy\Caddyfile.example`, `deploy\nginx.conf.example` (HTTPS proxy) | **Written, not tested**: no certificate, domain or proxy was available |
| PostgreSQL | **Not tested**; see section 7 |
| A university server or cloud host | **Not done**; only the checklist below |

## 2. Chosen target: a local deployment (Option A)

MODRIK runs on one machine, listens on `127.0.0.1` only, and is used from that machine's browser. Nothing is exposed to a network. This is what the project demonstration uses. Sections 6 and 8 describe what changes if you make it reachable by others.

## 3. Running MODRIK as a local service

Prerequisite: the installation in `01_INSTALLATION_AND_OPERATION.md` section 2 (venv, `init-db`, `import-dataset`, first administrator).

1. **Optional settings file.** Copy `deploy\production.env.example` to `deploy\production.env` and edit it. It is read by the scripts below and ignored by Git.
2. **Start.** From the project folder:
   ```powershell
   .\deploy\start_modrik.ps1                 # foreground, Ctrl+C to stop, output also in data\logs\modrik.log
   .\deploy\start_modrik.ps1 -Background     # hidden, process id kept in data\modrik.pid
   ```
   Before starting, the script checks that the database exists, is at the current schema and passes its integrity check, and refuses to start otherwise. It warns if no backup exists or no user exists, refuses the no-password development mode in production, warns if you bind to something other than localhost, rotates its logs at each start (10 MB, five files) and refuses a second copy.
3. **Check.** `.\deploy\healthcheck.ps1` prints PASS or FAIL for: database (schema, integrity), backup age, the server answering `/api/v1/health`, and free disk space. The exit code is the number of failed checks, so a scheduler or monitor can use it.
4. **Stop.** `.\deploy\stop_modrik.ps1` (ends the background server and its child processes).
5. **Open** http://127.0.0.1:8000/app/ and sign in.

## 4. Backups

Backups are the only protection against a failed disk, a mistaken edit or an attack, so decide on them before anyone relies on the system.

```powershell
.\deploy\run_backup.ps1 -OutDir "E:\modrik-backups" -KeepDays 30      # backup + verify + prune old ones, log in data\logs\backup.log
```

`run_backup.ps1` makes a backup, **verifies it**, removes regular backups older than `KeepDays` (always keeping the newest three, and never touching `pre-restore` safety copies), and exits non-zero on any failure. Use a **different drive or machine** for `OutDir`.

**Scheduling** (not registered on the build machine):

```powershell
.\deploy\register_tasks.ps1 -BackupDir "E:\modrik-backups" -KeepDays 30 -BackupTime 02:00 -DryRun    # shows the exact commands
.\deploy\register_tasks.ps1 -BackupDir "E:\modrik-backups" -KeepDays 30 -BackupTime 02:00           # registers "MODRIK Backup"
.\deploy\register_tasks.ps1 ... -StartAtLogon                                                       # also starts MODRIK at sign-in
.\deploy\unregister_tasks.ps1                                                                       # removes both tasks
```

The tasks run as the signed-in user, only while that user is signed in, and store no password. A machine that must back up while nobody is signed in needs a different arrangement (a Windows service account), which is outside what was tested. After registering, check the first run: `schtasks /Query /TN "MODRIK Backup" /V` and `data\logs\backup.log`. Also add `healthcheck.ps1` to a monitor or a task so a missing backup is noticed.

**Restore drill.** At least once, and after every change of procedure, rehearse a restore on a copy: back up, damage a copy, `restore ... --yes`, compare. `tools\fresh_install_rehearsal.ps1` does exactly this in step 9. A backup that has never been restored is an assumption.

## 5. Logs and privacy

| Log | Where | Contents |
|---|---|---|
| Server | `data\logs\modrik.log` (rotated at 10 MB, five old files kept) | One line per request (method, address, status). The address includes **search words**, for example a student's name. Never passwords, tokens, bodies or temporary passwords (checked against real logs) |
| Backup | `data\logs\backup.log` (rotated at 2 MB) | Time, result, file, counts |
| Audit | in the database | Important actions; see the Audit log screen |

Restrict read access to `data\` and delete old rotated logs when they are no longer needed.

## 6. Making MODRIK reachable by others (untested here)

1. **HTTPS is mandatory.** Put a reverse proxy in front: `deploy\Caddyfile.example` (Caddy obtains certificates automatically for a real domain) or `deploy\nginx.conf.example`. They add a body-size limit that also covers chunked uploads, an extra throttle on sign-in, forward the scheme, and rotate access logs. **They are untested examples:** review them with whoever runs your network.
2. Keep MODRIK on `127.0.0.1` and start it with `MODRIK_TRUST_PROXY=1` (so the Secure cookie flag and HSTS work behind the proxy). Block the MODRIK port in the firewall from everything except the proxy.
3. Keep `MODRIK_ENV=production`. Check after deploying: `/api/docs` must answer 404; the cookie must show `Secure` in the browser's developer tools; HTTP must redirect to HTTPS.
4. File permissions: only the account that runs MODRIK (and administrators) may read `data\` and the backup folder.
5. Run the health check from a monitor and alert on failures.
6. Run **one** server process. The sign-in rate limit and lockout counters are in memory.
7. Complete the checklist in section 8 and read `05_SECURITY.md` (residual risks).

## 7. Other databases and hosts (not done)

- **PostgreSQL.** The schema was written without SQLite-specific features and Alembic manages it, so `MODRIK_DATABASE_URL=postgresql+psycopg://...` with a PostgreSQL driver installed should work for a **new** installation (`init-db`, `import-dataset`). This was **not tested**. There is no tool for moving an existing SQLite database to PostgreSQL. The MODRIK backup commands refuse non-SQLite databases; use `pg_dump` and `pg_restore` instead.
- **Cloud.** Not done. If you choose it: use a managed service with HTTPS, keep the database on private storage, set up backups to a separate location, use the proxy examples as a starting point, and treat the sample data as still sensitive in structure (it looks like student data). Real student data in any shared host needs your institution's approval first.
- **Containers.** Docker is not installed on the build machine and no container files are provided.

## 8. Go-live checklist

- [ ] The dataset is the intended one (the import checks the hash), or real data has been through your institution's approval, and the methodology limits (`04_METHODOLOGY_AND_LIMITATIONS.md`) have been read by the people who will use the scores.
- [ ] First administrator created, temporary password changed; staff accounts created with the right role, department and assignments.
- [ ] `MODRIK_ENV=production`; no `MODRIK_AUTH_MODE` set.
- [ ] HTTPS in place (if reachable by others); `/api/docs` returns 404; cookie has `Secure`.
- [ ] `healthcheck.ps1` passes; a backup exists, verifies, and sits on another drive or machine.
- [ ] A restore drill has been done on a copy.
- [ ] Backup task registered and its first run checked (or another scheduler is in place).
- [ ] Logs and `data\` restricted; log retention decided.
- [ ] Someone is named responsible for updates (`pip-audit` regularly, Python and package updates, then the tests) and for the incident steps below.
- [ ] Staff know that scores are prompts for a conversation, not decisions.

## 9. If something goes wrong

**The server will not start.** Read the message (the start script explains database, schema and settings problems); run `.\deploy\healthcheck.ps1 -SkipServer`; see the troubleshooting table in `01_INSTALLATION_AND_OPERATION.md`.

**Data looks wrong or was damaged.** Stop the server. Make a copy of `data\modrik.db` as evidence. `modrik.cli verify-backup` the newest backup, then `restore` it (a safety copy of the current state is made first). Start, run the health check, and check the audit log for what happened.

**You suspect someone had unauthorised access.** Stop the server and block access. Keep the logs and the database as they are (copy them). Review the Audit log for sign-ins, failures, lockouts, permission and account changes, exports. Restore from a backup made before the suspected time. Reset every user's password (Users and assignments), review accounts and permissions, and find and close the cause before reopening. Tell whoever is responsible for student data protection at your institution.

**A lost administrator password.** See the troubleshooting table in `01_INSTALLATION_AND_OPERATION.md`.

## 10. Re-running the rehearsal

```powershell
.\tools\fresh_install_rehearsal.ps1 -Dataset "D:\data\Students Performance Dataset.csv"
```

It copies the project to a temporary folder, builds everything from zero, and removes the folder afterwards (`-KeepFolder` keeps it). Run it after any change to the installation steps or the scripts. The log of the run made for this project is `phase9_deployment/rehearsal_log.txt`.

