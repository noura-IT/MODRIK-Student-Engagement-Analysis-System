"""Shared fixtures: a fresh SQLite file per test class, six hand-made students, four users."""
import os
import tempfile
import shutil
from datetime import datetime, timezone
from modrik.db.base import Base, utcnow
from modrik.db.session import make_engine, make_session_factory
from modrik.db.models import Department, Student
from modrik.security.principal import SYSTEM, actor_from_user
from modrik.services.seed import ensure_seed
from modrik.services.engagement import recompute_all
from modrik.services import users as user_service, assignments as assignment_service

DATASET = os.environ.get("MODRIK_DATASET", r"D:\data\Students Performance Dataset.csv")

# (id, dept, attendance, total, hours) -> expected level under the approved formula
STUDENTS = [
    ("S0001", 1, 52.0, 58.0, 9.0),       # Low 50.00, three concerns
    ("S0002", 1, 97.36, 59.8865, 10.3),  # Medium 69.77, study + academic concerns
    ("S0003", 1, 59.30, 77.67, 22.9),    # Medium 70.05, attendance concern only
    ("S0004", 2, 64.58, 63.94, 19.7),    # Medium 64.54, WATCH
    ("S0005", 2, 97.71, 81.92, 27.1),    # High 89.92, POSITIVE
    ("S0006", 2, 70.0, 70.0, 21.0),      # Medium 70.00, nothing
]


class TempDB:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="modrik_test_")
        self.path = os.path.join(self.dir, "test.db")
        self.url = "sqlite:///" + self.path.replace("\\", "/")
        self.engine = make_engine(self.url)
        Base.metadata.create_all(self.engine)
        self.Session = make_session_factory(self.engine)

    def session(self):
        return self.Session()

    def close(self):
        self.engine.dispose()
        shutil.rmtree(self.dir, ignore_errors=True)


def seed_small(db):
    """Two departments, six students, scores and recommendations, four users with assignments."""
    db.add_all([Department(id=1, name="CS"), Department(id=2, name="Business")])
    db.flush()
    now = utcnow()
    for sid, dept, att, tot, hrs in STUDENTS:
        db.add(Student(student_id=sid, department_id=dept, first_name="Name" + sid[-1], last_name="Test", email=f"{sid.lower()}@example.edu",
                       internet_access_at_home="Yes", attendance=att, total_score=tot, study_hours=hrs, midterm_score=60, final_score=41.5,
                       assignments_avg=70, quizzes_avg=65, participation_score=50, projects_score=60, grade="C", is_active=True,
                       created_at=now, updated_at=now))
    db.flush()
    ensure_seed(db)
    recompute_all(db, SYSTEM)
    users = {}
    users["admin"] = user_service.create_user(db, SYSTEM, username="admin", full_name="Admin One", role="administrator")
    users["instructor"] = user_service.create_user(db, SYSTEM, username="instr", full_name="Instructor One", role="instructor")
    users["advisor"] = user_service.create_user(db, SYSTEM, username="advisor", full_name="Advisor One", role="academic_advisor")
    users["coordinator"] = user_service.create_user(db, SYSTEM, username="coord", full_name="Coordinator One", role="department_coordinator")
    assignment_service.assign(db, SYSTEM, users["instructor"]["id"], ["S0001", "S0002", "S0003"])
    assignment_service.assign(db, SYSTEM, users["advisor"]["id"], ["S0001", "S0004"])
    db.commit()
    return users


PASSWORD = "Correct-Horse-9x"


def give_passwords(db, password=PASSWORD):
    """Set a known password on every user (seed users otherwise have random temporary passwords)."""
    from sqlalchemy import select
    from modrik.db.models import User
    from modrik.services import auth
    for u in db.scalars(select(User)):
        auth.set_password(db, u, password, must_change=False)
    db.commit()


def actor(db, username):
    return actor_from_user(user_service.active_by_username(db, username))


def pdf_text(content: bytes) -> str:
    """All text drawn in a ReportLab PDF (its streams are Flate-compressed and ASCII85-encoded)."""
    import base64
    import re
    import zlib
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", content, re.S):
        raw = m.group(1).strip()
        try:
            raw = zlib.decompress(base64.a85decode(raw.rstrip(b">").rstrip(b"~") if raw.endswith(b"~>") else raw, adobe=False))
        except Exception:
            try:
                raw = zlib.decompress(raw)
            except Exception:
                continue
        out += [s.decode("latin-1") for s in re.findall(rb"\(((?:[^()\\]|\\.)*)\)\s*Tj", raw)]
    return " ".join(out)