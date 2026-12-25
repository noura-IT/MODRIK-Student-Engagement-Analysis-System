"""Authentication: login, sessions, lockout, password change and reset.

Design (approved in Phase 5):
  * Server-side sessions. The browser holds a random token in an HttpOnly cookie; the database holds only its
    SHA-256, so a database leak does not yield usable sessions. Plaintext passwords are never stored.
  * 5 failed attempts lock the account for 15 minutes. Unknown user, wrong password, inactive account and locked
    account all give the same generic answer.
  * Sessions end after 30 minutes without activity or 8 hours in total, and are revoked at once on logout,
    password change, password reset and deactivation.
"""
import hashlib
import secrets
import threading
from collections import deque, defaultdict
from datetime import timedelta
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from ..db.base import utcnow
from ..db.models import User, UserSession
from ..security import passwords
from ..security.principal import Actor, SYSTEM, actor_from_user
from ..security.permissions import PERMISSIONS, effective_scope, require
from . import audit
from .errors import AuthError, BadRequest, RateLimited, NotFound, ValidationFailed

IDLE_TIMEOUT = timedelta(minutes=30)
ABSOLUTE_TIMEOUT = timedelta(hours=8)
MAX_FAILED_ATTEMPTS = 5
LOCK_DURATION = timedelta(minutes=15)
GENERIC_LOGIN_ERROR = "invalid username or password"
ANONYMOUS = Actor(id=None, username="anonymous", role="administrator", is_system=False)


class RateLimiter:
    """Sliding-window limit per client address on the login endpoint (in memory; one server process)."""

    def __init__(self, limit=20, window=timedelta(minutes=5)):
        self.limit, self.window = limit, window
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, now):
        with self._lock:
            q = self._hits[key or "unknown"]
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                raise RateLimited("too many login attempts; try again later")
            q.append(now)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _record_failure(db: Session, user: User, now, request_id=None):
    user.failed_attempts = (user.failed_attempts or 0) + 1
    if user.failed_attempts >= MAX_FAILED_ATTEMPTS:
        user.locked_until = now + LOCK_DURATION
        user.failed_attempts = 0
        audit.log(db, ANONYMOUS, "login.locked", "user", user.id, {"username": user.username,
                  "locked_until": user.locked_until.isoformat()}, request_id)


def login(db: Session, username: str, password: str, ip: str = None, now=None, limiter: RateLimiter = None,
          request_id=None):
    """Returns (token, user). Raises AuthError with a generic message on any failure. Failures are committed
    here (before raising) because the request transaction rolls back on exceptions."""
    now = now or utcnow()
    if limiter is not None:
        limiter.check(ip, now)
    uname = (username or "").strip().lower()
    user = db.scalar(select(User).where(User.username == uname))
    if user is None or not user.password_hash:
        passwords.burn_time()
        audit.log(db, ANONYMOUS, "login.failure", "user", None, {"username": uname[:50], "reason": "unknown"}, request_id)
        db.commit()
        raise AuthError(GENERIC_LOGIN_ERROR)
    locked = user.locked_until is not None and now < user.locked_until
    ok = passwords.verify_password(password, user.password_hash)
    if locked or not user.is_active or not ok:
        if not locked and user.is_active and not ok:
            _record_failure(db, user, now, request_id)
        reason = "locked" if locked else ("inactive" if not user.is_active else "bad_password")
        audit.log(db, ANONYMOUS, "login.failure", "user", user.id, {"username": user.username, "reason": reason}, request_id)
        db.commit()
        raise AuthError(GENERIC_LOGIN_ERROR)
    user.failed_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    token = secrets.token_urlsafe(32)
    db.add(UserSession(user_id=user.id, token_hash=hash_token(token), created_at=now, last_seen_at=now,
                       expires_at=now + ABSOLUTE_TIMEOUT, ip=(ip or "")[:45] or None))
    audit.log(db, actor_from_user(user), "login.success", "user", user.id, {}, request_id)
    db.flush()
    return token, user


def authenticate_token(db: Session, token: str, now=None):
    """Returns (user, session) for a valid session, else None. Updates last_seen_at."""
    if not token:
        return None
    now = now or utcnow()
    s = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if s is None or s.revoked_at is not None or now >= s.expires_at or now - s.last_seen_at > IDLE_TIMEOUT:
        return None
    user = db.get(User, s.user_id)
    if user is None or not user.is_active:
        return None
    s.last_seen_at = now
    return user, s


def logout(db: Session, token: str, actor: Actor, now=None, request_id=None):
    now = now or utcnow()
    s = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token or "")))
    if s is not None and s.revoked_at is None:
        s.revoked_at, s.revoked_reason = now, "logout"
        audit.log(db, actor, "logout", "user", s.user_id, {}, request_id)


def revoke_all(db: Session, user_id: int, reason: str, now=None) -> int:
    now = now or utcnow()
    res = db.execute(update(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
                     .values(revoked_at=now, revoked_reason=reason))
    return res.rowcount or 0


def set_password(db: Session, user: User, new_password: str, must_change: bool, now=None):
    """Validate, hash and store a password; clears lockout. Callers revoke sessions."""
    passwords.validate_password(new_password, user.username)
    now = now or utcnow()
    user.password_hash = passwords.hash_password(new_password)
    user.must_change_password = must_change
    user.password_changed_at = now
    user.failed_attempts = 0
    user.locked_until = None
    user.updated_at = now


def change_password(db: Session, actor: Actor, current_password: str, new_password: str, now=None, request_id=None):
    now = now or utcnow()
    user = db.get(User, actor.id)
    if user is None:
        raise NotFound("user not found")
    if not passwords.verify_password(current_password, user.password_hash):
        _record_failure(db, user, now, request_id)
        audit.log(db, actor, "password.change_failed", "user", user.id, {}, request_id)
        db.commit()
        raise BadRequest("current password is incorrect")
    if passwords.verify_password(new_password, user.password_hash):
        raise ValidationFailed("the new password must differ from the current one")
    set_password(db, user, new_password, must_change=False, now=now)
    n = revoke_all(db, user.id, "password_change", now)
    audit.log(db, actor, "password.change", "user", user.id, {"sessions_revoked": n}, request_id)
    return {"sessions_revoked": n}


def reset_password(db: Session, actor: Actor, user_id: int, now=None, request_id=None) -> dict:
    """Administrator reset: returns a one-time temporary password (shown once, never stored in plaintext)."""
    require(db, actor, "users.manage")
    user = db.get(User, user_id)
    if user is None:
        raise NotFound(f"user {user_id} not found")
    now = now or utcnow()
    temp = passwords.generate_temporary_password(user.username)
    set_password(db, user, temp, must_change=True, now=now)
    n = revoke_all(db, user.id, "password_reset", now)
    audit.log(db, actor, "password.reset", "user", user.id, {"sessions_revoked": n}, request_id)
    return {"user_id": user.id, "username": user.username, "temporary_password": temp, "must_change_password": True}


# ------------------------------------------------------------------------------------------ /me
MENU = (  # (key, label, permission that unlocks it)
    ("students", "Students", "student.access"),
    ("recommendations", "Recommendations", "recommendation.view"),
    ("department_statistics", "Department statistics", "stats.department"),
    ("department_comparison", "Department comparison", "stats.compare_departments"),
    ("university_statistics", "University statistics", "stats.university"),
    ("users", "Users", "users.manage"),
    ("configuration", "Engagement settings", "config.manage"),
    ("permissions", "Roles and permissions", "permissions.manage"),
    ("audit", "Audit log", "audit.view"),
    ("login_history", "Login History", "audit.view"),
    ("logout_history", "Logout History", "audit.view"),
    ("data", "Dataset Update", "data.export"),
)


def me_payload(db: Session, actor: Actor) -> dict:
    user = db.get(User, actor.id)
    scopes = {p: effective_scope(db, actor, p) for p in PERMISSIONS}
    return {
        "id": user.id, "username": user.username, "full_name": user.full_name, "role": user.role,
        "department_id": user.department_id, "must_change_password": user.must_change_password,
        "permissions": {p: s for p, s in scopes.items() if s != "none"},
        "menu": [] if user.must_change_password else [{"key": k, "label": l} for k, l, perm in MENU if scopes.get(perm, "none") != "none"],
    }

