"""Which students an Instructor or Academic Advisor is responsible for (only the Administrator may change this).

An assignment is simply "this staff member is responsible for this student". It has no dates, terms or history:
adding and removing is all there is. Staff see only the students assigned to them (their "My Students")."""
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db.base import utcnow
from ..db.models import StaffStudentAssignment, User, Student
from ..security.principal import Actor
from ..security.permissions import require
from .errors import NotFound, ValidationFailed
from . import audit

ASSIGNABLE_ROLES = ("instructor", "academic_advisor")


def _user(db, user_id):
    u = db.get(User, user_id)
    if u is None:
        raise NotFound(f"user {user_id} not found")
    if u.role not in ASSIGNABLE_ROLES:
        raise ValidationFailed("students can only be assigned to instructors and academic advisors")
    return u


def _resolve(db, student_ids, department_id):
    """The student ids a request refers to: the explicit list, or every active student of the department."""
    if department_id is not None:
        from ..db.models import Department
        if db.get(Department, department_id) is None:
            raise NotFound(f"department {department_id} not found")
        return list(db.scalars(select(Student.student_id).where(Student.department_id == department_id, Student.is_active.is_(True))
                               .order_by(Student.student_id)))
    if not student_ids:
        raise ValidationFailed("give at least one student id, or a department")
    return list(dict.fromkeys(student_ids))


def assign(db: Session, actor: Actor, user_id: int, student_ids: list, request_id=None, department_id=None) -> dict:
    require(db, actor, "assignments.manage")
    u = _user(db, user_id)
    now = utcnow()
    added, existing, missing = [], [], []
    for sid in _resolve(db, student_ids, department_id):
        if db.get(Student, sid) is None:
            missing.append(sid)
            continue
        if db.get(StaffStudentAssignment, (u.id, sid)) is not None:
            existing.append(sid)
            continue
        db.add(StaffStudentAssignment(user_id=u.id, student_id=sid, assigned_by=actor.id, assigned_at=now))
        added.append(sid)
    if missing:
        raise NotFound(f"students not found: {missing[:10]}")
    db.flush()
    if added:
        details = {"students": added} if department_id is None else {"department_id": department_id, "count": len(added)}
        audit.log(db, actor, "assignment.add", "user", u.id, details, request_id)
    return {"user_id": u.id, "added": added, "already_assigned": existing}


def unassign(db: Session, actor: Actor, user_id: int, student_ids: list, request_id=None, department_id=None) -> dict:
    require(db, actor, "assignments.manage")
    u = _user(db, user_id)
    removed = []
    for sid in _resolve(db, student_ids, department_id):
        row = db.get(StaffStudentAssignment, (u.id, sid))
        if row is not None:
            db.delete(row)
            removed.append(sid)
    db.flush()
    if removed:
        details = {"students": removed} if department_id is None else {"department_id": department_id, "count": len(removed)}
        audit.log(db, actor, "assignment.remove", "user", u.id, details, request_id)
    return {"user_id": u.id, "removed": removed}


def list_for_user(db: Session, actor: Actor, user_id: int) -> list:
    require(db, actor, "assignments.manage")
    _user(db, user_id)
    return list(db.scalars(select(StaffStudentAssignment.student_id).where(StaffStudentAssignment.user_id == user_id)
                           .order_by(StaffStudentAssignment.student_id)))


def staff_for_student(db: Session, actor: Actor, student_id: str) -> dict:
    """The staff responsible for one student, and the staff who could be added (Administrator only)."""
    require(db, actor, "assignments.manage")
    if db.get(Student, student_id) is None:
        raise NotFound(f"student {student_id} not found")
    assigned = db.execute(select(User.id, User.username, User.full_name, User.role)
                          .join(StaffStudentAssignment, StaffStudentAssignment.user_id == User.id)
                          .where(StaffStudentAssignment.student_id == student_id).order_by(User.full_name)).all()
    ids = {a[0] for a in assigned}
    candidates = db.execute(select(User.id, User.username, User.full_name, User.role)
                            .where(User.role.in_(ASSIGNABLE_ROLES), User.is_active.is_(True)).order_by(User.full_name)).all()
    pack = lambda r: {"id": r[0], "username": r[1], "full_name": r[2], "role": r[3]}
    return {"assigned": [pack(a) for a in assigned], "available": [pack(c) for c in candidates if c[0] not in ids]}
