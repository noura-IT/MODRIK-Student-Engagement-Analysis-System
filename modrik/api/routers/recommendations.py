from typing import Optional
from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user, get_request_id
from ...security.principal import Actor
from ...schemas.recommendations import RecommendationOut
from ...services import recommendations as svc, reports

router = APIRouter(tags=["recommendations"])
SID = Path(pattern=r"^S\d{1,12}$", max_length=13)


@router.get("/recommendations")
def list_all(rule_id: Optional[str] = Query(default=None, max_length=20), search: Optional[str] = Query(default=None, max_length=50),
             department_id: Optional[int] = Query(default=None, ge=1),
             page: int = Query(default=1, ge=1), page_size: int = Query(default=50, ge=1, le=200),
             db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.list_all(db, actor, rule_id=rule_id, search=search, department_id=department_id, page=page, page_size=page_size)


@router.get("/students/{student_id}/recommendations", response_model=list[RecommendationOut], response_model_exclude_none=True)
def list_for_student(student_id: str = SID, db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.list_for_student(db, actor, student_id)


@router.get("/recommendations/{rec_id}", response_model=RecommendationOut, response_model_exclude_none=True)
def detail(rec_id: int = Path(ge=1), db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.detail(db, actor, rec_id)


@router.get("/recommendations/{rec_id}/report.pdf")
def report_pdf(rec_id: int = Path(ge=1), db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user),
               request_id: str = Depends(get_request_id)):
    pdf, filename = reports.recommendation_report(db, actor, rec_id, request_id=request_id)
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{filename}"', "Cache-Control": "no-store"})
