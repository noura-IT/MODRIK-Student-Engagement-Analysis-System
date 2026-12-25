"""Students: reading with row scope and column filtering, editing with history and recomputation."""
import math
import re
from sqlalchemy import select, func, case
from sqlalchemy.orm import Session
from ..db.base import utcnow
from ..db.models import Student, StudentHistory, EngagementScore, Department, StaffStudentAssignment, Recommendation
from ..security.principal import Actor
from ..security.permissions import require, effective_scope, visible_fields, student_in_scope, EDITABLE_FIELDS
from .errors import NotFound, ValidationFailed, PermissionDenied
from .configuration import active
from .engagement import recompute_student
from . import audit
from . import student_search

ID_PATTERN = re.compile(r"^S\d{1,12}$")
NUMERIC_RANGES = {"attendance": (0, 100), "total_score": (0, 100), "study_hours": (0, 168), "midterm_score": (0, 100),
                  "final_score": (0, 100), "assignments_avg": (0, 100), "quizzes_avg": (0, 100),
                  "participation_score": (0, 100), "projects_score": (0, 100)}
SORT_FIELDS = {  # field -> (expression, permission needed)
    "student_id": (Student.student_id, None),
    "last_name": (Student.last_name, "student.view_identity"),
    "attendance": (Student.attendance, "student.view_attendance"),
    "total_score": (Student.total_score, "student.view_academic"),
    "study_hours": (Student.study_hours, "student.view_study"),
    "engagement_score": (EngagementScore.engagement_score, "student.view_score"),
    "level": (EngagementScore.level, "student.view_score"),
}


def _scoped(stmt, actor: Actor, scope: str):
    if scope == "all":
        return stmt
    if scope == "assigned":
        return stmt.join(StaffStudentAssignment, (StaffStudentAssignment.student_id == Student.student_id)
                         & (StaffStudentAssignment.user_id == actor.id))
    if scope == "department":
        return stmt.where(Student.department_id == actor.department_id)
    raise PermissionDenied("no access to student records")


def serialize(s: Student, fields: set) -> dict:
    d = {"student_id": s.student_id, "department_id": s.department_id, "department": s.department.name if s.department else None,
         "is_active": s.is_active, "updated_at": s.updated_at}
    for f in ("first_name", "last_name", "email", "internet_access_at_home", "attendance", "total_score", "study_hours",
              "midterm_score", "final_score", "assignments_avg", "quizzes_avg", "participation_score", "projects_score", "grade"):
        if f in fields:
            d[f] = getattr(s, f)
    sc = s.score
    if sc is not None:
        for f in ("attendance_score", "academic_score", "study_commitment_score", "engagement_score", "level", "computed_at"):
            if f in fields:
                d[f] = getattr(sc, f)
    return d


def list_students(db: Session, actor: Actor, *, search=None, department_id=None, level=None, has_concern=None,
                  include_inactive=False, sort="student_id", order="asc", page=1, page_size=50) -> dict:
    scope = require(db, actor, "student.access")
    fields = visible_fields(db, actor)
    stmt = _scoped(select(Student).outerjoin(EngagementScore, EngagementScore.student_id == Student.student_id), actor, scope)
    if not include_inactive:
        stmt = stmt.where(Student.is_active.is_(True))
    if department_id is not None:
        stmt = stmt.where(Student.department_id == department_id)
    relevance = None
    if search and search.strip():
        ranked = student_search.rank(db, actor, search, limit=2000, department_id=department_id, include_inactive=include_inactive)
        relevance = {m["student_id"]: i for i, m in enumerate(ranked)}
        stmt = stmt.where(Student.student_id.in_(list(relevance) or ["-"]))
    if level is not None:
        if "level" not in fields:
            raise PermissionDenied("filtering by level requires permission to view scores")
        stmt = stmt.where(EngagementScore.level == level)
    if has_concern is not None:
        if effective_scope(db, actor, "recommendation.view") == "none":
            raise PermissionDenied("filtering by recommendations requires permission to view them")
        from .recommendations import visible_rule_ids
        sub = select(Recommendation.student_id).where(Recommendation.rule_id.in_(visible_rule_ids(db, actor) or ["-"])).distinct()
        stmt = stmt.where(Student.student_id.in_(sub) if has_concern else Student.student_id.not_in(sub))
    if sort not in SORT_FIELDS:
        raise ValidationFailed(f"cannot sort by {sort!r}")
    expr, perm = SORT_FIELDS[sort]
    if perm and effective_scope(db, actor, perm) == "none":
        raise PermissionDenied(f"sorting by {sort} requires permission {perm}")
    if relevance and sort == "student_id" and order == "asc":      # best match first when searching with the default sort
        stmt = stmt.order_by(case(relevance, value=Student.student_id, else_=len(relevance)), Student.student_id)
    else:
        stmt = stmt.order_by(expr.desc() if order == "desc" else expr.asc(), Student.student_id)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [serialize(s, fields) for s in rows], "total": total, "page": page, "page_size": page_size,
            "pages": max(1, math.ceil(total / page_size))}


def search_students(db: Session, actor: Actor, q: str, limit: int = 8) -> dict:
    """Ranked matches for the search box (typeahead). Only students the caller may see; names only if identity is visible."""
    ranked = student_search.rank(db, actor, q, limit=None)
    depts = {d.id: d.name for d in db.scalars(select(Department))}
    items = [{"student_id": m["student_id"], "name": m["name"], "department": depts.get(m["department_id"]), "approximate": m["approximate"]}
             for m in ranked[:limit]]
    return {"items": items, "total": len(ranked), "query": (q or "").strip()[:60]}


def get_student(db: Session, actor: Actor, student_id: str) -> dict:
    scope = require(db, actor, "student.access")
    s = db.get(Student, student_id)
    if s is None or not student_in_scope(db, actor, s, scope):
        raise NotFound(f"student {student_id} not found")
    return serialize(s, visible_fields(db, actor))


PEER_FIELDS = (("attendance", "student.view_attendance"), ("total_score", "student.view_academic"),
               ("midterm_score", "student.view_academic"), ("final_score", "student.view_academic"),
               ("assignments_avg", "student.view_academic"), ("quizzes_avg", "student.view_academic"),
               ("participation_score", "student.view_academic"), ("projects_score", "student.view_academic"),
               ("study_hours", "student.view_study"))


def peer_means(db: Session, actor: Actor, student_id: str) -> dict:
    """Department averages for the fields the actor may view for this student (for context on the profile)."""
    scope = require(db, actor, "student.access")
    s = db.get(Student, student_id)
    if s is None or not student_in_scope(db, actor, s, scope):
        raise NotFound(f"student {student_id} not found")
    cols = [(f, getattr(Student, f)) for f, perm in PEER_FIELDS if effective_scope(db, actor, perm) != "none"]
    out = {"department": s.department.name if s.department else None, "students": 0, "means": {}}
    if not cols:
        return out
    row = db.execute(select(func.count(), *[func.avg(c) for _, c in cols])
                     .where(Student.department_id == s.department_id, Student.is_active.is_(True))).one()
    out["students"] = int(row[0])
    out["means"] = {f: (None if v is None else round(float(v), 2)) for (f, _), v in zip(cols, row[1:])}
    return out


def _validate_changes(db: Session, changes: dict) -> dict:
    out = {}
    for k, v in changes.items():
        if k not in EDITABLE_FIELDS:
            raise ValidationFailed(f"field {k!r} cannot be edited")
        if k in NUMERIC_RANGES:
            lo, hi = NUMERIC_RANGES[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not (lo <= v <= hi):
                raise ValidationFailed(f"{k} must be a number between {lo} and {hi}")
            out[k] = float(v)
        elif k == "grade":
            if v not in ("A", "B", "C", "D", "F"):
                raise ValidationFailed("grade must be one of A, B, C, D, F")
            out[k] = v
        elif k == "internet_access_at_home":
            if v not in (None, "Yes", "No"):
                raise ValidationFailed("internet_access_at_home must be Yes, No or null")
            out[k] = v
        elif k == "department_id":
            if db.get(Department, v) is None:
                raise ValidationFailed(f"department {v} does not exist")
            out[k] = v
        elif k == "is_active":
            if not isinstance(v, bool):
                raise ValidationFailed("is_active must be true or false")
            out[k] = v
        else:  # identity strings
            if v is not None and (not isinstance(v, str) or len(v) > 254):
                raise ValidationFailed(f"{k} must be a string of at most 254 characters")
            out[k] = v.strip() if isinstance(v, str) else v
    return out


def update_student(db: Session, actor: Actor, student_id: str, changes: dict, note: str = "", request_id=None) -> dict:
    scope = require(db, actor, "student.edit")
    s = db.get(Student, student_id)
    if s is None or not student_in_scope(db, actor, s, scope):
        raise NotFound(f"student {student_id} not found")
    clean = _validate_changes(db, changes)
    now = utcnow()
    changed = []
    for k, v in clean.items():
        old = getattr(s, k)
        if old != v:
            db.add(StudentHistory(student_id=s.student_id, changed_at=now, changed_by=actor.id, actor_label=actor.label,
                                  field=k, old_value=None if old is None else str(old), new_value=None if v is None else str(v),
                                  note=(note or "")[:500]))
            setattr(s, k, v)
            changed.append(k)
    if changed:
        s.updated_at = now
        db.flush()
        if s.is_active:
            recompute_student(db, s, active(db), now)
        audit.log(db, actor, "student.update", "student", s.student_id, {"fields": changed, "note": (note or "")[:500]}, request_id)
    db.flush()
    db.refresh(s)
    return serialize(s, visible_fields(db, actor))


def history(db: Session, actor: Actor, student_id: str) -> list:
    scope = require(db, actor, "student.access")
    s = db.get(Student, student_id)
    if s is None or not student_in_scope(db, actor, s, scope):
        raise NotFound(f"student {student_id} not found")
    fields = visible_fields(db, actor)
    rows = db.scalars(select(StudentHistory).where(StudentHistory.student_id == student_id).order_by(StudentHistory.id))
    return [{"changed_at": h.changed_at, "actor": h.actor_label, "field": h.field, "old_value": h.old_value,
             "new_value": h.new_value, "note": h.note} for h in rows if h.field in fields or h.field in ("department_id", "is_active")]


def validate_student_id(student_id: str):
    if not ID_PATTERN.match(student_id or ""):
        raise ValidationFailed("student id must look like S1234")

