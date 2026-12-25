from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user, get_request_id
from ...security.principal import Actor
from ...schemas.admin import UserCreate, UserUpdate, UserOut, UserCreated
from ...services import users as svc

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.list_users(db, actor)


@router.post("", response_model=UserCreated, status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user),
                request_id: str = Depends(get_request_id)):
    return svc.create_user(db, actor, username=body.username, full_name=body.full_name, role=body.role,
                           department_id=body.department_id, email=body.email, request_id=request_id)


@router.get("/{user_id}", response_model=UserOut)
def get_user(user_id: int = Path(ge=1), db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.get_user(db, actor, user_id)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(body: UserUpdate, user_id: int = Path(ge=1), db: Session = Depends(get_db, scope="function"),
                actor: Actor = Depends(get_current_user), request_id: str = Depends(get_request_id)):
    return svc.update_user(db, actor, user_id, body.model_dump(exclude_unset=True), request_id=request_id)

