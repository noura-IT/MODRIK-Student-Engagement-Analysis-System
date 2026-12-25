"""Read-only access to the primary dataset for the Phase 3 prototype. Only the kept analytical columns and
Student_ID are copied out of each row; names, e-mail and all excluded columns are dropped immediately."""
import csv

COMPONENTS = ("Midterm_Score", "Final_Score", "Assignments_Avg", "Quizzes_Avg", "Participation_Score", "Projects_Score")
DEFAULT_PATH = r"D:\data\Students Performance Dataset.csv"


def load_students(path=DEFAULT_PATH):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    out = []
    for r in rows:
        out.append({
            "student_id": r["Student_ID"],
            "department": r["Department"],
            "attendance": r["Attendance (%)"],
            "total_score": r["Total_Score"],
            "study_hours": r["Study_Hours_per_Week"],
            "components": {k: float(r[k]) for k in COMPONENTS},
        })
    return out
