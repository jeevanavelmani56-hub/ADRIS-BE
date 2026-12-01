from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from core.exporter import export_detections_csv, export_detections_geojson
from database.database import get_db
from database.repository import get_detections

router = APIRouter(prefix="/api/detection", tags=["detection"])


@router.get("/results")
def get_detection_results(
    job_id: str | None = Query(None),
    class_name: str | None = Query(None),
    limit: int = Query(500, ge=1, le=5000),
    db: Session = Depends(get_db),
):
    rows = get_detections(db, job_id=job_id, class_name=class_name, limit=limit)
    counts: dict[str, int] = {}
    georeferenced_count = 0
    for d in rows:
        counts[d.class_name] = counts.get(d.class_name, 0) + 1
        if d.latitude is not None and d.longitude is not None:
            georeferenced_count += 1

    return {
        "total": len(rows),
        "georeferenced_count": georeferenced_count,
        "counts": counts,
        "detections": [
            {
                "id": d.id,
                "job_id": d.job_id,
                "frame_number": d.frame_number,
                "timestamp_sec": d.timestamp_sec,
                "class_id": d.class_id,
                "class_name": d.class_name,
                "confidence": d.confidence,
                "bbox": [d.bbox_x1, d.bbox_y1, d.bbox_x2, d.bbox_y2],
                "latitude": d.latitude,
                "longitude": d.longitude,
                "altitude_m": d.altitude_m,
                "georef_source": d.georef_source or "unavailable",
                "is_demo": d.is_demo,
            }
            for d in rows
        ],
    }


@router.get("/export/csv")
def download_detections_csv(
    job_id: str | None = Query(None),
    db: Session = Depends(get_db),
):
    rows = get_detections(db, job_id=job_id, limit=10000)
    filename = f"detections_{job_id or 'all'}.csv"
    out_path = export_detections_csv(rows, output_name=filename)
    return FileResponse(path=str(out_path), filename=filename, media_type="text/csv")


@router.get("/export/geojson")
def download_detections_geojson(
    job_id: str | None = Query(None),
    db: Session = Depends(get_db),
):
    rows = get_detections(db, job_id=job_id, limit=10000)
    filename = f"detections_{job_id or 'all'}.geojson"
    out_path = export_detections_geojson(rows, output_name=filename)
    return FileResponse(path=str(out_path), filename=filename, media_type="application/geo+json")
