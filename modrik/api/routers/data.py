from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session
from ..deps import get_db, get_current_user, get_request_id
from ...config import DATASET_SHA256
from ...security.principal import Actor
from ...schemas.admin import ImportIn, RecomputeSummary
from ...services import importer, engagement, configuration
from ...security.permissions import require
from ...services import audit as audit_service

router = APIRouter(tags=["data"])


@router.post("/import/dataset")
def import_dataset(body: ImportIn, db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user),
                   request_id: str = Depends(get_request_id)):
    return importer.import_dataset(db, actor, body.path, body.expected_sha256 or DATASET_SHA256, request_id=request_id)


@router.post("/recompute", response_model=RecomputeSummary)
def recompute(db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user), request_id: str = Depends(get_request_id)):
    require(db, actor, "config.manage")
    summary = engagement.recompute_all(db, actor, configuration.active(db))
    audit_service.log(db, actor, "data.recompute", "students", None, summary, request_id)
    return summary


@router.get("/export/scores.csv", response_class=PlainTextResponse)
def export_scores(db: Session = Depends(get_db, scope="function"), actor: Actor = Depends(get_current_user)):
    return PlainTextResponse(importer.export_scores_csv(db, actor), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="engagement_scores.csv"'})

