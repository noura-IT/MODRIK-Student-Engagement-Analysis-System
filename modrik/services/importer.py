"""One-time import of the primary dataset, and the scores export.

Only kept and display-only columns are read. Every row is validated before anything is written; the import is
one transaction; afterwards every student's score, level and recommendations are computed and the result is
verified against an independent in-memory evaluation of the same rows."""
import csv
import hashlib
import io
import math
import re
from collections import Counter
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from ..config import DATASET_SHA256
from ..core import scoring as core_scoring
from ..db.base import utcnow
from ..db.models import Student, Department, EngagementScore
from ..security.principal import Actor
from ..security.permissions import require
from .errors import Conflict, ValidationFailed
from .seed import ensure_seed
from .engagement import recompute_all
from . import audit

COLUMNS = {
    "Student_ID": "student_id", "Department": "department", "First_Name": "first_name", "Last_Name": "last_name",
    "Email": "email", "Internet_Access_at_Home": "internet_access_at_home", "Attendance (%)": "attendance",
    "Midterm_Score": "midterm_score", "Final_Score": "final_score", "Assignments_Avg": "assignments_avg",
    "Quizzes_Avg": "quizzes_avg", "Participation_Score": "participation_score", "Projects_Score": "projects_score",
    "Total_Score": "total_score", "Grade": "grade", "Study_Hours_per_Week": "study_hours",
}
NUMERIC = {"attendance": (0, 100), "midterm_score": (0, 100), "final_score": (0, 100), "assignments_avg": (0, 100),
           "quizzes_avg": (0, 100), "participation_score": (0, 100), "projects_score": (0, 100), "total_score": (0, 100),
           "study_hours": (0, 168)}
ID_PATTERN = re.compile(r"^S\d{1,12}$")


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _parse_rows(path: str):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValidationFailed(f"dataset is missing columns: {missing}")
        raw = list(reader)
    rows, errors, seen = [], [], set()
    for i, r in enumerate(raw, start=2):
        rec = {}
        for src, dst in COLUMNS.items():
            rec[dst] = (r.get(src) or "").strip()
        problems = []
        if not ID_PATTERN.match(rec["student_id"]):
            problems.append("bad Student_ID")
        elif rec["student_id"] in seen:
            problems.append("duplicate Student_ID")
        seen.add(rec["student_id"])
        if not rec["department"]:
            problems.append("missing Department")
        for k, (lo, hi) in NUMERIC.items():
            try:
                v = float(rec[k])
                if not math.isfinite(v) or not (lo <= v <= hi):
                    problems.append(f"{k} out of range")
                rec[k] = v
            except ValueError:
                problems.append(f"{k} not numeric")
        if rec["grade"] not in ("A", "B", "C", "D", "F"):
            problems.append("bad Grade")
        if rec["internet_access_at_home"] not in ("Yes", "No", ""):
            problems.append("bad Internet_Access_at_Home")
        rec["internet_access_at_home"] = rec["internet_access_at_home"] or None
        for k in ("first_name", "last_name", "email"):
            if len(rec[k]) > 254:
                problems.append(f"{k} too long")
            rec[k] = rec[k] or None
        if problems:
            errors.append({"line": i, "student_id": rec["student_id"], "problems": problems})
        rows.append(rec)
    return rows, errors


def import_dataset(db: Session, actor: Actor, path: str, expected_sha256: str = DATASET_SHA256, request_id=None) -> dict:
    require(db, actor, "data.import")
    if (db.scalar(select(func.count()).select_from(Student)) or 0) > 0:
        raise Conflict("students are already imported; the import runs once")
    sha = file_sha256(path)
    if expected_sha256 and sha != expected_sha256.upper():
        raise ValidationFailed("the file's SHA-256 does not match the approved primary dataset")
    rows, errors = _parse_rows(path)
    if errors:
        raise ValidationFailed(f"{len(errors)} invalid rows; first: {errors[:5]}")
    now = utcnow()
    departments = {}
    for name in sorted({r["department"] for r in rows}):
        d = db.scalar(select(Department).where(Department.name == name))
        if d is None:
            d = Department(name=name)
            db.add(d)
            db.flush()
        departments[name] = d.id
    for r in rows:
        db.add(Student(student_id=r["student_id"], department_id=departments[r["department"]], first_name=r["first_name"],
                       last_name=r["last_name"], email=r["email"], internet_access_at_home=r["internet_access_at_home"],
                       attendance=r["attendance"], total_score=r["total_score"], study_hours=r["study_hours"],
                       midterm_score=r["midterm_score"], final_score=r["final_score"], assignments_avg=r["assignments_avg"],
                       quizzes_avg=r["quizzes_avg"], participation_score=r["participation_score"], projects_score=r["projects_score"],
                       grade=r["grade"], is_active=True, created_at=now, updated_at=now))
    db.flush()
    seeded = ensure_seed(db, actor.id)
    summary = recompute_all(db, actor, now=now)
    # independent verification: evaluate the same rows in memory with the approved core module
    from .configuration import active
    cfg = active(db).settings["scoring"]
    expected = Counter(core_scoring.score_student({"student_id": r["student_id"], "attendance": r["attendance"],
                                                   "total_score": r["total_score"], "study_hours": r["study_hours"]}, cfg)["level"] for r in rows)
    db_levels = dict(db.execute(select(EngagementScore.level, func.count()).group_by(EngagementScore.level)).all())
    verified = all(int(db_levels.get(k, 0)) == expected.get(k, 0) for k in ("Low", "Medium", "High"))
    report = {
        "file": path, "sha256": sha, "rows_read": len(rows), "students_inserted": len(rows),
        "departments": sorted(departments), "seed": seeded, "levels_in_database": {k: int(db_levels.get(k, 0)) for k in ("Low", "Medium", "High")},
        "levels_recomputed_in_memory": {k: int(expected.get(k, 0)) for k in ("Low", "Medium", "High")},
        "verified_levels_match": verified, "recommendations_created": summary["recommendations"]["created"],
        "configuration_id": summary["configuration_id"], "imported_at": now.isoformat(),
    }
    if not verified:
        raise ValidationFailed(f"verification failed: {report}")
    audit.log(db, actor, "data.import", "dataset", sha, {k: v for k, v in report.items() if k != "file"}, request_id)
    return report


def export_scores_csv(db: Session, actor: Actor) -> str:
    """Current scores and levels for every student, in the v1 layout plus the level."""
    require(db, actor, "data.export")
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["Student_ID", "Attendance Score", "Academic Performance Score", "Study Commitment Score", "Engagement Percentage", "Engagement Level"])
    stmt = select(EngagementScore).join(Student, Student.student_id == EngagementScore.student_id).where(Student.is_active.is_(True)).order_by(EngagementScore.student_id)
    for r in db.scalars(stmt):
        w.writerow([r.student_id, repr(r.attendance_score), repr(r.academic_score), repr(r.study_commitment_score), f"{r.engagement_score:.2f}", r.level])
    audit.log(db, actor, "data.export", "scores", None, {})
    return out.getvalue()
