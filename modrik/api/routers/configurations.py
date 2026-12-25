from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user, get_request_id
from ...security.principal import Actor
from ...schemas.admin import ConfigurationIn, ConfigurationOut, RecomputeSummary, PreviewIn
from ...services import configuration as svc

router = APIRouter(prefix="/configurations", tags=["configuration"])


@router.get("", response_model=list[ConfigurationOut])
def list_versions(db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.list_versions(db, actor)


@router.get("/active", response_model=ConfigurationOut)
def active(db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    svc.require(db, actor, "config.manage")
    return svc.active(db)


@router.post("", response_model=ConfigurationOut, status_code=201)
def create(body: ConfigurationIn, db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.create_version(db, actor, body.settings.model_dump(), body.note)


@router.post("/preview")
def preview(body: PreviewIn, db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.preview(db, actor, body.settings.model_dump())


@router.post("/{version_id}/activate", response_model=RecomputeSummary)
def activate(version_id: int = Path(ge=1), db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return svc.activate(db, actor, version_id)

