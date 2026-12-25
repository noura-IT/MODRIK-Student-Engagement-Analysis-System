# MODRIK: a student engagement analysis system

**Final project report**

> **Update, November 2026 (owner instruction, applied after this report was written).** Four things below are superseded; the rest of the report still stands. (1) **Roles:** the Administrator has fixed full access in code (not in the permission table); the Instructor works with the Engagement Percentage, grades, attendance and Study Commitment of *assigned* students; the Advisor with grades of assigned students; there is **one Coordinator for the whole university** who sees aggregate statistics and department comparisons, never individual students. (2) **Recommendations** have no follow-up workflow (no statuses, deadlines, assignees or history): a recommendation exists while its concern holds, only four concern types are kept, and academic concerns go to the Advisor, the others to the Instructor. (3) A **PDF report** can be generated from each recommendation. (4) The interface says **Total Grade** instead of Total Score (presentation only; the Engagement Percentage formula is unchanged). See `06_DECISION_LOG.md` section 10, `PERMISSION_MATRIX.md` and `02_USER_GUIDE.md`.

## Abstract

MODRIK is a web system that helps university staff see which students may need attention. It combines three dimensions available in a public student dataset, attendance, academic performance and study hours, into a transparent Engagement Percentage from 0 to 100, classifies students as Low, Medium or High engagement, and produces explained, trackable recommendations for four kinds of staff: administrators, instructors, academic advisors and department coordinators. Each role sees only what its responsibilities require, and this is enforced by the server, not only by the screens. The project followed nine approved stages with an explicit stop for approval after each. Its central scientific finding is a negative one, and it is part of the result: on this dataset, machine-learning models can only re-learn the formula that defines the levels, and attendance and study hours carry no information about an independent outcome, so MODRIK assigns levels by a formula and makes no predictive claim. The data appears to be synthetic, so the system demonstrates a method; it has not been validated on real students.

## 1. Introduction

**Problem.** Universities hold attendance, grades and study information in separate places, and staff notice struggling students late. The project asked: *can these sources be combined into a transparent score that highlights students who may need attention, without pretending to know more than the data supports?*

**Objectives.**
1. Audit the dataset and decide honestly what it can and cannot support.
2. Define an Engagement Percentage from three dimensions: Attendance, Academic Performance and Study Commitment.
3. Define High, Medium and Low levels.
4. Test Decision Tree, Random Forest, SVM and K-Means and decide, with evidence, whether any belongs in the system.
5. Build a recommendation engine that explains every suggestion and tracks follow-up.
6. Build a secure, role-based web application with a dashboard for each of four roles.
7. Test, document and be open about limitations.

**Working method.** Accuracy and planning were valued over speed. The work was split into stages (dataset audit, scoring, levels, machine learning, recommendations, database and backend, authentication, dashboards, integration, review and documentation). After each stage the work stopped, was explained, and waited for explicit approval. Every decision is recorded in `06_DECISION_LOG.md`.

## 2. The data

The primary dataset (5,000 students, 23 columns) was audited completely before any design decision; the findings are in `04_METHODOLOGY_AND_LIMITATIONS.md`. The most important ones:

- Clean: no missing values, duplicates or out-of-range values.
- `Total_Score` is an exact weighted sum of six component scores, and `Grade` is a threshold of it. Any model predicting them from the components would be re-discovering a formula.
- Numeric columns are evenly spread and unrelated to each other (|r| ≤ 0.035 outside the derived ones). Names are randomly assigned (every first name occurs with both genders).
- Together these strongly suggest the data is **synthetic**. This is an inference, not a documented fact.
- A second file in the same download (the "Biased" variant) was examined and excluded because its grades are unrelated to their components.

Column decisions protect privacy and fairness: identity fields are display-only, and seven sensitive or irrelevant attributes (gender, age, family income, parent education, stress, sleep, extracurriculars) are never even stored.

## 3. Method

### 3.1 The Engagement Percentage
`Engagement Percentage = 0.40 × Attendance + 0.40 × Total_Score + 0.20 × Study Commitment`, where Study Commitment = weekly study hours ÷ 30 × 100 (capped at 100). The score is rounded to two decimals before its level is decided.

The weights were not guessed. An equal-weight first version was measured: because study commitment varies far more between students than academic score does, "equal" weights gave study hours 69% of the score's variation and academic performance 6%. Three formulas were compared on the real data (including how students strong in both attendance and grades were treated), and the owner approved 40 / 40 / 20. Under it, attendance accounts for 51.5% of the variation, study commitment 36.0% and academic performance 12.5%. Academic performance remains the least influential dimension in practice because its values vary least, and this is stated openly in the system.

### 3.2 Levels
Low below 60, Medium from 60 up to 80, High from 80. The score distribution is a single smooth hump with no natural gap, so the cutoffs are a policy choice among six schemes that were counted. With these cutoffs 502 students (10.0%) are Low, 3,858 (77.2%) Medium and 640 (12.8%) High.

### 3.3 Machine-learning experiments
Four algorithm families were tested properly: separate training and test data, tuning only inside the training data, repeated random splits, metrics that suit an imbalanced target, and controls against leakage. Results (details in section 5 of the methodology document):

- Models reproduce the level formula from its inputs (macro-F1 0.92 to 0.998) and collapse when one input is withheld. They were reading the formula.
- Asked to predict an outcome *not* built from the inputs (Grade F from attendance and study hours), all three classifiers scored at chance level (ROC-AUC 0.47 to 0.52).
- K-Means groups were no better than groups found in shuffled data and were unstable.

**Conclusion:** no model is used. Levels are assigned directly by the formula and thresholds. This was an evidence-based decision, and it is part of what MODRIK explains to its users.

### 3.4 Recommendation engine
A small set of transparent rules (low attendance, low academic performance, low study commitment, low level, several concerns, watch, positive) turns the dimension scores into suggestions that always state their reason and a suggested action. Follow-ups have a life cycle (open, acknowledged, in progress, resolved, dismissed with a mandatory note, or cleared automatically when the situation ends) and are recorded. A role sees a recommendation only when it may also see the data behind it.

## 4. The system

**Architecture.** A FastAPI backend with a SQLite database (schema portable to PostgreSQL), service functions that enforce permissions, and a plain HTML/CSS/JavaScript interface with hand-written SVG charts and no build step (`03_TECHNICAL_DOCUMENTATION.md`). The approved logic exists once, in a small framework-free core.

**Roles and boundaries.**

| Role | Sees |
|---|---|
| Administrator | Everything, per the permission matrix; manages accounts, assignments, permissions and settings; audit log |
| Instructor | For assigned students only: identity, attendance and grades; attendance and academic recommendations |
| Academic Advisor | For assigned students only: identity and grades; academic recommendations. No attendance, study hours or Engagement Percentage |
| Department Coordinator | Aggregated statistics for their own department only; no student records |

**Features.** Sign-in with forced password change; role-specific dashboards, student directory and detail, recommendation worklist with follow-up actions; administrator screens for users, assignments, permissions, engagement settings (with a **preview of the effect on all students before activation**), audit log, import and export; a "About" screen that explains the active formula, the levels and the limits; versioned configuration; full change history; verified backup and restore.

**Security** (`05_SECURITY.md`): server-side sessions, bcrypt, lockout, CSRF defence, strict content-security policy, deny-by-default authorization checked by tests for every route and role, audit trail, no sensitive data in logs, and a development shortcut that is impossible in production.

## 5. Testing and results

| Evidence | Result |
|---|---|
| Automated tests | **102 tests**, 0 failures: unit, service, API contract, an authorization test that calls every route as each role and anonymously, nine end-to-end journeys on the real dataset, backup and restore at full size, and hardening tests |
| Original engine record | 30 tests, 0 failures |
| Real-browser tests (Microsoft Edge) | **174 checks**, 0 failures, for all four roles at desktop and phone widths |
| Mutation check | Deliberately weakening three permissions made the authorization tests fail |
| Coverage | About 92% of statements in the application package by the 102 tests |
| Dependency audit | No known vulnerabilities in the pinned dependencies on the review date |
| Backup drill | A copy of the real database was damaged and restored: 5,596 recommendations, 502 Low students, integrity ok |
| Review findings | One high-severity reliability bug found and fixed (a failed database save could be reported to the user as a success), plus six low-severity and informational items (`05_SECURITY.md`) |

Size of the work (measured line counts): about 3,400 lines of application Python (including three database migrations), about 1,100 lines of JavaScript and 140 of CSS for the interface, about 1,800 lines of automated tests plus 200 lines of browser tests, and about 600 lines of documentation in addition to this report.

## 6. Discussion

**What worked.** Measuring before deciding changed three decisions: the equal-weight formula was replaced after its hidden imbalance was measured; the interface hides the Engagement Percentage from roles that must not infer attendance or study hours; and the plan to include a machine-learning model was dropped after it was shown to add nothing. Putting each rule into tests (every route × every role) made the permission boundaries something that is checked repeatedly, not merely intended.

**What was harder than expected.** Permissions that look simple ("advisors see grades only") reach into recommendations, filters, sorting, statistics and wording; each needed its own rule. The review found a subtle framework behaviour (changes saved after the answer was sent) that no ordinary test would have caught; it needed a test that makes the save fail.

## 7. Limitations

The honest summary: **MODRIK demonstrates a transparent method on a probably synthetic dataset; it is not validated for real students.** In particular: the score is not a validated measure of engagement; the data is a single snapshot with no outside measure of engagement; study hours are weak evidence; weights and cutoffs are policy choices; recommended actions are untested; excluded attributes may matter in reality; the security review was not independent; the system was tested in one browser. Full list in `04_METHODOLOGY_AND_LIMITATIONS.md` and `05_SECURITY.md`.

## 8. Future work

1. Replace the sample data with real data and re-run the audit; check whether the dimensions then relate to each other and to real outcomes.
2. Obtain an independent outcome (later grades, completion, withdrawal) so that supervised learning, or at least validation of the score, becomes meaningful.
3. Measure whether follow-ups help, for example by comparing students who received a follow-up with similar students who did not.
4. Add time: per-session attendance, assignment submission timing and learning-platform activity, which would give study behaviour a real basis.
5. Review the weights, cutoffs and recommendation wording with the staff who work with students, and gather their feedback.
6. Operational: HTTPS hosting, scheduled off-machine backups, multi-factor sign-in, a shared rate-limit store if several servers are used.
7. An independent security review and an accessibility audit with assistive technology.

## 9. Conclusion

The project produced a working, tested, documented system whose behaviour a university student can explain: a three-dimension score with measured weights, levels with stated cutoffs, rules with stated reasons, and boundaries between roles that are checked by tests. Its most valuable conclusions are about restraint: formula-derived labels cannot validate themselves, a model that re-learns a formula adds nothing, and a score from synthetic data should be presented as a method, not as a finding about real people.

## Appendix A: where to find things

| Question | Document |
|---|---|
| How do I install and run it? | `01_INSTALLATION_AND_OPERATION.md` |
| How do I use it (per role)? | `02_USER_GUIDE.md` |
| How is it built? | `03_TECHNICAL_DOCUMENTATION.md`, `API_REFERENCE.md`, `PERMISSION_MATRIX.md` |
| Why this formula, these levels, no ML? What are the limits? | `04_METHODOLOGY_AND_LIMITATIONS.md` |
| How secure is it? What did the review find? | `05_SECURITY.md` |
| What was decided, when? | `06_DECISION_LOG.md` |
| The working record of each stage | folders `stage2_engagement_scores`, `phase1_…` to `phase8_…` |

## Appendix B: suggestions for presenting the project

1. Start with the problem and the question in section 1.
2. Show the dataset audit finding that `Total_Score` is an exact formula (it explains the machine-learning result).
3. Show the weight comparison (69% → 36% study influence) as an example of measuring before deciding.
4. Demonstrate the four roles side by side on the same student: the administrator sees everything, the instructor sees attendance and grades, the advisor only grades, the coordinator only statistics.
5. Demonstrate the settings preview: change a weight, show how many students would move, and do not save.
6. Finish with the limitations slide: say clearly what MODRIK does **not** claim.


