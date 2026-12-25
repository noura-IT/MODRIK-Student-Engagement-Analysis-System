from typing import Optional, Literal
from fastapi import APIRouter, Depends, Query, Path
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user, get_request_id
from ...security.principal import Actor
from ...schemas.students import StudentUpdate, StudentOut, StudentPage, HistoryEntry
from ...schemas.common import Level
from ...services import students as svc

router = APIRouter(prefix="/students", tags=["students"])
SID = Path(pattern=r"^S\d{1,12}$", max_length=13)


@router.get("", response_model=StudentPage, response_model_exclude_none=True)
def list_students(db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user),
                  search: Optional[str] = Query(default=None, max_length=100),
                  department_id: Optional[int] = Query(default=None, ge=1),
                  level: Optional[Level] = None,
                  has_concern: Optional[bool] = None,
                  include_inactive: bool = False,
                  sort: Literal["student_id", "last_name", "attendance", "total_score", "study_hours", "engagement_score", "level"] = "student_id",
                  order: Literal["asc", "desc"] = "asc",
                  page: int = Query(default=1, ge=1), page_size: int = Query(default=50, ge=1, le=200)):
    return svc.list_students(db, actor, search=search, department_id=department_id, level=level,
                             has_concern=has_concern, include_inactive=include_inactive,
                             sort=sort, order=order, page=page, page_size=page_size)


@router.get("/search")
def search_students(q: str = Query(min_length=1, max_length=60), limit: int = Query(default=8, ge=1, le=25),
                    db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    """Ranked matches for the search box: partial names or IDs, with or without the S, tolerant of small typos."""
    return svc.search_students(db, actor, q, limit)


@router.get("/{student_id}", response_model=StudentOut, response_model_exclude_none=True)
def get_student(student_id: str = SID, db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.get_student(db, actor, student_id)


@router.get("/{student_id}/peers")
def peer_means(student_id: str = SID, db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.peer_means(db, actor, student_id)


@router.get("/{student_id}/staff")
def student_staff(student_id: str = SID, db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    from ...services import assignments
    return assignments.staff_for_student(db, actor, student_id)


@router.patch("/{student_id}", response_model=StudentOut, response_model_exclude_none=True)
def update_student(body: StudentUpdate, student_id: str = SID, db: Session = Depends(get_db, scope="function"),
                   actor: Actor = Depends(get_current_user), request_id: str = Depends(get_request_id)):
    changes = body.model_dump(exclude_unset=True)
    note = changes.pop("note", "")
    return svc.update_student(db, actor, student_id, changes, note=note, request_id=request_id)


@router.get("/{student_id}/history", response_model=list[HistoryEntry])
def student_history(student_id: str = SID, db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.history(db, actor, student_id)

