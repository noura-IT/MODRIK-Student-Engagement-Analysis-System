from fastapi import APIRouter, Depends, Path
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user
from ...db.models import Department
from ...security.principal import Actor
from ...services import statistics as svc

router = APIRouter(tags=["statistics"])


@router.get("/departments")
def list_departments(db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    rows = db.scalars(select(Department).order_by(Department.name)).all()
    return [{"id": d.id, "name": d.name} for d in rows]


@router.get("/departments/{department_id}/statistics")
def department_statistics(department_id: int = Path(ge=1), db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.department_stats(db, actor, department_id)


@router.get("/statistics/departments")
def compare(db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.compare_departments(db, actor)


@router.get("/statistics/university")
def university(db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.university_stats(db, actor)

