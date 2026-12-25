"""The permission matrix and how it is applied.

A permission has a SCOPE for a role: 'all' (every student / every department), 'assigned' (students assigned to
the user), 'department' (aggregates of the user's own department), or 'none' (denied). Anything not present in
the table is denied. A per-user grant (not expired) overrides the role's row for that permission.

Column visibility is expressed as field groups, each guarded by one permission, so a student record returned to
a role never contains a field that role may not see.
"""
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..config import ROLES
from ..db.base import utcnow
from ..db.models import RolePermission, UserPermissionGrant, StaffStudentAssignment
from .principal import Actor
from ..services.errors import PermissionDenied

PERMISSIONS = (
    "student.access",            # whether a student row may be seen at all (row scope)
    "student.view_identity",     # names, e-mail, internet access (display-only group)
    "student.view_academic",     # Total_Score, components, Grade
    "student.view_attendance",   # Attendance (%)
    "student.view_study",        # study hours, Study Commitment
    "student.view_score",        # Engagement Percentage and Level
    "student.edit",              # change attendance, grades, study hours, identity fields
    "recommendation.view",       # see recommendations and generate their PDF reports (no follow-up actions exist)
    "stats.department",
    "stats.compare_departments",
    "stats.university",
    "users.manage",
    "assignments.manage",
    "config.manage",
    "permissions.manage",
    "audit.view",
    "data.import",
    "data.export",
)
SCOPES = ("all", "assigned", "department", "none")

# The Administrator is NOT part of the configurable matrix: administrator access is fixed in code (see
# effective_scope) and cannot be restricted by any table row or per-user grant. Only these three roles are configurable.
CONFIGURABLE_ROLES = ("instructor", "academic_advisor", "department_coordinator")

# Default policy for the configurable roles (owner decision, Nov 2026). Absent = denied.
#   Instructor: Engagement Percentage, grades, attendance and Study Commitment of ASSIGNED students.
#   Academic Advisor: grades of ASSIGNED students only (no attendance, study or Engagement Percentage).
#   Department Coordinator (one for the whole university): aggregated statistics only, never student records.
DEFAULT_MATRIX = {
    "instructor": {
        "student.access": "assigned", "student.view_identity": "assigned", "student.view_academic": "assigned",
        "student.view_attendance": "assigned", "student.view_study": "assigned", "student.view_score": "assigned",
        "recommendation.view": "assigned",
    },
    "academic_advisor": {
        "student.access": "assigned", "student.view_identity": "assigned", "student.view_academic": "assigned",
        "recommendation.view": "assigned",
    },
    "department_coordinator": {
        "stats.department": "all", "stats.compare_departments": "all", "stats.university": "all",
    },
}

# Hard limits that no matrix row or grant can lift. They express the role responsibilities.
ADMIN_ONLY = frozenset({"users.manage", "assignments.manage", "config.manage", "permissions.manage", "audit.view",
                        "data.import", "data.export", "student.edit"})
_STUDENT_DATA = frozenset({"student.access", "student.view_identity", "student.view_academic", "student.view_attendance",
                           "student.view_study", "student.view_score", "recommendation.view"})
FORBIDDEN = {
    "instructor": ADMIN_ONLY,
    "academic_advisor": ADMIN_ONLY | {"student.view_attendance", "student.view_study", "student.view_score"},
    "department_coordinator": ADMIN_ONLY | _STUDENT_DATA,
}


def is_forbidden(role: str, permission: str) -> bool:
    """True when the role may never hold this permission, whatever the table says."""
    return permission in FORBIDDEN.get(role, ())

FIELD_GROUPS = {
    "student.view_identity": ("first_name", "last_name", "email", "internet_access_at_home"),
    "student.view_academic": ("total_score", "midterm_score", "final_score", "assignments_avg", "quizzes_avg",
                              "participation_score", "projects_score", "grade", "academic_score"),
    "student.view_attendance": ("attendance", "attendance_score"),
    "student.view_study": ("study_hours", "study_commitment_score"),
    "student.view_score": ("engagement_score", "level", "computed_at"),
}
ALWAYS_VISIBLE = ("student_id", "department_id", "department", "is_active", "updated_at")
EDITABLE_FIELDS = ("attendance", "total_score", "study_hours", "midterm_score", "final_score", "assignments_avg",
                   "quizzes_avg", "participation_score", "projects_score", "grade", "first_name", "last_name",
                   "email", "internet_access_at_home", "department_id", "is_active")


def seed_matrix(db: Session, actor_id=None) -> int:
    """Insert the default matrix if the table is empty. Returns the number of rows inserted."""
    if db.scalar(select(RolePermission).limit(1)) is not None:
        return 0
    now = utcnow()
    n = 0
    for role, perms in DEFAULT_MATRIX.items():
        for perm, scope in perms.items():
            db.add(RolePermission(role=role, permission=perm, scope=scope, updated_at=now, updated_by=actor_id))
            n += 1
    db.flush()
    return n


def effective_scope(db: Session, actor: Actor, permission: str, now: datetime = None) -> str:
    if permission not in PERMISSIONS:
        raise ValueError(f"unknown permission {permission!r}")
    if actor.is_system or actor.role == "administrator":
        return "all"          # fixed full access: never read from the table, so it can never be removed or restricted
    if is_forbidden(actor.role, permission):
        return "none"
    now = now or utcnow()
    if actor.id is not None:
        grant = db.scalar(select(UserPermissionGrant).where(UserPermissionGrant.user_id == actor.id,
                                                            UserPermissionGrant.permission == permission))
        if grant is not None and (grant.expires_at is None or grant.expires_at > now):
            return grant.scope
    row = db.get(RolePermission, (actor.role, permission))
    return row.scope if row is not None else "none"


def require(db: Session, actor: Actor, permission: str) -> str:
    """Return the scope, or raise PermissionDenied when the scope is 'none'."""
    scope = effective_scope(db, actor, permission)
    if scope == "none":
        raise PermissionDenied(f"{actor.role} may not {permission}")
    return scope


def visible_fields(db: Session, actor: Actor) -> set:
    fields = set(ALWAYS_VISIBLE)
    for perm, group in FIELD_GROUPS.items():
        if effective_scope(db, actor, perm) != "none":
            fields.update(group)
    return fields


def student_in_scope(db: Session, actor: Actor, student, scope: str) -> bool:
    if scope == "all":
        return True
    if scope == "assigned":
        return db.get(StaffStudentAssignment, (actor.id, student.student_id)) is not None
    if scope == "department":
        return actor.department_id is not None and student.department_id == actor.department_id
    return False


def assigned_student_ids(db: Session, actor: Actor) -> list:
    return list(db.scalars(select(StaffStudentAssignment.student_id).where(StaffStudentAssignment.user_id == actor.id)))


def validate_role(role: str):
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}")
