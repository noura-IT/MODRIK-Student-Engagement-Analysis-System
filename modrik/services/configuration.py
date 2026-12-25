"""Versioned configuration: scoring weights and cutoffs, rule thresholds and switches, follow-up period and
role routing. Version 1 holds the approved values. Exactly one version is active; activating another version
recomputes every student's score, level and recommendations."""
import copy
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from ..config import ROLES
from ..core import rules as core_rules
from ..db.base import utcnow
from ..db.models import Configuration
from ..security.principal import Actor
from ..security.permissions import require
from .errors import ValidationFailed, NotFound, Conflict
from . import audit

APPROVED_SETTINGS = {
    "scoring": {
        "weights": {"attendance": 0.40, "academic": 0.40, "study": 0.20},
        "study_reference_hours": 30.0,
        "level_low_below": 60.0,
        "level_high_at_or_above": 80.0,
    },
    "rules": {
        "thresholds": {"attendance": 60.0, "academic": 60.0, "study": 60.0},
        "escalate_at_concerns": 2,
        "watch_margin": 5.0,
        "positive_feedback": True,
        "include_component_detail": True,
        "follow_up_days": 14,
    },
    "routing": None,   # filled below from RESPONSIBILITY
}
RULE_IDS = tuple(core_rules.TARGET_ROLES.keys())

# Who is responsible for each concern. Fixed by the role responsibilities (owner decision, Nov 2026):
# academic grade concerns go to the Academic Advisor; attendance, Engagement Percentage and Study Commitment concerns go
# to the Instructor. MULTI, WATCH and POSITIVE are not stored as recommendations (see recommendations.CONCERN_RULES);
# they keep a harmless entry so the settings shape stays complete.
RESPONSIBILITY = {
    "ATT_LOW": ["instructor"],
    "ACA_LOW": ["academic_advisor"],
    "STUDY_LOW": ["instructor"],
    "LEVEL_LOW": ["instructor"],
    "MULTI": ["instructor"],
    "WATCH": ["instructor"],
    "POSITIVE": ["instructor"],
}
APPROVED_SETTINGS["routing"] = copy.deepcopy(RESPONSIBILITY)


def _num(d, key, lo, hi, allow_none=False):
    v = d.get(key, "missing")
    if v == "missing":
        raise ValidationFailed(f"settings: {key} is required")
    if v is None and allow_none:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValidationFailed(f"settings: {key} must be a number")
    if not (lo <= v <= hi):
        raise ValidationFailed(f"settings: {key} must be between {lo} and {hi}")
    return v


def validate_settings(s: dict) -> dict:
    if not isinstance(s, dict) or set(s) != {"scoring", "rules", "routing"}:
        raise ValidationFailed("settings must have exactly the sections: scoring, rules, routing")
    sc, ru, ro = s["scoring"], s["rules"], s["routing"]
    if set(sc) != {"weights", "study_reference_hours", "level_low_below", "level_high_at_or_above"}:
        raise ValidationFailed("settings.scoring has unexpected or missing keys")
    w = sc["weights"]
    if not isinstance(w, dict) or set(w) != {"attendance", "academic", "study"}:
        raise ValidationFailed("settings.scoring.weights must have attendance, academic and study")
    for k in w:
        _num(w, k, 0.0, 1.0)
    if abs(sum(w.values()) - 1.0) > 1e-9:
        raise ValidationFailed("settings.scoring.weights must sum to 1")
    _num(sc, "study_reference_hours", 1.0, 168.0)
    lo, hi = _num(sc, "level_low_below", 0.0, 100.0), _num(sc, "level_high_at_or_above", 0.0, 100.0)
    if not lo < hi:
        raise ValidationFailed("level_low_below must be smaller than level_high_at_or_above")
    if set(ru) != {"thresholds", "escalate_at_concerns", "watch_margin", "positive_feedback", "include_component_detail", "follow_up_days"}:
        raise ValidationFailed("settings.rules has unexpected or missing keys")
    th = ru["thresholds"]
    if not isinstance(th, dict) or set(th) != {"attendance", "academic", "study"}:
        raise ValidationFailed("settings.rules.thresholds must have attendance, academic and study")
    for k in th:
        _num(th, k, 0.0, 100.0)
    e = ru["escalate_at_concerns"]
    if not isinstance(e, int) or isinstance(e, bool) or not (1 <= e <= 3):
        raise ValidationFailed("escalate_at_concerns must be an integer from 1 to 3")
    _num(ru, "watch_margin", 0.0, 100.0, allow_none=True)
    for k in ("positive_feedback", "include_component_detail"):
        if not isinstance(ru[k], bool):
            raise ValidationFailed(f"{k} must be true or false")
    f = ru["follow_up_days"]
    if not isinstance(f, int) or isinstance(f, bool) or not (1 <= f <= 365):
        raise ValidationFailed("follow_up_days must be an integer from 1 to 365")
    if not isinstance(ro, dict) or set(ro) != set(RULE_IDS):
        raise ValidationFailed(f"settings.routing must have exactly the rules {sorted(RULE_IDS)}")
    if ro != RESPONSIBILITY:
        raise ValidationFailed("settings.routing is fixed by the role responsibilities: academic concerns go to the Academic "
                               "Advisor; attendance, Engagement Percentage and Study Commitment concerns go to the Instructor")
    return copy.deepcopy(s)


def active(db: Session) -> Configuration:
    cfg = db.scalar(select(Configuration).where(Configuration.is_active.is_(True)))
    if cfg is None:
        raise NotFound("no active configuration")
    return cfg


def ensure_seed(db: Session, actor_id=None) -> bool:
    """Create version 1 (the approved values, active) if no configuration exists."""
    if db.scalar(select(Configuration).limit(1)) is not None:
        return False
    db.add(Configuration(created_at=utcnow(), created_by=actor_id, is_active=True,
                         note="Approved values: Stage 2 formula, Phase 1 levels, Phase 3 C1 defaults",
                         settings=validate_settings(APPROVED_SETTINGS)))
    db.flush()
    return True


def list_versions(db: Session, actor: Actor):
    require(db, actor, "config.manage")
    return list(db.scalars(select(Configuration).order_by(Configuration.id)))


def create_version(db: Session, actor: Actor, settings: dict, note: str = "") -> Configuration:
    require(db, actor, "config.manage")
    cfg = Configuration(created_at=utcnow(), created_by=actor.id, is_active=False, note=note or "",
                        settings=validate_settings(settings))
    db.add(cfg)
    db.flush()
    audit.log(db, actor, "configuration.create", "configuration", cfg.id, {"note": note})
    return cfg


def preview(db: Session, actor: Actor, settings: dict) -> dict:
    """What a proposed configuration would do to every student, computed in memory. Nothing is written."""
    require(db, actor, "config.manage")
    proposed = validate_settings(settings)
    current = active(db).settings
    from collections import Counter
    from sqlalchemy import select as _select
    from ..db.models import Student
    from .engagement import evaluate_student
    cur_levels, new_levels, cur_rules, new_rules = Counter(), Counter(), Counter(), Counter()
    cur_action, new_action, moves, n = 0, 0, Counter(), 0
    from .recommendations import CONCERN_RULES
    action_rules = set(CONCERN_RULES)
    # only stored concerns are counted: MULTI, WATCH and POSITIVE are not kept as recommendations
    for s in db.scalars(_select(Student).where(Student.is_active.is_(True))):
        sc0, r0 = evaluate_student(s, current)
        sc1, r1 = evaluate_student(s, proposed)
        cur_levels[sc0["level"]] += 1; new_levels[sc1["level"]] += 1
        cur_rules.update(r["rule_id"] for r in r0 if r["rule_id"] in action_rules)
        new_rules.update(r["rule_id"] for r in r1 if r["rule_id"] in action_rules)
        cur_action += any(r["rule_id"] in action_rules for r in r0); new_action += any(r["rule_id"] in action_rules for r in r1)
        if sc0["level"] != sc1["level"]:
            moves[f"{sc0['level']} to {sc1['level']}"] += 1
        n += 1

    def pack(levels, rules, action):
        return {"levels": {k: levels.get(k, 0) for k in ("Low", "Medium", "High")}, "recommendations_by_rule": dict(sorted(rules.items())),
                "students_with_action": action, "recommendations_total": sum(rules.values())}
    return {"students": n, "current": pack(cur_levels, cur_rules, cur_action), "proposed": pack(new_levels, new_rules, new_action),
            "students_changing_level": sum(moves.values()), "level_changes": dict(sorted(moves.items()))}


def activate(db: Session, actor: Actor, version_id: int) -> dict:
    """Make a version active and recompute everything. Returns the recomputation summary."""
    require(db, actor, "config.manage")
    cfg = db.get(Configuration, version_id)
    if cfg is None:
        raise NotFound(f"configuration {version_id} not found")
    if cfg.is_active:
        raise Conflict(f"configuration {version_id} is already active")
    db.execute(update(Configuration).where(Configuration.is_active.is_(True)).values(is_active=False))
    cfg.is_active = True
    db.flush()
    from .engagement import recompute_all   # local import: engagement depends on this module
    summary = recompute_all(db, actor, cfg)
    audit.log(db, actor, "configuration.activate", "configuration", cfg.id, summary)
    return summary
