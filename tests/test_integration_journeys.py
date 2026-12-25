"""End-to-end journeys on a database built exactly as a real installation is: Alembic migrations, first administrator,
real login sessions, the real dataset imported through the API. Tests run in numbered order and share state, because
each journey continues from the previous one. Skipped if the primary dataset is not available."""
import hashlib
import json
import os
import re
import sqlite3
import shutil
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.migration import MigrationContext
from modrik import cli, backup
from modrik.api.app import create_app
from modrik.config import Settings, ROOT, DATASET_SHA256
from modrik.core import scoring as core_scoring
from modrik.db.models import Student, EngagementScore, Recommendation, User
from modrik.db.session import make_engine, make_session_factory
from modrik.security.principal import SYSTEM
from modrik.security.permissions import DEFAULT_MATRIX
from modrik.services import users as user_service, configuration
from modrik.services.auth import RateLimiter
from modrik.services.engagement import evaluate_student
from modrik.services.recommendations import CONCERN_RULES
from .support import DATASET

CSRF = {"X-Requested-With": "modrik"}
NEW_PW = "Integration-Test-Pass-9"
V1_SCORES = ROOT / "stage2_engagement_scores" / "engagement_scores.csv"
V1_SHA = "AF72F719FEC9FCE5862C7B4FA61F20C9EEF4FA0731E0736C2847B740AD1EF450"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest().upper()


def walk(obj, path=""):
    """Yield (key path, key, value) for every dict key and (path, None, value) for strings in a JSON structure."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield path + "/" + k, k, v
            yield from walk(v, path + "/" + k)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v, path)
    elif isinstance(obj, str):
        yield path, None, obj


FORBIDDEN_KEYS = {
    "academic_advisor": {"attendance", "attendance_score", "study_hours", "study_commitment_score", "engagement_score", "level", "computed_at"},
    "instructor": set(),          # the Instructor works with score, grades, attendance and study
}
FORBIDDEN_WORDS = {"academic_advisor": ("attendance", "study", "engagement"), "instructor": ()}


@unittest.skipUnless(os.path.exists(DATASET), "primary dataset not available")
class JourneyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="modrik_journey_")
        cls.db_path = os.path.join(cls.dir, "journey.db")
        cls.url = "sqlite:///" + cls.db_path.replace("\\", "/")
        cls._env = {k: os.environ.get(k) for k in ("MODRIK_DATABASE_URL", "MODRIK_ENV", "MODRIK_AUTH_MODE")}
        os.environ.update(MODRIK_DATABASE_URL=cls.url, MODRIK_ENV="test")
        os.environ.pop("MODRIK_AUTH_MODE", None)
        cls.settings = Settings(cls.url, "session", env="test")
        cls.seed = cli.init_db(cls.settings)                      # real migrations + seed, as `modrik init-db`
        cls.engine = make_engine(cls.url)
        cls.Session = make_session_factory(cls.engine)
        cls.app = create_app(cls.settings, engine=cls.engine)
        cls.app.state.login_limiter = RateLimiter(limit=10_000)
        cls.clients, cls.ids, cls.passwords = {}, {}, {}
        cls.state = {}

    @classmethod
    def tearDownClass(cls):
        for c in cls.clients.values():
            c.close()
        cls.engine.dispose()
        for k, v in cls._env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        shutil.rmtree(cls.dir, ignore_errors=True)

    # ------------------------------------------------------------------------------------------ helpers
    def client(self, name):
        return self.clients[name]

    def new_client(self, name):
        c = TestClient(self.app, headers=CSRF)
        self.clients[name] = c
        return c

    def first_login(self, name, username, temp):
        """Temporary password -> forced change -> real login. Returns the signed-in client."""
        c = TestClient(self.app, headers=CSRF)
        me = c.post("/api/v1/auth/login", json={"username": username, "password": temp}).json()
        self.assertTrue(me["must_change_password"], username)
        self.assertEqual(c.get("/api/v1/students").status_code, 403)               # blocked until the password is changed
        r = c.post("/api/v1/auth/change-password", json={"current_password": temp, "new_password": NEW_PW})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(c.get("/api/v1/me").status_code, 401)                    # every session was revoked
        me = c.post("/api/v1/auth/login", json={"username": username, "password": NEW_PW}).json()
        self.assertFalse(me["must_change_password"])
        self.clients[name] = c
        return c

    def get(self, who, path, **kw):
        return self.clients[who].get("/api/v1" + path, **kw)

    def levels(self):
        with self.Session() as db:
            rows = db.execute(select(EngagementScore.level, func.count()).group_by(EngagementScore.level)).all()
        return {k: v for k, v in rows}

    # ------------------------------------------------------------------------------------------ journeys
    def test_01_first_run_setup_and_import(self):
        self.assertTrue(self.seed["configuration_created"]); self.assertEqual(self.seed["permission_rows_created"], sum(len(v) for v in DEFAULT_MATRIX.values()))
        with self.Session() as db:
            first = user_service.create_user(db, SYSTEM, username="firstadmin", full_name="First Administrator", role="administrator")
            db.commit()
        admin = self.first_login("admin", "firstadmin", first["temporary_password"])
        self.assertEqual(admin.get("/api/v1/statistics/university").json()["students"], 0)      # empty system, no crash
        r = admin.post("/api/v1/import/dataset", json={"path": DATASET})
        self.assertEqual(r.status_code, 200, r.text)
        rep = r.json()
        self.assertEqual((rep["students_inserted"], rep["sha256"], rep["verified_levels_match"]), (5000, DATASET_SHA256, True))
        self.assertEqual(rep["levels_in_database"], {"Low": 502, "Medium": 3858, "High": 640})
        self.assertEqual(rep["recommendations_created"], 4344)     # stored concerns only
        self.assertEqual(admin.post("/api/v1/import/dataset", json={"path": DATASET}).status_code, 409)      # runs once
        stats = admin.get("/api/v1/statistics/university").json()
        self.assertEqual((stats["students"], stats["levels"]), (5000, {"Low": 502, "Medium": 3858, "High": 640}))
        self.assertEqual(sum(b["count"] for b in stats["histogram"]), 5000)
        self.assertEqual(stats["concerns"]["total"], 4344)
        self.assertEqual([d["department"] for d in stats["departments"]], ["Business", "CS", "Engineering", "Mathematics"])

    def test_02_staff_accounts_and_assignments(self):
        admin = self.client("admin")
        depts = {d["name"]: d["id"] for d in admin.get("/api/v1/departments").json()}
        self.state["cs"] = depts["CS"]
        specs = [("instr", "int_instr", "Integration Instructor", "instructor", None), ("advisor", "int_advisor", "Integration Advisor", "academic_advisor", None),
                 ("coord", "int_coord", "Integration Coordinator", "department_coordinator", None)]
        for name, uname, full, role, dept in specs:
            r = admin.post("/api/v1/users", json={"username": uname, "full_name": full, "role": role, "department_id": dept})
            self.assertEqual(r.status_code, 201, r.text)
            self.ids[name] = r.json()["id"]
            self.first_login(name, uname, r.json()["temporary_password"])
        sids = [f"S{1000 + i}" for i in range(150)]
        for name in ("instr", "advisor"):
            r = admin.post(f"/api/v1/users/{self.ids[name]}/students", json={"student_ids": sids})
            self.assertEqual(len(r.json()["added"]), 150)
        self.assertEqual(self.get("instr", "/students").json()["total"], 150)
        self.assertEqual(len(self.get("coord", "/departments").json()), 4)       # the single Coordinator covers every department

    def test_03_recommendations_pdf_and_roles(self):
        recs = self.get("instr", "/recommendations", params={"page_size": 200}).json()["items"]
        self.assertTrue(recs)
        self.assertEqual({r["rule_id"] for r in recs} - {"ATT_LOW", "STUDY_LOW", "LEVEL_LOW"}, set())     # academic concerns go to the advisor
        att = [r for r in recs if r["rule_id"] == "ATT_LOW"][0]
        sid = att["student_id"]; self.state["followed_up"] = sid
        for gone in ("status", "due_at", "assigned_to", "events"):
            self.assertNotIn(gone, att)
        adv_view = self.get("advisor", f"/students/{sid}/recommendations").json()
        self.assertEqual({r["rule_id"] for r in adv_view} - {"ACA_LOW"}, set())
        self.assertEqual(self.get("advisor", f"/recommendations/{att['id']}").status_code, 404)     # advisor cannot open it by id
        self.assertEqual(self.get("advisor", f"/recommendations/{att['id']}/report.pdf").status_code, 404)
        r = self.get("instr", f"/recommendations/{att['id']}/report.pdf")
        self.assertEqual(r.status_code, 200); self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertIn(att["student_id"].encode(), r.content[:0] + r.headers["content-disposition"].encode())
        aca = [r for r in self.get("advisor", "/recommendations", params={"page_size": 50}).json()["items"] if r["rule_id"] == "ACA_LOW"][0]
        r = self.get("advisor", f"/recommendations/{aca['id']}/report.pdf")
        self.assertEqual(r.status_code, 200); self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertEqual(self.get("instr", f"/recommendations/{aca['id']}/report.pdf").status_code, 404)   # not the instructor's concern
        aud = self.get("admin", "/audit", params={"action": "report.generate"}).json()
        self.assertEqual({a["actor"] for a in aud["items"]}, {"int_instr", "int_advisor"}); self.assertGreaterEqual(aud["total"], 2)
    def test_04_data_correction_recomputes_everything(self):
        admin, instr = self.client("admin"), self.client("instr")
        recs = [r for r in self.get("instr", "/recommendations", params={"page_size": 200}).json()["items"]
                if r["rule_id"] == "ATT_LOW" and r["student_id"] != self.state["followed_up"]]
        sid = recs[0]["student_id"]; self.state["corrected"] = sid
        before = self.get("admin", f"/students/{sid}").json()
        self.assertLess(before["attendance"], 60)
        self.assertEqual(self.client("instr").patch(f"/api/v1/students/{sid}", json={"attendance": 95}).status_code, 403)
        r = admin.patch(f"/api/v1/students/{sid}", json={"attendance": 95.0, "note": "attendance sheet corrected"})
        self.assertEqual(r.status_code, 200, r.text)
        after = r.json()
        # score recomputed, and equal to an independent calculation with the approved core module
        expect = core_scoring.score_student({"student_id": sid, "attendance": after["attendance"], "total_score": after["total_score"], "study_hours": after["study_hours"]})
        self.assertEqual((after["engagement_score"], after["level"]), (expect["engagement"], expect["level"]))
        self.assertGreater(after["engagement_score"], before["engagement_score"])
        # the attendance concern disappeared by itself; history and audit were written
        open_rules = {x["rule_id"] for x in self.get("instr", f"/students/{sid}/recommendations").json()}
        self.assertNotIn("ATT_LOW", open_rules)
        hist = self.get("instr", f"/students/{sid}/history").json()
        self.assertEqual([(h["field"], h["old_value"], h["new_value"], h["note"]) for h in hist][0][0], "attendance")
        self.assertEqual(hist[0]["actor"], "firstadmin")
        self.assertTrue(any(a["entity_id"] == sid for a in self.get("admin", "/audit", params={"action": "student.update"}).json()["items"]))

    def test_05_settings_change_flows_to_the_coordinator_dashboard(self):
        admin, cs = self.client("admin"), self.state["cs"]
        self.assertEqual(admin.post("/api/v1/recompute").status_code, 200)            # normalise the stored concerns first
        base = self.get("coord", f"/departments/{cs}/statistics").json()
        v1 = admin.get("/api/v1/configurations/active").json()
        proposed = json.loads(json.dumps(v1["settings"])); proposed["rules"]["thresholds"]["study"] = 100 / 3
        pv = admin.post("/api/v1/configurations/preview", json={"settings": proposed}).json()
        self.assertEqual(pv["students"], 5000); self.assertEqual(pv["students_changing_level"], 0)
        self.assertLess(pv["proposed"]["recommendations_by_rule"]["STUDY_LOW"], pv["current"]["recommendations_by_rule"]["STUDY_LOW"])
        self.assertEqual(self.get("coord", f"/departments/{cs}/statistics").json(), base)      # preview changed nothing
        v2 = admin.post("/api/v1/configurations", json={"settings": proposed, "note": "journey: stricter study threshold"}).json()
        self.assertFalse(v2["is_active"])
        self.assertEqual(admin.post(f"/api/v1/configurations/{v2['id']}/activate").status_code, 200)
        changed = self.get("coord", f"/departments/{cs}/statistics").json()
        self.assertLess(changed["concerns"]["by_type"]["STUDY_LOW"], base["concerns"]["by_type"]["STUDY_LOW"])
        self.assertEqual(changed["levels"], base["levels"])                                 # thresholds on concerns do not move levels
        self.assertIn("mean_study_commitment", changed)                                     # approved: study aggregates stay visible to coordinators
        self.assertIn("STUDY_LOW", base["concerns"]["by_type"])
        # the coordinator still gets aggregates only
        blob = json.dumps(changed)
        self.assertNotIn("student_id", blob); self.assertNotIn('"first_name"', blob)
        for path in ("/students", "/students/S1000", "/recommendations", "/students/S1000/recommendations", "/users"):
            self.assertEqual(self.get("coord", path).status_code, 403, path)                 # no individual students, ever
        for path in ("/statistics/university", "/statistics/departments"):
            self.assertEqual(self.get("coord", path).status_code, 200, path)                 # all departments, aggregates only
        # return to the approved configuration and confirm everything is restored
        self.assertEqual(admin.post(f"/api/v1/configurations/{v1['id']}/activate").status_code, 200)
        self.assertEqual(self.get("coord", f"/departments/{cs}/statistics").json()["concerns"]["by_type"], base["concerns"]["by_type"])
        self.assertEqual(self.levels(), {"Low": 502, "Medium": 3858, "High": 640} if True else {})

    def test_06_role_boundaries_hold_across_every_response(self):
        problems = []
        sids = [f"S{1000 + i}" for i in range(0, 150, 7)]
        for role, who in (("academic_advisor", "advisor"), ("instructor", "instr")):
            paths = ["/me", "/departments", "/students?page_size=200", "/recommendations?page_size=200"]
            paths += [f"/students/{s}" for s in sids] + [f"/students/{s}/recommendations" for s in sids] + [f"/students/{s}/history" for s in sids[:5]]
            for p in paths:
                r = self.get(who, p)
                self.assertEqual(r.status_code, 200, f"{who} {p} {r.status_code}")
                for kpath, key, val in walk(r.json()):
                    if key in FORBIDDEN_KEYS[role] and not p.startswith("/me"):
                        problems.append(f"{role} {p}: key {key}")
                    if isinstance(val, str) and not p.startswith("/me") and not p.startswith("/departments"):
                        low = val.lower()
                        problems += [f"{role} {p}: '{w}' in text {val[:60]!r}" for w in FORBIDDEN_WORDS[role] if w in low and key is None]
            perms = self.get(who, "/me").json()["permissions"]
            problems += [f"{role} /me lists {p}" for p in (("student.view_study", "student.view_score", "student.view_attendance") if role == "academic_advisor" else ()) if p in perms]
        self.assertEqual(problems, [])
        # students outside the assignment are invisible, not forbidden
        self.assertEqual(self.get("instr", "/students/S4000").status_code, 404)
        # the coordinator's whole API surface carries no individual record
        r = self.get("coord", f"/departments/{self.state['cs']}/statistics")
        self.assertEqual(r.status_code, 200)
        blob = json.dumps(r.json())
        self.assertIsNone(re.search(r"S\d{4}", blob))

    def test_06b_how_modrik_works_is_open_to_every_role_and_follows_the_active_configuration(self):
        for who in ("admin", "instr", "advisor", "coord"):
            r = self.get(who, "/about")
            self.assertEqual(r.status_code, 200, who)
            a = r.json()
            self.assertEqual(a["scoring"]["weights"], {"attendance": 0.4, "academic": 0.4, "study": 0.2})
            self.assertEqual((a["scoring"]["level_low_below"], a["scoring"]["level_high_at_or_above"]), (60.0, 80.0))
            self.assertIn("not scientifically validated", a["limitations"][0])
            self.assertIn("No machine-learning model", a["machine_learning"]["decision"])
            self.assertNotIn("student_id", json.dumps(a))
        self.assertEqual(TestClient(self.app, headers=CSRF).get("/api/v1/about").status_code, 401)
        admin = self.client("admin")
        base = json.loads(json.dumps(admin.get("/api/v1/configurations/active").json()["settings"]))
        changed = json.loads(json.dumps(base)); changed["scoring"].update(level_low_below=55.0, level_high_at_or_above=85.0)
        changed["scoring"]["weights"] = {"attendance": 0.5, "academic": 0.3, "study": 0.2}
        v = admin.post("/api/v1/configurations", json={"settings": changed, "note": "about test"}).json()
        self.assertEqual(admin.post("/api/v1/configurations/%d/activate" % v["id"]).status_code, 200)
        live = self.get("advisor", "/about").json()["scoring"]                              # the explanation follows the active settings
        self.assertEqual((live["weights"]["attendance"], live["level_low_below"], live["level_high_at_or_above"]), (0.5, 55.0, 85.0))
        self.assertEqual(admin.post("/api/v1/configurations/1/activate").status_code, 200)
        self.assertEqual(self.get("advisor", "/about").json()["scoring"]["weights"]["attendance"], 0.4)
        self.assertEqual(self.levels(), {"Low": 502, "Medium": 3858, "High": 640})

    def test_07_deactivation_and_lockout(self):
        admin = self.client("admin")
        self.assertEqual(self.get("instr", "/me").status_code, 200)
        self.assertEqual(admin.patch(f"/api/v1/users/{self.ids['instr']}", json={"is_active": False}).status_code, 200)
        self.assertEqual(self.get("instr", "/me").status_code, 401)                           # open session ended immediately
        self.assertEqual(self.client("instr").post("/api/v1/auth/login", json={"username": "int_instr", "password": NEW_PW}).status_code, 401)
        probe = TestClient(self.app, headers=CSRF)
        for _ in range(5):
            self.assertEqual(probe.post("/api/v1/auth/login", json={"username": "int_advisor", "password": "wrong-password-123"}).status_code, 401)
        self.assertEqual(probe.post("/api/v1/auth/login", json={"username": "int_advisor", "password": NEW_PW}).status_code, 401)   # locked
        temp = admin.post(f"/api/v1/users/{self.ids['advisor']}/reset-password").json()["temporary_password"]
        self.assertEqual(self.get("advisor", "/me").status_code, 401)                          # reset also ended the session
        self.assertEqual(probe.post("/api/v1/auth/login", json={"username": "int_advisor", "password": temp}).status_code, 200)   # unlocked
        actions = {a["action"] for a in self.get("admin", "/audit", params={"page_size": 200}).json()["items"]}
        for a in ("login.success", "login.failure", "login.locked", "password.change", "password.reset", "user.update", "data.import", "student.update"):
            self.assertIn(a, actions)
        probe.close()

    def test_08_data_integrity_and_approved_inputs_unchanged(self):
        con = sqlite3.connect(self.db_path)
        self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(con.execute("SELECT COUNT(*) FROM (SELECT student_id, rule_id FROM recommendations GROUP BY 1,2 HAVING COUNT(*) > 1)").fetchone()[0], 0)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM students s LEFT JOIN engagement_scores e USING(student_id) WHERE e.student_id IS NULL").fetchone()[0], 0)
        self.assertEqual([c[1] for c in con.execute("PRAGMA table_info(recommendations)") if c[1] in ('status', 'due_at', 'closed_at', 'assigned_to')], [])   # no follow-up columns
        self.assertEqual(con.execute("SELECT COUNT(*) FROM sessions WHERE token_hash NOT GLOB '[0-9a-f]*' OR length(token_hash) <> 64").fetchone()[0], 0)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM users WHERE password_hash IS NULL OR password_hash NOT LIKE '$2b$%'").fetchone()[0], 0)
        con.close()
        with self.Session() as db:
            cfg = configuration.active(db)
            self.assertEqual(cfg.id, 1)
            bad = 0
            for s in db.scalars(select(Student)):
                scored, recs = evaluate_student(s, cfg.settings)
                row = db.get(EngagementScore, s.student_id)
                if (row.engagement_score, row.level) != (scored["engagement"], scored["level"]):
                    bad += 1
                want = sorted(r["rule_id"] for r in recs if r["rule_id"] in CONCERN_RULES)
                have = sorted(r.rule_id for r in db.scalars(select(Recommendation).where(Recommendation.student_id == s.student_id)))
                if want != have:
                    bad += 1
            self.assertEqual(bad, 0)
            self.assertEqual(db.scalar(select(func.count()).select_from(Student)), 5000)
        self.assertEqual(sha256(DATASET), DATASET_SHA256)
        self.assertEqual(sha256(V1_SCORES), V1_SHA)

    def test_09_restart_persistence_and_migrations_current(self):
        admin = self.client("admin")
        engine2 = make_engine(self.url)
        app2 = create_app(self.settings, engine=engine2)                                      # a "restarted" server on the same database
        c2 = TestClient(app2, headers=CSRF)
        c2.cookies.update(admin.cookies)
        self.assertEqual(c2.get("/api/v1/me").json()["username"], "firstadmin")               # sessions live in the database
        self.assertEqual(c2.get("/api/v1/statistics/university").json()["students"], 5000)
        head = ScriptDirectory.from_config(cli.alembic_config()).get_current_head()
        with engine2.connect() as conn:
            self.assertEqual(MigrationContext.configure(conn).get_current_revision(), head)
        c2.close(); engine2.dispose()

    def test_10_backup_and_restore_round_trip_at_full_size(self):
        bk = Path(self.dir) / "bk"
        m = backup.backup_database(self.url, bk)
        v = backup.verify_backup(m["path"])
        self.assertEqual((v["counts"]["students"], v["counts"]["users"], v["counts"]["engagement_scores"]), (5000, 4, 5000))
        self.assertGreater(v["counts"]["audit_log"], 20)

        def fingerprint(path):
            con = sqlite3.connect(path)
            try:
                scores = con.execute("SELECT group_concat(student_id || ':' || engagement_score || ':' || level, ';') FROM (SELECT * FROM engagement_scores ORDER BY student_id)").fetchone()[0]
                recs = con.execute("SELECT group_concat(student_id || rule_id || priority, ';') FROM (SELECT * FROM recommendations ORDER BY id)").fetchone()[0]
                return hashlib.sha256(((scores or "") + (recs or "")).encode()).hexdigest()
            finally:
                con.close()
        original = fingerprint(self.db_path)
        # (a) restore into a brand-new location and compare everything that matters
        fresh_url = "sqlite:///" + (bk / "fresh.db").as_posix()
        out = backup.restore_database(fresh_url, m["path"], safety_dir=bk)
        self.assertEqual(out["counts"], v["counts"]); self.assertEqual(fingerprint(bk / "fresh.db"), original)
        # (b) damage the live database, "stop the server", restore, and confirm the service picks up where it left off
        con = sqlite3.connect(self.db_path); con.execute("UPDATE students SET attendance = 1 WHERE student_id = ?", ("S1000",)); con.execute("DELETE FROM users WHERE username = ?", ("int_coord",))
        con.execute("PRAGMA foreign_keys=OFF"); con.commit(); con.close()
        self.engine.dispose()
        res = backup.restore_database(self.url, m["path"], safety_dir=bk)
        self.assertTrue(Path(res["safety_backup"]).exists())
        self.assertEqual(fingerprint(self.db_path), original)
        engine3 = make_engine(self.url)
        app3 = create_app(self.settings, engine=engine3)
        c3 = TestClient(app3, headers=CSRF); c3.cookies.update(self.client("admin").cookies)
        self.assertEqual(c3.get("/api/v1/me").status_code, 200)                              # sessions came back with the data
        self.assertEqual(c3.get("/api/v1/students/S1000").json()["attendance"], 97.36)
        self.assertEqual(sorted(u["username"] for u in c3.get("/api/v1/users").json()), ["firstadmin", "int_advisor", "int_coord", "int_instr"])
        self.assertEqual(c3.get("/api/v1/statistics/university").json()["levels"], {"Low": 502, "Medium": 3858, "High": 640})
        c3.close(); engine3.dispose()

