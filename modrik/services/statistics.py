"""Aggregated statistics. Department Coordinators receive these and never individual rows."""
from sqlalchemy import select, func, cast, Integer
from sqlalchemy.orm import Session
from ..db.models import Student, EngagementScore, Recommendation, Department
from ..security.principal import Actor
from ..security.permissions import require
from .errors import NotFound, PermissionDenied
from .recommendations import CONCERN_RULES


def _aggregate(db: Session, department_id=None, now=None) -> dict:
    base = select(Student.student_id).where(Student.is_active.is_(True))
    if department_id is not None:
        base = base.where(Student.department_id == department_id)
    ids = base.subquery()
    n = db.scalar(select(func.count()).select_from(ids)) or 0
    lv = dict(db.execute(select(EngagementScore.level, func.count()).where(EngagementScore.student_id.in_(select(ids.c.student_id)))
                         .group_by(EngagementScore.level)).all())
    levels = {k: int(lv.get(k, 0)) for k in ("Low", "Medium", "High")}
    means = db.execute(select(func.avg(EngagementScore.engagement_score), func.avg(EngagementScore.attendance_score),
                              func.avg(EngagementScore.academic_score), func.avg(EngagementScore.study_commitment_score))
                       .where(EngagementScore.student_id.in_(select(ids.c.student_id)))).one()
    in_group = Recommendation.student_id.in_(select(ids.c.student_id))
    by_rule = dict(db.execute(select(Recommendation.rule_id, func.count()).where(in_group).group_by(Recommendation.rule_id)).all())
    students_with_concern = db.scalar(select(func.count(func.distinct(Recommendation.student_id))).where(in_group)) or 0
    r2 = lambda x: None if x is None else round(float(x), 2)
    bucket = cast(EngagementScore.engagement_score / 5.0, Integer).label("b")
    raw = dict(db.execute(select(bucket, func.count()).where(EngagementScore.student_id.in_(select(ids.c.student_id))).group_by(bucket)).all())
    histogram = []
    if raw:
        for b in range(min(raw), max(raw) + 1):
            histogram.append({"from": b * 5, "to": b * 5 + 5, "count": int(raw.get(b, 0))})
    from .configuration import active as _active
    sc = _active(db).settings["scoring"]
    return {
        "histogram": histogram,
        "level_definition": {"low_below": sc["level_low_below"], "high_at_or_above": sc["level_high_at_or_above"]},
        "students": n,
        "levels": levels,
        "level_shares": {k: (round(v / n * 100, 1) if n else 0.0) for k, v in levels.items()},
        "mean_engagement_score": r2(means[0]), "mean_attendance": r2(means[1]),
        "mean_total_score": r2(means[2]), "mean_study_commitment": r2(means[3]),
        # concerns are aggregated counts only (no student is identifiable from them)
        "concerns": {"total": int(sum(by_rule.values())), "by_type": {k: int(by_rule.get(k, 0)) for k in CONCERN_RULES},
                     "students_with_concerns": int(students_with_concern),
                     "share_of_students": round(students_with_concern / n * 100, 1) if n else 0.0},
    }


def department_stats(db: Session, actor: Actor, department_id: int, now=None) -> dict:
    scope = require(db, actor, "stats.department")
    dept = db.get(Department, department_id)
    if dept is None:
        raise NotFound(f"department {department_id} not found")
    if scope == "department" and actor.department_id != department_id:
        raise PermissionDenied("you may only view your own department")
    if scope not in ("all", "department"):
        raise PermissionDenied("no access to department statistics")
    out = _aggregate(db, department_id, now)
    out.update({"department_id": dept.id, "department": dept.name})
    return out


def compare_departments(db: Session, actor: Actor, now=None) -> list:
    require(db, actor, "stats.compare_departments")
    out = []
    for d in db.scalars(select(Department).order_by(Department.name)):
        a = _aggregate(db, d.id, now)
        a.update({"department_id": d.id, "department": d.name})
        out.append(a)
    return out


def university_stats(db: Session, actor: Actor, now=None) -> dict:
    require(db, actor, "stats.university")
    out = _aggregate(db, None, now)
    out["departments"] = compare_departments(db, actor, now)
    return out
