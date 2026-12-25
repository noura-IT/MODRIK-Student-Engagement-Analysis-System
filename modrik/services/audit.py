from sqlalchemy.orm import Session
from ..db.base import utcnow
from ..db.models import AuditLog
from ..security.principal import Actor


def log(db: Session, actor: Actor, action: str, entity: str, entity_id=None, details: dict = None, request_id: str = None):
    row = AuditLog(at=utcnow(), user_id=actor.id, actor_label=actor.label, action=action, entity=entity,
                   entity_id=None if entity_id is None else str(entity_id), details=details or {}, request_id=request_id)
    db.add(row)
    return row
