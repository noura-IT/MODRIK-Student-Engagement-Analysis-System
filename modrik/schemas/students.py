from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel, Field
from .common import StrictModel, Level, Grade


class StudentUpdate(StrictModel):
    """Only the fields present are changed. Numeric ranges and the grade list are enforced here and again by the
    database."""
    attendance: Optional[float] = Field(default=None, ge=0, le=100)
    total_score: Optional[float] = Field(default=None, ge=0, le=100)
    study_hours: Optional[float] = Field(default=None, ge=0, le=168)
    midterm_score: Optional[float] = Field(default=None, ge=0, le=100)
    final_score: Optional[float] = Field(default=None, ge=0, le=100)
    assignments_avg: Optional[float] = Field(default=None, ge=0, le=100)
    quizzes_avg: Optional[float] = Field(default=None, ge=0, le=100)
    participation_score: Optional[float] = Field(default=None, ge=0, le=100)
    projects_score: Optional[float] = Field(default=None, ge=0, le=100)
    grade: Optional[Grade] = None
    first_name: Optional[str] = Field(default=None, max_length=100)
    last_name: Optional[str] = Field(default=None, max_length=100)
    email: Optional[str] = Field(default=None, max_length=254)
    internet_access_at_home: Optional[Literal["Yes", "No"]] = None
    department_id: Optional[int] = Field(default=None, ge=1)
    is_active: Optional[bool] = None
    note: str = Field(default="", max_length=500)


class StudentOut(BaseModel):
    """Fields a role may not see are simply absent."""
    student_id: str
    department_id: int
    department: Optional[str] = None
    is_active: bool
    updated_at: datetime
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    internet_access_at_home: Optional[str] = None
    attendance: Optional[float] = None
    total_score: Optional[float] = None
    study_hours: Optional[float] = None
    midterm_score: Optional[float] = None
    final_score: Optional[float] = None
    assignments_avg: Optional[float] = None
    quizzes_avg: Optional[float] = None
    participation_score: Optional[float] = None
    projects_score: Optional[float] = None
    grade: Optional[str] = None
    attendance_score: Optional[float] = None
    academic_score: Optional[float] = None
    study_commitment_score: Optional[float] = None
    engagement_score: Optional[float] = None
    level: Optional[Level] = None
    computed_at: Optional[datetime] = None


class StudentPage(BaseModel):
    items: list[StudentOut]
    total: int
    page: int
    page_size: int
    pages: int


class HistoryEntry(BaseModel):
    changed_at: datetime
    actor: str
    field: str
    old_value: Optional[str]
    new_value: Optional[str]
    note: str
