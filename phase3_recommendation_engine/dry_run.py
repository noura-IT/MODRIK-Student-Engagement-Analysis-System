"""Phase 3 dry run: evaluates the recommendation rules over the whole primary dataset IN MEMORY under several
candidate threshold sets, runs the test suite, and writes PHASE3_RECOMMENDATION_ENGINE_DESIGN.md.

Usage: python dry_run.py [dataset csv] [output folder]
No per-student recommendation file is written; only aggregate counts and a few illustrative students (by ID)."""
import os, sys, io, hashlib, unittest, collections, statistics as st
from datetime import datetime, timedelta, timezone
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scoring, rules, tracking, dataset  # noqa: E402

DS = sys.argv[1] if len(sys.argv) > 1 else dataset.DEFAULT_PATH
OUT = sys.argv[2] if len(sys.argv) > 2 else HERE
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)

CANDIDATES = [
    ("C1", "Uniform 60 (same cutoff as the Low level, on every dimension)", {"thresholds": {"attendance": 60.0, "academic": 60.0, "study": 60.0}}),
    ("C2", "Policy-style: attendance 75, academic 70 (Grade D or F), study 50 (15 h/week)", {"thresholds": {"attendance": 75.0, "academic": 70.0, "study": 50.0}}),
    ("C3", "Primary dimensions 60, study 33.33 (10 h/week)", {"thresholds": {"attendance": 60.0, "academic": 60.0, "study": 100.0 / 3}}),
]
CONCERN_RULES = {"ATT_LOW", "ACA_LOW", "STUDY_LOW"}
ACTION_RULES = CONCERN_RULES | {"LEVEL_LOW", "MULTI"}


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest().upper()


students = dataset.load_students(DS)
S = [scoring.score_student(s) for s in students]
n = len(S)
level_counts = {lv: sum(1 for s in S if s["level"] == lv) for lv in scoring.LEVELS}
deps = sorted(set(s["department"] for s in S))
f2 = lambda x: f"{x:.2f}"
pc = lambda k: f"{k / n * 100:.1f}%"


def run_config(cfg):
    R = [rules.evaluate(s, cfg) for s in S]
    by_rule = collections.Counter(x["rule_id"] for r in R for x in r)
    n_conc = [len(set(x["rule_id"] for x in r) & CONCERN_RULES) for r in R]
    any_action = sum(1 for r in R if set(x["rule_id"] for x in r) & ACTION_RULES)
    any_rec = sum(1 for r in R if r)
    prio = collections.Counter(min(x["priority"] for x in r) for r in R if set(x["rule_id"] for x in r) & ACTION_RULES)
    dep = {}
    for d in deps:
        ix = [i for i in range(n) if S[i]["department"] == d]
        dep[d] = (sum(1 for i in ix if set(x["rule_id"] for x in R[i]) & ACTION_RULES) / len(ix),
                  sum(len(R[i]) for i in ix) / len(ix))
    roles = {role: sum(len(rules.for_role(r, role)) for r in R) for role in ("instructor", "academic_advisor")}
    return dict(R=R, by_rule=by_rule, n_conc=collections.Counter(n_conc), any_action=any_action, any_rec=any_rec,
                prio=prio, dep=dep, roles=roles, total=sum(len(r) for r in R))


results = {code: run_config(cfg) for code, _, cfg in CANDIDATES}

# marginal counts per dimension threshold
grid = {
    "attendance": [(t, sum(1 for s in S if s["attendance"] < t)) for t in (55, 60, 65, 70, 75)],
    "academic": [(t, sum(1 for s in S if s["academic"] < t)) for t in (55, 60, 65, 70)],
    "study": [(t, sum(1 for s in S if s["study"] < t)) for t in (100 / 3, 40, 50, 60)],
}
_c1 = CANDIDATES[0][2]["thresholds"]
_noconcern = lambda s: all(s[d] >= _c1[d] for d in ("attendance", "academic", "study"))
watch = [(m, sum(1 for s in S if s["level"] == "Medium" and _noconcern(s) and s["engagement"] < 60 + m)) for m in (3, 5, 10)]

# illustrative students (real rows, IDs only) under C1
R1 = results["C1"]["R"]
def pick(cond):
    c = [i for i in range(n) if cond(i)]
    return c[0] if c else None
rid = lambda i: set(x["rule_id"] for x in R1[i])
ex = {
    "Low with three concerns": max((i for i in range(n) if len(rid(i) & CONCERN_RULES) == 3), key=lambda i: -S[i]["engagement"]),
    "Medium with two concerns": pick(lambda i: S[i]["level"] == "Medium" and len(rid(i) & CONCERN_RULES) == 2),
    "Medium with one concern (attendance)": pick(lambda i: S[i]["level"] == "Medium" and rid(i) == {"ATT_LOW"}),
    "Medium on watch": pick(lambda i: rid(i) == {"WATCH"}),
    "High with no concern": pick(lambda i: rid(i) == {"POSITIVE"}),
}

# tracking walk-through on one real student, then a HYPOTHETICAL improvement
tr = tracking.Tracker(follow_up_days=rules.DEFAULT_RULES["follow_up_days"])
i0 = ex["Low with three concerns"]
walk = []
out = tr.sync(S[i0]["student_id"], R1[i0], T0)
walk.append(f"Day 0: evaluation creates {len(out['created'])} open records (ids {out['created']}), due in {tr.follow_up_days} days.")
att_id = [i for i in out["created"] if tr.records[i]["rule_id"] == "ATT_LOW"][0]
tr.assign(att_id, "instructor_demo", "administrator_demo", T0)
tr.transition(att_id, "acknowledged", "instructor_demo", T0 + timedelta(days=1))
tr.transition(att_id, "in_progress", "instructor_demo", T0 + timedelta(days=3), "spoke with the student")
walk.append("Day 1-3: the attendance record is assigned, acknowledged and moved to in_progress with a note.")
out2 = tr.sync(S[i0]["student_id"], R1[i0], T0 + timedelta(days=7))
walk.append(f"Day 7: re-evaluation with unchanged data: created {len(out2['created'])}, confirmed {len(out2['confirmed'])}, cleared {len(out2['cleared'])} (idempotent).")
walk.append(f"Day 15: overdue check lists {len(tr.overdue(T0 + timedelta(days=15)))} active records past their due date.")
hyp = scoring.score_student({"student_id": S[i0]["student_id"], "attendance": 85, "total_score": S[i0]["academic"], "study_hours": 20})
out3 = tr.sync(S[i0]["student_id"], rules.evaluate(hyp), T0 + timedelta(days=30))
walk.append(f"Day 30 (HYPOTHETICAL improved data: attendance 85, 20 h/week, same Total_Score -> score {hyp['engagement']:.2f}, {hyp['level']}): "
            f"cleared {len(out3['cleared'])} records whose condition no longer holds ({', '.join(tr.records[i]['rule_id'] for i in out3['cleared'])}), "
            f"confirmed {len(out3['confirmed'])} still open ({', '.join(tr.records[i]['rule_id'] for i in out3['confirmed'])}), created {len(out3['created'])} new.")
hist = tr.records[att_id]["history"]
walk.append("History of the attendance record: " + " -> ".join(f"{h['status']} by {h['actor']}" + (f" ({h['note']})" if h['note'] else "") for h in hist) + ".")

# tests
buf = io.StringIO()
suite = unittest.defaultTestLoader.loadTestsFromName("test_engine")
res = unittest.TextTestRunner(stream=buf, verbosity=2).run(suite)
test_lines = [l for l in buf.getvalue().splitlines() if " ... " in l]
test_summary = f"{res.testsRun} tests run, {len(res.failures)} failures, {len(res.errors)} errors, {len(res.skipped)} skipped"

# ------------------------------------------------------------------------------------------------ document
L = []
L.append("# MODRIK Phase 3: Recommendation Engine (design, prototype and dry run)\n")
L.append("Status: **prototype built and tested; rule thresholds and switches are PROPOSALS awaiting project-owner approval.** Nothing is stored, no official file of recommendations exists, and no application code was written.\n")
L.append("## 1. Inputs and preserved decisions\n")
L.append(f"- Dataset `Students Performance Dataset.csv`, SHA-256 `{sha(DS)}`, read-only. Columns used: Student_ID (key), Department (grouping), Attendance (%), Total_Score, Study_Hours_per_Week, and the six Total_Score components (only to name the weakest one in an explanation). Nothing else is read into memory.")
L.append(f"- Scoring and levels exactly as approved: 0.40 / 0.40 / 0.20, study reference 30 h, rounding to two decimals, Low < 60.00 <= Medium < 80.00 <= High. On the dataset: Low {level_counts['Low']}, Medium {level_counts['Medium']}, High {level_counts['High']}.")
L.append("- The v1 scores file is untouched and no v2 file was created; the 40/40/20 scores are computed in memory by `scoring.py`, which is now the single implementation of the approved formula for all later phases.\n")
L.append("## 2. How the engine works\n")
L.append("```\nstudent record -> scoring.score_student() -> dimension scores, Engagement Score, Level\n              -> rules.evaluate()         -> 0..n recommendations, each with a reason and an action\n              -> tracking.Tracker.sync()  -> open / confirm / clear follow-up records\n              -> rules.for_role()         -> what each role may see\n```\n")
L.append("Every recommendation is produced by a named rule and carries the numbers that triggered it, so the explanation is always \"rule X fired because value V is below threshold T\". There is no scoring model or hidden weighting inside the engine; it is a transparent rule set whose parameters the Administrator will be able to change (Phase 5 requirement).\n")
L.append("## 3. Rule catalogue\n")
L.append("| Rule | Fires when | Dimension | Default action | Who acts | Priority |\n|---|---|---|---|---|---|")
L.append("| ATT_LOW | Attendance (%) is below its threshold | attendance | " + rules.ACTIONS["ATT_LOW"] + " | Instructor | student priority |")
L.append("| ACA_LOW | Total_Score is below its threshold; the explanation names the weakest component | academic | " + rules.ACTIONS["ACA_LOW"] + " | Instructor, Academic Advisor | student priority |")
L.append("| STUDY_LOW | Study Commitment is below its threshold | study | " + rules.ACTIONS["STUDY_LOW"] + " | Academic Advisor | student priority |")
L.append("| LEVEL_LOW | Engagement Level is Low (always, so no Low student is ever without a recommendation) | overall | " + rules.ACTIONS["LEVEL_LOW"] + " | Academic Advisor | student priority |")
L.append("| MULTI | Two or more dimensions are below threshold; also raises the student's priority one step | overall | " + rules.ACTIONS["MULTI"] + " | Academic Advisor, Instructor | student priority |")
L.append("| WATCH (optional) | Level is Medium, no dimension is below threshold, and the score is within a margin of the Low cutoff | overall | " + rules.ACTIONS["WATCH"] + " | Academic Advisor | 3 (low) |")
L.append("| POSITIVE (optional) | Level is High and no dimension is below threshold | overall | " + rules.ACTIONS["POSITIVE"] + " | Instructor, Academic Advisor | 4 (informational) |")
L.append("")
L.append("**Student priority:** Low level = 1 (urgent), Medium = 2 (standard), High = 3 (low); two or more concerns move the student one step up (never past 1). Within a student, recommendations are ordered by priority and then by how far the value is below its threshold (`gap`).\n")
L.append("**Boundary rule:** a dimension is a concern only when its score is *strictly below* the threshold, matching the level rule (a score of exactly 60.00 is not Low).\n")
L.append("## 4. Candidate thresholds and their effect on the real data\n")
L.append("All three candidates keep the same rules; only the dimension thresholds differ. Counts are actual results on the 5,000 students; nothing was stored.\n")
L.append("| Candidate | Thresholds (attendance / academic / study) | Students with an action recommendation | ATT_LOW | ACA_LOW | STUDY_LOW | LEVEL_LOW | MULTI | WATCH | POSITIVE | Total records |\n|---|---|---|---|---|---|---|---|---|---|---|")
for code, name, cfg in CANDIDATES:
    r = results[code]; t = cfg["thresholds"]
    L.append(f"| **{code}** | {t['attendance']:g} / {t['academic']:g} / {t['study']:.2f} | {r['any_action']} ({pc(r['any_action'])}) | {r['by_rule']['ATT_LOW']} | {r['by_rule']['ACA_LOW']} | {r['by_rule']['STUDY_LOW']} | {r['by_rule']['LEVEL_LOW']} | {r['by_rule']['MULTI']} | {r['by_rule']['WATCH']} | {r['by_rule']['POSITIVE']} | {r['total']} |")
L.append("")
for code, name, cfg in CANDIDATES:
    L.append(f"- **{code}: {name}.**")
L.append("")
L.append("Students by number of dimensions below threshold:\n")
L.append("| Candidate | 0 concerns | 1 | 2 | 3 | Priority 1 (urgent) | Priority 2 | Priority 3 | Records visible to Instructors | Records visible to Advisors |\n|---|---|---|---|---|---|---|---|---|---|")
for code, name, cfg in CANDIDATES:
    r = results[code]
    L.append(f"| {code} | {r['n_conc'][0]} | {r['n_conc'][1]} | {r['n_conc'][2]} | {r['n_conc'][3]} | {r['prio'][1]} | {r['prio'][2]} | {r['prio'][3]} | {r['roles']['instructor']} | {r['roles']['academic_advisor']} |")
L.append("")
L.append("Share of each department with at least one action recommendation, and records per student:\n")
L.append("| Candidate | " + " | ".join(deps) + " |\n|---|" + "---|" * len(deps))
for code, name, cfg in CANDIDATES:
    L.append(f"| {code} | " + " | ".join(f"{results[code]['dep'][d][0] * 100:.1f}% ({results[code]['dep'][d][1]:.2f}/student)" for d in deps) + " |")
L.append("")
L.append("How many students each single threshold would flag (to let you compose your own set):\n")
L.append("| Attendance below | Students | | Total_Score below | Students | | Study Commitment below (hours) | Students |\n|---|---|---|---|---|---|---|---|")
rows = max(len(v) for v in grid.values())
def _cells(entries, i, label):
    if i >= len(entries):
        return "", ""
    t, k = entries[i]
    return label(t), f"{k} ({pc(k)})"
for i in range(rows):
    a = _cells(grid["attendance"], i, lambda t: f"{t:g}")
    p = _cells(grid["academic"], i, lambda t: f"{t:g}")
    s = _cells(grid["study"], i, lambda t: f"{t:.2f} ({t * 0.3:.0f} h)")
    L.append(f"| {a[0]} | {a[1]} | | {p[0]} | {p[1]} | | {s[0]} | {s[1]} |")
L.append("")
L.append("WATCH margin options (Medium students with no concern under C1, within the margin above 60): " + "; ".join(f"margin {m}: {k} students ({pc(k)})" for m, k in watch) + ".\n")
L.append("### Reading these numbers\n")
r1, r2, r3 = results["C1"], results["C2"], results["C3"]
L.append(f"- Under **C1** about {pc(r1['any_action'])} of students receive an action recommendation, driven mostly by STUDY_LOW ({r1['by_rule']['STUDY_LOW']} students report under 18 h/week against the 30 h reference). Attendance and academic flags are moderate ({r1['by_rule']['ATT_LOW']} and {r1['by_rule']['ACA_LOW']}).")
L.append(f"- Under **C2** almost everyone is flagged ({pc(r2['any_action'])}); with uniform synthetic data, policy-style cutoffs at 75 / 70 / 50 each catch 40 to 50% of students, so the recommendations stop being selective.")
L.append(f"- Under **C3** the study threshold at 10 h/week brings STUDY_LOW down to {r3['by_rule']['STUDY_LOW']} and the flagged share to {pc(r3['any_action'])}, the most selective of the three.")
L.append("- In every candidate the Low-level students (502) all receive LEVEL_LOW, and students with two or more concerns are escalated. Department shares differ by at most a few points, so no department is singled out.")
L.append("- The study flag is the one most sensitive to the threshold because Study Commitment is spread evenly from 17 to 100; it is also the least reliable indicator (self-reported). Whatever is chosen, the explanation text says that hours are self-reported.\n")
L.append("## 5. Proposal (for your decision)\n")
L.append("**Proposed default: C1, a uniform threshold of 60 on all three dimensions**, with WATCH (margin 5) and POSITIVE switched on, escalation at two concerns, and a 14-day follow-up period.\n")
L.append("Reasons: one number with one meaning across the whole system (\"below 60 is low\", for the index and for each of its parts); every Low student necessarily has at least one concern, so levels and recommendations never contradict each other; no dimension-specific policy figures have to be invented or defended; and the Administrator can lower the study threshold later if the study flag proves too frequent in real data. Its weakness is exactly that frequency: on this dataset the study flag reaches half of all students. **C3 is the alternative** if you prefer a more selective study flag from the start, at the cost of a second, less principled number (10 h/week).\n")
L.append("## 6. Explanations: real examples from the dataset (candidate C1)\n")
L.append("Students are identified by Student_ID only. Each line is the actual engine output for that row.\n")
for title, i in ex.items():
    if i is None:
        continue
    s = S[i]
    L.append(f"**{title}: {s['student_id']}** (attendance {s['attendance']:.2f}, Total_Score {s['academic']:.2f}, study {s['study_hours']:g} h -> Study Commitment {s['study']:.2f}; Engagement Score {s['engagement']:.2f}, {s['level']})\n")
    for x in R1[i]:
        L.append(f"- `{x['rule_id']}` priority {x['priority']} ({x['priority_label']}), for {', '.join(x['target_roles'])}. Reason: {x['reason']} Action: {x['action']}")
    adv = rules.for_role(R1[i], "academic_advisor")
    if any(x["rule_id"] == "ATT_LOW" for x in R1[i]):
        if adv:
            L.append(f"- Academic Advisor view of the same student ({len(adv)} records, attendance details removed): " + " | ".join(f"{x['rule_id']}: {x['reason']}" for x in adv))
        else:
            L.append("- Academic Advisor view of the same student: no records (the only recommendation concerns attendance, which advisors do not see by default).")
    L.append("")
L.append("## 7. Follow-up tracking\n")
L.append("Each (student, rule) pair has at most one active record. Life cycle: `open -> acknowledged -> in_progress -> resolved`; staff may `dismiss` with a mandatory note; re-evaluation automatically sets `cleared` when the triggering condition no longer holds; `resolved`, `dismissed` and `cleared` are final and a recurrence opens a new record linked to the old one (`supersedes`). Records carry: id, student_id, rule_id, dimension, priority, gap, reason, reason_restricted, action, target_roles, evidence, status, created_at, last_confirmed_at, due_at, closed_at, assigned_to, supersedes, history (status, actor, time, note). Re-evaluation is idempotent, so the engine can be re-run on every data update without duplicating work.\n")
L.append("Walk-through on a real student (data unchanged until the last step, which uses made-up improved values and is labeled as such):\n")
for w in walk:
    L.append(f"- {w}")
L.append("")
L.append("## 8. Roles and privacy (requirements handed to Phases 4 and 5)\n")
L.append("- Each record names its target roles; the Administrator sees everything.")
L.append("- The Academic Advisor must not see attendance by default, so attendance recommendations are not routed to advisors and every record carries a `reason_restricted` text without attendance figures; `for_role()` applies it and strips attendance from `evidence`. LEVEL_LOW and MULTI tell the advisor that a restricted area exists without saying what it is.")
L.append("- Instructors receive attendance and academic recommendations, not study-planning ones (STUDY_LOW goes to advisors). This routing is a proposal and is configurable.")
L.append("- Department Coordinators see counts only (records per rule and per priority for their department); the backend must enforce this.")
L.append("- Names and e-mail never enter the engine; display is a frontend concern under the display-only rule.\n")
L.append("## 9. Tests (actual results)\n")
L.append(f"`python -m unittest -v test_engine` from the phase folder: **{test_summary}**.\n")
L.append("```\n" + "\n".join(test_lines) + "\n```\n")
L.append("Coverage: approved formula on a known student, equal-weights reproduction of v1, half-up rounding, level boundaries, study cap and flag, input validation, strict thresholds, every rule and switch, priority escalation, restricted reasons and role views, tracker creation / idempotency / clearing / re-opening / transitions / overdue / assignment, and dataset-wide invariants (level counts 502 / 3,858 / 640 as in Phase 2; every Low student and only Low students get LEVEL_LOW; MULTI exactly when two or more concerns; High students never have two concerns; whole-dataset tracker sync is idempotent).\n")
L.append("## 10. Limitations\n")
L.append("- The rules are heuristics expressed in the project's own index. They are transparent and configurable, but no outside evidence shows that the proposed actions improve outcomes; the dataset has no follow-up data to test that.")
L.append("- Study Commitment is a single self-reported figure; STUDY_LOW should be read as a prompt for a conversation, not a finding.")
L.append("- Because the data appear synthetic and the dimensions are independent, the flag frequencies above describe this dataset, not a real cohort.")
L.append("- Recommendation texts are defaults written for the prototype; wording for students, staff and the dashboard should be reviewed by the project owner.")
L.append("- The tracker is in memory; persistence, users and audit logging arrive with Phases 4 and 5.\n")
L.append("## 11. Decisions for the project owner\n")
L.append("1. Threshold set: C1 (proposed), C3, or your own combination from the grid in section 4.")
L.append("2. Optional rules: WATCH on or off (margin 5 proposed); POSITIVE on or off.")
L.append("3. Escalation at two concerns, and the priority scale 1 to 4 as defined.")
L.append("4. Role routing: attendance to Instructor; academic to Instructor and Advisor; study to Advisor; overall to Advisor.")
L.append("5. Follow-up period of 14 days by default; dismissal requires a note; automatic clearing on re-evaluation.")
L.append("6. Whether the weakest Total_Score component may be named in academic explanations (proposed yes).")
L.append("7. Approval of the default action wording, or changes to it.\n")
L.append("## 12. What was not done\n")
L.append("No recommendation was stored or exported; no database, API or frontend code exists; no model is involved. The dataset, v1 scores and all earlier documents are unchanged. Phase 4 has not started.")
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "PHASE3_RECOMMENDATION_ENGINE_DESIGN.md"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write("\n".join(L) + "\n")
print(test_summary)
print("document written")
