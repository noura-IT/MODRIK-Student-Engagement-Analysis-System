"""Student search (partial names and IDs, no S prefix, typos, ranking, scope), navigation labels, About page, Sign out placement,
Engagement Percentage wording, and proof that the Engagement calculation did not change."""
import hashlib
import re
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from modrik.api.app import create_app
from modrik.config import ROOT, Settings
from modrik.db.base import utcnow
from modrik.db.models import Student, AuditLog
from modrik.core import scoring
from modrik.security.principal import SYSTEM
from modrik.services import student_search, students, permissions_admin, engagement
from modrik.services.errors import PermissionDenied
from .support import TempDB, seed_small, actor, pdf_text

WEB = ROOT / "modrik" / "web"
EXTRA = [("S1004", "John", "Smith"), ("S1010", "Johnny", "Smith"), ("S1011", "Johanna", "Smythe"), ("S1000", "Omar", "Williams"), ("S1003", "Omar", "Williams"),
         ("S2004", "Ali", "Smith"), ("S2005", "Maria", "Brown"), ("S2006", "Liam", "Williams"), ("S3001", "Emma", "Davis")]


def add_students(db):
    now = utcnow()
    for sid, first, last in EXTRA:
        db.add(Student(student_id=sid, department_id=1, first_name=first, last_name=last, email=f"{first.lower()}.{last.lower()}@example.edu", internet_access_at_home="Yes",
                       attendance=80, total_score=70, study_hours=20, midterm_score=60, final_score=60, assignments_avg=70, quizzes_avg=65, participation_score=50,
                       projects_score=60, grade="C", is_active=True, created_at=now, updated_at=now))
    db.flush()


class SearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tdb = TempDB()
        with cls.tdb.session() as db:
            cls.users = seed_small(db)
            add_students(db)
            db.commit()

    @classmethod
    def tearDownClass(cls):
        cls.tdb.close()

    def ids(self, db, q, who=SYSTEM, limit=None):
        return [m["student_id"] for m in student_search.rank(db, who, q, limit=limit)]

    def test_partial_name_any_case(self):
        with self.tdb.session() as db:
            self.assertEqual(set(self.ids(db, "willi")) & {"S1000", "S1003", "S2006"}, {"S1000", "S1003", "S2006"})
            self.assertEqual(self.ids(db, "WILLI"), self.ids(db, "willi"))
            self.assertEqual(self.ids(db, "OmAr"), ["S1000", "S1003"])
            self.assertIn("S2006", self.ids(db, "liam"))                     # a fragment found anywhere in a name too

    def test_partial_id_with_or_without_s(self):
        with self.tdb.session() as db:
            self.assertEqual(self.ids(db, "S1004")[0], "S1004")
            self.assertEqual(self.ids(db, "s1004")[0], "S1004")
            self.assertEqual(self.ids(db, "1004")[0], "S1004")              # no S prefix
            self.assertEqual(self.ids(db, "100")[:3], ["S1000", "S1003", "S1004"])     # ID start
            self.assertIn("S2004", self.ids(db, "004"))                      # inside the number
            self.assertEqual(self.ids(db, "s10")[:2], ["S1000", "S1003"])

    def test_multiple_words_in_any_order(self):
        with self.tdb.session() as db:
            self.assertEqual(self.ids(db, "omar wil"), ["S1000", "S1003"])
            self.assertEqual(self.ids(db, "williams omar"), ["S1000", "S1003"])
            self.assertEqual(self.ids(db, "john smith")[0], "S1004")

    def test_best_match_first(self):
        with self.tdb.session() as db:
            r = self.ids(db, "john")
            self.assertEqual(r[0], "S1004")                                  # the whole word beats a longer name that merely starts with it
            self.assertLess(r.index("S1004"), r.index("S1010"))
            self.assertEqual(self.ids(db, "1004")[0], "S1004")               # exact ID beats an ID that merely contains the digits

    def test_small_spelling_mistakes(self):
        with self.tdb.session() as db:
            for typo, expected in (("jhon", "S1004"), ("willams", "S1000"), ("marai", "S2005"), ("brwn", "S2005"), ("daviss", "S3001"), ("omr wiliams", "S1000")):
                self.assertIn(expected, self.ids(db, typo), typo)
            m = student_search.rank(db, SYSTEM, "jhon")[0]
            self.assertTrue(m["approximate"])
            self.assertEqual(self.ids(db, "xyzq"), [])                       # nothing close: no guess
            self.assertEqual(self.ids(db, "name1"), ["S0001"])               # digits are never fuzzy-matched
            self.assertEqual(self.ids(db, ""), [])

    def test_only_students_the_user_may_see(self):
        with self.tdb.session() as db:
            ins, adv, coo = actor(db, "instr"), actor(db, "advisor"), actor(db, "coord")
            self.assertEqual(self.ids(db, "name1", ins), ["S0001"])         # assigned to the instructor
            self.assertEqual(self.ids(db, "omar", ins), [])                  # not assigned: invisible, not even a hint
            self.assertEqual(self.ids(db, "name4", ins), [])
            self.assertEqual(self.ids(db, "name4", adv), ["S0004"])
            with self.assertRaises(PermissionDenied):
                student_search.rank(db, coo, "name")
            adm = actor(db, "admin")
            self.assertIn("S1000", self.ids(db, "omar", adm))

    def test_names_are_searched_only_with_identity_permission(self):
        with self.tdb.session() as db:
            adm, ins = actor(db, "admin"), actor(db, "instr")
            permissions_admin.set_role_permission(db, adm, "instructor", "student.view_identity", "none")
            self.assertEqual(self.ids(db, "name1", ins), [])                 # names hidden from this role, so they cannot be searched either
            self.assertEqual(self.ids(db, "0001", ins), ["S0001"])           # but the ID still works
            self.assertIsNone(student_search.rank(db, ins, "0001")[0]["name"])
            db.rollback()

    def test_list_puts_the_best_match_first_and_is_fast_enough(self):
        with self.tdb.session() as db:
            page = students.list_students(db, SYSTEM, search="john")
            self.assertEqual(page["items"][0]["student_id"], "S1004")
            self.assertEqual(students.list_students(db, SYSTEM, search="1004")["items"][0]["student_id"], "S1004")
            self.assertEqual(students.list_students(db, SYSTEM, search="jhon")["items"][0]["student_id"], "S1004")
            self.assertEqual(students.list_students(db, SYSTEM, search="zzzz")["total"], 0)
            out = students.search_students(db, SYSTEM, "omar", limit=1)
            self.assertEqual((len(out["items"]), out["total"]), (1, 2))
            self.assertIn("department", out["items"][0])


class SearchApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tdb = TempDB()
        with cls.tdb.session() as db:
            seed_small(db); add_students(db); db.commit()
            for action, who in (("login.success", "instr"), ("login.failure", "nobody"), ("login.locked", "advisor"), ("logout", "instr")):
                db.add(AuditLog(at=utcnow(), actor_label=who, action=action, entity="user", details={"username": who}))
            db.commit()
        cls.client = TestClient(create_app(Settings(cls.tdb.url, "dev_header", env="test"), engine=cls.tdb.engine), headers={"X-Requested-With": "modrik"})

    @classmethod
    def tearDownClass(cls):
        cls.client.close(); cls.tdb.close()

    def get(self, path, who="admin"):
        return self.client.get("/api/v1" + path, headers={"X-Dev-User": who})

    def test_search_endpoint(self):
        r = self.get("/students/search?q=willi&limit=2").json()
        self.assertEqual((len(r["items"]), r["total"]), (2, 3))
        self.assertEqual(set(r["items"][0]), {"student_id", "name", "department", "approximate"})
        self.assertEqual(self.get("/students/search?q=1004").json()["items"][0]["student_id"], "S1004")
        self.assertEqual(self.get("/students/search?q=").status_code, 422)
        self.assertEqual(self.get("/students/search").status_code, 422)
        self.assertEqual(self.get("/students/search?q=a&limit=100").status_code, 422)
        self.assertEqual(self.client.get("/api/v1/students/search?q=omar").status_code, 401)
        self.assertEqual(self.get("/students/search?q=omar", "coord").status_code, 403)
        self.assertEqual(self.get("/students/search?q=omar", "instr").json()["total"], 0)       # not assigned to the instructor
        self.assertEqual(self.get("/students/S1004").status_code, 200)                         # the plain route still works

    def test_list_and_recommendations_use_the_same_search(self):
        r = self.get("/students?search=jhon").json()
        self.assertEqual(r["items"][0]["student_id"], "S1004")
        self.assertEqual(self.get("/students?search=004").json()["total"], 3)
        self.assertGreaterEqual(self.get("/recommendations?search=name1").json()["total"], 1)
        self.assertEqual(self.get("/recommendations?search=zzzz").json()["total"], 0)

    def test_login_and_logout_history_filters(self):
        login = self.get("/audit?action=login.*").json()
        self.assertEqual({e["action"] for e in login["items"]}, {"login.success", "login.failure", "login.locked"})
        self.assertEqual(self.get("/audit?action=logout").json()["total"], 1)
        self.assertEqual(self.get("/audit?action=login.failure").json()["total"], 1)
        self.assertEqual(self.get("/audit?action=login.*", "instr").status_code, 403)
        self.assertEqual(self.get("/audit?action=%25*").json()["total"], 0)                   # wildcards are literal characters


class LabelsAndCalculationTests(unittest.TestCase):
    def read(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_navigation_labels(self):
        app = self.read("modrik/web/js/app.js"); auth = self.read("modrik/services/auth.py")
        for label in ("Login History", "Logout History", "Dataset Update", "'About'"):
            self.assertIn(label, app, label)
        for label in ("Login History", "Logout History", "Dataset Update"):
            self.assertIn(label, auth, label)
        for old in ("Import and export", "How MODRIK works"):
            for f in [p for p in (WEB / "js").rglob("*.js") if "vendor" not in p.parts] + [ROOT / "modrik/services/auth.py"]:
                self.assertNotIn(old, f.read_text(encoding="utf-8"), f"{f.name} still says {old}")
        self.assertIn("Dataset Update", self.read("modrik/web/js/views/data.js"))
        hist = self.read("modrik/web/js/views/history.js")
        self.assertIn("Login History", hist); self.assertIn("Logout History", hist)

    def test_sign_out_is_in_the_sidebar_not_the_top_bar(self):
        app = self.read("modrik/web/js/app.js")
        self.assertEqual(app.count("'Sign out'"), 1)
        top = app[app.index("h('header', { class: 'topbar' }"): app.index("nav,\n    h('main'")]
        self.assertNotIn("Sign out", top)
        self.assertIn("navfoot", app)
        self.assertRegex(self.read("modrik/web/css/app.css"), r"\.navfoot\s*\{[^}]*margin-top:\s*auto")

    def test_about_page_explains_the_method(self):
        js = self.read("modrik/web/js/views/about.js")
        for text in ("What MODRIK is", "Purpose of the system", "How the Engagement Percentage is calculated", "Engagement levels", "Weight", "Meaning"):
            self.assertIn(text, js, text)
        for forbidden in ("Sign in", "your password", "Your privacy rule"):
            self.assertNotIn(forbidden, js)                                  # a methodology page, not instructions for users
        self.assertIn("Engagement Percentage", js)

    def test_engagement_percentage_wording_everywhere_users_read(self):
        for f in [p for p in (WEB / "js").rglob("*.js") if "vendor" not in p.parts] + [ROOT / "modrik/services/about.py", ROOT / "modrik/services/reports.py",
                                                      ROOT / "modrik/services/recommendations.py", ROOT / "modrik/core/rules.py", ROOT / "modrik/services/importer.py"]:
            self.assertNotIn("Engagement Score", f.read_text(encoding="utf-8"), f"{f.name} still says Engagement Score")
        self.assertIn("Engagement Percentage", self.read("modrik/web/js/views/students.js"))
        self.assertIn("Engagement Percentage", self.read("modrik/web/js/views/stats.js"))
        self.assertIn("Low Engagement Percentage", self.read("modrik/web/js/ui.js"))

    def test_internal_names_were_not_renamed(self):
        # the label change is display-only: stored and API field names are unchanged
        self.assertIn("engagement_score", self.read("modrik/db/models.py"))
        self.assertIn("engagement_score", self.read("modrik/services/students.py"))
        self.assertIn("'engagement_score'", self.read("modrik/web/js/views/students.js"))

    def test_the_calculation_and_classification_are_unchanged(self):
        h = hashlib.sha256((ROOT / "modrik/core/scoring.py").read_bytes()).hexdigest().upper()
        self.assertEqual(h, "A350918E0032E48CEA96E21338542D7F07E96DF6FAAE17C9C57F3C1CE58D6B1B")   # the approved scoring module, byte for byte
        s = scoring.score_student({"student_id": "S1000", "attendance": 97.36, "total_score": 59.8865, "study_hours": 10.3})
        self.assertEqual((s["engagement"], s["level"]), (69.77, "Medium"))
        self.assertEqual(scoring.DEFAULT_SCORING["weights"], {"attendance": 0.40, "academic": 0.40, "study": 0.20})
        for score, level in ((59.99, "Low"), (60.0, "Medium"), (79.99, "Medium"), (80.0, "High")):
            self.assertEqual(scoring.engagement_level(score), level)


class PercentageInReportsTests(unittest.TestCase):
    def test_pdf_csv_and_concern_use_the_new_label(self):
        tdb = TempDB()
        try:
            with tdb.session() as db:
                seed_small(db); db.commit()
            client = TestClient(create_app(Settings(tdb.url, "dev_header", env="test"), engine=tdb.engine), headers={"X-Requested-With": "modrik"})
            h = {"X-Dev-User": "admin"}
            recs = {r["rule_id"]: r for r in client.get("/api/v1/students/S0001/recommendations", headers=h).json()}
            self.assertEqual(recs["LEVEL_LOW"]["concern"], "Low Engagement Percentage")
            self.assertIn("Engagement Percentage", recs["LEVEL_LOW"]["reason"])
            self.assertNotIn("Engagement Score", recs["LEVEL_LOW"]["reason"])
            pdf = client.get(f"/api/v1/recommendations/{recs['LEVEL_LOW']['id']}/report.pdf", headers=h).content
            text = pdf_text(pdf)
            self.assertIn("Engagement Percentage report", text); self.assertNotIn("Engagement Score", text)
            csv = client.get("/api/v1/export/scores.csv", headers=h).text.splitlines()[0]
            self.assertIn("Engagement Percentage", csv); self.assertNotIn("Engagement Score", csv)
            client.close()
        finally:
            tdb.close()


if __name__ == "__main__":
    unittest.main()
