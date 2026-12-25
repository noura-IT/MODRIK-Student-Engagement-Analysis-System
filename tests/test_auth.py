import os
import unittest
from datetime import timedelta
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from modrik.api.app import create_app
from modrik.config import Settings, get_settings
from modrik.db.base import utcnow
from modrik.db.models import User, UserSession, AuditLog
from modrik.security import passwords
from modrik.services import auth
from modrik.services.errors import ValidationFailed
from .support import TempDB, seed_small, give_passwords, PASSWORD

CSRF = {"X-Requested-With": "modrik"}


def make_client(tdb, base_url="http://testserver", **settings_kw):
    app = create_app(Settings(tdb.url, "session", env="test", **settings_kw), engine=tdb.engine)
    return TestClient(app, base_url=base_url, headers=CSRF), app


class AuthTestBase(unittest.TestCase):
    def setUp(self):
        self.tdb = TempDB()
        with self.tdb.session() as db:
            self.users = seed_small(db)
            give_passwords(db)
        self.client, self.app = make_client(self.tdb)

    def tearDown(self):
        self.client.close()
        self.tdb.close()

    def login(self, username="admin", password=PASSWORD, client=None):
        return (client or self.client).post("/api/v1/auth/login", json={"username": username, "password": password})

    def db(self):
        return self.tdb.session()


class LoginTests(AuthTestBase):
    def test_login_success_sets_hardened_cookie_and_returns_me(self):
        r = self.login("instr")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["role"], "instructor"); self.assertFalse(body["must_change_password"])
        sc = r.headers["set-cookie"].lower()
        self.assertIn("modrik_session=", sc); self.assertIn("httponly", sc); self.assertIn("samesite=strict", sc)
        self.assertNotIn("secure", sc)    # plain HTTP request
        self.assertEqual(self.client.get("/api/v1/me").json()["username"], "instr")
        self.assertEqual(self.client.get("/api/v1/students").status_code, 200)

    def test_secure_flag_set_over_https_and_when_forced(self):
        c, _ = make_client(self.tdb, base_url="https://testserver")
        self.assertIn("secure", self.login("admin", client=c).headers["set-cookie"].lower())
        c2, _ = make_client(self.tdb, cookie_secure="always")
        self.assertIn("secure", self.login("admin", client=c2).headers["set-cookie"].lower())
        c3, _ = make_client(self.tdb, trust_proxy=True)
        r = c3.post("/api/v1/auth/login", json={"username": "admin", "password": PASSWORD}, headers={"X-Forwarded-Proto": "https"})
        self.assertIn("secure", r.headers["set-cookie"].lower())
        c4, _ = make_client(self.tdb)     # proxy header ignored unless trusted
        r = c4.post("/api/v1/auth/login", json={"username": "admin", "password": PASSWORD}, headers={"X-Forwarded-Proto": "https"})
        self.assertNotIn("secure", r.headers["set-cookie"].lower())
        for c in (c, c2, c3, c4):
            c.close()

    def test_failures_are_generic_and_audited(self):
        bad_user = self.login("nobody", "Whatever-123456")
        bad_pw = self.login("admin", "wrong-password-123")
        self.assertEqual(bad_user.status_code, 401); self.assertEqual(bad_pw.status_code, 401)
        self.assertEqual(bad_user.json()["detail"], bad_pw.json()["detail"])
        with self.db() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "login.failure")), 2)
            self.assertEqual(db.scalar(select(func.count()).select_from(UserSession)), 0)

    def test_inactive_user_cannot_login_and_gets_generic_error(self):
        with self.db() as db:
            db.scalar(select(User).where(User.username == "instr")).is_active = False
            db.commit()
        r = self.login("instr")
        self.assertEqual((r.status_code, r.json()["detail"]), (401, auth.GENERIC_LOGIN_ERROR))

    def test_lockout_after_five_failures_and_expiry(self):
        for _ in range(5):
            self.assertEqual(self.login("advisor", "bad-password-1234").status_code, 401)
        self.assertEqual(self.login("advisor").status_code, 401)      # correct password, but locked
        with self.db() as db:
            u = db.scalar(select(User).where(User.username == "advisor"))
            self.assertIsNotNone(u.locked_until)
            self.assertEqual(db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "login.locked")), 1)
            u.locked_until = utcnow() - timedelta(seconds=1)
            db.commit()
        self.assertEqual(self.login("advisor").status_code, 200)

    def test_rate_limit_per_address(self):
        codes = [self.login("nobody", "x").status_code for _ in range(22)]
        self.assertEqual(codes[:20], [401] * 20); self.assertEqual(codes[20:], [429, 429])

    def test_unauthenticated_and_bad_cookie(self):
        self.assertEqual(self.client.get("/api/v1/students").status_code, 401)
        self.client.cookies.set("modrik_session", "not-a-real-token")
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)

    def test_dev_header_does_not_work_in_session_mode(self):
        r = TestClient(self.app).get("/api/v1/students", headers={"X-Dev-User": "admin"})
        self.assertEqual(r.status_code, 401)


class SessionTests(AuthTestBase):
    def test_tokens_and_passwords_are_never_stored_in_plaintext(self):
        r = self.login("admin")
        token = self.client.cookies.get("modrik_session")
        self.assertTrue(token)
        with self.db() as db:
            s = db.scalar(select(UserSession))
            self.assertEqual(s.token_hash, auth.hash_token(token)); self.assertNotEqual(s.token_hash, token)
            u = db.scalar(select(User).where(User.username == "admin"))
            self.assertTrue(u.password_hash.startswith("$2b$"))
        with open(self.tdb.path, "rb") as fh:
            raw = fh.read()
        self.assertNotIn(token.encode(), raw)
        self.assertNotIn(PASSWORD.encode(), raw)

    def test_logout_revokes_session_and_clears_cookie(self):
        self.login("instr")
        token = self.client.cookies.get("modrik_session")
        r = self.client.post("/api/v1/auth/logout")
        self.assertEqual(r.status_code, 200)
        self.client.cookies.set("modrik_session", token)           # replay the old token
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)
        with self.db() as db:
            self.assertEqual(db.scalar(select(UserSession.revoked_reason)), "logout")

    def test_idle_and_absolute_expiry(self):
        self.login("instr")
        with self.db() as db:
            s = db.scalar(select(UserSession))
            s.last_seen_at = utcnow() - timedelta(minutes=31)
            db.commit()
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)
        self.login("instr")
        with self.db() as db:
            s = db.scalars(select(UserSession).order_by(UserSession.id.desc())).first()
            s.expires_at = utcnow() - timedelta(seconds=1)
            db.commit()
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)
        self.login("instr")
        self.assertEqual(self.client.get("/api/v1/me").status_code, 200)

    def test_activity_extends_idle_window(self):
        self.login("instr")
        with self.db() as db:
            s = db.scalar(select(UserSession)); s.last_seen_at = utcnow() - timedelta(minutes=29); db.commit()
        self.assertEqual(self.client.get("/api/v1/me").status_code, 200)
        with self.db() as db:
            self.assertLess(utcnow() - db.scalar(select(UserSession.last_seen_at)), timedelta(minutes=1))

    def test_deactivation_revokes_sessions_immediately(self):
        admin = self.client
        other, _ = make_client(self.tdb)
        self.login("admin", client=admin); self.login("instr", client=other)
        self.assertEqual(other.get("/api/v1/me").status_code, 200)
        uid = self.users["instructor"]["id"]
        self.assertEqual(admin.patch(f"/api/v1/users/{uid}", json={"is_active": False}).status_code, 200)
        self.assertEqual(other.get("/api/v1/me").status_code, 401)
        with self.db() as db:
            self.assertEqual(db.scalar(select(UserSession.revoked_reason).where(UserSession.user_id == uid)), "deactivated")
            self.assertEqual(db.scalar(select(AuditLog.details).where(AuditLog.action == "user.update")).get("sessions_revoked"), 1)
        self.assertEqual(self.login("instr", client=other).status_code, 401)
        other.close()

    def test_password_change_revokes_all_sessions_and_requires_new_login(self):
        c1, c2 = self.client, make_client(self.tdb)[0]
        self.login("advisor", client=c1); self.login("advisor", client=c2)
        r = c1.post("/api/v1/auth/change-password", json={"current_password": PASSWORD, "new_password": "A-brand-new-Pass-77"})
        self.assertEqual(r.status_code, 200); self.assertEqual(r.json()["sessions_revoked"], 2)
        self.assertEqual(c1.get("/api/v1/me").status_code, 401); self.assertEqual(c2.get("/api/v1/me").status_code, 401)
        self.assertEqual(self.login("advisor", PASSWORD).status_code, 401)
        self.assertEqual(self.login("advisor", "A-brand-new-Pass-77").status_code, 200)
        c2.close()

    def test_password_change_rules(self):
        self.login("advisor")
        url = "/api/v1/auth/change-password"
        self.assertEqual(self.client.post(url, json={"current_password": "wrong-password-1", "new_password": "Another-Strong-Pass-1"}).status_code, 400)
        for weak in ("short1!", "password12345678", "qwertyuiop12345", "advisor-advisor-1", "aaaaaaaaaaaaaaaa", "x" * 80):
            r = self.client.post(url, json={"current_password": PASSWORD, "new_password": weak})
            self.assertEqual(r.status_code, 422, weak)
        self.assertEqual(self.client.post(url, json={"current_password": PASSWORD, "new_password": PASSWORD}).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/me").status_code, 200)   # nothing was revoked by the failed attempts

    def test_admin_reset_revokes_sessions_and_forces_change(self):
        admin = self.client
        other, _ = make_client(self.tdb)
        self.login("admin", client=admin); self.login("instr", client=other)
        r = admin.post(f"/api/v1/users/{self.users['instructor']['id']}/reset-password")
        self.assertEqual(r.status_code, 200)
        temp = r.json()["temporary_password"]
        self.assertGreaterEqual(len(temp), 16)
        self.assertEqual(other.get("/api/v1/me").status_code, 401)
        self.assertEqual(self.login("instr", PASSWORD, client=other).status_code, 401)
        me = self.login("instr", temp, client=other).json()
        self.assertTrue(me["must_change_password"]); self.assertEqual(me["menu"], [])
        other.close()


class FirstLoginTests(AuthTestBase):
    def test_new_account_temporary_password_flow(self):
        self.login("admin")
        r = self.client.post("/api/v1/users", json={"username": "newstaff", "full_name": "New Staff", "role": "instructor"})
        self.assertEqual(r.status_code, 201)
        temp = r.json()["temporary_password"]
        with self.db() as db:
            u = db.scalar(select(User).where(User.username == "newstaff"))
            self.assertTrue(u.must_change_password); self.assertNotEqual(u.password_hash, temp); self.assertTrue(u.password_hash.startswith("$2b$"))
        self.assertNotIn("temporary_password", self.client.get(f"/api/v1/users/{r.json()['id']}").json())
        staff, _ = make_client(self.tdb)
        me = self.login("newstaff", temp, client=staff)
        self.assertEqual(me.status_code, 200); self.assertTrue(me.json()["must_change_password"])
        self.assertEqual(staff.get("/api/v1/me").status_code, 200)
        r = staff.get("/api/v1/students")
        self.assertEqual((r.status_code, r.json()["detail"]), (403, "password change required"))
        self.assertEqual(staff.post("/api/v1/auth/change-password", json={"current_password": temp, "new_password": "Fresh-Secret-Pass-5"}).status_code, 200)
        self.assertEqual(self.login("newstaff", temp, client=staff).status_code, 401)
        me = self.login("newstaff", "Fresh-Secret-Pass-5", client=staff).json()
        self.assertFalse(me["must_change_password"]); self.assertTrue(me["menu"])
        staff.close()

    def test_me_menu_and_permissions_follow_the_role(self):
        expected = {
            "admin": {"students", "recommendations", "department_statistics", "department_comparison", "university_statistics", "users",
                      "configuration", "permissions", "audit", "login_history", "logout_history", "data"},
            "instr": {"students", "recommendations"},
            "advisor": {"students", "recommendations"},
            "coord": {"department_statistics", "department_comparison", "university_statistics"},   # one Coordinator, all departments
        }
        for user, keys in expected.items():
            c, _ = make_client(self.tdb)
            body = self.login(user, client=c).json()
            self.assertEqual({m["key"] for m in body["menu"]}, keys, user)
            c.close()
        c, _ = make_client(self.tdb)
        perms = self.login("advisor", client=c).json()["permissions"]
        for p in ("student.view_attendance", "student.view_study", "student.view_score"):
            self.assertNotIn(p, perms)
        self.assertIn("student.view_academic", perms)
        c.close()


class CsrfAndConfigTests(AuthTestBase):
    def test_state_changing_requests_need_the_custom_header(self):
        self.login("admin")
        bare = TestClient(self.app, cookies=self.client.cookies)       # same cookie, no X-Requested-With
        r = bare.patch("/api/v1/students/S0006", json={"attendance": 71})
        self.assertEqual((r.status_code, r.json()["error"]), (403, "CsrfCheckFailed"))
        self.assertEqual(bare.post("/api/v1/auth/login", json={"username": "admin", "password": PASSWORD}).status_code, 403)
        self.assertEqual(bare.get("/api/v1/me").status_code, 200)       # reads need no header
        self.assertEqual(self.client.patch("/api/v1/students/S0006", json={"attendance": 71}).status_code, 200)

    def test_security_headers(self):
        r = self.client.get("/api/v1/health")
        self.assertEqual(r.headers["x-content-type-options"], "nosniff"); self.assertEqual(r.headers["cache-control"], "no-store")
        self.assertEqual(r.headers["x-frame-options"], "DENY")
        self.assertNotIn("access-control-allow-origin", r.headers)

    def test_dev_header_mode_is_impossible_in_production(self):
        with self.assertRaises(ValueError):
            Settings("sqlite://", "dev_header")                           # default env is production
        with self.assertRaises(ValueError):
            Settings("sqlite://", "dev_header", env="production")
        Settings("sqlite://", "dev_header", env="development"); Settings("sqlite://", "dev_header", env="test")
        with self.assertRaises(ValueError):
            Settings("sqlite://", "session", env="staging")
        old = {k: os.environ.get(k) for k in ("MODRIK_AUTH_MODE", "MODRIK_ENV")}
        try:
            os.environ["MODRIK_AUTH_MODE"] = "dev_header"; os.environ.pop("MODRIK_ENV", None)
            with self.assertRaises(ValueError):
                get_settings()                                            # env var route, MODRIK_ENV unset = production
            os.environ["MODRIK_ENV"] = "production"
            with self.assertRaises(ValueError):
                get_settings()
            with self.assertRaises(ValueError):
                create_app(get_settings())
            os.environ["MODRIK_ENV"] = "development"
            self.assertEqual(get_settings().auth_mode, "dev_header")
            os.environ.pop("MODRIK_AUTH_MODE")
            self.assertEqual(get_settings().auth_mode, "session"); self.assertEqual(get_settings().env, "development")
        finally:
            for k, v in old.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def test_default_settings_are_production_with_session_auth(self):
        old = {k: os.environ.pop(k, None) for k in ("MODRIK_AUTH_MODE", "MODRIK_ENV")}
        try:
            s = get_settings()
            self.assertEqual((s.env, s.auth_mode), ("production", "session"))
        finally:
            for k, v in old.items():
                if v is not None:
                    os.environ[k] = v


class PasswordUnitTests(unittest.TestCase):
    def test_hash_verify_and_rules(self):
        h = passwords.hash_password("Some-Long-Passphrase-1")
        self.assertTrue(passwords.verify_password("Some-Long-Passphrase-1", h)); self.assertFalse(passwords.verify_password("some-long-passphrase-1", h))
        self.assertFalse(passwords.verify_password("x", None)); self.assertFalse(passwords.verify_password("x", "not-a-hash"))
        self.assertNotEqual(passwords.hash_password("Some-Long-Passphrase-1"), h)     # salted
        passwords.validate_password("Some-Long-Passphrase-1", "alice")
        for bad in ("short", "Welcome123456789", "alice-is-the-user-1", "a" * 13, "é" * 40):
            with self.assertRaises(ValidationFailed):
                passwords.validate_password(bad, "alice")
        for _ in range(20):
            passwords.validate_password(passwords.generate_temporary_password())
