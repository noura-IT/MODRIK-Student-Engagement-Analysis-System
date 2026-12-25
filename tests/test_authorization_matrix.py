"""Backend authorization tests: every API route is called with a real login for each of the four roles (and with no
login) and the status code is compared with the approved role boundaries. A coverage test fails if any route in
the OpenAPI document is not listed here, so a new endpoint cannot ship without an authorization test."""
import copy
import unittest
from fastapi.testclient import TestClient
from sqlalchemy import select
from modrik.api.app import create_app
from modrik.config import Settings
from modrik.db.models import Recommendation, User
from modrik.services.configuration import APPROVED_SETTINGS
from .support import TempDB, seed_small, give_passwords, PASSWORD
from modrik.services import users as user_service
from modrik.security.principal import SYSTEM

A, I, V, C = "administrator", "instructor", "academic_advisor", "department_coordinator"
USERNAME = {A: "admin", I: "instr", V: "advisor", C: "coord"}
OK = {200, 201}
ALLOW_MUTATION = {200, 201, 422, 409}    # allowed role reached the service (state may already have changed)


def only(allowed, status=OK, denied=403):
    """Expected codes: `allowed` roles get `status`, every other role gets `denied`."""
    return {r: (status if r in allowed else {denied}) for r in (A, I, V, C)}


class Case:
    def __init__(self, method, template, expect, path=None, json=None, public=False, note=""):
        self.method, self.template, self.expect = method, template, expect
        self.path, self.json, self.public, self.note = path or template, json, public, note


class AuthorizationMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tdb = TempDB()
        with cls.tdb.session() as db:
            cls.users = seed_small(db)
            cls.target_instr = user_service.create_user(db, SYSTEM, username="instr2", full_name="Second Instructor", role=I)
            cls.target_user = user_service.create_user(db, SYSTEM, username="target", full_name="Target User", role=V)
            give_passwords(db)
            rec = lambda sid, rule: db.scalar(select(Recommendation.id).where(Recommendation.student_id == sid, Recommendation.rule_id == rule))
            cls.att_rec, cls.study_rec, cls.aca_rec = rec("S0001", "ATT_LOW"), rec("S0001", "STUDY_LOW"), rec("S0001", "ACA_LOW")
        cls.app = create_app(Settings(cls.tdb.url, "session", env="test"), engine=cls.tdb.engine)
        cls.clients = {}
        for role, uname in USERNAME.items():
            c = TestClient(cls.app, headers={"X-Requested-With": "modrik"})
            assert c.post("/api/v1/auth/login", json={"username": uname, "password": PASSWORD}).status_code == 200
            cls.clients[role] = c
        cls.anon = TestClient(cls.app, headers={"X-Requested-With": "modrik"})
        cls.cases = cls.build_cases()

    @classmethod
    def tearDownClass(cls):
        for c in list(cls.clients.values()) + [cls.anon]:
            c.close()
        cls.tdb.close()

    @classmethod
    def build_cases(cls):
        ti, tu = cls.target_instr["id"], cls.target_user["id"]
        everyone = {r: OK for r in (A, I, V, C)}
        P = "/api/v1"
        cs = []
        # authentication
        cs += [Case("GET", f"{P}/health", {r: {200} for r in (A, I, V, C)}, public=True),
               Case("GET", f"{P}/me", everyone),
               Case("GET", f"{P}/about", everyone),
               Case("POST", f"{P}/auth/login", {r: {200} for r in (A, I, V, C)}, json=None, public=True, note="covered by test_auth"),
               Case("POST", f"{P}/auth/logout", {r: {200} for r in (A, I, V, C)}, note="covered by test_auth"),
               Case("POST", f"{P}/auth/change-password", {r: {400} for r in (A, I, V, C)}, json={"current_password": "wrong-password-1", "new_password": "Another-Strong-Pass-1"})]
        # students (row scope: instructor has S0001-S0003, advisor has S0001 and S0004)
        cs += [Case("GET", f"{P}/students", only([A, I, V])),
               Case("GET", f"{P}/students/search", only([A, I, V]), path=f"{P}/students/search?q=name"),
               Case("GET", f"{P}/students/{{student_id}}", {A: {200}, I: {200}, V: {200}, C: {403}}, path=f"{P}/students/S0001"),
               Case("GET", f"{P}/students/{{student_id}}", {A: {200}, I: {200}, V: {404}, C: {403}}, path=f"{P}/students/S0002", note="not assigned to advisor"),
               Case("GET", f"{P}/students/{{student_id}}", {A: {200}, I: {404}, V: {200}, C: {403}}, path=f"{P}/students/S0004", note="not assigned to instructor"),
               Case("PATCH", f"{P}/students/{{student_id}}", only([A]), path=f"{P}/students/S0006", json={"attendance": 71.0}),
               Case("GET", f"{P}/students/{{student_id}}/history", {A: {200}, I: {200}, V: {200}, C: {403}}, path=f"{P}/students/S0001/history"),
               Case("GET", f"{P}/students/{{student_id}}/recommendations", {A: {200}, I: {200}, V: {200}, C: {403}}, path=f"{P}/students/S0001/recommendations"),
               Case("GET", f"{P}/students/{{student_id}}/recommendations", {A: {200}, I: {404}, V: {404}, C: {403}}, path=f"{P}/students/S0006/recommendations"),
               Case("GET", f"{P}/students/{{student_id}}/peers", {A: {200}, I: {200}, V: {200}, C: {403}}, path=f"{P}/students/S0001/peers"),
               Case("GET", f"{P}/students/{{student_id}}/staff", only([A]), path=f"{P}/students/S0001/staff")]
        # recommendations (no follow-up actions exist any more; attendance/study/engagement go to the instructor, academic to the advisor)
        cs += [Case("GET", f"{P}/recommendations/{{rec_id}}", {A: {200}, I: {200}, V: {404}, C: {403}}, path=f"{P}/recommendations/{cls.att_rec}", note="attendance rec is not routed to advisors"),
               Case("GET", f"{P}/recommendations/{{rec_id}}", {A: {200}, I: {200}, V: {404}, C: {403}}, path=f"{P}/recommendations/{cls.study_rec}", note="study rec goes to the instructor"),
               Case("GET", f"{P}/recommendations/{{rec_id}}", {A: {200}, I: {404}, V: {200}, C: {403}}, path=f"{P}/recommendations/{cls.aca_rec}", note="academic rec goes to the advisor"),
               Case("GET", f"{P}/recommendations", only([A, I, V])),
               Case("GET", f"{P}/recommendations/{{rec_id}}/report.pdf", {A: {200}, I: {200}, V: {404}, C: {403}}, path=f"{P}/recommendations/{cls.att_rec}/report.pdf"),
               Case("GET", f"{P}/recommendations/{{rec_id}}/report.pdf", {A: {200}, I: {404}, V: {200}, C: {403}}, path=f"{P}/recommendations/{cls.aca_rec}/report.pdf")]        # statistics: the single Coordinator sees every department (aggregates only)
        cs += [Case("GET", f"{P}/departments", everyone),
               Case("GET", f"{P}/departments/{{department_id}}/statistics", {A: {200}, I: {403}, V: {403}, C: {200}}, path=f"{P}/departments/1/statistics"),
               Case("GET", f"{P}/departments/{{department_id}}/statistics", {A: {200}, I: {403}, V: {403}, C: {200}}, path=f"{P}/departments/2/statistics", note="one coordinator for all departments"),
               Case("GET", f"{P}/statistics/departments", only([A, C])),
               Case("GET", f"{P}/statistics/university", only([A, C]))]        # configuration
        cs += [Case("GET", f"{P}/configurations", only([A])),
               Case("GET", f"{P}/configurations/active", only([A])),
               Case("POST", f"{P}/configurations", only([A]), json={"settings": copy.deepcopy(APPROVED_SETTINGS), "note": "matrix test"}),
               Case("POST", f"{P}/configurations/preview", only([A]), json={"settings": copy.deepcopy(APPROVED_SETTINGS)}),
               Case("POST", f"{P}/configurations/{{version_id}}/activate", {A: {409}, I: {403}, V: {403}, C: {403}}, path=f"{P}/configurations/1/activate", note="already active"),
               Case("POST", f"{P}/recompute", only([A])),
               Case("GET", f"{P}/export/scores.csv", only([A])),
               Case("POST", f"{P}/import/dataset", {A: {409}, I: {403}, V: {403}, C: {403}}, json={"path": "x.csv"}, note="students already imported")]
        # users, assignments, permissions, audit
        cs += [Case("GET", f"{P}/users", only([A])),
               Case("POST", f"{P}/users", only([A]), json={"username": "matrixuser", "full_name": "Matrix User", "role": I}),
               Case("GET", f"{P}/users/{{user_id}}", only([A]), path=f"{P}/users/{tu}"),
               Case("PATCH", f"{P}/users/{{user_id}}", only([A]), path=f"{P}/users/{tu}", json={"full_name": "Target Renamed"}),
               Case("POST", f"{P}/users/{{user_id}}/reset-password", only([A]), path=f"{P}/users/{tu}/reset-password"),
               Case("GET", f"{P}/users/{{user_id}}/students", only([A]), path=f"{P}/users/{ti}/students"),
               Case("POST", f"{P}/users/{{user_id}}/students", only([A]), path=f"{P}/users/{ti}/students", json={"student_ids": ["S0005"]}),
               Case("DELETE", f"{P}/users/{{user_id}}/students", only([A]), path=f"{P}/users/{ti}/students", json={"student_ids": ["S0005"]}),
               Case("GET", f"{P}/permissions/matrix", only([A])),
               Case("PUT", f"{P}/permissions/matrix", only([A]), json={"role": I, "permission": "student.view_study", "scope": "assigned"}),
               Case("GET", f"{P}/permissions/grants/{{user_id}}", only([A]), path=f"{P}/permissions/grants/{ti}"),
               Case("PUT", f"{P}/permissions/grants/{{user_id}}", only([A]), path=f"{P}/permissions/grants/{ti}", json={"permission": "student.view_study", "scope": "assigned"}),
               Case("DELETE", f"{P}/permissions/grants/{{user_id}}/{{permission}}", only([A]), path=f"{P}/permissions/grants/{ti}/student.view_study"),
               Case("GET", f"{P}/audit", only([A]))]
        return cs

    def call(self, client, case):
        kw = {"json": case.json} if case.json is not None else {}
        return client.request(case.method, case.path, **kw)

    def test_each_role_gets_exactly_the_approved_access(self):
        failures = []
        for case in self.cases:
            if case.template.endswith("/auth/login") or case.template.endswith("/auth/logout"):
                continue                                   # exercised in test_auth (they change the session itself)
            for role in (A, I, V, C):
                got = self.call(self.clients[role], case).status_code
                if got not in case.expect[role]:
                    failures.append(f"{role} {case.method} {case.path}: got {got}, expected {sorted(case.expect[role])} {case.note}")
        self.assertEqual(failures, [], "\n".join(failures))

    def test_every_protected_route_rejects_anonymous_requests(self):
        failures = []
        for case in self.cases:
            if case.public or case.template.endswith("/auth/logout"):
                continue
            got = self.call(self.anon, case).status_code
            if got != 401:
                failures.append(f"anonymous {case.method} {case.path}: got {got}")
        self.assertEqual(failures, [], "\n".join(failures))

    def test_every_route_in_the_api_has_an_authorization_case(self):
        spec = self.app.openapi()["paths"]
        routes = {(m.upper(), p) for p, ops in spec.items() for m in ops if p.startswith("/api/v1")}
        covered = {(c.method, c.template) for c in self.cases}
        missing = sorted(routes - covered)
        self.assertEqual(missing, [], f"routes without an authorization test: {missing}")

    def test_logout_is_available_to_every_role_and_revokes(self):
        for role, uname in USERNAME.items():
            c = TestClient(self.app, headers={"X-Requested-With": "modrik"})
            c.post("/api/v1/auth/login", json={"username": uname, "password": PASSWORD})
            self.assertEqual(c.post("/api/v1/auth/logout").status_code, 200)
            self.assertEqual(c.get("/api/v1/me").status_code, 401)
            c.close()

    def test_role_boundaries_on_returned_data(self):
        adv = self.clients[V].get("/api/v1/students/S0004").json()
        for f in ("attendance", "attendance_score", "study_hours", "study_commitment_score", "engagement_score", "level"):
            self.assertNotIn(f, adv)
        self.assertIn("total_score", adv); self.assertIn("grade", adv)
        ins = self.clients[I].get("/api/v1/students/S0001").json()       # the Instructor: score, grades, attendance, study
        for f in ("attendance", "grade", "study_hours", "study_commitment_score", "engagement_score", "level"):
            self.assertIn(f, ins)
        for role, allowed in ((V, {"ACA_LOW"}), (I, {"ATT_LOW", "STUDY_LOW", "LEVEL_LOW"})):
            recs = self.clients[role].get("/api/v1/students/S0001/recommendations").json()
            self.assertEqual({r["rule_id"] for r in recs}, allowed)
            blob = str(recs).lower()
            if role == V:
                for word in ("study", "engagement", "attendance", "52.0"):
                    self.assertNotIn(word, blob)
        self.assertEqual(self.clients[I].get("/api/v1/students?level=Low").status_code, 200)
        self.assertEqual(self.clients[V].get("/api/v1/students?level=Low").status_code, 403)
        self.assertEqual(self.clients[V].get("/api/v1/students?sort=attendance").status_code, 403)
        stats = self.clients[C].get("/api/v1/departments/1/statistics").json()
        self.assertNotIn("items", stats)
        self.assertEqual(sorted(d["id"] for d in self.clients[C].get("/api/v1/departments").json()), [1, 2])
        for path in ("/api/v1/students", "/api/v1/students/S0001", "/api/v1/recommendations", "/api/v1/students/S0001/recommendations"):
            self.assertEqual(self.clients[C].get(path).status_code, 403, path)      # never individual students or identities
        self.assertEqual(self.clients[C].get("/api/v1/users").status_code, 403)
    def test_exactly_four_roles_exist(self):
        from modrik.config import ROLES
        self.assertEqual(ROLES, ("administrator", "instructor", "academic_advisor", "department_coordinator"))
        r = self.clients[A].post("/api/v1/users", json={"username": "fifth", "full_name": "Fifth Role", "role": "teaching_assistant"})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.clients[A].put("/api/v1/permissions/matrix", json={"role": "teaching_assistant", "permission": "audit.view", "scope": "all"}).status_code, 422)

