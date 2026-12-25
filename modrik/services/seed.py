"""Idempotent seeding of what the application needs before any data: the approved configuration (version 1)
and the permission matrix."""
from sqlalchemy.orm import Session
from ..security.permissions import seed_matrix
from .configuration import ensure_seed as ensure_config


def ensure_seed(db: Session, actor_id=None) -> dict:
    created_cfg = ensure_config(db, actor_id)
    n_perm = seed_matrix(db, actor_id)
    return {"configuration_created": created_cfg, "permission_rows_created": n_perm}
