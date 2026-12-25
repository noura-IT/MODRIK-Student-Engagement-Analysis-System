from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user
from ...security.principal import Actor
from ...services import about as svc

router = APIRouter(tags=["about"])


@router.get("/about")
def about(db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    """Explanation of the active scoring configuration and of the limits of the index. Available to every signed-in
    role; it describes the method, not any student."""
    return svc.about(db)

