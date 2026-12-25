# MODRIK Phase 3: Recommendation Engine (design, prototype and dry run)

Status: **prototype built and tested; rule thresholds and switches are PROPOSALS awaiting project-owner approval.** Nothing is stored, no official file of recommendations exists, and no application code was written.

## 1. Inputs and preserved decisions

- Dataset `Students Performance Dataset.csv`, SHA-256 `2AE5CDD58DAF9193B6E649044EB3642A25A69E64C032BB28CF11BB9EA48EB76E`, read-only. Columns used: Student_ID (key), Department (grouping), Attendance (%), Total_Score, Study_Hours_per_Week, and the six Total_Score components (only to name the weakest one in an explanation). Nothing else is read into memory.
- Scoring and levels exactly as approved: 0.40 / 0.40 / 0.20, study reference 30 h, rounding to two decimals, Low < 60.00 <= Medium < 80.00 <= High. On the dataset: Low 502, Medium 3858, High 640.
- The v1 scores file is untouched and no v2 file was created; the 40/40/20 scores are computed in memory by `scoring.py`, which is now the single implementation of the approved formula for all later phases.

## 2. How the engine works

```
student record -> scoring.score_student() -> dimension scores, Engagement Score, Level
              -> rules.evaluate()         -> 0..n recommendations, each with a reason and an action
              -> tracking.Tracker.sync()  -> open / confirm / clear follow-up records
              -> rules.for_role()         -> what each role may see
```

Every recommendation is produced by a named rule and carries the numbers that triggered it, so the explanation is always "rule X fired because value V is below threshold T". There is no scoring model or hidden weighting inside the engine; it is a transparent rule set whose parameters the Administrator will be able to change (Phase 5 requirement).

## 3. Rule catalogue

| Rule | Fires when | Dimension | Default action | Who acts | Priority |
|---|---|---|---|---|---|
| ATT_LOW | Attendance (%) is below its threshold | attendance | Contact the student about attendance, identify any barriers, and review attendance again at the end of the follow-up period. | Instructor | student priority |
| ACA_LOW | Total_Score is below its threshold; the explanation names the weakest component | academic | Refer the student to academic support (tutoring or office hours) and review the academic plan. | Instructor, Academic Advisor | student priority |
| STUDY_LOW | Study Commitment is below its threshold | study | Discuss a realistic weekly study plan and offer time-management support. | Academic Advisor | student priority |
| LEVEL_LOW | Engagement Level is Low (always, so no Low student is ever without a recommendation) | overall | Schedule an advisor review meeting and agree an improvement plan that covers every area of concern. | Academic Advisor | student priority |
| MULTI | Two or more dimensions are below threshold; also raises the student's priority one step | overall | Coordinate one plan between the instructor and the academic advisor instead of separate actions. | Academic Advisor, Instructor | student priority |
| WATCH (optional) | Level is Medium, no dimension is below threshold, and the score is within a margin of the Low cutoff | overall | Monitor the student and make a light-touch check-in before the next review. | Academic Advisor | 3 (low) |
| POSITIVE (optional) | Level is High and no dimension is below threshold | overall | Acknowledge the student's engagement; consider peer-support or mentoring opportunities. | Instructor, Academic Advisor | 4 (informational) |

**Student priority:** Low level = 1 (urgent), Medium = 2 (standard), High = 3 (low); two or more concerns move the student one step up (never past 1). Within a student, recommendations are ordered by priority and then by how far the value is below its threshold (`gap`).

**Boundary rule:** a dimension is a concern only when its score is *strictly below* the threshold, matching the level rule (a score of exactly 60.00 is not Low).

## 4. Candidate thresholds and their effect on the real data

All three candidates keep the same rules; only the dimension thresholds differ. Counts are actual results on the 5,000 students; nothing was stored.

| Candidate | Thresholds (attendance / academic / study) | Students with an action recommendation | ATT_LOW | ACA_LOW | STUDY_LOW | LEVEL_LOW | MULTI | WATCH | POSITIVE | Total records |
|---|---|---|---|---|---|---|---|---|---|---|
| **C1** | 60 / 60 / 60.00 | 3190 (63.8%) | 973 | 279 | 2590 | 502 | 631 | 29 | 592 | 5596 |
| **C2** | 75 / 70 / 50.00 | 4089 (81.8%) | 2431 | 2039 | 1993 | 502 | 1979 | 0 | 504 | 9448 |
| **C3** | 60 / 60 / 33.33 | 1989 (39.8%) | 973 | 279 | 991 | 502 | 267 | 205 | 632 | 3849 |

- **C1: Uniform 60 (same cutoff as the Low level, on every dimension).**
- **C2: Policy-style: attendance 75, academic 70 (Grade D or F), study 50 (15 h/week).**
- **C3: Primary dimensions 60, study 33.33 (10 h/week).**

Students by number of dimensions below threshold:

| Candidate | 0 concerns | 1 | 2 | 3 | Priority 1 (urgent) | Priority 2 | Priority 3 | Records visible to Instructors | Records visible to Advisors |
|---|---|---|---|---|---|---|---|---|---|
| C1 | 1810 | 2559 | 610 | 21 | 777 | 2365 | 48 | 2475 | 4623 |
| C2 | 911 | 2110 | 1584 | 395 | 1981 | 1972 | 136 | 6953 | 7017 |
| C3 | 3033 | 1700 | 258 | 9 | 558 | 1423 | 8 | 2151 | 2876 |

Share of each department with at least one action recommendation, and records per student:

| Candidate | Business | CS | Engineering | Mathematics |
|---|---|---|---|---|
| C1 | 65.0% (1.11/student) | 65.4% (1.16/student) | 60.8% (1.09/student) | 64.1% (1.12/student) |
| C2 | 80.5% (1.84/student) | 82.4% (1.92/student) | 82.3% (1.88/student) | 82.0% (1.92/student) |
| C3 | 39.4% (0.76/student) | 42.0% (0.81/student) | 38.6% (0.75/student) | 39.2% (0.75/student) |

How many students each single threshold would flag (to let you compose your own set):

| Attendance below | Students | | Total_Score below | Students | | Study Commitment below (hours) | Students |
|---|---|---|---|---|---|---|---|
| 55 | 502 (10.0%) | | 55 | 42 (0.8%) | | 33.33 (10 h) | 991 (19.8%) |
| 60 | 973 (19.5%) | | 60 | 279 (5.6%) | | 40.00 (12 h) | 1350 (27.0%) |
| 65 | 1434 (28.7%) | | 65 | 932 (18.6%) | | 50.00 (15 h) | 1993 (39.9%) |
| 70 | 1939 (38.8%) | | 70 | 2039 (40.8%) | | 60.00 (18 h) | 2590 (51.8%) |
| 75 | 2431 (48.6%) | |  |  | |  |  |

WATCH margin options (Medium students with no concern under C1, within the margin above 60): margin 3: 7 students (0.1%); margin 5: 29 students (0.6%); margin 10: 219 students (4.4%).

### Reading these numbers

- Under **C1** about 63.8% of students receive an action recommendation, driven mostly by STUDY_LOW (2590 students report under 18 h/week against the 30 h reference). Attendance and academic flags are moderate (973 and 279).
- Under **C2** almost everyone is flagged (81.8%); with uniform synthetic data, policy-style cutoffs at 75 / 70 / 50 each catch 40 to 50% of students, so the recommendations stop being selective.
- Under **C3** the study threshold at 10 h/week brings STUDY_LOW down to 991 and the flagged share to 39.8%, the most selective of the three.
- In every candidate the Low-level students (502) all receive LEVEL_LOW, and students with two or more concerns are escalated. Department shares differ by at most a few points, so no department is singled out.
- The study flag is the one most sensitive to the threshold because Study Commitment is spread evenly from 17 to 100; it is also the least reliable indicator (self-reported). Whatever is chosen, the explanation text says that hours are self-reported.

## 5. Proposal (for your decision)

**Proposed default: C1, a uniform threshold of 60 on all three dimensions**, with WATCH (margin 5) and POSITIVE switched on, escalation at two concerns, and a 14-day follow-up period.

Reasons: one number with one meaning across the whole system ("below 60 is low", for the index and for each of its parts); every Low student necessarily has at least one concern, so levels and recommendations never contradict each other; no dimension-specific policy figures have to be invented or defended; and the Administrator can lower the study threshold later if the study flag proves too frequent in real data. Its weakness is exactly that frequency: on this dataset the study flag reaches half of all students. **C3 is the alternative** if you prefer a more selective study flag from the start, at the cost of a second, less principled number (10 h/week).

## 6. Explanations: real examples from the dataset (candidate C1)

Students are identified by Student_ID only. Each line is the actual engine output for that row.

**Low with three concerns: S4448** (attendance 50.21, Total_Score 53.62, study 6.4 h -> Study Commitment 21.33; Engagement Score 45.80, Low)

- `STUDY_LOW` priority 1 (urgent), for academic_advisor. Reason: Reported study time is 6.4 hours per week (Study Commitment 21.33, below 60). Study hours are self-reported. Action: Discuss a realistic weekly study plan and offer time-management support.
- `LEVEL_LOW` priority 1 (urgent), for academic_advisor. Reason: Engagement Score 45.80 is below 60 (Low). Areas of concern: study commitment, attendance, academic performance. Action: Schedule an advisor review meeting and agree an improvement plan that covers every area of concern.
- `ATT_LOW` priority 1 (urgent), for instructor. Reason: Attendance is 50.21%, below the 60% threshold (gap 9.79 points). Action: Contact the student about attendance, identify any barriers, and review attendance again at the end of the follow-up period.
- `ACA_LOW` priority 1 (urgent), for instructor, academic_advisor. Reason: Total score is 53.62, below the academic threshold of 60. Weakest component: participation (24.30). Action: Refer the student to academic support (tutoring or office hours) and review the academic plan.
- `MULTI` priority 1 (urgent), for academic_advisor, instructor. Reason: 3 dimensions are below their thresholds: study commitment, attendance, academic performance. Action: Coordinate one plan between the instructor and the academic advisor instead of separate actions.
- Academic Advisor view of the same student (4 records, attendance details removed): STUDY_LOW: Reported study time is 6.4 hours per week (Study Commitment 21.33, below 60). Study hours are self-reported. | LEVEL_LOW: Engagement Score 45.80 is below 60 (Low). Areas of concern: study commitment, academic performance plus 1 restricted area. | ACA_LOW: Total score is 53.62, below the academic threshold of 60. Weakest component: participation (24.30). | MULTI: 3 dimensions are below their thresholds: study commitment, academic performance plus 1 restricted area.

**Medium with two concerns: S1000** (attendance 97.36, Total_Score 59.89, study 10.3 h -> Study Commitment 34.33; Engagement Score 69.77, Medium)

- `STUDY_LOW` priority 1 (urgent), for academic_advisor. Reason: Reported study time is 10.3 hours per week (Study Commitment 34.33, below 60). Study hours are self-reported. Action: Discuss a realistic weekly study plan and offer time-management support.
- `ACA_LOW` priority 1 (urgent), for instructor, academic_advisor. Reason: Total score is 59.89, below the academic threshold of 60. Weakest component: midterm exam (40.61). Action: Refer the student to academic support (tutoring or office hours) and review the academic plan.
- `MULTI` priority 1 (urgent), for academic_advisor, instructor. Reason: 2 dimensions are below their thresholds: study commitment, academic performance. Action: Coordinate one plan between the instructor and the academic advisor instead of separate actions.

**Medium with one concern (attendance): S1011** (attendance 59.30, Total_Score 77.67, study 22.9 h -> Study Commitment 76.33; Engagement Score 70.05, Medium)

- `ATT_LOW` priority 2 (standard), for instructor. Reason: Attendance is 59.30%, below the 60% threshold (gap 0.70 points). Action: Contact the student about attendance, identify any barriers, and review attendance again at the end of the follow-up period.
- Academic Advisor view of the same student: no records (the only recommendation concerns attendance, which advisors do not see by default).

**Medium on watch: S1084** (attendance 64.58, Total_Score 63.94, study 19.7 h -> Study Commitment 65.67; Engagement Score 64.54, Medium)

- `WATCH` priority 3 (low), for academic_advisor. Reason: Engagement Score 64.54 is within 5 points of the Low threshold (60). Action: Monitor the student and make a light-touch check-in before the next review.

**High with no concern: S1001** (attendance 97.71, Total_Score 81.92, study 27.1 h -> Study Commitment 90.33; Engagement Score 89.92, High)

- `POSITIVE` priority 4 (informational), for instructor, academic_advisor. Reason: Engagement Score 89.92 is High (at or above 80) with no dimension below its threshold. Action: Acknowledge the student's engagement; consider peer-support or mentoring opportunities.

## 7. Follow-up tracking

Each (student, rule) pair has at most one active record. Life cycle: `open -> acknowledged -> in_progress -> resolved`; staff may `dismiss` with a mandatory note; re-evaluation automatically sets `cleared` when the triggering condition no longer holds; `resolved`, `dismissed` and `cleared` are final and a recurrence opens a new record linked to the old one (`supersedes`). Records carry: id, student_id, rule_id, dimension, priority, gap, reason, reason_restricted, action, target_roles, evidence, status, created_at, last_confirmed_at, due_at, closed_at, assigned_to, supersedes, history (status, actor, time, note). Re-evaluation is idempotent, so the engine can be re-run on every data update without duplicating work.

Walk-through on a real student (data unchanged until the last step, which uses made-up improved values and is labeled as such):

- Day 0: evaluation creates 5 open records (ids [1, 2, 3, 4, 5]), due in 14 days.
- Day 1-3: the attendance record is assigned, acknowledged and moved to in_progress with a note.
- Day 7: re-evaluation with unchanged data: created 0, confirmed 5, cleared 0 (idempotent).
- Day 15: overdue check lists 5 active records past their due date.
- Day 30 (HYPOTHETICAL improved data: attendance 85, 20 h/week, same Total_Score -> score 68.78, Medium): cleared 4 records whose condition no longer holds (STUDY_LOW, LEVEL_LOW, ATT_LOW, MULTI), confirmed 1 still open (ACA_LOW), created 0 new.
- History of the attendance record: open by system (generated by rule evaluation) -> open by administrator_demo (assigned to instructor_demo) -> acknowledged by instructor_demo -> in_progress by instructor_demo (spoke with the student) -> cleared by system (condition no longer met at re-evaluation).

## 8. Roles and privacy (requirements handed to Phases 4 and 5)

- Each record names its target roles; the Administrator sees everything.
- The Academic Advisor must not see attendance by default, so attendance recommendations are not routed to advisors and every record carries a `reason_restricted` text without attendance figures; `for_role()` applies it and strips attendance from `evidence`. LEVEL_LOW and MULTI tell the advisor that a restricted area exists without saying what it is.
- Instructors receive attendance and academic recommendations, not study-planning ones (STUDY_LOW goes to advisors). This routing is a proposal and is configurable.
- Department Coordinators see counts only (records per rule and per priority for their department); the backend must enforce this.
- Names and e-mail never enter the engine; display is a frontend concern under the display-only rule.

## 9. Tests (actual results)

`python -m unittest -v test_engine` from the phase folder: **30 tests run, 0 failures, 0 errors, 0 skipped**.

```
test_attendance_rule_count_matches_direct_count (test_engine.DatasetIntegrationTests.test_attendance_rule_count_matches_direct_count) ... ok
test_every_low_student_has_level_low_and_only_them (test_engine.DatasetIntegrationTests.test_every_low_student_has_level_low_and_only_them) ... ok
test_high_students_never_have_two_concerns (test_engine.DatasetIntegrationTests.test_high_students_never_have_two_concerns) ... ok
test_level_counts_match_phase2 (test_engine.DatasetIntegrationTests.test_level_counts_match_phase2) ... ok
test_low_students_have_a_dimension_concern_under_uniform_60 (test_engine.DatasetIntegrationTests.test_low_students_have_a_dimension_concern_under_uniform_60) ... ok
test_no_duplicate_rules_and_multi_consistency (test_engine.DatasetIntegrationTests.test_no_duplicate_rules_and_multi_consistency) ... ok
test_recommendation_records_are_well_formed (test_engine.DatasetIntegrationTests.test_recommendation_records_are_well_formed) ... ok
test_tracker_sync_over_whole_dataset_is_idempotent (test_engine.DatasetIntegrationTests.test_tracker_sync_over_whole_dataset_is_idempotent) ... ok
test_component_detail (test_engine.RuleTests.test_component_detail) ... ok
test_high_with_one_concern_gets_no_positive (test_engine.RuleTests.test_high_with_one_concern_gets_no_positive) ... ok
test_low_level_always_gets_level_low (test_engine.RuleTests.test_low_level_always_gets_level_low) ... ok
test_low_without_dimension_concern_still_explained (test_engine.RuleTests.test_low_without_dimension_concern_still_explained) ... ok
test_multi_concern_escalates_priority (test_engine.RuleTests.test_multi_concern_escalates_priority) ... ok
test_no_concern_medium_gives_nothing (test_engine.RuleTests.test_no_concern_medium_gives_nothing) ... ok
test_positive_feedback_switch (test_engine.RuleTests.test_positive_feedback_switch) ... ok
test_restricted_reasons_and_role_views (test_engine.RuleTests.test_restricted_reasons_and_role_views) ... ok
test_sorted_by_priority (test_engine.RuleTests.test_sorted_by_priority) ... ok
test_threshold_is_strict (test_engine.RuleTests.test_threshold_is_strict) ... ok
test_watch_rule (test_engine.RuleTests.test_watch_rule) ... ok
test_equal_weights_config_reproduces_v1 (test_engine.ScoringTests.test_equal_weights_config_reproduces_v1) ... ok
test_formula_on_known_student_values (test_engine.ScoringTests.test_formula_on_known_student_values) ... ok
test_invalid_inputs_are_rejected (test_engine.ScoringTests.test_invalid_inputs_are_rejected) ... ok
test_level_boundaries (test_engine.ScoringTests.test_level_boundaries) ... ok
test_round_half_up (test_engine.ScoringTests.test_round_half_up) ... ok
test_study_cap_and_flag (test_engine.ScoringTests.test_study_cap_and_flag) ... ok
test_cleared_when_condition_gone_and_reopen_links (test_engine.TrackingTests.test_cleared_when_condition_gone_and_reopen_links) ... ok
test_overdue_and_assign (test_engine.TrackingTests.test_overdue_and_assign) ... ok
test_sync_creates_then_is_idempotent (test_engine.TrackingTests.test_sync_creates_then_is_idempotent) ... ok
test_sync_rejects_other_students_recommendations (test_engine.TrackingTests.test_sync_rejects_other_students_recommendations) ... ok
test_transitions (test_engine.TrackingTests.test_transitions) ... ok
```

Coverage: approved formula on a known student, equal-weights reproduction of v1, half-up rounding, level boundaries, study cap and flag, input validation, strict thresholds, every rule and switch, priority escalation, restricted reasons and role views, tracker creation / idempotency / clearing / re-opening / transitions / overdue / assignment, and dataset-wide invariants (level counts 502 / 3,858 / 640 as in Phase 2; every Low student and only Low students get LEVEL_LOW; MULTI exactly when two or more concerns; High students never have two concerns; whole-dataset tracker sync is idempotent).

## 10. Limitations

- The rules are heuristics expressed in the project's own index. They are transparent and configurable, but no outside evidence shows that the proposed actions improve outcomes; the dataset has no follow-up data to test that.
- Study Commitment is a single self-reported figure; STUDY_LOW should be read as a prompt for a conversation, not a finding.
- Because the data appear synthetic and the dimensions are independent, the flag frequencies above describe this dataset, not a real cohort.
- Recommendation texts are defaults written for the prototype; wording for students, staff and the dashboard should be reviewed by the project owner.
- The tracker is in memory; persistence, users and audit logging arrive with Phases 4 and 5.

## 11. Decisions for the project owner

1. Threshold set: C1 (proposed), C3, or your own combination from the grid in section 4.
2. Optional rules: WATCH on or off (margin 5 proposed); POSITIVE on or off.
3. Escalation at two concerns, and the priority scale 1 to 4 as defined.
4. Role routing: attendance to Instructor; academic to Instructor and Advisor; study to Advisor; overall to Advisor.
5. Follow-up period of 14 days by default; dismissal requires a note; automatic clearing on re-evaluation.
6. Whether the weakest Total_Score component may be named in academic explanations (proposed yes).
7. Approval of the default action wording, or changes to it.

## 12. What was not done

No recommendation was stored or exported; no database, API or frontend code exists; no model is involved. The dataset, v1 scores and all earlier documents are unchanged. Phase 4 has not started.
