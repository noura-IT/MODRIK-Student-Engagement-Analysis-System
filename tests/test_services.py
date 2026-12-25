import unittest
from datetime import timedelta
from sqlalchemy import select, func
from modrik.core import rules as core_rules
from modrik.db.base import utcnow
from modrik.db.models import Recommendation, AuditLog, StudentHistory, EngagementScore, StaffStudentAssignment
from modrik.security.principal import SYSTEM
from modrik.services import students, recommendations, statistics, configuration, users, assignments, permissions_admin, engagement
from modrik.services.errors import NotFound, PermissionDenied, ValidationFailed, Conflict
from modrik.services.configuration import APPROVED_SETTINGS
from .support import TempDB, seed_small, actor, STUDENTS
import copy


class ServiceTestBase(unittest.TestCase):
    def setUp(self):
        self.tdb = TempDB()
        with self.tdb.session() as db:
            self.users = seed_small(db)

    def tearDown(self):
        self.tdb.close()


class StudentServiceTests(ServiceTestBase):
    def test_levels_and_recommendations_match_core_engine(self):
        with self.tdb.session() as db:
            for sid, dept, att, tot, hrs in STUDENTS:
                sc = db.get(EngagementScore, sid)
                scored = engagement.evaluate_student(db.get(students.Student, sid), configuration.active(db).settings)[0]
                self.assertEqual(sc.engagement_score, scored["engagement"]); self.assertEqual(sc.level, scored["level"])
                expected = sorted(r["rule_id"] for r in engagement.evaluate_student(db.get(students.Student, sid), configuration.active(db).settings)[1]
                                  if r["rule_id"] in recommendations.CONCERN_RULES)   # MULTI, WATCH and POSITIVE are not stored
                got = sorted(r.rule_id for r in recommendations.for_student(db, sid))
                self.assertEqual(got, expected, sid)
            self.assertEqual(db.get(EngagementScore, "S0001").level, "Low")
            self.assertEqual(db.get(EngagementScore, "S0005").level, "High")

    def test_row_scope_and_column_filtering(self):
        with self.tdb.session() as db:
            ins, adv, adm, coo = (actor(db, u) for u in ("instr", "advisor", "admin", "coord"))
            page = students.list_students(db, ins)
            self.assertEqual([s["student_id"] for s in page["items"]], ["S0001", "S0002", "S0003"])
            self.assertIn("attendance", page["items"][0]); self.assertIn("study_hours", page["items"][0]); self.assertIn("engagement_score", page["items"][0])
            self.assertIn("first_name", page["items"][0])
            s = students.get_student(db, adv, "S0004")
            for f in ("attendance", "attendance_score", "study_hours", "study_commitment_score", "level", "engagement_score"):
                self.assertNotIn(f, s)
            self.assertIn("total_score", s); self.assertIn("grade", s)
            with self.assertRaises(NotFound):
                students.get_student(db, adv, "S0002")      # exists but not assigned: hidden
            with self.assertRaises(NotFound):
                students.get_student(db, adm, "S9999")
            with self.assertRaises(PermissionDenied):
                students.list_students(db, coo)
            self.assertEqual(students.list_students(db, adm)["total"], 6)
            self.assertEqual(students.list_students(db, adm, level="Low")["total"], 1)
            self.assertEqual(students.list_students(db, adm, department_id=2)["total"], 3)
            self.assertEqual(students.list_students(db, adm, search="Name5")["items"][0]["student_id"], "S0005")
            self.assertEqual(students.list_students(db, adm, sort="engagement_score", order="desc")["items"][0]["student_id"], "S0005")
            with self.assertRaises(PermissionDenied):
                students.list_students(db, adv, sort="study_hours")      # advisors may not see or sort by study hours
            self.assertEqual(students.list_students(db, adm, has_concern=False)["items"][0]["student_id"], "S0004")
            self.assertEqual(students.list_students(db, adm, has_concern=True)["total"], 3)   # S0001, S0002, S0003

    def test_update_writes_history_audit_and_recomputes(self):
        with self.tdb.session() as db:
            adm, ins = actor(db, "admin"), actor(db, "instr")
            with self.assertRaises(PermissionDenied):
                students.update_student(db, ins, "S0001", {"attendance": 90})
            before = {r.rule_id for r in recommendations.for_student(db, "S0001")}
            self.assertEqual(before, {"ATT_LOW", "ACA_LOW", "STUDY_LOW", "LEVEL_LOW"})
            out = students.update_student(db, adm, "S0001", {"attendance": 95.0, "study_hours": 25.0}, note="data correction")
            self.assertEqual(out["level"], "Medium")
            after = {r.rule_id for r in recommendations.for_student(db, "S0001")}
            self.assertEqual(after, {"ACA_LOW"})
            self.assertEqual(db.scalar(select(func.count()).select_from(Recommendation).where(Recommendation.student_id == "S0001")), 1)   # cleared ones are gone
            hist = db.scalars(select(StudentHistory).where(StudentHistory.student_id == "S0001")).all()
            self.assertEqual({h.field for h in hist}, {"attendance", "study_hours"})
            self.assertEqual(hist[0].note, "data correction")
            self.assertEqual(db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "student.update")), 1)
            with self.assertRaises(ValidationFailed):
                students.update_student(db, adm, "S0001", {"attendance": 120})
            with self.assertRaises(ValidationFailed):
                students.update_student(db, adm, "S0001", {"grade": "E"})
            # editing student records is Administrator-only: no grant can give it to an instructor
            with self.assertRaises(ValidationFailed):
                permissions_admin.grant(db, adm, ins.id, "student.edit", "assigned")
            with self.assertRaises(PermissionDenied):
                students.update_student(db, ins, "S0002", {"attendance": 80})

    def test_unchanged_update_writes_nothing(self):
        with self.tdb.session() as db:
            adm = actor(db, "admin")
            students.update_student(db, adm, "S0006", {"attendance": 70.0})
            self.assertEqual(db.scalar(select(func.count()).select_from(StudentHistory)), 0)


class RecommendationServiceTests(ServiceTestBase):
    def test_role_views_and_restricted_text(self):
        with self.tdb.session() as db:
            ins, adv, adm = actor(db, "instr"), actor(db, "advisor"), actor(db, "admin")
            a = recommendations.list_for_student(db, adv, "S0001")
            # advisors: grades only, so only the academic concern, with nothing about attendance or study
            self.assertEqual(sorted(r["rule_id"] for r in a), ["ACA_LOW"])
            for r in a:
                for banned in ("52.00", "ttendance", "tudy", "ngagement"):
                    self.assertNotIn(banned, r["reason"])
                self.assertNotIn("attendance", r["evidence"]); self.assertNotIn("study_hours", r["evidence"])
                self.assertEqual(r["responsible_role"], "Academic Advisor")
            i = recommendations.list_for_student(db, ins, "S0001")
            # instructors: attendance, Engagement Percentage and Study Commitment concerns; academic grade concerns go to the advisor
            self.assertEqual(sorted(r["rule_id"] for r in i), ["ATT_LOW", "LEVEL_LOW", "STUDY_LOW"])
            self.assertIn("52.00", [r for r in i if r["rule_id"] == "ATT_LOW"][0]["reason"])
            self.assertEqual(recommendations.list_all(db, ins)["total"], 5)     # S0001: ATT+STUDY+LEVEL, S0002: STUDY, S0003: ATT
            self.assertEqual(sorted({r["rule_id"] for r in recommendations.list_all(db, adv)["items"]}), ["ACA_LOW"])
            self.assertEqual(recommendations.list_all(db, adv)["total"], 1)     # only S0001 (assigned) has an academic concern
            self.assertEqual(recommendations.list_all(db, adm)["total"], 7)     # 4 + 2 + 1 stored concerns in the whole sample
            self.assertEqual(len(recommendations.list_for_student(db, adm, "S0001")), 4)
            with self.assertRaises(NotFound):
                recommendations.list_for_student(db, adv, "S0002")              # not assigned
            att = [r for r in i if r["rule_id"] == "ATT_LOW"][0]
            with self.assertRaises(NotFound):
                recommendations.detail(db, adv, att["id"])                      # not routed to advisors
            with self.assertRaises(PermissionDenied):
                recommendations.list_all(db, actor(db, "coord"))                # the Coordinator never sees student concerns

    def test_names_counts_and_responsible_staff(self):
        with self.tdb.session() as db:
            ins, adm = actor(db, "instr"), actor(db, "admin")
            page = recommendations.list_all(db, ins)
            self.assertEqual(page["counts"], {"ATT_LOW": 2, "STUDY_LOW": 2, "LEVEL_LOW": 1})
            first = page["items"][0]
            self.assertTrue(first["student_name"].startswith("Name"))
            self.assertNotIn("responsible_staff", first)                          # only the Administrator sees who is responsible
            self.assertEqual(recommendations.list_all(db, ins, search="Name3")["total"], 1)
            adm_items = recommendations.list_all(db, adm)["items"]
            att = [r for r in adm_items if r["rule_id"] == "ATT_LOW" and r["student_id"] == "S0001"][0]
            self.assertEqual(att["responsible_staff"], ["Instructor One"])
            aca = [r for r in adm_items if r["rule_id"] == "ACA_LOW" and r["student_id"] == "S0001"][0]
            self.assertEqual(aca["responsible_staff"], ["Advisor One"])
            unassigned = [r for r in adm_items if r["student_id"] == "S0006" or r["student_id"] == "S0004"]
            self.assertEqual(unassigned, [])                                     # no concerns at all for these two

    def test_no_workflow_fields_or_actions(self):
        self.assertFalse(hasattr(recommendations, "transition"))
        self.assertFalse(hasattr(recommendations, "assign"))
        with self.tdb.session() as db:
            item = recommendations.list_all(db, actor(db, "admin"))["items"][0]
            for gone in ("status", "due_at", "closed_at", "assigned_to", "supersedes", "created_at", "events"):
                self.assertNotIn(gone, item)

    def test_concerns_follow_the_data_without_duplicates_or_history(self):
        with self.tdb.session() as db:
            adm = actor(db, "admin")
            before = db.scalar(select(func.count()).select_from(Recommendation))
            res = engagement.recompute_all(db, SYSTEM)
            self.assertEqual(res["recommendations"]["created"], 0)               # nothing new, nothing duplicated
            self.assertEqual(res["recommendations"]["cleared"], 0)
            self.assertEqual(db.scalar(select(func.count()).select_from(Recommendation)), before)
            students.update_student(db, adm, "S0003", {"attendance": 90})        # the attendance concern is fixed
            self.assertEqual([r.rule_id for r in recommendations.for_student(db, "S0003")], [])
            students.update_student(db, adm, "S0003", {"attendance": 40})        # and comes back
            self.assertEqual({r.rule_id for r in recommendations.for_student(db, "S0003")} & {"ATT_LOW"}, {"ATT_LOW"})
            self.assertEqual(db.scalar(select(func.count()).select_from(Recommendation).where(Recommendation.student_id == "S0003", Recommendation.rule_id == "ATT_LOW")), 1)


class StatisticsAndConfigTests(ServiceTestBase):
    def test_coordinator_sees_every_department_but_no_students(self):
        with self.tdb.session() as db:
            coo, adm, ins = actor(db, "coord"), actor(db, "admin"), actor(db, "instr")
            s = statistics.department_stats(db, coo, 1)
            self.assertEqual(s["students"], 3); self.assertEqual(s["levels"], {"Low": 1, "Medium": 2, "High": 0})
            self.assertEqual(s["concerns"]["by_type"]["ATT_LOW"], 2)
            self.assertEqual(s["concerns"]["students_with_concerns"], 3)
            self.assertEqual(statistics.department_stats(db, coo, 2)["students"], 3)     # one Coordinator for the whole university
            u = statistics.university_stats(db, coo)
            self.assertEqual(u["students"], 6); self.assertEqual(len(u["departments"]), 2)
            self.assertEqual(len(statistics.compare_departments(db, coo)), 2)
            with self.assertRaises(PermissionDenied):
                statistics.department_stats(db, ins, 1)
            with self.assertRaises(PermissionDenied):
                students.list_students(db, coo)
            for key in ("active_recommendations", "overdue", "by_priority"):
                self.assertNotIn(key, str(u))
            self.assertEqual(u["concerns"]["total"], 7)
            self.assertEqual(statistics.university_stats(db, adm)["concerns"], u["concerns"])
    def test_configuration_validation_and_activation(self):
        with self.tdb.session() as db:
            adm, ins = actor(db, "admin"), actor(db, "instr")
            bad = copy.deepcopy(APPROVED_SETTINGS); bad["scoring"]["weights"]["study"] = 0.5
            with self.assertRaises(ValidationFailed):
                configuration.create_version(db, adm, bad)
            bad = copy.deepcopy(APPROVED_SETTINGS); bad["rules"]["thresholds"]["study"] = 101
            with self.assertRaises(ValidationFailed):
                configuration.create_version(db, adm, bad)
            bad = copy.deepcopy(APPROVED_SETTINGS); bad["routing"]["ATT_LOW"] = ["administrator"]
            with self.assertRaises(ValidationFailed):
                configuration.create_version(db, adm, bad)
            with self.assertRaises(PermissionDenied):
                configuration.create_version(db, ins, APPROVED_SETTINGS)
            with self.assertRaises(Conflict):
                configuration.activate(db, adm, 1)
            new = copy.deepcopy(APPROVED_SETTINGS); new["rules"]["thresholds"]["study"] = 100 / 3; new["rules"]["watch_margin"] = None
            v2 = configuration.create_version(db, adm, new, "C3 trial")
            summary = configuration.activate(db, adm, v2.id)
            self.assertEqual(summary["configuration_id"], v2.id)
            self.assertFalse(db.get(configuration.Configuration, 1).is_active)
            self.assertEqual({r.rule_id for r in recommendations.for_student(db, "S0002")}, {"ACA_LOW"})
            self.assertEqual(recommendations.for_student(db, "S0004"), [])
            self.assertEqual(db.get(EngagementScore, "S0002").configuration_id, v2.id)


class UserAndAssignmentTests(ServiceTestBase):
    def test_user_rules(self):
        with self.tdb.session() as db:
            adm, ins = actor(db, "admin"), actor(db, "instr")
            with self.assertRaises(PermissionDenied):
                users.create_user(db, ins, username="x1", full_name="X", role="instructor")
            with self.assertRaises(Conflict):
                users.create_user(db, adm, username="ADMIN", full_name="Dup", role="instructor")
            with self.assertRaises(ValidationFailed):     # the university has exactly one Coordinator
                users.create_user(db, adm, username="c2", full_name="Second", role="department_coordinator")
            with self.assertRaises(ValidationFailed):     # and that Coordinator has no department
                users.update_user(db, adm, actor(db, "coord").id, {"department_id": 1})
            with self.assertRaises(ValidationFailed):
                users.create_user(db, adm, username="bad name!", full_name="Bad", role="instructor")
            with self.assertRaises(ValidationFailed):
                users.update_user(db, adm, adm.id, {"is_active": False})
            with self.assertRaises(ValidationFailed):
                users.update_user(db, adm, adm.id, {"role": "instructor"})   # last administrator
            u = users.update_user(db, adm, ins.id, {"is_active": False})
            self.assertFalse(u["is_active"]); self.assertIsNone(users.active_by_username(db, "instr"))

    def test_assignment_rules(self):
        with self.tdb.session() as db:
            adm, ins, coo = actor(db, "admin"), actor(db, "instr"), actor(db, "coord")
            with self.assertRaises(ValidationFailed):
                assignments.assign(db, adm, coo.id, ["S0001"])
            with self.assertRaises(NotFound):
                assignments.assign(db, adm, ins.id, ["S9999"])
            with self.assertRaises(PermissionDenied):
                assignments.assign(db, ins, ins.id, ["S0004"])
            out = assignments.assign(db, adm, ins.id, ["S0004", "S0001"])
            self.assertEqual(out["added"], ["S0004"]); self.assertEqual(out["already_assigned"], ["S0001"])
            self.assertEqual(assignments.unassign(db, adm, ins.id, ["S0004"])["removed"], ["S0004"])
            self.assertEqual(assignments.list_for_user(db, adm, ins.id), ["S0001", "S0002", "S0003"])

    def test_assignment_by_department_and_staff_view(self):
        with self.tdb.session() as db:
            adm, ins = actor(db, "admin"), actor(db, "instr")
            out = assignments.assign(db, adm, ins.id, [], department_id=2)
            self.assertEqual(sorted(out["added"]), ["S0004", "S0005", "S0006"])
            self.assertEqual({s["student_id"] for s in students.list_students(db, ins)["items"]}, {"S0001", "S0002", "S0003", "S0004", "S0005", "S0006"})
            who = assignments.staff_for_student(db, adm, "S0004")
            self.assertEqual({u["username"] for u in who["assigned"]}, {"advisor", "instr"})
            self.assertNotIn("advisor", {u["username"] for u in who["available"]})
            self.assertEqual(len(assignments.unassign(db, adm, ins.id, [], department_id=2)["removed"]), 3)
            with self.assertRaises(ValidationFailed):
                assignments.assign(db, adm, ins.id, [])                     # nothing to assign
            with self.assertRaises(PermissionDenied):
                assignments.staff_for_student(db, ins, "S0001")
            with self.assertRaises(NotFound):
                students.get_student(db, ins, "S0004")                     # unassigned students stay invisible

    def test_unassigned_staff_see_nothing(self):
        with self.tdb.session() as db:
            adm, adv = actor(db, "admin"), actor(db, "advisor")
            assignments.unassign(db, adm, adv.id, ["S0001", "S0004"])
            self.assertEqual(students.list_students(db, adv)["total"], 0)
            self.assertEqual(recommendations.list_all(db, adv)["total"], 0)