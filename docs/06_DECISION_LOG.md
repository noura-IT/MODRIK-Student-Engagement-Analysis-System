# MODRIK: decision log

Every project decision approved by the project owner, in order, with the reason where the project record gives one. Nothing here was changed silently: where a later decision replaced an earlier one, both are shown.

## Stage 1: dataset audit

| # | Decision | Notes |
|---|---|---|
| 1.1 | Use `Students Performance Dataset.csv` as the only base dataset; the "Biased" file is out of scope | The biased file's grades are statistically unrelated to its components |
| 1.2 | Keep Participation_Score at 0–100 as stored | The data dictionary says 0–10; the discrepancy is documented |
| 1.3 | Keep: Student_ID, Department, Attendance, six components, Total_Score, Grade, Study_Hours_per_Week | |
| 1.4 | Display only: First_Name, Last_Name, Email, Internet_Access_at_Home | Never used in analysis, scoring or models |
| 1.5 | Exclude: Gender, Age, Extracurricular_Activities, Parent_Education_Level, Family_Income_Level, Stress_Level, Sleep_Hours_per_Night | Fairness, privacy and no measured effect |
| 1.6 | Total_Score and Grade retained; their analytical roles to be decided later | Grade is never used in scoring |

## Stage 2: the Engagement Percentage

| # | Decision | Notes |
|---|---|---|
| 2.1 | Three dimensions: Attendance, Academic Performance (Total_Score), Study Commitment (Study_Hours_per_Week) | Study hours judged a partial, weak indicator |
| 2.2 | Study Commitment = hours ÷ 30 × 100, capped at 100; 30 is a calculation reference, not an ideal | |
| 2.3 | First formula: equal weights (v1), full precision, round only for display | Kept as history; never overwritten |
| 2.4 | Percentile rank is not to be used | Owner instruction |
| 2.5 | After a comparison of three formulas, **weights 40% / 40% / 20%** with the current Study Commitment calculation | Replaces 2.3 as the live formula; v1 file kept |
| 2.6 | The database table of scores is the official store; an Administrator export produces the CSV on demand | Closes the "v2 file" question |

## Phase 1: engagement levels

| # | Decision | Notes |
|---|---|---|
| 3.1 | **Low < 60.00, Medium 60.00 to < 80.00, High ≥ 80.00** | Fixed numbers |
| 3.2 | Classify on the score rounded to two decimals; exactly 60.00 is Medium and exactly 80.00 is High | |
| 3.3 | Thresholds configurable by the Administrator later | Implemented as versioned configuration |
| 3.4 | Documentation must state that levels are positions on MODRIK's index, not validated measurements | Banner, About screen, this documentation |

## Phase 2: machine-learning experiments

| # | Decision | Notes |
|---|---|---|
| 4.1 | Test Decision Tree, Random Forest, SVM and K-Means on the primary dataset only | Done, with leakage controls |
| 4.2 | Levels are assigned by the formula and thresholds; no model in the decision path | Recommendation approved |
| 4.3 | No machine-learning model in the running system (Option A) | Confirmed in Phase 7 |

## Phase 3: recommendation engine

| # | Decision | Notes |
|---|---|---|
| 5.1 | Concern when a dimension score is below 60 on all three dimensions ("C1") | Strictly below |
| 5.2 | WATCH (margin 5, only when there is no concern) and POSITIVE on; escalate at two concerns; priority 1 to 4 | |
| 5.3 | Routing: attendance to Instructor; academic to Instructor and Advisor; study and overall to Advisor | **Narrowed by 8.2** below |
| 5.4 | Follow-up period 14 days; dismissal needs a note; automatic clearing on re-evaluation; weakest component named in academic explanations | |

## Phase 4: database and backend

| # | Decision | Notes |
|---|---|---|
| 6.1 | FastAPI + SQLAlchemy + Pydantic; SQLite with a PostgreSQL-compatible schema; Alembic; Python 3.15 | |
| 6.2 | Layout with the approved logic in `modrik/core` | |
| 6.3 | Data model as in the technical documentation; excluded columns never stored | |
| 6.4 | Permission matrix as the initial policy; Instructors edit grades only with an explicit grant; Coordinators' cross-department comparison only when granted | |

## Phase 5: authentication and roles

| # | Decision | Notes |
|---|---|---|
| 7.1 | Exactly four roles: Administrator, Instructor, Academic Advisor, Department Coordinator | |
| 7.2 | Server-side sessions in an HttpOnly cookie; bcrypt; 12-character passwords with common-password check; 5 failures lock for 15 minutes; 30 minutes idle / 8 hours absolute; temporary passwords with forced change; no e-mail reset; development header removed from normal operation | |
| 7.3 | Secure cookie flag over HTTPS; sessions revoked on deactivation and password change; no plaintext passwords or tokens stored; backend authorization tests for all roles and every endpoint group; development header impossible in production | |

## Phase 6: dashboard and frontend

| # | Decision | Notes |
|---|---|---|
| 8.1 | Static HTML, CSS and JavaScript served by FastAPI, no build step; hand-written SVG charts; light theme; plain MODRIK wordmark; responsive; honesty banner on score screens; Administrator settings screen with a preview before activation | |
| 8.2 | **Permission correction:** Advisors see grades only; Instructors grades and attendance only; neither sees study hours or the Engagement Percentage and level; Coordinators see aggregated statistics for their department only | Overrides parts of 5.3 and of the Phase 4 matrix; recommendations are now visible only to roles that may view the data behind them |

## Phase 7: integration

| # | Decision | Notes |
|---|---|---|
| 9.1 | No ML model in the running system | |
| 9.2 | "About" screen for all four roles, reading the active configuration | |
| 9.3 | Coordinators keep the study-commitment average and study-recommendation counts, as department aggregates only | |
| 9.4 | Documented and tested backup and restore commands | |

## Phase 8: testing, security and documentation

| # | Decision | Notes |
|---|---|---|
| 10.1 | Security review findings fixed without changing any approved requirement (see 05_SECURITY.md) | A failed-commit bug, hidden API docs in production, body-size limit, extra headers, literal search wildcards, temporary-password rule, `.gitignore` |

## Phase 9: deployment and hosting

| # | Decision | Notes |
|---|---|---|
| 11.1 | Target: a local deployment on this machine (Option A), with written-but-untested examples for a network server | No cloud accounts, purchases or publishing |
| 11.2 | SQLite stays; PostgreSQL only documented as an untested path | |
| 11.3 | Scheduled backup and start-at-sign-in scripts are provided but **not registered**, because no backup folder and retention period were given | `register_tasks.ps1` has a dry run |
| 11.4 | A fresh-install rehearsal on a temporary copy of the project proves the instructions | 10 of 10 steps passed; it also found and fixed a real script bug |
| 11.5 | No container files, since Docker is not installed | |

## Still open

- Whether Git will be installed to keep a version history (recommended).
- Real data, a real validation of the index, and an institutional review before any use with real students.
- Whether to register the scheduled backup task (needs a backup folder and a retention period) and where the system will really be hosted.

## Nov 2026: role responsibilities, simple recommendations and PDF reports (owner instruction)

| # | Decision | Note |
|---|---|---|
| 10.1 | The Administrator has fixed full access in code and is removed from the permission table; only Instructor, Academic Advisor and Coordinator are configurable | Replaces the lock-out guard on two permissions |
| 10.2 | Fixed role limits: the Advisor never sees attendance, study or Engagement Percentage; the Coordinator never sees students; only the Administrator manages users, assignments, settings, permissions, audit, data and student edits | Overrides parts of decision 8.2 (the Instructor now also sees study and Engagement Percentage) |
| 10.3 | One Coordinator for the whole university, with consolidated statistics and comparisons across all departments and no individual students or identities | Replaces the per-department Coordinator (6.4, 8.2, 9.3 wording) |
| 10.4 | Instructors and Advisors see only students assigned to them ("My Students"); assignment is managed in Users and assignments and on the student page, with no dates, terms or history; nobody is assigned automatically | The real database had been widened to all students by a manual edit; migration 0004 resets it |
| 10.5 | The follow-up workflow (status, deadline, assignee, events) is removed; a recommendation exists while its concern holds and disappears when it no longer applies | Replaces 5.4 (14-day period, dismissal note, tracking) |
| 10.6 | Only four concerns are stored: attendance, academic grades, study commitment, Engagement Percentage. Academic goes to the Advisor, the others to the Instructor. MULTI, WATCH and POSITIVE are not stored | "Assigned to the responsible staff member" is implemented as routing to the staff assigned to the student, not a per-recommendation assignee |
| 10.7 | PDF reports per recommendation (ReportLab), one focused report per concern type, built only from data the requesting role may see, generated on demand, audited | New dependency: reportlab (with pillow) |
| 10.8 | "Total Score" is shown as "Total Grade" everywhere in the interface and reports; the calculation, the stored field `total_score` and the API field names are unchanged. The A-F letter is shown as "Letter grade" | Presentation only; the Engagement Percentage formula is untouched |

## Nov 2026 (second revision): search, labels and navigation (owner instruction)

| # | Decision | Note |
|---|---|---|
| 11.1 | Student search is ranked and forgiving: partial names and IDs, with or without the S, any letter case, small spelling mistakes (including swapped letters), live suggestions while typing; only students and fields the user may see are searched | New `services/student_search.py`, `GET /students/search`; no database change |
| 11.2 | Navigation: Login History and Logout History pages (filtered views of the audit records), Dataset Update (was Import and export), About (was How MODRIK works, now a methodology page); the full Audit log remains | Presentation only |
| 11.3 | Sign out moved to the bottom-left of the sidebar | |
| 11.5 | The PDF report opens in a viewer inside MODRIK and is drawn on canvases by the bundled PDF.js 3.11.174 (Apache-2.0, files in `modrik/web/js/vendor`, SHA-256 checked by a test), not by the browser's own PDF viewer, because browser extensions (for example download managers) hook that viewer and broke it. The server sends the report inline; Print prints the drawn pages; "Open in a new tab" remains as a fallback | Policy `frame-src 'self' blob:` stays for that fallback; no database change |
| 11.4 | "Engagement Score" is displayed as "Engagement Percentage" everywhere users read it (screens, charts, recommendations, PDF reports, CSV header); stored and API field names (engagement_score) are unchanged | Display only: formula, weights, rounding and cutoffs are untouched (scoring.py is byte-identical) |

