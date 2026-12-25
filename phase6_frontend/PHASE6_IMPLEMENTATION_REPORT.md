# MODRIK Phase 6: Dashboard and Frontend, implementation report

Status: implemented and tested; awaiting project-owner review. Phase 7 (system integration) has not started.

## Permission correction applied (project owner)
- **Academic Advisors: grades only.** No attendance, no study hours, and no Engagement Score or Level (those are composites that include attendance and study hours). They see only the *academic* recommendation, worded without any other data.
- **Instructors: grades and attendance only.** No study hours, no Engagement Score or Level. They see only the attendance and academic recommendations.
- **Department Coordinators: aggregated statistics for their own department only**, no individual student records (unchanged, now also verified in a real browser).
- **Administrators: system-wide, per the approved matrix.**
- Enforced in the backend, not just the screens: a recommendation is visible only if the role is a target of its rule *and* may view the data behind it (attendance rule needs attendance access, academic rule needs grade access, study rule needs study access, every overall rule needs score access). Applies to lists, details, transitions, assignments, the worklist and the "has follow-ups" filter. Migration `0003` updates the stored matrix (only rows still at the old default).
- This changes the earlier Phase 3/4 defaults (advisors and instructors previously saw the Engagement Score and, for advisors, study hours and overall recommendations). The Administrator can widen it again under Roles and permissions.

## Screens built (static HTML, CSS and JavaScript modules served by FastAPI; no build step, no third-party code)
- Sign-in, forced password change (temporary passwords), My account.
- **Administrator:** University overview (level counts, distribution histogram with the 60/80 cutoffs, recommendations by type and priority, department comparison); Department dashboard (any department); Students (search, filters, sorting, paging) and Student detail (identity, academic breakdown, engagement breakdown, recommendations with follow-up actions, change history, record editing with a mandatory audit trail); Recommendations worklist; Users and assignments (create with one-time temporary password, edit, deactivate, reset, assign students); Roles and permissions (matrix editor and expiring per-user grants); **Engagement settings** (weights, cutoffs, thresholds, routing; **Preview effect** on all 5,000 students before saving; versioned save; activate with recompute); Audit log; Import and export.
- **Instructor and Academic Advisor:** My students, student detail (only the fields the role may see), recommendation worklist, and follow-up actions (acknowledge, start, resolve, dismiss with a required note).
- **Department Coordinator:** one Department dashboard, aggregated only.
- Honesty banner (levels are positions on MODRIK's index, not validated measurements; data appears synthetic) on every screen that shows scores or levels.
- Responsive: tables turn into cards on phones, menu collapses, no horizontal overflow at 390 px width. Plain "MODRIK" wordmark; light theme built on CSS variables so a dark theme can be added later. Hand-written SVG charts.

## New backend pieces (needed by the screens)
`GET /recommendations` (role-scoped worklist), `POST /configurations/preview` (in-memory effect of proposed settings, nothing written), score histogram and level definition in the statistics responses, static serving at `/app/` with a strict Content-Security-Policy (no inline scripts or styles, no external hosts).

## Files
New: `modrik/web/` (index.html, css/app.css, js/app.js, api.js, ui.js, charts.js, views/: account, overview, department, stats, students, recommendations, users, permissions, settings, audit, data), `modrik/db/migrations/versions/0003_phase6_permission_correction.py`, `tests/test_frontend_static.py`, `tests_browser/run_browser_tests.py`, `tests_browser/prepare_demo_db.py`, `phase6_frontend/` (this report and 33 screenshots).
Modified: `modrik/security/permissions.py` (corrected matrix), `modrik/services/recommendations.py` (visibility rule, worklist), `students.py`, `configuration.py` (preview), `statistics.py` (histogram, level definition), `modrik/api/app.py` (static files, CSP), routers for recommendations and configurations, `schemas/admin.py`, and the existing tests updated to the corrected policy.

## Actual test results
- **Backend and static-interface suite: 65 tests, 0 failures** (57 earlier tests updated to the corrected policy, plus 8 new checks that the page has strict CSP, no inline code, no HTML built from data, no external resources, and path traversal is refused). The authorization matrix test now also covers the two new endpoints and checks that advisors and instructors cannot read forbidden recommendations even by id. Phase 3 suite: 30 tests, 0 failures.
- **Browser tests in Microsoft Edge (Playwright) against the real server on a copy of the real database: 142 checks, 0 failures.** For all four roles at desktop (1366 px) and phone (390 px) width: sign-in, every screen loads, menu matches the role, advisor screens contain none of the words attendance, study, engagement or level, instructor screens none of study, engagement or level, coordinator screens show no student ids or names, a coordinator typing a student URL is sent back to the dashboard and gets 403 from the API for students and for another department, no console errors, no horizontal overflow, every control labelled, dismiss requires a note, creating a user shows the temporary password once, the forced password change works (weak password refused), the settings preview shows level changes, and the audit log records the account creation.
- Screenshots are in `phase6_frontend/screenshots/`.

## Limitations
- Not tested with a screen reader; accessibility was checked structurally (labels, headings, focus styles, keyboard-usable dialogs, colour plus text for levels), not by an assistive-technology audit or a formal contrast tool.
- Tested in Microsoft Edge (Chromium) only; no Firefox or Safari run.
- No dark theme, no second language, no logo (plain wordmark, as approved).
- Charts are simple (bars, stacked bars, histogram); no per-student trend because the dataset has no time dimension.
- The Coordinator's department statistics include aggregate means of all three dimensions and counts by recommendation type (aggregates only; say if the study mean or STUDY_LOW counts should be hidden from them).
- Importing the dataset is deliberately command-line only; the screen explains this.
- Git is still not installed, so there is no version history.
- The browser test script needs Playwright and Edge, which are not part of `requirements.txt`; it runs only on a copy of the database (the preparation script refuses other paths).
- Real database: migrated to revision 0003 (backup `data/modrik.pre-phase6.db`), still no user accounts.
