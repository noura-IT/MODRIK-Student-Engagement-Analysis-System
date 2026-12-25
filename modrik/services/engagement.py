"""Recomputation of scores, levels and recommendations from the student rows and the active configuration.
The arithmetic and the rules are the approved Phase 2/3 code in modrik.core; this module only persists."""
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..core import scoring as core_scoring, rules as core_rules
from ..db.base import utcnow
from ..db.models import Student, EngagementScore, Configuration
from ..security.principal import Actor
from .configuration import active
from . import recommendations as rec_service

COMPONENTS = ("midterm_score", "final_score", "assignments_avg", "quizzes_avg", "participation_score", "projects_score")
COMPONENT_DATASET_NAMES = {"midterm_score": "Midterm_Score", "final_score": "Final_Score", "assignments_avg": "Assignments_Avg",
                           "quizzes_avg": "Quizzes_Avg", "participation_score": "Participation_Score", "projects_score": "Projects_Score"}


def student_record(s: Student) -> dict:
    return {
        "student_id": s.student_id, "department": s.department_id,
        "attendance": s.attendance, "total_score": s.total_score, "study_hours": s.study_hours,
        "components": {COMPONENT_DATASET_NAMES[c]: getattr(s, c) for c in COMPONENTS},
    }


def evaluate_student(s: Student, settings: dict):
    """Returns (scored, recommendations) for one student under a configuration's settings."""
    scored = core_scoring.score_student(student_record(s), settings["scoring"])
    recs = core_rules.evaluate(scored, settings["rules"], settings["scoring"])
    routing = settings["routing"]
    for r in recs:
        r["target_roles"] = list(routing[r["rule_id"]])
    return scored, recs


def recompute_student(db: Session, s: Student, cfg: Configuration, now=None) -> dict:
    now = now or utcnow()
    scored, recs = evaluate_student(s, cfg.settings)
    row = db.get(EngagementScore, s.student_id)
    if row is None:
        row = EngagementScore(student_id=s.student_id)
        db.add(row)
    row.attendance_score = scored["attendance"]
    row.academic_score = scored["academic"]
    row.study_commitment_score = scored["study"]
    row.engagement_score = scored["engagement"]
    row.level = scored["level"]
    row.configuration_id = cfg.id
    row.computed_at = now
    sync = rec_service.sync(db, s.student_id, recs, cfg, now)
    return {"scored": scored, "sync": sync}


def recompute_all(db: Session, actor: Actor, cfg: Configuration = None, now=None) -> dict:
    """Recompute every active student. Permission is checked by the callers (configuration.activate, import,
    command line as system)."""
    cfg = cfg or active(db)
    now = now or utcnow()
    levels = {"Low": 0, "Medium": 0, "High": 0}
    created = confirmed = cleared = 0
    n = 0
    for s in db.scalars(select(Student).where(Student.is_active.is_(True)).order_by(Student.student_id)):
        out = recompute_student(db, s, cfg, now)
        levels[out["scored"]["level"]] += 1
        created += len(out["sync"]["created"]); confirmed += len(out["sync"]["confirmed"]); cleared += len(out["sync"]["cleared"])
        n += 1
        if n % 500 == 0:
            db.flush()
    db.flush()
    return {"students": n, "levels": levels, "configuration_id": cfg.id,
            "recommendations": {"created": created, "confirmed": confirmed, "cleared": cleared}}
