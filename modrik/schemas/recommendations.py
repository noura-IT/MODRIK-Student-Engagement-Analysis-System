from typing import Optional
from pydantic import BaseModel


class RecommendationOut(BaseModel):
    """A current concern for a student. There are no statuses, dates or follow-up fields."""
    id: int
    student_id: str
    student_name: Optional[str] = None
    department: Optional[str] = None
    rule_id: str
    concern: str
    dimension: str
    priority: int
    gap: Optional[float] = None
    reason: str
    action: str
    target_roles: list[str]
    responsible_role: Optional[str] = None
    responsible_staff: Optional[list[str]] = None
    evidence: dict
