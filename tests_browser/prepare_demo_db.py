"""Prepare a COPY of the MODRIK database for browser testing: four users with a known password and assigned students.

    set MODRIK_DATABASE_URL=sqlite:///<copy>
    python tests_browser\\prepare_demo_db.py

Never run this against the real database: it creates accounts with a publicly known test password."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sqlalchemy import select
from modrik.config import get_settings
from modrik.db.session import make_engine, make_session_factory
from modrik.db.models import Department, User
from modrik.security.principal import SYSTEM
from modrik.services import users, assignments, auth

PASSWORD = "Demo-Passphrase-2026"
settings = get_settings()
if "demo" not in settings.database_url.lower() and "copy" not in settings.database_url.lower():
    raise SystemExit("refusing to run: the database URL must contain 'demo' or 'copy' (use a copy, not the real database)")
engine = make_engine(settings.database_url)
with make_session_factory(engine)() as db:
    cs = db.scalar(select(Department).where(Department.name == "CS"))
    spec = [("demo_admin", "Dana Admin", "administrator", None), ("demo_instructor", "Ian Instructor", "instructor", None),
            ("demo_advisor", "Ada Advisor", "academic_advisor", None), ("demo_coordinator", "Cora Coordinator", "department_coordinator", None)]   # the one coordinator covers every department
    ids = {}
    for uname, full, role, dept in spec:
        u = users.create_user(db, SYSTEM, username=uname, full_name=full, role=role, department_id=dept)
        user = db.get(User, u["id"])
        auth.set_password(db, user, PASSWORD, must_change=False)
        ids[role] = u["id"]
    sids = [f"S{1000 + i}" for i in range(60)]
    assignments.assign(db, SYSTEM, ids["instructor"], sids)
    assignments.assign(db, SYSTEM, ids["academic_advisor"], sids)
    db.commit()
print("demo users ready; password:", PASSWORD)
