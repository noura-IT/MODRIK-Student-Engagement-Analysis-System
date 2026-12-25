"""MODRIK Recommendation Engine: rule evaluation (Phase 3 prototype, pure Python, no storage).

Pipeline for one student:
    scored = scoring.score_student(record)          -> dimension scores, Engagement Percentage, Level
    recs   = evaluate(scored, config)                -> list of recommendation dicts, each with a reason

Rule catalogue (ids are stable and referenced by tracking and, later, by the database):
    ATT_LOW    attendance  < threshold              -> attendance follow-up (Instructor)
    ACA_LOW    total score < threshold              -> academic support (Instructor, Academic Advisor)
    STUDY_LOW  study commitment < threshold         -> study planning (Academic Advisor)
    LEVEL_LOW  Engagement Level is Low              -> advisor review, always generated for Low students
    MULTI      >= N dimensions below threshold      -> coordinated plan; also raises the student's priority
    WATCH      Medium, no concern, score within a margin of Low -> monitor (optional)
    POSITIVE   High with no concern                 -> acknowledgement (optional)

Every recommendation carries: rule_id, dimension, priority, reason (full), reason_restricted (no attendance
figures, for roles that may not see attendance), action, target_roles, evidence (the numbers used), gap
(how far below the threshold). All thresholds and switches live in DEFAULT_RULES and are meant to be
Administrator-configurable later. The default values are PROPOSALS awaiting project-owner approval.
"""
from copy import deepcopy

DEFAULT_RULES = {
    # a dimension is a concern when its 0-100 score is strictly below the threshold
    "thresholds": {"attendance": 60.0, "academic": 60.0, "study": 60.0},
    "escalate_at_concerns": 2,   # this many concerns or more raises the student's priority by one step
    "watch_margin": 5.0,         # Medium students with score < low cutoff + margin get WATCH; None disables
    "positive_feedback": True,   # generate POSITIVE for High students with no concern
    "include_component_detail": True,  # name the weakest grade component in ACA_LOW reasons
    "follow_up_days": 14,        # default due period for tracking
}

DIMENSION_LABEL = {"attendance": "Attendance", "academic": "Academic performance", "study": "Study commitment"}
COMPONENT_LABEL = {
    "Midterm_Score": "midterm exam", "Final_Score": "final exam", "Assignments_Avg": "assignments",
    "Quizzes_Avg": "quizzes", "Participation_Score": "participation", "Projects_Score": "projects",
}
TARGET_ROLES = {
    "ATT_LOW": ["instructor"],
    "ACA_LOW": ["instructor", "academic_advisor"],
    "STUDY_LOW": ["academic_advisor"],
    "LEVEL_LOW": ["academic_advisor"],
    "MULTI": ["academic_advisor", "instructor"],
    "WATCH": ["academic_advisor"],
    "POSITIVE": ["instructor", "academic_advisor"],
}
ACTIONS = {
    "ATT_LOW": "Contact the student about attendance, identify any barriers, and review attendance again later.",
    "ACA_LOW": "Refer the student to academic support (tutoring or office hours) and review the academic plan.",
    "STUDY_LOW": "Discuss a realistic weekly study plan and offer time-management support.",
    "LEVEL_LOW": "Schedule an advisor review meeting and agree an improvement plan that covers every area of concern.",
    "MULTI": "Coordinate one plan between the instructor and the academic advisor instead of separate actions.",
    "WATCH": "Monitor the student and make a light-touch check-in before the next review.",
    "POSITIVE": "Acknowledge the student's engagement; consider peer-support or mentoring opportunities.",
}
PRIORITY_LABEL = {1: "urgent", 2: "standard", 3: "low", 4: "informational"}


def merged(config=None):
    cfg = deepcopy(DEFAULT_RULES)
    for k, v in (config or {}).items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    return cfg


def _rec(scored, rule_id, dimension, priority, reason, reason_restricted, evidence, gap=None):
    return {
        "student_id": scored["student_id"],
        "rule_id": rule_id,
        "dimension": dimension,
        "priority": priority,
        "priority_label": PRIORITY_LABEL[priority],
        "gap": None if gap is None else round(gap, 2),
        "reason": reason,
        "reason_restricted": reason_restricted,
        "action": ACTIONS[rule_id],
        "target_roles": list(TARGET_ROLES[rule_id]),
        "evidence": evidence,
    }


def concerns(scored, cfg):
    """Dimensions strictly below their thresholds, weakest (largest gap) first."""
    out = []
    for dim in ("attendance", "academic", "study"):
        t = float(cfg["thresholds"][dim])
        v = scored[dim]
        if v < t:
            out.append({"dimension": dim, "value": v, "threshold": t, "gap": t - v})
    out.sort(key=lambda c: -c["gap"])
    return out


def student_priority(level, n_concerns, cfg):
    base = {"Low": 1, "Medium": 2, "High": 3}[level]
    if n_concerns >= int(cfg["escalate_at_concerns"]):
        base = max(1, base - 1)
    return base


def evaluate(scored, config=None, scoring_config=None):
    """Return the list of recommendations for one scored student (possibly empty)."""
    cfg = merged(config)
    low_cut = float((scoring_config or {}).get("level_low_below", 60.0))
    high_cut = float((scoring_config or {}).get("level_high_at_or_above", 80.0))
    cs = concerns(scored, cfg)
    names = [DIMENSION_LABEL[c["dimension"]].lower() for c in cs]
    prio = student_priority(scored["level"], len(cs), cfg)
    recs = []

    for c in cs:
        d = c["dimension"]
        if d == "attendance":
            reason = (f"Attendance is {scored['attendance']:.2f}%, below the {c['threshold']:g}% threshold "
                      f"(gap {c['gap']:.2f} points).")
            restricted = "Attendance details are restricted for this role."
            ev = {"attendance": scored["attendance"], "threshold": c["threshold"]}
        elif d == "academic":
            reason = f"Total grade is {scored['academic']:.2f}, below the academic threshold of {c['threshold']:g}."
            ev = {"total_score": scored["academic"], "threshold": c["threshold"]}
            comps = scored.get("components") or {}
            if cfg["include_component_detail"] and comps:
                worst = min(comps.items(), key=lambda kv: kv[1])
                reason += f" Weakest component: {COMPONENT_LABEL.get(worst[0], worst[0])} ({worst[1]:.2f})."
                ev["weakest_component"] = {"name": worst[0], "value": worst[1]}
            restricted = reason
        else:
            reason = (f"Reported study time is {scored['study_hours']:g} hours per week (Study Commitment "
                      f"{scored['study']:.2f}, below {c['threshold']:g}). Study hours are self-reported.")
            restricted = reason
            ev = {"study_hours": scored["study_hours"], "study_commitment": scored["study"], "threshold": c["threshold"]}
        recs.append(_rec(scored, {"attendance": "ATT_LOW", "academic": "ACA_LOW", "study": "STUDY_LOW"}[d], d, prio,
                         reason, restricted, ev, c["gap"]))

    if scored["level"] == "Low":
        if names:
            areas = ", ".join(names)
            reason = f"Engagement Percentage {scored['engagement']:.2f} is below {low_cut:g} (Low). Areas of concern: {areas}."
        else:
            reason = (f"Engagement Percentage {scored['engagement']:.2f} is below {low_cut:g} (Low). No single dimension is "
                      f"below its threshold; the score is low because several dimensions are moderately low.")
        vis = [n for n, c in zip(names, cs) if c["dimension"] != "attendance"]
        hidden = len(names) - len(vis)
        rtxt = ", ".join(vis) + (f" plus {hidden} restricted area" if hidden else "") if (vis or hidden) else "none below threshold"
        restricted = f"Engagement Percentage {scored['engagement']:.2f} is below {low_cut:g} (Low). Areas of concern: {rtxt}."
        recs.append(_rec(scored, "LEVEL_LOW", "overall", prio, reason, restricted,
                         {"engagement": scored["engagement"], "level_low_below": low_cut, "concerns": [c["dimension"] for c in cs]},
                         low_cut - scored["engagement"]))

    if len(cs) >= int(cfg["escalate_at_concerns"]):
        reason = f"{len(cs)} dimensions are below their thresholds: {', '.join(names)}."
        vis = [n for n, c in zip(names, cs) if c["dimension"] != "attendance"]
        hidden = len(names) - len(vis)
        restricted = f"{len(cs)} dimensions are below their thresholds: " + ", ".join(vis) + (f" plus {hidden} restricted area." if hidden else ".")
        recs.append(_rec(scored, "MULTI", "overall", prio, reason, restricted, {"concerns": [c["dimension"] for c in cs]}))

    if (cfg["watch_margin"] is not None and scored["level"] == "Medium" and not cs
            and scored["engagement"] < low_cut + float(cfg["watch_margin"])):
        reason = f"Engagement Percentage {scored['engagement']:.2f} is within {float(cfg['watch_margin']):g} points of the Low threshold ({low_cut:g})."
        recs.append(_rec(scored, "WATCH", "overall", 3, reason, reason,
                         {"engagement": scored["engagement"], "margin": float(cfg["watch_margin"])}, low_cut + float(cfg["watch_margin"]) - scored["engagement"]))

    if cfg["positive_feedback"] and scored["level"] == "High" and not cs:
        reason = f"Engagement Percentage {scored['engagement']:.2f} is High (at or above {high_cut:g}) with no dimension below its threshold."
        recs.append(_rec(scored, "POSITIVE", "overall", 4, reason, reason, {"engagement": scored["engagement"]}))

    recs.sort(key=lambda r: (r["priority"], -(r["gap"] or 0)))
    return recs


def for_role(recs, role):
    """View of a student's recommendations for one role: filters by target role (administrator sees all) and
    swaps in the restricted reason for roles that may not see attendance figures."""
    out = []
    for r in recs:
        if role != "administrator" and role not in r["target_roles"]:
            continue
        v = dict(r)
        if role == "academic_advisor":
            v["reason"] = r["reason_restricted"]
            v["evidence"] = {k: val for k, val in r["evidence"].items() if k != "attendance"}
        out.append(v)
    return out
