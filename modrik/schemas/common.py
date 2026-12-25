from typing import Optional, Literal
from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ErrorResponse(BaseModel):
    error: str
    detail: str
    request_id: Optional[str] = None


Role = Literal["administrator", "instructor", "academic_advisor", "department_coordinator"]
Scope = Literal["all", "assigned", "department", "none"]
Level = Literal["Low", "Medium", "High"]
Status = Literal["open", "acknowledged", "in_progress", "resolved", "dismissed", "cleared"]
Grade = Literal["A", "B", "C", "D", "F"]
StudentId = Field(pattern=r"^S\d{1,12}$", max_length=13)
