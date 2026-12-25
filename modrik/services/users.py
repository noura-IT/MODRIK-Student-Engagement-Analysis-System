"""Staff accounts (passwords and login arrive in Phase 5)."""
import re
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..config import ROLES
from ..db.base import utcnow
from ..db.models import User, Department
from ..security.principal import Actor
from ..security.permissions import require
from ..security import passwords
from .errors import NotFound, ValidationFailed, Conflict
from . import audit, auth

USERNAME = re.compile(r"^[a-z0-9][a-z0-9_.-]{2,49}$")


def _check(db, role, department_id, email, user_id=None, active=True):
    if role not in ROLES:
        raise ValidationFailed(f"role must be one of {', '.join(ROLES)}")
    if role == "department_coordinator":
        if department_id is not None:
            raise ValidationFailed("the Department Coordinator covers the whole university and has no department")
        # exactly one coordinator for the whole university
        if active:
            other = db.scalar(select(User).where(User.role == "department_coordinator", User.is_active.is_(True),
                                                 User.id != (user_id if user_id is not None else -1)))
            if other is not None:
                raise ValidationFailed(f"there is already an active Department Coordinator ({other.username}); the university has only one")
    if department_id is not None and db.get(Department, department_id) is None:
        raise ValidationFailed(f"department {department_id} does not exist")
    if email is not None and (len(email) > 254 or "@" not in email):
        raise ValidationFailed("email must contain @ and be at most 254 characters")


def serialize(u: User) -> dict:
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "email": u.email, "role": u.role,
            "department_id": u.department_id, "is_active": u.is_active, "created_at": u.created_at,
            "updated_at": u.updated_at, "last_login_at": u.last_login_at}


def create_user(db: Session, actor: Actor, *, username: str, full_name: str, role: str, department_id=None, email=None,
                request_id=None) -> dict:
    require(db, actor, "users.manage")
    uname = (username or "").strip().lower()
    if not USERNAME.match(uname):
        raise ValidationFailed("username must be 3-50 characters: letters, digits, '.', '_' or '-'")
    if not full_name or len(full_name.strip()) < 2 or len(full_name) > 150:
        raise ValidationFailed("full_name must be 2-150 characters")
    _check(db, role, department_id, email)
    if db.scalar(select(User).where(User.username == uname)) is not None:
        raise Conflict(f"username {uname!r} already exists")
    now = utcnow()
    u = User(username=uname, full_name=full_name.strip(), email=email, role=role, department_id=department_id,
             is_active=True, created_at=now, created_by=actor.id, updated_at=now)
    db.add(u)
    db.flush()
    temp = passwords.generate_temporary_password(uname)
    auth.set_password(db, u, temp, must_change=True, now=now)
    audit.log(db, actor, "user.create", "user", u.id, {"username": uname, "role": role, "department_id": department_id}, request_id)
    out = serialize(u)
    out["temporary_password"] = temp      # returned once, to the creating administrator only; never stored in plaintext
    return out


def update_user(db: Session, actor: Actor, user_id: int, changes: dict, request_id=None) -> dict:
    require(db, actor, "users.manage")
    u = db.get(User, user_id)
    if u is None:
        raise NotFound(f"user {user_id} not found")
    allowed = {"full_name", "email", "role", "department_id", "is_active"}
    bad = set(changes) - allowed
    if bad:
        raise ValidationFailed(f"cannot change {sorted(bad)}")
    role = changes.get("role", u.role)
    if role == "department_coordinator":
        changes.setdefault("department_id", None)
    dept = changes.get("department_id", u.department_id)
    _check(db, role, dept, changes.get("email", u.email), user_id=u.id, active=changes.get("is_active", u.is_active))
    if "full_name" in changes and (not changes["full_name"] or len(changes["full_name"].strip()) < 2 or len(changes["full_name"]) > 150):
        raise ValidationFailed("full_name must be 2-150 characters")
    if changes.get("is_active") is False and actor.id == u.id:
        raise ValidationFailed("you cannot deactivate your own account")
    if u.role == "administrator" and (role != "administrator" or changes.get("is_active") is False):
        others = db.scalar(select(User).where(User.role == "administrator", User.is_active.is_(True), User.id != u.id))
        if others is None:
            raise ValidationFailed("the last active administrator cannot be demoted or deactivated")
    changed = {}
    for k, v in changes.items():
        if getattr(u, k) != v:
            changed[k] = v
            setattr(u, k, v.strip() if isinstance(v, str) else v)
    if changed:
        u.updated_at = utcnow()
        revoked = 0
        if changes.get("is_active") is False:
            revoked = auth.revoke_all(db, u.id, "deactivated", u.updated_at)
        audit.log(db, actor, "user.update", "user", u.id, {"fields": sorted(changed), "sessions_revoked": revoked}, request_id)
    db.flush()
    return serialize(u)


def list_users(db: Session, actor: Actor) -> list:
    require(db, actor, "users.manage")
    return [serialize(u) for u in db.scalars(select(User).order_by(User.username))]


def get_user(db: Session, actor: Actor, user_id: int) -> dict:
    require(db, actor, "users.manage")
    u = db.get(User, user_id)
    if u is None:
        raise NotFound(f"user {user_id} not found")
    return serialize(u)


def active_by_username(db: Session, username: str):
    u = db.scalar(select(User).where(User.username == (username or "").strip().lower()))
    return u if (u is not None and u.is_active) else None

