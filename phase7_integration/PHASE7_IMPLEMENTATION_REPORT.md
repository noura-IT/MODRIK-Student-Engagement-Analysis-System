# MODRIK Phase 7: System Integration, implementation report

Status: implemented and tested; awaiting project-owner review. Phase 8 (testing, security review and final documentation) has not started.

## Order of work (as you required)
1. **Integration test plan first, on the unchanged system.** Nine end-to-end journeys were written and run before any product change. All passed on the first full run; **no conflict with any approved requirement was found**.
2. Then the four approved decisions were implemented.

## Integration journeys (`tests/test_integration_journeys.py`)
Run on a database built exactly like a real installation: Alembic migrations, first administrator with a temporary password, real login sessions, the real dataset imported through the API.
| # | Journey | What it proves |
|---|---|---|
| 1 | First run | temporary password, forced change, empty-system overview, import (5,000 students; 502 / 3,858 / 640; 5,596 recommendations), import refuses to run twice |
| 2 | Accounts and assignments | three staff accounts created and activated, 150 students assigned to the Instructor and the Advisor |
| 3 | Assignment to follow-up | Instructor sees only attendance and academic follow-ups, Advisor only academic ones; Advisor cannot open or act on an attendance follow-up even by id; events show who did what; final states cannot be changed; audit entries exist |
| 4 | Data correction | an attendance fix recomputes score, level and recommendations (equal to an independent calculation with the approved core module); the Instructor's attendance follow-up closes itself; history and audit written |
| 5 | Settings change | preview changes nothing; saved version inactive until activated; coordinator figures change and stay aggregate-only; reverting restores the original counts |
| 6 | Boundaries across every response | about 40 API responses per role scanned for forbidden keys and words (advisor: attendance, study, engagement, level; instructor: study, engagement, level); coordinator responses contain no student id or name |
| 6b | How MODRIK works | open to all four roles; follows the active configuration (changed weights and cutoffs appear, then revert) |
| 7 | Deactivation and lockout | an open session ends the moment the account is deactivated; five bad passwords lock; an administrator reset unlocks and ends the session |
| 8 | Data integrity | no foreign-key problems, one active follow-up per student and rule, every student has a score, all 5,000 scores and follow-ups equal an independent recomputation, dataset and v1 file hashes unchanged |
| 9 | Restart | a second server instance on the same database accepts the old session cookie; migrations at head |
| 10 | Backup and restore at full size | see below |

## Decisions implemented
1. **No machine-learning model in the running system.** Levels come only from the formula and thresholds. The Phase 2 experiments and conclusions are documented on the new screen.
2. **"How MODRIK works"**, open to all four roles: what is measured, the formula with the **active** weights and reference hours, the level cutoffs and boundary rule, a worked example (labelled as an invented student), how recommendations work, the limitations of the index, and the machine-learning findings with their numbers. New endpoint `GET /api/v1/about`; it returns method information only, never student data. The numbers update when an Administrator activates a new configuration (tested).
3. **Coordinator aggregates unchanged:** study-commitment mean and study-recommendation counts stay visible, for their department only, aggregated; verified again (journey 5 and 6, and 403 on every student endpoint).
4. **Backup and restore:** `backup`, `verify-backup`, `restore` commands (`modrik/backup.py`, `modrik/cli.py`), documented in the README.

## Backup and restore: how it works and what was verified
- **Backup** uses SQLite's online backup API (consistent, safe while the server runs; uncommitted writes elsewhere are not included), writes to a temporary file, checks integrity, then renames it into place with a manifest (`.json`: SHA-256, size, schema revision, row counts, time, version). Names never overwrite an earlier backup.
- **Verify** checks the SHA-256, SQLite integrity, foreign keys, that the schema revision is known to this program (refuses backups from a newer MODRIK), and that counts equal the manifest.
- **Restore** verifies first, then refuses if the database is in use, takes a safety copy of the current state (even if it is damaged or not a database at all, in which case the raw file is kept), writes a verified temporary copy and swaps it in, then upgrades an older backup to the current schema. `restore` without `--yes` changes nothing.
- **Tests (13):** manifest and hash; backup while another connection has an uncommitted write; round trip back to the backed-up state and forward again through the safety copy; restore into a missing path; tampered file refused with live data untouched; missing or altered manifest refused; newer-schema backup refused; locked database refused; destroyed (garbage) database recovered with the old file kept; non-SQLite refused; the three CLI commands including the dry run and a restore of a 0001-schema backup that upgrades to head; and at full size (5,000 students) a restore into a new location and over a deliberately damaged live database, with a checksum of all scores and follow-ups equal to the original and the old session cookie working afterwards.
- **Drill on a copy of the real database** with the real commands: backup (5,000 students, 5,596 recommendations, SHA-256 `9BABD6C1…FC86D1`), verify OK, dry-run restore changed nothing, then the copy was damaged (all follow-ups deleted, S1000 attendance set to 1, every level set to Low) and restored: 5,596 recommendations, attendance 97.36, 502 Low students, integrity ok, 0 foreign-key problems, safety copy created next to the copy.
- **Problems found and fixed while building it:** a damaged live database would have blocked its own safety backup, and a file that is not a database would have crashed the lock check (both fixed and tested); command-line commands now release the database file on exit (it blocked restores on Windows when run inside one process); my own test runs initially wrote safety copies into the real `data/backups` folder, so the default backup folder is now always next to the database in use, and I deleted those test files (only the real backup `modrik-backup-20261116-055218.db` remains there).

## Files
New: `modrik/backup.py`, `modrik/services/about.py`, `modrik/api/routers/about.py`, `modrik/web/js/views/about.js`, `tests/test_integration_journeys.py`, `tests/test_backup_restore.py`, `phase7_integration/` (this report, 6 About screenshots), and a real backup in `data/backups/`.
Modified: `modrik/cli.py` (backup commands, engine release), `modrik/api/app.py` (about router), `modrik/web/js/app.js` (menu entry and route), `tests/test_authorization_matrix.py` (About endpoint), `tests_browser/run_browser_tests.py` (About screen, menus), `README.md`.

## Test results
- **Whole suite: 88 tests, 0 failures** (65 earlier + 10 journeys + 13 backup and restore). Phase 3 suite: 30 tests, 0 failures.
- **Real-browser tests (Edge, all four roles, desktop and phone): 166 checks, 0 failures**, including the new screen: advisor and instructor menus gain "How MODRIK works", no console errors, no overflow, all controls labelled.

## Limitations
- The backup commands support SQLite only; hosting on PostgreSQL (Phase 9) needs `pg_dump` and `pg_restore`.
- Restore must be run with the server stopped; the command detects most in-use cases but the operating system is the final guard.
- Backups are not encrypted and contain password hashes and student details; scheduling and off-machine copies are the operator's job. No automatic retention or scheduled backups.
- A backup records the moment it was taken; recent changes after it are lost by a restore (the safety copy keeps them).
- The audit log is part of the database, so a restore also rewinds it; the restore itself is therefore not logged in the audit table (the command output and the safety copy are the record).
- The How MODRIK works screen shows the same method statements to every role, including the description of how much each dimension drives the score; it contains no student data. Tell me if any role should not see that paragraph.
- Instructor and Advisor screens still cannot show Engagement Scores, by design (Phase 6 correction).
- Git is still not installed. The real database still has no user accounts.
