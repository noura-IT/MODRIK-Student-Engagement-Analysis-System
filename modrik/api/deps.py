"""Request-scoped dependencies: database session, request id and the acting user.

Authentication: the browser sends the session cookie set at login. A session whose user must still change a
temporary password may only use /me, /auth/change-password and /auth/logout. MODRIK_AUTH_MODE=dev_header (only
possible when MODRIK_ENV is development or test) additionally accepts the X-Dev-User header."""
import uuid
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session
from ..security.principal import Actor, actor_from_user
from ..services import users as user_service, auth as auth_service

COOKIE_NAME = "modrik_session"


def get_db(request: Request):
    db: Session = request.app.state.session_factory()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_request_id(request: Request) -> str:
    rid = getattr(request.state, "request_id", None)
    if not rid:
        rid = uuid.uuid4().hex[:16]
        request.state.request_id = rid
    return rid


def cookie_is_secure(request: Request) -> bool:
    s = request.app.state.settings
    if s.cookie_secure == "always" or request.url.scheme == "https":
        return True
    return bool(s.trust_proxy and request.headers.get("x-forwarded-proto", "").lower() == "https")


def _resolve(request: Request, db: Session, x_dev_user, allow_password_change: bool) -> Actor:
    token = request.cookies.get(COOKIE_NAME)
    found = auth_service.authenticate_token(db, token) if token else None
    if found is not None:
        user, _session = found
        if user.must_change_password and not allow_password_change:
            raise HTTPException(status_code=403, detail="password change required")
        return actor_from_user(user)
    if request.app.state.settings.auth_mode == "dev_header" and x_dev_user:
        u = user_service.active_by_username(db, x_dev_user)
        if u is not None:
            return actor_from_user(u)
    raise HTTPException(status_code=401, detail="authentication required")


def get_current_user(request: Request, db: Session = Depends(get_db, scope="function"),
                     x_dev_user: str | None = Header(default=None, alias="X-Dev-User")) -> Actor:
    return _resolve(request, db, x_dev_user, allow_password_change=False)


def get_current_user_any(request: Request, db: Session = Depends(get_db, scope="function"),
                         x_dev_user: str | None = Header(default=None, alias="X-Dev-User")) -> Actor:
    """Like get_current_user, but also accepts a session that must still change its temporary password."""
    return _resolve(request, db, x_dev_user, allow_password_change=True)

