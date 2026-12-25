from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user, get_request_id
from ...security.principal import Actor
from ...schemas.admin import AssignmentIn
from ...services import assignments as svc

router = APIRouter(prefix="/users/{user_id}/students", tags=["assignments"])


@router.get("", response_model=list[str])
def list_assigned(user_id: int = Path(ge=1), db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.list_for_user(db, actor, user_id)


@router.post("")
def assign(body: AssignmentIn, user_id: int = Path(ge=1), db: Session = Depends(get_db, scope="function"),
           actor: Actor = Depends(get_current_user), request_id: str = Depends(get_request_id)):
    return svc.assign(db, actor, user_id, body.student_ids, request_id=request_id, department_id=body.department_id)


@router.delete("")
def unassign(body: AssignmentIn, user_id: int = Path(ge=1), db: Session = Depends(get_db, scope="function"),
             actor: Actor = Depends(get_current_user), request_id: str = Depends(get_request_id)):
    return svc.unassign(db, actor, user_id, body.student_ids, request_id=request_id, department_id=body.department_id)

