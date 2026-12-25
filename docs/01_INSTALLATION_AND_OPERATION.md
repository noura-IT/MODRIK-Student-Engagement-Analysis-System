# MODRIK: installation and operation guide

For the person who installs and runs MODRIK (usually the system administrator). It assumes Windows with PowerShell, which is what the project was built and tested on. Commands are given for the project folder, written here as `D:\MODRIK`.

## 1. What you need

| Item | Version used and tested | Notes |
|---|---|---|
| Python | 3.15.2 (also expected to work on 3.14) | Install from python.org; tick "Add python.exe to PATH" |
| The MODRIK folder | this repository | Copy it anywhere; paths below assume `D:\MODRIK` |
| The dataset | `Students Performance Dataset.csv` | The primary dataset used for the project. Keep it **outside** the MODRIK folder. Its SHA-256 must be `2AE5CDD58DAF9193B6E649044EB3642A25A69E64C032BB28CF11BB9EA48EB76E`; the import refuses any other file |
| A modern browser | Microsoft Edge (tested), Chrome or Firefox | No plug-ins needed |
| Git (recommended, not installed on the build machine) | any | Gives you a history of changes; a `.gitignore` is included so that databases, backups and the dataset are never committed |

No Node.js, Docker or database server is needed. MODRIK stores its data in one SQLite file.

## 2. First installation

Open PowerShell in the MODRIK folder.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

For development and running the tests, install `requirements-dev.txt` instead.

Create the database and load the data:

```powershell
.venv\Scripts\python.exe -m modrik.cli init-db
.venv\Scripts\python.exe -m modrik.cli import-dataset "D:\data\Students Performance Dataset.csv"
```

`init-db` creates `data\modrik.db`, applies every schema migration, and seeds the approved engagement settings (version 1) and the default permission matrix. `import-dataset` checks the file's fingerprint, validates all 5,000 rows, imports them in one step, computes every score, level and recommendation, and verifies the result. You should see 5,000 students, levels Low 502 / Medium 3,858 / High 640 and 4,344 recommendations (current concerns only). The import runs once; a second attempt is refused.

Create the first administrator:

```powershell
.venv\Scripts\python.exe -m modrik.cli create-user myadmin administrator "Your Name"
```

The command prints a **temporary password once**. Write it down; it cannot be shown again. Start the server:

```powershell
.venv\Scripts\python.exe -m modrik.cli serve
```

Open http://127.0.0.1:8000/app/ in a browser, sign in as `myadmin` with the temporary password, and choose a new password when asked (at least 12 characters, not common or predictable, not containing your username). Create the other staff accounts under **Users and assignments**, which also shows each new person's temporary password once.

Stop the server with Ctrl+C. The server runs as a single process; do not start several workers, because the login rate limit and lockout counters live in memory.

## 3. Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `MODRIK_ENV` | `production` | `production`, `development` or `test`. In production the API documentation is hidden and the development login header is impossible |
| `MODRIK_DATABASE_URL` | `sqlite:///<folder>/data/modrik.db` | Which database to use |
| `MODRIK_AUTH_MODE` | `session` | `dev_header` (no password, for tests only) is refused at start-up unless `MODRIK_ENV` is `development` or `test`. Never use it on a machine other people can reach |
| `MODRIK_COOKIE_SECURE` | `auto` | The session cookie gets the Secure flag whenever the request used HTTPS; `always` forces it |
| `MODRIK_TRUST_PROXY` | off | Set to `1` only behind a reverse proxy you control; then `X-Forwarded-Proto: https` is honoured |

Set them in PowerShell before starting, for example `$env:MODRIK_COOKIE_SECURE = "always"`.

## 4. Daily operation

- **Sign-in problems:** five wrong passwords lock an account for 15 minutes. An administrator can reset a password under **Users and assignments**; this signs the person out everywhere and creates a new temporary password.
- **Leaving staff:** deactivate the account; their open sessions end immediately.
- **Changing the formula, cutoffs or rules:** **Engagement settings**. Save a new version, use **Preview effect**, then activate. Activation recomputes every score and recommendation.
- **A lost administrator password:** if another administrator exists, they reset it. If not, create a new administrator with `create-user` as above, sign in, and reset or deactivate the old account.
- **Logs:** the server prints one line per request to its console. Passwords, session tokens, temporary passwords and request bodies are never logged (verified by test). Search words appear in the address of a search request and therefore in these lines; protect the log like the database.

## 5. Backup and restore (see also 07_DEPLOYMENT.md for scheduling and the deployment scripts)

```powershell
.venv\Scripts\python.exe -m modrik.cli backup                    # into data\backups (safe while the server runs)
.venv\Scripts\python.exe -m modrik.cli backup --out "E:\safe"    # or a folder of your choice
.venv\Scripts\python.exe -m modrik.cli verify-backup "data\backups\modrik-backup-....db"
.venv\Scripts\python.exe -m modrik.cli restore "data\backups\modrik-backup-....db"        # describes only, changes nothing
.venv\Scripts\python.exe -m modrik.cli restore "data\backups\modrik-backup-....db" --yes  # STOP THE SERVER FIRST
.venv\Scripts\python.exe -m modrik.cli prune-backups --dir "E:\safe" --keep-days 30        # delete old backups (the newest 3 are always kept)
.venv\Scripts\python.exe -m modrik.cli status                                              # read-only health report (exit code 0 = healthy)
```

Each backup has a manifest (`.json`) with its SHA-256, schema revision and row counts. A restore verifies all of this first; refuses a damaged, altered or newer-than-this-program backup; refuses while another program uses the database; keeps a safety copy of the current state (`modrik-pre-restore-*.db`, even if the current file is damaged); and upgrades an older backup to the current schema. To undo a restore, restore the safety copy.

Recommended routine: a backup before every upgrade and after every import or large change, plus a regular one (daily is sensible), and a copy of the backups to another disk or machine. The scripts in `deploy\` make this routine: `run_backup.ps1` (backup, verify, prune), `register_tasks.ps1` (a daily Windows task, with a `-DryRun` to see the commands first), `healthcheck.ps1`, `start_modrik.ps1` and `stop_modrik.ps1`. See 07_DEPLOYMENT.md.

Backups contain **everything**, including password hashes and student details. Protect them like the database. These commands support SQLite; a PostgreSQL deployment uses `pg_dump` and `pg_restore` instead.

## 6. Upgrading

1. Make a backup.
2. Replace the application files (keep `data\`).
3. `.venv\Scripts\python.exe -m pip install -r requirements.txt`
4. `.venv\Scripts\python.exe -m modrik.cli init-db` (applies new migrations; safe to repeat), then `.venv\Scripts\python.exe -m modrik.cli recompute` once after upgrading to migration 0004 so the stored recommendations pick up the new wording and routing.

**Upgrading to the Nov 2026 release (migration 0004).** Take a backup first (`python -m modrik.cli backup`), stop the server, run `pip install -r requirements.txt` (adds ReportLab for PDF reports), `init-db`, `recompute`, then start the server again. The migration deletes the old follow-up history (statuses, deadlines, events), keeps only the four concern types, resets the Instructor, Academic Advisor and Coordinator permissions to the new defaults (staff see only assigned students; the Administrator rows are removed because administrator access is fixed in code), clears the Coordinator's department (only the oldest active Coordinator stays active), and fixes the routing in every saved settings version. **Nobody is assigned automatically**, so Instructors and Advisors see no students until an administrator assigns them (Users and assignments, or a student's page).
5. Start the server and sign in. Run the tests if you have a development install (section 8).

## 7. Putting MODRIK on a network (checklist)

MODRIK is designed to be safe for a trusted internal network after the steps below. It has not been through an independent penetration test.

- [ ] Serve it only over **HTTPS**, through a reverse proxy you control (for example IIS, nginx or Caddy) with a valid certificate. Browsers will then keep the Secure flag on the session cookie, and MODRIK sends HSTS.
- [ ] Start MODRIK with `MODRIK_TRUST_PROXY=1` (so it knows the proxy used HTTPS) and keep `MODRIK_ENV=production`. The server listens on 127.0.0.1 by default; leave it there and let only the proxy reach it.
- [ ] Do not expose the port directly. Block it in the firewall except for the proxy.
- [ ] Restrict who can read `data\` and `data\backups\` (operating-system permissions). The database contains password hashes and student details.
- [ ] Schedule backups and test a restore at least once on a copy.
- [ ] Keep Python and the packages updated; run `pip install -r requirements.txt` after reading release notes, then the tests. `pip-audit` was run on the pinned versions with no known vulnerabilities at the time of the review (see 05_SECURITY.md).
- [ ] Remember that the sample data is synthetic. Before using MODRIK with real students, read 04_METHODOLOGY_AND_LIMITATIONS.md, check your institution's rules on student data, and have the formula, thresholds and recommendation wording reviewed by the people responsible for students.

## 8. Running the tests

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m unittest discover -s tests -t .          # 131 tests, about one minute
cd phase3_recommendation_engine ; python -m unittest test_engine      # 30 tests for the original engine record
```

The browser tests (`tests_browser`) need Playwright and Microsoft Edge, which are not in `requirements.txt`, and run only against a **copy** of the database:

```powershell
python -m pip install playwright
$env:MODRIK_DATABASE_URL = "sqlite:///D:/copies/demo_copy.db"
.venv\Scripts\python.exe tests_browser\prepare_demo_db.py          # creates four demo users with a PUBLIC test password
python tests_browser\run_browser_tests.py D:\copies\demo_copy.db D:\copies\screenshots
```

Never run `prepare_demo_db.py` against a real database: the script refuses paths that do not contain "demo" or "copy".

## 9. Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| "authentication required" everywhere | You are not signed in, or the session ended (30 minutes idle, 8 hours total). Sign in again |
| "invalid username or password" for a correct password | The account is locked (15 minutes), deactivated, or you are using the temporary password after it was already changed |
| "password change required" | A temporary password must be changed first: use the change-password form |
| Server will not start: "dev_header is not allowed in production" | `MODRIK_AUTH_MODE=dev_header` is set while `MODRIK_ENV` is production. Remove it |
| Port 8000 already in use | Another copy is running. Stop it or use `serve --port 8001` |
| `import-dataset` refuses the file | Wrong file (hash differs), the database already contains students, or a row is invalid; the message says which |
| "database is locked" or restore says the database is in use | The server (or another program) has the file open. Stop the server and try again |
| A browser shows a blank page | Open the browser's developer console; the page needs JavaScript, and the server must be reachable at `/app/` |


