# MODRIK: project overview

## What MODRIK is
MODRIK (the Student Engagement Analysis System) is a web application for university staff. It turns three measurable things that universities already record (**attendance**, **academic grades** and **weekly study hours**) into one explained measure, the **Engagement Percentage**, classifies every student as **Low, Medium or High** engagement, and tells the right staff member which students need attention and why. Each person sees only the students and the data that belong to their role.

## What it does, in one picture
```
Dataset (5,000 students) --import--> database
        |
        v
Scoring:  Engagement Percentage = 0.40 x Attendance + 0.40 x Total Grade + 0.20 x Study Commitment
          Level: Low < 60  |  Medium 60 to < 80  |  High >= 80
        |
        v
Concerns: attendance, academic grades, study commitment or the percentage below 60
        |--> academic concern  -> the student's Academic Advisor
        |--> all other concerns -> the student's Instructor
        v
Screens, dashboards, recommendations, PDF reports (each role sees only what it is allowed to)
```

## The four roles
| Role | What the person does in MODRIK | Sees |
|---|---|---|
| **Administrator** | Runs the system: accounts, who is responsible for which students, permissions, settings, data corrections, audit | Everything (fixed full access, independent of the permission table) |
| **Instructor** | Follows attendance, study and engagement of assigned students | Their assigned students only: Engagement Percentage, grades, attendance, study commitment; their recommendations |
| **Academic Advisor** | Follows the grades of assigned students | Their assigned students only: the six grade components and Total Grade; academic recommendations. Never attendance, study or Engagement Percentage |
| **Coordinator** (one for the whole university) | Follows university-wide numbers | Statistics and department comparisons only. Never an individual student or name |

## The pages (16 screens)
Before sign-in: **Sign-in** and the **forced password change** at first login.

After sign-in (14 screens; the menu shows only the pages a role may use):

| # | Page | Who | What it shows or does |
|---|---|---|---|
| 1 | University overview / University dashboard | Administrator, Coordinator | Totals, students with concerns, concerns by type, level shares, score distribution, department comparison |
| 2 | Department | Administrator, Coordinator | The same figures for one department |
| 3 | Students (My Students for staff) | Administrator, Instructor, Advisor | Searchable, sortable list; the search finds partial names and IDs, with or without the S, tolerates small typos and suggests matches as you type |
| 4 | Student profile | same | Header with key figures, current recommendations, grade table with department averages, engagement details, student information (e-mail shown for information only); the administrator also sees who is responsible and can correct the record |
| 5 | Recommendations | Administrator, Instructor, Advisor | Current concerns with reason, suggested action, responsible role, **Open student** and **Generate PDF** (the report opens in a viewer inside MODRIK) |
| 6 | Users and assignments | Administrator | Create and edit accounts, reset passwords, assign students to staff (by ID or whole department) |
| 7 | Roles and permissions | Administrator | Edit what the three configurable roles may do, within fixed limits; individual grants |
| 8 | Engagement settings | Administrator | Formula weights, cutoffs, thresholds as versions: preview, save, activate |
| 9 | Audit log | Administrator | Every important action |
| 10 | Login History | Administrator | Every sign-in attempt: successful, failed, locked out |
| 11 | Logout History | Administrator | Every sign-out |
| 12 | Dataset Update | Administrator | Export the results (CSV), recompute everything, how the dataset is imported |
| 13 | About | everyone | What MODRIK is, its purpose, the calculation with components and weights, the levels and what they mean, limits of the method |
| 14 | My account | everyone | Own details and password change |

Menu size per role: Administrator 13 entries, Instructor 4, Academic Advisor 4, Coordinator 4. **Sign out** is at the bottom-left of the sidebar for every role, under the official MODRIK logo.

## How it works inside
- **Back end:** Python with FastAPI. A framework-free `core` holds the one implementation of the formula and the concern rules. `services` check the caller's role, scope and visible fields on every call. A REST API of 43 endpoints sits on top.
- **Database:** SQLite (13 tables), changed only through four migrations. The Engagement Percentage is stored in `engagement_scores`; recommendations hold current concerns only (no statuses or deadlines).
- **Front end:** plain HTML, CSS and JavaScript (no framework), SVG charts, strict Content-Security-Policy.
- **Security:** bcrypt passwords of at least 12 characters, server-side sessions, lockout after 5 failures, idle and absolute session limits, request-header protection, audit log, deny-by-default permissions, outside-of-scope students look non-existent.
- **Reports:** PDF reports are built on request with ReportLab from permitted data only, drawn inside the page by the bundled PDF.js library (so browser extensions such as download managers cannot interfere), never stored, and logged.
- **Operations:** PowerShell scripts to start, stop, health-check and back up; verified backup and restore.

## Results on the 5,000-student dataset
502 Low (10.0%), 3,858 Medium (77.2%), 640 High (12.8%); 4,344 current concerns for 3,190 students (973 attendance, 279 academic, 2,590 study, 502 low percentage).

## Quality
131 automated tests (plus 30 engine tests) cover the scoring, the rules, permissions for every route and role, search, PDF content, backup and restore, security hardening and end-to-end journeys. The Engagement calculation file is guarded by a test that checks it byte for byte.

## Limits to remember
The dataset appears synthetic; the Engagement Percentage is MODRIK's own index, not a validated measure of real engagement; each student has a single value per grade (no history or trends); study hours are self-reported; the system runs locally and was not tested on a server or with PostgreSQL. See `04_METHODOLOGY_AND_LIMITATIONS.md`.

## Where to read more
`01` installation and operation, `02` user guide, `03` technical documentation, `04` methodology, `05` security, `06` decision log, `07` deployment, plus the generated `API_REFERENCE.md` and `PERMISSION_MATRIX.md`.
