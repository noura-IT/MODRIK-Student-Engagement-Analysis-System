import os
import unittest
from datetime import timedelta
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from alembic import command
from alembic.migration import MigrationContext
from alembic.autogenerate import compare_metadata
from modrik.db.base import Base, utcnow
from modrik.db.models import Student, Recommendation, Configuration
from modrik.db.session import make_engine
from modrik.cli import alembic_config
from modrik.security import permissions as P
from modrik.security.principal import SYSTEM, Actor
from modrik.services.errors import PermissionDenied
from modrik.services import permissions_admin
from .support import TempDB, seed_small, actor


class SchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tdb = TempDB()
        with cls.tdb.session() as db:
            seed_small(db)

    @classmethod
    def tearDownClass(cls):
        cls.tdb.close()

    def test_check_constraint_rejects_out_of_range(self):
        with self.tdb.session() as db:
            s = db.get(Student, "S0006")
            s.attendance = 101
            with self.assertRaises(IntegrityError):
                db.flush()
            db.rollback()

    def test_only_one_recommendation_per_student_and_rule(self):
        with self.tdb.session() as db:
            r = db.scalar(select(Recommendation).where(Recommendation.student_id == "S0001", Recommendation.rule_id == "ATT_LOW"))
            dup = Recommendation(student_id="S0001", rule_id="ATT_LOW", dimension="attendance", priority=1, gap=1, reason="x", reason_restricted="x",
                                 action="x", target_roles=["instructor"], evidence={}, configuration_id=r.configuration_id)
            db.add(dup)
            with self.assertRaises(IntegrityError):
                db.flush()
            db.rollback()

    def test_recommendations_have_no_workflow_columns(self):
        cols = {c.name for c in Recommendation.__table__.columns}
        for gone in ("status", "due_at", "closed_at", "assigned_to", "supersedes", "created_at", "last_confirmed_at"):
            self.assertNotIn(gone, cols)
    def test_only_one_active_configuration(self):
        with self.tdb.session() as db:
            db.add(Configuration(created_at=utcnow(), is_active=True, note="dup", settings={}))
            with self.assertRaises(IntegrityError):
                db.flush()
            db.rollback()

    def test_alembic_migration_matches_models(self):
        t = TempDB()
        try:
            t.engine.dispose()
            os.remove(t.path)
            os.environ["MODRIK_DATABASE_URL"] = t.url
            command.upgrade(alembic_config(), "head")
            engine = make_engine(t.url)
            with engine.connect() as conn:
                diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
            engine.dispose()
            self.assertEqual(diff, [], f"migration and models differ: {diff}")
        finally:
            os.environ.pop("MODRIK_DATABASE_URL", None)
            t.close()


class PermissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tdb = TempDB()
        with cls.tdb.session() as db:
            cls.users = seed_small(db)

    @classmethod
    def tearDownClass(cls):
        cls.tdb.close()

    def test_matrix_defaults(self):
        with self.tdb.session() as db:
            adm, ins, adv, coo = (actor(db, u) for u in ("admin", "instr", "advisor", "coord"))
            self.assertEqual(P.effective_scope(db, adm, "users.manage"), "all")
            for perm in ("student.view_attendance", "student.view_study", "student.view_score", "student.view_academic"):
                self.assertEqual(P.effective_scope(db, ins, perm), "assigned", perm)      # Instructor: score, grades, attendance, study
            self.assertEqual(P.effective_scope(db, adv, "student.view_academic"), "assigned")
            for perm in ("student.view_attendance", "student.view_study", "student.view_score"):
                self.assertEqual(P.effective_scope(db, adv, perm), "none", perm)           # Advisor: grades only
            for perm in ("stats.department", "stats.compare_departments", "stats.university"):
                self.assertEqual(P.effective_scope(db, coo, perm), "all", perm)           # one Coordinator for the whole university
            for perm in ("student.access", "student.view_identity", "recommendation.view"):
                self.assertEqual(P.effective_scope(db, coo, perm), "none", perm)          # never individual students
            self.assertEqual(P.effective_scope(db, SYSTEM, "data.import"), "all")
            with self.assertRaises(PermissionDenied):
                P.require(db, coo, "student.access")
            with self.assertRaises(ValueError):
                P.effective_scope(db, adm, "not.a.permission")

    def test_administrator_access_does_not_depend_on_the_matrix(self):
        from modrik.db.models import RolePermission, UserPermissionGrant
        with self.tdb.session() as db:
            adm = actor(db, "admin")
            db.query(RolePermission).filter(RolePermission.role == "administrator").delete()
            db.add(RolePermission(role="administrator", permission="users.manage", scope="none", updated_at=utcnow()))
            db.add(UserPermissionGrant(user_id=adm.id, permission="permissions.manage", scope="none", granted_at=utcnow()))
            db.flush()
            for perm in P.PERMISSIONS:
                self.assertEqual(P.effective_scope(db, adm, perm), "all", perm)       # even a corrupted matrix cannot restrict it
            db.rollback()

    def test_visible_fields_by_role(self):
        with self.tdb.session() as db:
            ins, adv = actor(db, "instr"), actor(db, "advisor")
            fi, fa = P.visible_fields(db, ins), P.visible_fields(db, adv)
            for f in ("attendance", "study_hours", "total_score", "first_name", "engagement_score", "level", "study_commitment_score", "attendance_score"):
                self.assertIn(f, fi, f)
            self.assertNotIn("attendance", fa); self.assertNotIn("study_hours", fa)    # advisors: grades only
            self.assertIn("first_name", fa); self.assertIn("total_score", fa); self.assertIn("grade", fa)
            for f in ("engagement_score", "level", "study_commitment_score", "attendance_score"):
                self.assertNotIn(f, fa)

    def test_grant_overrides_and_expires(self):
        with self.tdb.session() as db:
            adm, ins = actor(db, "admin"), actor(db, "instr")
            permissions_admin.set_role_permission(db, adm, "instructor", "student.view_study", "none")
            self.assertEqual(P.effective_scope(db, ins, "student.view_study"), "none")
            permissions_admin.grant(db, adm, ins.id, "student.view_study", "assigned")
            self.assertEqual(P.effective_scope(db, ins, "student.view_study"), "assigned")
            permissions_admin.grant(db, adm, ins.id, "student.view_study", "assigned", expires_at=utcnow() + timedelta(seconds=1))
            self.assertEqual(P.effective_scope(db, ins, "student.view_study", now=utcnow() + timedelta(days=1)), "none")
            permissions_admin.revoke(db, adm, ins.id, "student.view_study")
            self.assertEqual(P.effective_scope(db, ins, "student.view_study"), "none")
            db.rollback()

    def test_matrix_edit_and_role_limits(self):
        from modrik.services.errors import ValidationFailed
        with self.tdb.session() as db:
            adm, ins, adv = actor(db, "admin"), actor(db, "instr"), actor(db, "advisor")
            permissions_admin.set_role_permission(db, adm, "instructor", "student.view_study", "none")
            self.assertEqual(P.effective_scope(db, ins, "student.view_study"), "none")
            permissions_admin.set_role_permission(db, adm, "instructor", "student.view_study", "assigned")
            self.assertEqual(P.effective_scope(db, ins, "student.view_study"), "assigned")
            with self.assertRaises(ValidationFailed):     # the Administrator is not configurable at all
                permissions_admin.set_role_permission(db, adm, "administrator", "users.manage", "none")
            with self.assertRaises(ValidationFailed):     # fixed role limits cannot be lifted by the matrix ...
                permissions_admin.set_role_permission(db, adm, "academic_advisor", "student.view_attendance", "assigned")
            with self.assertRaises(ValidationFailed):
                permissions_admin.set_role_permission(db, adm, "department_coordinator", "student.access", "all")
            with self.assertRaises(ValidationFailed):
                permissions_admin.set_role_permission(db, adm, "instructor", "users.manage", "all")
            with self.assertRaises(ValidationFailed):     # ... nor by an individual grant
                permissions_admin.grant(db, adm, adv.id, "student.view_score", "assigned")
            with self.assertRaises(ValidationFailed):
                permissions_admin.grant(db, adm, adm.id, "users.manage", "none")
            with self.assertRaises(PermissionDenied):
                permissions_admin.set_role_permission(db, ins, "instructor", "student.view_study", "all")
            rows = permissions_admin.matrix(db, adm)
            self.assertEqual(len(rows), 3 * len(P.PERMISSIONS))
            self.assertNotIn("administrator", {r["role"] for r in rows})
            self.assertTrue(all(r["scope"] == "none" for r in rows if r["locked"]))
            db.rollback()