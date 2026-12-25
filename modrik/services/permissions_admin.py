"""Administrator management of the permission matrix and per-user grants.

Only the Instructor, Academic Advisor and Department Coordinator are configurable. The Administrator has fixed,
full access that is never read from the matrix, so there is nothing here that could remove or restrict it. Each
configurable role also has hard limits (permissions.FORBIDDEN) that reflect its responsibilities; the matrix and
grants cannot lift them."""
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db.base import utcnow
from ..db.models import RolePermission, UserPermissionGrant, User
from ..security.principal import Actor
from ..security.permissions import require, PERMISSIONS, SCOPES, CONFIGURABLE_ROLES, is_forbidden
from .errors import NotFound, ValidationFailed
from . import audit


def _validate(role, permission, scope):
    if role == "administrator":
        raise ValidationFailed("the Administrator has fixed full access and cannot be configured")
    if role not in CONFIGURABLE_ROLES:
        raise ValidationFailed("unknown role")
    if permission not in PERMISSIONS:
        raise ValidationFailed("unknown permission")
    if scope not in SCOPES:
        raise ValidationFailed("scope must be all, assigned, department or none")
    if scope != "none" and is_forbidden(role, permission):
        raise ValidationFailed(f"the {role.replace('_', ' ')} role can never hold {permission}")


def matrix(db: Session, actor: Actor) -> list:
    require(db, actor, "permissions.manage")
    rows = db.scalars(select(RolePermission).order_by(RolePermission.role, RolePermission.permission)).all()
    present = {(r.role, r.permission): r.scope for r in rows}
    return [{"role": role, "permission": p, "scope": "none" if is_forbidden(role, p) else present.get((role, p), "none"),
             "locked": is_forbidden(role, p)} for role in CONFIGURABLE_ROLES for p in PERMISSIONS]


def set_role_permission(db: Session, actor: Actor, role: str, permission: str, scope: str, request_id=None) -> dict:
    require(db, actor, "permissions.manage")
    _validate(role, permission, scope)
    row = db.get(RolePermission, (role, permission))
    if row is None:
        row = RolePermission(role=role, permission=permission, scope=scope, updated_at=utcnow(), updated_by=actor.id)
        db.add(row)
    else:
        row.scope, row.updated_at, row.updated_by = scope, utcnow(), actor.id
    db.flush()
    audit.log(db, actor, "permission.set", "role_permission", f"{role}:{permission}", {"scope": scope}, request_id)
    return {"role": role, "permission": permission, "scope": scope}


def grants_for_user(db: Session, actor: Actor, user_id: int) -> list:
    require(db, actor, "permissions.manage")
    if db.get(User, user_id) is None:
        raise NotFound(f"user {user_id} not found")
    rows = db.scalars(select(UserPermissionGrant).where(UserPermissionGrant.user_id == user_id).order_by(UserPermissionGrant.permission))
    return [{"id": g.id, "user_id": g.user_id, "permission": g.permission, "scope": g.scope, "granted_at": g.granted_at,
             "expires_at": g.expires_at, "note": g.note} for g in rows]


def grant(db: Session, actor: Actor, user_id: int, permission: str, scope: str, expires_at=None, note: str = "", request_id=None) -> dict:
    require(db, actor, "permissions.manage")
    u = db.get(User, user_id)
    if u is None:
        raise NotFound(f"user {user_id} not found")
    _validate(u.role, permission, scope)       # rejects administrators: their access is fixed and needs no grants
    if expires_at is not None and expires_at <= utcnow():
        raise ValidationFailed("expires_at must be in the future")
    g = db.scalar(select(UserPermissionGrant).where(UserPermissionGrant.user_id == user_id, UserPermissionGrant.permission == permission))
    if g is None:
        g = UserPermissionGrant(user_id=user_id, permission=permission, scope=scope, granted_by=actor.id, granted_at=utcnow(),
                                expires_at=expires_at, note=(note or "")[:500])
        db.add(g)
    else:
        g.scope, g.granted_by, g.granted_at, g.expires_at, g.note = scope, actor.id, utcnow(), expires_at, (note or "")[:500]
    db.flush()
    audit.log(db, actor, "permission.grant", "user", user_id, {"permission": permission, "scope": scope,
              "expires_at": expires_at.isoformat() if expires_at else None}, request_id)
    return {"id": g.id, "user_id": user_id, "permission": permission, "scope": scope, "expires_at": expires_at, "note": g.note}


def revoke(db: Session, actor: Actor, user_id: int, permission: str, request_id=None) -> dict:
    require(db, actor, "permissions.manage")
    g = db.scalar(select(UserPermissionGrant).where(UserPermissionGrant.user_id == user_id, UserPermissionGrant.permission == permission))
    if g is None:
        raise NotFound("grant not found")
    db.delete(g)
    db.flush()
    audit.log(db, actor, "permission.revoke", "user", user_id, {"permission": permission}, request_id)
    return {"user_id": user_id, "permission": permission, "revoked": True}
