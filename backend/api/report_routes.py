import json
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from core.config import settings
from database.database import get_db
from services.report_service import build_emergency_response_report

router = APIRouter(prefix="/api/report", tags=["report"])


@router.get("/export")
def export_report(
    download: bool = Query(False),
    db: Session = Depends(get_db),
):
    report = build_emergency_response_report(db)
    if download:
        return JSONResponse(
            content=report,
            headers={"Content-Disposition": 'attachment; filename="adris_emergency_report.json"'},
        )
    return report
