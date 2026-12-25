"""Recommendations: the concerns detected for students.

A recommendation exists exactly while its concern holds. Re-evaluation (after an import, an edit or a settings
change) updates it in place, creates it when a concern appears and deletes it when the concern is gone, so the list
is always the current picture. There are no statuses, deadlines, assignees or follow-up stages.

Responsibility is fixed by role: academic grade concerns are for the Academic Advisor; attendance, Engagement Percentage
and Study Commitment concerns are for the Instructor. Staff see the recommendations of the students assigned to them
(Administrators see all), and only for data their role may view."""
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from ..db.models import Recommendation, Student, User, Configuration, StaffStudentAssignment
from ..security.principal import Actor
from ..security.permissions import require, effective_scope, student_in_scope
from .errors import NotFound, PermissionDenied
from .util import like_prefix, LIKE_ESCAPE

# Only real concerns are stored. MULTI, WATCH and POSITIVE are rule outputs of the Phase 3 engine that are not
# concerns of their own (MULTI restates the others, WATCH and POSITIVE are not problems), so they are not kept.
CONCERN_RULES = ("ATT_LOW", "ACA_LOW", "STUDY_LOW", "LEVEL_LOW")
CONCERN_LABEL = {"ATT_LOW": "Low attendance", "ACA_LOW": "Low academic grades", "STUDY_LOW": "Low study commitment",
                 "LEVEL_LOW": "Low Engagement Percentage"}
REQUIRED_PERMISSION = {"ATT_LOW": "student.view_attendance", "ACA_LOW": "student.view_academic",
                       "STUDY_LOW": "student.view_study", "LEVEL_LOW": "student.view_score"}
ROLE_NAME = {"instructor": "Instructor", "academic_advisor": "Academic Advisor"}


def required_permission(rule_id: str) -> str:
    return REQUIRED_PERMISSION.get(rule_id, "student.view_score")


def for_student(db: Session, student_id: str):
    return list(db.scalars(select(Recommendation).where(Recommendation.student_id == student_id).order_by(Recommendation.id)))


def sync(db: Session, student_id: str, recs: list, cfg: Configuration, now=None) -> dict:
    """Bring the student's stored recommendations in line with freshly evaluated ones (idempotent)."""
    current = {r.rule_id: r for r in for_student(db, student_id)}
    created, confirmed, cleared = [], [], []
    for rec in recs:
        if rec["student_id"] != student_id:
            raise ValueError("recommendation belongs to another student")
        rid = rec["rule_id"]
        if rid not in CONCERN_RULES:
            continue
        if rid in current:
            r = current.pop(rid)
            r.dimension, r.priority, r.gap, r.reason, r.reason_restricted = rec["dimension"], rec["priority"], rec["gap"], rec["reason"], rec["reason_restricted"]
            r.evidence, r.target_roles, r.action, r.configuration_id = rec["evidence"], list(rec["target_roles"]), rec["action"], cfg.id
            confirmed.append(r.id)
        else:
            r = Recommendation(student_id=student_id, rule_id=rid, dimension=rec["dimension"], priority=rec["priority"], gap=rec["gap"],
                               reason=rec["reason"], reason_restricted=rec["reason_restricted"], action=rec["action"],
                               target_roles=list(rec["target_roles"]), evidence=rec["evidence"], configuration_id=cfg.id)
            db.add(r)
            db.flush()
            created.append(r.id)
    for r in current.values():          # the condition no longer holds
        cleared.append(r.id)
        db.delete(r)
    if cleared:
        db.flush()
    return {"created": created, "confirmed": confirmed, "cleared": cleared}


# ------------------------------------------------------------------------------------------ visibility
def _routed_to(actor: Actor, rec: Recommendation) -> bool:
    return actor.is_system or actor.role == "administrator" or actor.role in (rec.target_roles or [])


def _visible(db: Session, actor: Actor, rec: Recommendation) -> bool:
    return _routed_to(actor, rec) and effective_scope(db, actor, required_permission(rec.rule_id)) != "none"


def visible_rule_ids(db: Session, actor: Actor) -> list:
    """Concern types this actor may see: routed to the actor's role AND backed by data the role may view."""
    from .configuration import active
    routing = active(db).settings["routing"]
    out = []
    for rid in CONCERN_RULES:
        if effective_scope(db, actor, required_permission(rid)) == "none":
            continue
        if actor.is_system or actor.role == "administrator" or actor.role in routing.get(rid, []):
            out.append(rid)
    return out


def _staff_by_student(db: Session, student_ids: list) -> dict:
    """{student_id: {role: [full names]}} for active staff assigned to those students."""
    if not student_ids:
        return {}
    rows = db.execute(select(StaffStudentAssignment.student_id, User.role, User.full_name)
                      .join(User, User.id == StaffStudentAssignment.user_id)
                      .where(StaffStudentAssignment.student_id.in_(student_ids), User.is_active.is_(True))
                      .order_by(User.full_name)).all()
    out = {}
    for sid, role, name in rows:
        out.setdefault(sid, {}).setdefault(role, []).append(name)
    return out


def serialize(db: Session, actor: Actor, rec: Recommendation, student: Student, staff: dict = None) -> dict:
    restricted = effective_scope(db, actor, "student.view_attendance") == "none"
    show_identity = effective_scope(db, actor, "student.view_identity") != "none"
    role = (rec.target_roles or [None])[0]
    d = {
        "id": rec.id, "student_id": rec.student_id,
        "student_name": f"{student.first_name or ''} {student.last_name or ''}".strip() or None if show_identity else None,
        "department": student.department.name if student.department else None,
        "rule_id": rec.rule_id, "concern": CONCERN_LABEL.get(rec.rule_id, rec.rule_id), "dimension": rec.dimension,
        "priority": rec.priority, "gap": rec.gap, "reason": rec.reason_restricted if restricted else rec.reason,
        "action": rec.action, "target_roles": list(rec.target_roles), "responsible_role": ROLE_NAME.get(role, role),
        "evidence": {k: v for k, v in (rec.evidence or {}).items() if not (restricted and k == "attendance")},
    }
    if actor.is_system or actor.role == "administrator":
        d["responsible_staff"] = (staff or {}).get(rec.student_id, {}).get(role, [])
    return d


# ------------------------------------------------------------------------------------------ reading
def _base(db: Session, actor: Actor):
    scope = require(db, actor, "recommendation.view")
    if scope not in ("all", "assigned"):
        raise PermissionDenied("no access to recommendations")
    stmt = select(Recommendation).join(Student, Student.student_id == Recommendation.student_id).where(Student.is_active.is_(True))
    if scope == "assigned":
        stmt = stmt.join(StaffStudentAssignment, (StaffStudentAssignment.student_id == Recommendation.student_id)
                         & (StaffStudentAssignment.user_id == actor.id))
    return stmt.where(Recommendation.rule_id.in_(visible_rule_ids(db, actor) or ["-"]))


def list_all(db: Session, actor: Actor, *, rule_id=None, search=None, department_id=None, page=1, page_size=50) -> dict:
    stmt = _base(db, actor)
    if search and search.strip():
        try:
            from . import student_search
            ids = [m["student_id"] for m in student_search.rank(db, actor, search, limit=2000)]
            stmt = stmt.where(Recommendation.student_id.in_(ids or ["-"]))
        except PermissionDenied:          # a role without student access: fall back to a plain ID prefix
            stmt = stmt.where(Recommendation.student_id.ilike(like_prefix(search), escape=LIKE_ESCAPE))
    if department_id is not None:
        stmt = stmt.where(Student.department_id == department_id)
    # counts by concern type (ignoring the type filter, so the filter chips always show the full picture)
    ids = stmt.with_only_columns(Recommendation.id).order_by(None).subquery()
    counts = dict(db.execute(select(Recommendation.rule_id, func.count()).where(Recommendation.id.in_(select(ids.c.id)))
                             .group_by(Recommendation.rule_id)).all())
    if rule_id:
        stmt = stmt.where(Recommendation.rule_id == rule_id)
    stmt = stmt.order_by(Recommendation.priority, Recommendation.student_id, Recommendation.id)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    staff = _staff_by_student(db, [r.student_id for r in rows]) if (actor.is_system or actor.role == "administrator") else {}
    students = {s.student_id: s for s in db.scalars(select(Student).where(Student.student_id.in_([r.student_id for r in rows])))} if rows else {}
    return {"items": [serialize(db, actor, r, students[r.student_id], staff) for r in rows], "total": total, "page": page,
            "page_size": page_size, "counts": {k: int(v) for k, v in counts.items()},
            "labels": {k: CONCERN_LABEL[k] for k in visible_rule_ids(db, actor)}}     # only the concern types this role may see


def _student_for(db, actor, student_id):
    scope = require(db, actor, "recommendation.view")
    s = db.get(Student, student_id)
    if s is None or scope not in ("all", "assigned") or not student_in_scope(db, actor, s, scope):
        raise NotFound(f"student {student_id} not found")
    return s


def list_for_student(db: Session, actor: Actor, student_id: str) -> list:
    s = _student_for(db, actor, student_id)
    rows = [r for r in for_student(db, student_id) if _visible(db, actor, r)]
    rows.sort(key=lambda r: (r.priority, r.id))
    staff = _staff_by_student(db, [student_id]) if (actor.is_system or actor.role == "administrator") else {}
    return [serialize(db, actor, r, s, staff) for r in rows]


def get(db: Session, actor: Actor, rec_id: int) -> Recommendation:
    rec = db.get(Recommendation, rec_id)
    if rec is None:
        raise NotFound(f"recommendation {rec_id} not found")
    _student_for(db, actor, rec.student_id)
    if not _visible(db, actor, rec):
        raise NotFound(f"recommendation {rec_id} not found")
    return rec


def detail(db: Session, actor: Actor, rec_id: int) -> dict:
    rec = get(db, actor, rec_id)
    s = db.get(Student, rec.student_id)
    staff = _staff_by_student(db, [rec.student_id]) if (actor.is_system or actor.role == "administrator") else {}
    return serialize(db, actor, rec, s, staff)
