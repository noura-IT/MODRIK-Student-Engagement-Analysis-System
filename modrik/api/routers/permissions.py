from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user, get_request_id
from ...security.principal import Actor
from ...schemas.admin import RolePermissionIn, GrantIn
from ...services import permissions_admin as svc

router = APIRouter(prefix="/permissions", tags=["permissions"])


@router.get("/matrix")
def matrix(db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.matrix(db, actor)


@router.put("/matrix")
def set_role_permission(body: RolePermissionIn, db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user),
                        request_id: str = Depends(get_request_id)):
    return svc.set_role_permission(db, actor, body.role, body.permission, body.scope, request_id=request_id)


@router.get("/grants/{user_id}")
def grants(user_id: int = Path(ge=1), db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.grants_for_user(db, actor, user_id)


@router.put("/grants/{user_id}")
def grant(body: GrantIn, user_id: int = Path(ge=1), db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user),
          request_id: str = Depends(get_request_id)):
    return svc.grant(db, actor, user_id, body.permission, body.scope, body.expires_at, body.note, request_id=request_id)


@router.delete("/grants/{user_id}/{permission}")
def revoke(user_id: int = Path(ge=1), permission: str = Path(max_length=50), db: Session = Depends(get_db, scope="function"),
           actor: Actor = Depends(get_current_user), request_id: str = Depends(get_request_id)):
    return svc.revoke(db, actor, user_id, permission, request_id=request_id)

