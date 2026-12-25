import os
import copy
import unittest
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from modrik.api.app import create_app
from modrik.config import Settings, DATASET_SHA256
from modrik.db.models import Student, EngagementScore, Recommendation
from modrik.security.principal import SYSTEM
from modrik.services import importer
from modrik.services.errors import Conflict, ValidationFailed
from modrik.services.configuration import APPROVED_SETTINGS
from .support import TempDB, seed_small, DATASET, pdf_text


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tdb = TempDB()
        with cls.tdb.session() as db:
            cls.users = seed_small(db)
        cls.app = create_app(Settings(cls.tdb.url, "dev_header", env="test"), engine=cls.tdb.engine)
        cls.client = TestClient(cls.app, headers={"X-Requested-With": "modrik"})

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.tdb.close()

    def h(self, user):
        return {"X-Dev-User": user}

    def test_health_and_request_id(self):
        r = self.client.get("/api/v1/health")
        self.assertEqual(r.status_code, 200); self.assertEqual(r.json()["status"], "ok"); self.assertIn("X-Request-ID", r.headers)

    def test_authentication_required(self):
        self.assertEqual(self.client.get("/api/v1/students").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/students", headers=self.h("nobody")).status_code, 401)
        session_only = TestClient(create_app(Settings(self.tdb.url, "session", env="test"), engine=self.tdb.engine),
                                  headers={"X-Requested-With": "modrik"})
        self.assertEqual(session_only.get("/api/v1/students", headers=self.h("admin")).status_code, 401)   # header ignored

    def test_students_scoped_and_filtered(self):
        r = self.client.get("/api/v1/students", headers=self.h("instr"))
        self.assertEqual(r.status_code, 200)
        ids = [s["student_id"] for s in r.json()["items"]]
        self.assertEqual(ids, ["S0001", "S0002", "S0003"])
        self.assertIn("study_hours", r.json()["items"][0]); self.assertIn("attendance", r.json()["items"][0])
        self.assertIn("engagement_score", r.json()["items"][0])     # the Instructor works with the Engagement Percentage
        r = self.client.get("/api/v1/students/S0004", headers=self.h("advisor"))
        self.assertEqual(r.status_code, 200)
        for f in ("attendance", "study_hours", "level", "engagement_score"):
            self.assertNotIn(f, r.json())
        self.assertIn("total_score", r.json())
        self.assertEqual(self.client.get("/api/v1/students/S0002", headers=self.h("advisor")).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/students", headers=self.h("coord")).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/students/not-an-id", headers=self.h("admin")).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/students?page_size=1000", headers=self.h("admin")).status_code, 422)

    def test_update_validation_and_permissions(self):
        self.assertEqual(self.client.patch("/api/v1/students/S0003", json={"attendance": 80}, headers=self.h("instr")).status_code, 403)
        self.assertEqual(self.client.patch("/api/v1/students/S0003", json={"attendance": 120}, headers=self.h("admin")).status_code, 422)
        self.assertEqual(self.client.patch("/api/v1/students/S0003", json={"gender": "Male"}, headers=self.h("admin")).status_code, 422)
        self.assertEqual(self.client.patch("/api/v1/students/S0003", json={"grade": "E"}, headers=self.h("admin")).status_code, 422)
        r = self.client.patch("/api/v1/students/S0003", json={"attendance": 61.0, "note": "correction"}, headers=self.h("admin"))
        self.assertEqual(r.status_code, 200); self.assertEqual(r.json()["attendance"], 61.0)
        self.assertEqual(self.client.get("/api/v1/students/S0003/recommendations", headers=self.h("instr")).json(), [])
        h = self.client.get("/api/v1/students/S0003/history", headers=self.h("admin")).json()
        self.assertEqual(h[0]["field"], "attendance"); self.assertEqual(h[0]["note"], "correction")
        self.client.patch("/api/v1/students/S0003", json={"attendance": 59.30}, headers=self.h("admin"))

    def test_recommendation_endpoints(self):
        recs = self.client.get("/api/v1/students/S0001/recommendations", headers=self.h("advisor")).json()
        self.assertEqual(sorted(r["rule_id"] for r in recs), ["ACA_LOW"])           # grades only
        aca = recs[0]
        for gone in ("status", "due_at", "assigned_to", "events"):
            self.assertNotIn(gone, aca)
        self.assertEqual(aca["responsible_role"], "Academic Advisor")
        # the old follow-up actions no longer exist
        self.assertIn(self.client.post(f"/api/v1/recommendations/{aca['id']}/transition", json={"status": "acknowledged"}, headers=self.h("advisor")).status_code, (404, 405))
        self.assertIn(self.client.post(f"/api/v1/recommendations/{aca['id']}/assign", json={"user_id": None}, headers=self.h("advisor")).status_code, (404, 405))
        self.assertEqual(self.client.get(f"/api/v1/recommendations/{aca['id']}", headers=self.h("coord")).status_code, 403)
        d = self.client.get(f"/api/v1/recommendations/{aca['id']}", headers=self.h("admin")).json()
        self.assertEqual(d["responsible_staff"], ["Advisor One"])
        all_rules = {r["rule_id"] for r in self.client.get("/api/v1/students/S0001/recommendations", headers=self.h("admin")).json()}
        self.assertEqual(all_rules, {"ATT_LOW", "ACA_LOW", "STUDY_LOW", "LEVEL_LOW"})
        for rec in all_rules - {"ACA_LOW"}:     # advisors cannot open recommendations that reveal other data, even by id
            rid = [r["id"] for r in self.client.get("/api/v1/students/S0001/recommendations", headers=self.h("admin")).json() if r["rule_id"] == rec][0]
            self.assertEqual(self.client.get(f"/api/v1/recommendations/{rid}", headers=self.h("advisor")).status_code, 404)
        lst = self.client.get("/api/v1/recommendations", headers=self.h("advisor")).json()
        self.assertEqual({x["rule_id"] for x in lst["items"]}, {"ACA_LOW"})
        self.assertEqual(lst["counts"], {"ACA_LOW": 1})
        self.assertEqual(self.client.get("/api/v1/recommendations", headers=self.h("coord")).status_code, 403)

    def test_pdf_reports_follow_the_concern_and_the_role(self):
        recs = {r["rule_id"]: r["id"] for r in self.client.get("/api/v1/students/S0001/recommendations", headers=self.h("admin")).json()}
        for rule, word in (("ATT_LOW", b"Attendance report"), ("ACA_LOW", b"Academic report"), ("STUDY_LOW", b"Study commitment report"), ("LEVEL_LOW", b"Engagement Percentage report")):
            r = self.client.get(f"/api/v1/recommendations/{recs[rule]}/report.pdf", headers=self.h("admin"))
            self.assertEqual(r.status_code, 200, rule)
            self.assertEqual(r.headers["content-type"], "application/pdf")
            self.assertTrue(r.content.startswith(b"%PDF"))
            self.assertIn(f"MODRIK_{rule}_S0001.pdf", r.headers["content-disposition"])
            self.assertTrue(r.headers["content-disposition"].startswith("inline"))     # opens in the browser, not a download
            self.assertIn("no-store", r.headers["cache-control"])
            text = pdf_text(r.content)
            self.assertIn(word.decode(), text, rule)                       # each concern gets its own focused report
            self.assertIn("S0001", text); self.assertIn("Suggested action", text)
        texts = {rule: pdf_text(self.client.get(f"/api/v1/recommendations/{recs[rule]}/report.pdf", headers=self.h("admin")).content) for rule in recs}
        self.assertIn("Attendance", texts["ATT_LOW"]); self.assertNotIn("Midterm", texts["ATT_LOW"])       # attendance report: no grades
        self.assertIn("Midterm", texts["ACA_LOW"]); self.assertNotIn("Study hours", texts["ACA_LOW"])      # academic report: no study/attendance sections
        self.assertIn("Total Grade", texts["ACA_LOW"]); self.assertNotIn("Total score", texts["ACA_LOW"])
        # what the role may see is all a report can contain: the advisor's academic report has no attendance, study or engagement data
        adv = pdf_text(self.client.get(f"/api/v1/recommendations/{recs['ACA_LOW']}/report.pdf", headers=self.h("advisor")).content)
        for banned in ("ttendance", "tudy", "ngagement", "52.0"):
            self.assertNotIn(banned, adv)
        # roles: the advisor gets the academic report only; attendance/engagement concerns are not theirs, even by id
        self.assertEqual(self.client.get(f"/api/v1/recommendations/{recs['ACA_LOW']}/report.pdf", headers=self.h("advisor")).status_code, 200)
        for rule in ("ATT_LOW", "STUDY_LOW", "LEVEL_LOW"):
            self.assertEqual(self.client.get(f"/api/v1/recommendations/{recs[rule]}/report.pdf", headers=self.h("advisor")).status_code, 404, rule)
        # the instructor gets attendance/study/engagement reports for assigned students, not the academic one
        self.assertEqual(self.client.get(f"/api/v1/recommendations/{recs['ATT_LOW']}/report.pdf", headers=self.h("instr")).status_code, 200)
        self.assertEqual(self.client.get(f"/api/v1/recommendations/{recs['ACA_LOW']}/report.pdf", headers=self.h("instr")).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/recommendations/{recs['ATT_LOW']}/report.pdf", headers=self.h("coord")).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/recommendations/999999/report.pdf", headers=self.h("admin")).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/recommendations/{recs['ATT_LOW']}/report.pdf").status_code, 401)
        # an unassigned student's concern is invisible to a staff member who is not responsible for that student
        s3 = {r["rule_id"]: r["id"] for r in self.client.get("/api/v1/students/S0003/recommendations", headers=self.h("admin")).json()}
        self.assertEqual(self.client.get(f"/api/v1/recommendations/{s3['ATT_LOW']}/report.pdf", headers=self.h("advisor")).status_code, 404)
        audit = self.client.get("/api/v1/audit?action=report.generate", headers=self.h("admin")).json()
        self.assertGreaterEqual(audit["total"], 5)

    def test_statistics_endpoints(self):
        for who in ("coord", "admin"):
            self.assertEqual(self.client.get("/api/v1/departments/1/statistics", headers=self.h(who)).status_code, 200)
            self.assertEqual(self.client.get("/api/v1/departments/2/statistics", headers=self.h(who)).status_code, 200)   # all departments
            self.assertEqual(self.client.get("/api/v1/statistics/university", headers=self.h(who)).status_code, 200)
            self.assertEqual(self.client.get("/api/v1/statistics/departments", headers=self.h(who)).status_code, 200)
        self.assertEqual([d["id"] for d in self.client.get("/api/v1/departments", headers=self.h("coord")).json()], [2, 1])   # ordered by name: Business, CS
        for who in ("instr", "advisor"):
            self.assertEqual(self.client.get("/api/v1/statistics/university", headers=self.h(who)).status_code, 403)
        u = self.client.get("/api/v1/statistics/university", headers=self.h("coord")).json()
        self.assertEqual(u["students"], 6); self.assertEqual(u["concerns"]["total"], 7)
        self.assertEqual(self.client.get("/api/v1/students", headers=self.h("coord")).status_code, 403)

    def test_staff_for_student_and_department_assignment(self):
        r = self.client.get("/api/v1/students/S0001/staff", headers=self.h("admin")).json()
        self.assertEqual({u["username"] for u in r["assigned"]}, {"instr", "advisor"})
        self.assertEqual(self.client.get("/api/v1/students/S0001/staff", headers=self.h("instr")).status_code, 403)
        uid = self.client.get("/api/v1/users", headers=self.h("admin")).json()
        instr_id = [u["id"] for u in uid if u["username"] == "instr"][0]
        out = self.client.post(f"/api/v1/users/{instr_id}/students", json={"department_id": 2}, headers=self.h("admin")).json()
        self.assertEqual(sorted(out["added"]), ["S0004", "S0005", "S0006"])
        self.assertEqual(self.client.post(f"/api/v1/users/{instr_id}/students", json={}, headers=self.h("admin")).status_code, 422)
        self.assertEqual(self.client.request("DELETE", f"/api/v1/users/{instr_id}/students", json={"department_id": 2}, headers=self.h("admin")).json()["removed"].__len__(), 3)
    def test_admin_endpoints(self):
        self.assertEqual(self.client.get("/api/v1/users", headers=self.h("instr")).status_code, 403)
        r = self.client.post("/api/v1/users", json={"username": "newadv", "full_name": "New Advisor", "role": "academic_advisor"}, headers=self.h("admin"))
        self.assertEqual(r.status_code, 201)
        uid = r.json()["id"]
        self.assertEqual(self.client.post("/api/v1/users", json={"username": "newadv", "full_name": "Dup", "role": "instructor"}, headers=self.h("admin")).status_code, 409)
        self.assertEqual(self.client.post("/api/v1/users", json={"username": "c9", "full_name": "C", "role": "department_coordinator"}, headers=self.h("admin")).status_code, 422)
        self.assertEqual(self.client.post(f"/api/v1/users/{uid}/students", json={"student_ids": ["S0005"]}, headers=self.h("admin")).json()["added"], ["S0005"])
        self.assertEqual(self.client.get("/api/v1/students", headers=self.h("newadv")).json()["total"], 1)
        self.assertIn("study_hours", self.client.get("/api/v1/students/S0001", headers=self.h("instr")).json())
        self.assertEqual(self.client.put("/api/v1/permissions/matrix", json={"role": "instructor", "permission": "student.view_study", "scope": "none"}, headers=self.h("admin")).status_code, 200)
        self.assertNotIn("study_hours", self.client.get("/api/v1/students/S0001", headers=self.h("instr")).json())
        self.client.put("/api/v1/permissions/matrix", json={"role": "instructor", "permission": "student.view_study", "scope": "assigned"}, headers=self.h("admin"))
        self.assertEqual(self.client.put("/api/v1/permissions/matrix", json={"role": "administrator", "permission": "users.manage", "scope": "none"}, headers=self.h("admin")).status_code, 422)
        self.assertEqual(self.client.put("/api/v1/permissions/matrix", json={"role": "academic_advisor", "permission": "student.view_attendance", "scope": "all"}, headers=self.h("admin")).status_code, 422)
        self.assertEqual(self.client.put("/api/v1/permissions/matrix", json={"role": "instructor", "permission": "bogus", "scope": "all"}, headers=self.h("admin")).status_code, 422)
        cfg = self.client.get("/api/v1/configurations/active", headers=self.h("admin")).json()
        self.assertEqual(cfg["settings"]["scoring"]["weights"]["attendance"], 0.4)
        bad = copy.deepcopy(APPROVED_SETTINGS); bad["scoring"]["weights"]["study"] = 0.5
        self.assertEqual(self.client.post("/api/v1/configurations", json={"settings": bad}, headers=self.h("admin")).status_code, 422)
        bad2 = copy.deepcopy(APPROVED_SETTINGS); bad2["scoring"]["extra"] = 1
        self.assertEqual(self.client.post("/api/v1/configurations", json={"settings": bad2}, headers=self.h("admin")).status_code, 422)
        audit = self.client.get("/api/v1/audit", headers=self.h("admin")).json()
        self.assertGreater(audit["total"], 0)
        self.assertEqual(self.client.get("/api/v1/audit", headers=self.h("coord")).status_code, 403)
        csv_text = self.client.get("/api/v1/export/scores.csv", headers=self.h("admin")).text
        self.assertEqual(csv_text.splitlines()[0], "Student_ID,Attendance Score,Academic Performance Score,Study Commitment Score,Engagement Percentage,Engagement Level")
        self.assertEqual(len(csv_text.splitlines()), 7)
        self.assertEqual(self.client.get("/api/v1/export/scores.csv", headers=self.h("instr")).status_code, 403)
        self.assertEqual(self.client.post("/api/v1/import/dataset", json={"path": "x.csv"}, headers=self.h("admin")).status_code, 409)
        self.assertEqual(self.client.post("/api/v1/recompute", headers=self.h("admin")).json()["students"], 6)


@unittest.skipUnless(os.path.exists(DATASET), "primary dataset not available")
class ImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tdb = TempDB()
        with cls.tdb.session() as db:
            cls.report = importer.import_dataset(db, SYSTEM, DATASET)
            db.commit()

    @classmethod
    def tearDownClass(cls):
        cls.tdb.close()

    def test_import_counts_and_verification(self):
        self.assertEqual(self.report["students_inserted"], 5000)
        self.assertEqual(self.report["levels_in_database"], {"Low": 502, "Medium": 3858, "High": 640})
        self.assertTrue(self.report["verified_levels_match"])
        self.assertEqual(self.report["recommendations_created"], 4344)   # stored concerns only: 973 + 279 + 2590 + 502
        self.assertEqual(self.report["sha256"], DATASET_SHA256)
        self.assertEqual(self.report["departments"], ["Business", "CS", "Engineering", "Mathematics"])
        with self.tdb.session() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Student)), 5000)
            self.assertEqual(db.scalar(select(func.count()).select_from(Recommendation)), 4344)
            s = db.get(EngagementScore, "S1000")
            self.assertEqual(s.engagement_score, 69.77); self.assertEqual(s.level, "Medium")
            self.assertEqual(db.get(Student, "S1000").participation_score, 73.4)   # 0-100 as stored
            self.assertFalse(hasattr(Student, "gender"))

    def test_import_runs_once_and_checks_hash(self):
        with self.tdb.session() as db:
            with self.assertRaises(Conflict):
                importer.import_dataset(db, SYSTEM, DATASET)
        t = TempDB()
        try:
            with t.session() as db:
                with self.assertRaises(ValidationFailed):
                    importer.import_dataset(db, SYSTEM, DATASET, expected_sha256="0" * 64)
        finally:
            t.close()

    def test_export_matches_v1_components(self):
        with self.tdb.session() as db:
            text = importer.export_scores_csv(db, SYSTEM)
        lines = text.splitlines()
        self.assertEqual(len(lines), 5001)
        row = lines[1].split(",")
        self.assertEqual(row[0], "S1000"); self.assertEqual(float(row[1]), 97.36); self.assertEqual(float(row[2]), 59.8865)
        self.assertAlmostEqual(float(row[3]), 34.333333333333336); self.assertEqual(row[4], "69.77"); self.assertEqual(row[5], "Medium")
