from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user
from ...db.models import AuditLog
from ...security.principal import Actor
from ...security.permissions import require
from ...schemas.admin import AuditEntry

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("")
def list_audit(db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user),
               action: Optional[str] = Query(default=None, max_length=60), entity: Optional[str] = Query(default=None, max_length=40),
               page: int = Query(default=1, ge=1), page_size: int = Query(default=50, ge=1, le=200)):
    require(db, actor, "audit.view")
    stmt = select(AuditLog)
    if action and action.endswith("*"):            # e.g. "login.*" lists login.success, login.failure and login.locked
        prefix = action[:-1].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(AuditLog.action.like(prefix + "%", escape="\\"))
    elif action:
        stmt = stmt.where(AuditLog.action == action)
    if entity:
        stmt = stmt.where(AuditLog.entity == entity)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    items = [AuditEntry(id=r.id, at=r.at, actor=r.actor_label, action=r.action, entity=r.entity, entity_id=r.entity_id,
                        details=r.details or {}, request_id=r.request_id) for r in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size}

