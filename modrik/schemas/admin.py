from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from .common import StrictModel, Role, Scope


# ---------------------------------------------------------------- configuration
class WeightsIn(StrictModel):
    attendance: float = Field(ge=0, le=1)
    academic: float = Field(ge=0, le=1)
    study: float = Field(ge=0, le=1)


class ScoringIn(StrictModel):
    weights: WeightsIn
    study_reference_hours: float = Field(ge=1, le=168)
    level_low_below: float = Field(ge=0, le=100)
    level_high_at_or_above: float = Field(ge=0, le=100)


class ThresholdsIn(StrictModel):
    attendance: float = Field(ge=0, le=100)
    academic: float = Field(ge=0, le=100)
    study: float = Field(ge=0, le=100)


class RulesIn(StrictModel):
    thresholds: ThresholdsIn
    escalate_at_concerns: int = Field(ge=1, le=3)
    watch_margin: Optional[float] = Field(default=None, ge=0, le=100)
    positive_feedback: bool
    include_component_detail: bool
    follow_up_days: int = Field(ge=1, le=365)   # legacy setting, no longer used (there are no follow-up deadlines)


class SettingsIn(StrictModel):
    scoring: ScoringIn
    rules: RulesIn
    routing: dict[str, list[Role]]


class ConfigurationIn(StrictModel):
    settings: SettingsIn
    note: str = Field(default="", max_length=500)


class PreviewIn(StrictModel):
    settings: SettingsIn


class ConfigurationOut(BaseModel):
    id: int
    created_at: datetime
    created_by: Optional[int]
    is_active: bool
    note: str
    settings: dict


class RecomputeSummary(BaseModel):
    students: int
    levels: dict[str, int]
    configuration_id: int
    recommendations: dict[str, int]


# ---------------------------------------------------------------- users, assignments, permissions
class UserCreate(StrictModel):
    username: str = Field(min_length=3, max_length=50)
    full_name: str = Field(min_length=2, max_length=150)
    role: Role
    department_id: Optional[int] = Field(default=None, ge=1)
    email: Optional[str] = Field(default=None, max_length=254)


class UserUpdate(StrictModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    email: Optional[str] = Field(default=None, max_length=254)
    role: Optional[Role] = None
    department_id: Optional[int] = Field(default=None, ge=1)
    is_active: Optional[bool] = None


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    email: Optional[str]
    role: str
    department_id: Optional[int]
    is_active: bool
    created_at: datetime
    updated_at: datetime
    last_login_at: Optional[datetime]


class UserCreated(UserOut):
    """Returned once when an account is created; the temporary password must be changed at first login."""
    temporary_password: str


class AssignmentIn(StrictModel):
    """Either explicit student ids, or every active student of one department (a convenience for large groups)."""
    student_ids: list[str] = Field(default_factory=list, max_length=500)
    department_id: Optional[int] = Field(default=None, ge=1)


class RolePermissionIn(StrictModel):
    role: Role
    permission: str = Field(max_length=50)
    scope: Scope


class GrantIn(StrictModel):
    permission: str = Field(max_length=50)
    scope: Scope
    expires_at: Optional[datetime] = None
    note: str = Field(default="", max_length=500)


class ImportIn(StrictModel):
    path: str = Field(max_length=1000)
    expected_sha256: Optional[str] = Field(default=None, pattern=r"^[0-9A-Fa-f]{64}$")


class AuditEntry(BaseModel):
    id: int
    at: datetime
    actor: str
    action: str
    entity: str
    entity_id: Optional[str]
    details: dict
    request_id: Optional[str]
