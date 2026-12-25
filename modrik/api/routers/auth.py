from fastapi import APIRouter, Depends, Request, Response, Path
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user, get_current_user_any, get_request_id, cookie_is_secure, COOKIE_NAME
from ...security.principal import Actor
from ...schemas.auth import LoginIn, ChangePasswordIn, MeOut, TemporaryPasswordOut
from ...services import auth as svc

router = APIRouter(tags=["authentication"])


def _cookie_args(request: Request) -> dict:
    return dict(key=COOKIE_NAME, httponly=True, samesite="strict", secure=cookie_is_secure(request), path="/")


@router.post("/auth/login", response_model=MeOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db, scope="function"),
          request_id: str = Depends(get_request_id)):
    ip = request.client.host if request.client else None
    token, user = svc.login(db, body.username, body.password, ip=ip, limiter=request.app.state.login_limiter, request_id=request_id)
    response.set_cookie(value=token, max_age=int(svc.ABSOLUTE_TIMEOUT.total_seconds()), **_cookie_args(request))
    return svc.me_payload(db, Actor(id=user.id, username=user.username, role=user.role, department_id=user.department_id))


@router.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user_any),
           request_id: str = Depends(get_request_id)):
    svc.logout(db, request.cookies.get(COOKIE_NAME), actor, request_id=request_id)
    response.delete_cookie(**_cookie_args(request))
    return {"status": "logged_out"}


@router.post("/auth/change-password")
def change_password(body: ChangePasswordIn, request: Request, response: Response, db: Session = Depends(get_db, scope="function"),
                    actor: Actor = Depends(get_current_user_any), request_id: str = Depends(get_request_id)):
    out = svc.change_password(db, actor, body.current_password, body.new_password, request_id=request_id)
    response.delete_cookie(**_cookie_args(request))     # every session, including this one, was revoked
    return {"status": "password_changed", "sessions_revoked": out["sessions_revoked"], "login_required": True}


@router.get("/me", response_model=MeOut)
def me(db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user_any)):
    return svc.me_payload(db, actor)


@router.post("/users/{user_id}/reset-password", response_model=TemporaryPasswordOut)
def reset_password(user_id: int = Path(ge=1), db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user),
                   request_id: str = Depends(get_request_id)):
    return svc.reset_password(db, actor, user_id, request_id=request_id)

