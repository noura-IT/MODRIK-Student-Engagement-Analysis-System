"""MODRIK scoring: the single implementation of the approved Engagement Score and Engagement Level.

Approved (Stage 2 / Phase 1):
    Study Commitment  = min(Study_Hours_per_Week / 30 * 100, 100)
    Engagement Score  = 0.40 * Attendance + 0.40 * Total_Score + 0.20 * Study Commitment
    Classification uses the score rounded HALF-UP to two decimals:
        Low    : score <  60.00
        Medium : 60.00 <= score < 80.00
        High   : score >= 80.00
All numbers are configurable through `config` so that the Administrator can change them later; the values in
DEFAULT_SCORING are the approved ones. Standard library only.
"""
from decimal import Decimal, ROUND_HALF_UP
import math

DEFAULT_SCORING = {
    "weights": {"attendance": 0.40, "academic": 0.40, "study": 0.20},
    "study_reference_hours": 30.0,
    "level_low_below": 60.0,
    "level_high_at_or_above": 80.0,
}
LEVELS = ("Low", "Medium", "High")


def round2(x):
    """Round half-up to two decimals (59.995 -> 60.00), independent of binary float rounding."""
    return float(Decimal(repr(float(x))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _num(value, name, lo, hi):
    if value is None or (isinstance(value, str) and value.strip() == ""):
        raise ValueError(f"{name} is missing")
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} is not numeric: {value!r}")
    if not math.isfinite(v):
        raise ValueError(f"{name} is not finite")
    if not (lo <= v <= hi):
        raise ValueError(f"{name}={v} outside the allowed range [{lo}, {hi}]")
    return v


def study_commitment(hours, reference_hours=30.0):
    """Returns (score 0-100, over_reference flag). Hours above the reference are capped at 100 and flagged."""
    h = _num(hours, "Study_Hours_per_Week", 0.0, 168.0)
    raw = h / reference_hours * 100.0
    return (min(raw, 100.0), raw > 100.0)


def engagement_level(score2, low_below=60.0, high_at_or_above=80.0):
    """Level from a score already rounded to two decimals."""
    if score2 < low_below:
        return "Low"
    if score2 >= high_at_or_above:
        return "High"
    return "Medium"


def score_student(record, config=None):
    """record: dict with 'student_id', 'attendance', 'total_score', 'study_hours' (optional 'department',
    'components'). Returns a dict with validated inputs, the three dimension scores, the engagement score
    (raw and rounded) and the level."""
    cfg = dict(DEFAULT_SCORING, **(config or {}))
    w = cfg["weights"]
    if abs(sum(w.values()) - 1.0) > 1e-9:
        raise ValueError("weights must sum to 1")
    att = _num(record.get("attendance"), "Attendance (%)", 0.0, 100.0)
    tot = _num(record.get("total_score"), "Total_Score", 0.0, 100.0)
    study, over = study_commitment(record.get("study_hours"), cfg["study_reference_hours"])
    raw = w["attendance"] * att + w["academic"] * tot + w["study"] * study
    e2 = round2(raw)
    return {
        "student_id": str(record.get("student_id", "")),
        "department": record.get("department"),
        "attendance": att,
        "academic": tot,
        "study_hours": float(record.get("study_hours")),
        "study": study,
        "study_over_reference": over,
        "engagement_raw": raw,
        "engagement": e2,
        "level": engagement_level(e2, cfg["level_low_below"], cfg["level_high_at_or_above"]),
        "components": dict(record.get("components") or {}),
    }
