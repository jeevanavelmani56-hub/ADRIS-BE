import shutil
import threading
import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.config import settings
from core.validation import sanitize_filename, validate_telemetry_file, validate_video_file
from database.database import get_db
from database.repository import get_video_job, list_video_jobs
from services.demo_service import create_demo_video_and_telemetry
from services.video_service import (
    create_video_job,
    request_stop_job,
    run_video_detection_job,
    serialize_video_job,
)

router = APIRouter(prefix="/api", tags=["video-detection"])

ALLOWED_VIDEO_EXTS = {".mp4", ".mov", ".avi"}


class RunDetectionRequest(BaseModel):
    job_id: str
    backend: str = "pytorch"  # pytorch | onnx
    confidence_threshold: float = 0.35
    img_size: int = 640
    frame_stride: int = 2
    use_demo_telemetry: bool = False


class StopDetectionRequest(BaseModel):
    job_id: str


@router.post("/video/upload")
async def upload_video(
    file: UploadFile = File(...),
    telemetry_file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing video filename.")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported video format '{ext}'. Allowed formats: MP4, MOV, AVI.",
        )

    clean_video_name = sanitize_filename(file.filename, "drone_video.mp4")
    safe_name = f"{uuid.uuid4().hex[:8]}_{clean_video_name}"
    video_dest = settings.uploads_dir / "videos" / safe_name
    video_dest.parent.mkdir(parents=True, exist_ok=True)

    with open(video_dest, "wb") as out:
        shutil.copyfileobj(file.file, out)
    validate_video_file(file, video_dest)

    telemetry_dest: Path | None = None
    if telemetry_file and telemetry_file.filename:
        clean_tel_name = sanitize_filename(telemetry_file.filename, "telemetry.csv")
        t_name = f"{uuid.uuid4().hex[:8]}_{clean_tel_name}"
        telemetry_dest = settings.uploads_dir / "telemetry" / t_name
        telemetry_dest.parent.mkdir(parents=True, exist_ok=True)
        with open(telemetry_dest, "wb") as t_out:
            shutil.copyfileobj(telemetry_file.file, t_out)
        try:
            validate_telemetry_file(telemetry_file, telemetry_dest)
        except HTTPException:
            video_dest.unlink(missing_ok=True)
            raise

    job = create_video_job(
        db=db,
        filename=file.filename,
        file_path=video_dest,
        telemetry_path=telemetry_dest,
        is_demo=False,
    )
    return {"job": serialize_video_job(job, db)}


@router.post("/video/demo")
def load_demo_video(db: Session = Depends(get_db)):
    video_path, telemetry_path = create_demo_video_and_telemetry()
    dest_vid = settings.uploads_dir / "videos" / f"demo_{uuid.uuid4().hex[:6]}.mp4"
    dest_tel = settings.uploads_dir / "telemetry" / f"demo_{uuid.uuid4().hex[:6]}.csv"
    shutil.copy2(video_path, dest_vid)
    shutil.copy2(telemetry_path, dest_tel)

    job = create_video_job(
        db=db,
        filename="demo_uav_flood_corridor.mp4 (DEMO DATA)",
        file_path=dest_vid,
        telemetry_path=dest_tel,
        is_demo=True,
    )
    return {"job": serialize_video_job(job, db)}


@router.get("/video/jobs")
def get_jobs(db: Session = Depends(get_db)):
    jobs = list_video_jobs(db)
    return {"jobs": [serialize_video_job(j, db) for j in jobs]}


@router.get("/video/jobs/{job_id}")
def get_single_job(job_id: str, db: Session = Depends(get_db)):
    job = get_video_job(db, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Video job not found.")
    return {"job": serialize_video_job(job, db)}


@router.post("/detection/run")
def run_detection(
    payload: RunDetectionRequest,
    db: Session = Depends(get_db),
):
    job = get_video_job(db, payload.job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Video job not found.")
    if job.status == "processing":
        raise HTTPException(status_code=409, detail="Detection is already running for this job.")
    if payload.confidence_threshold <= 0.0 or payload.confidence_threshold >= 1.0:
        raise HTTPException(status_code=400, detail="confidence_threshold must be between 0.0 and 1.0.")
    if payload.backend not in ("pytorch", "onnx"):
        raise HTTPException(status_code=400, detail="backend must be 'pytorch' or 'onnx'.")

    worker = threading.Thread(
        target=run_video_detection_job,
        args=(
            payload.job_id,
            payload.backend,
            payload.confidence_threshold,
            payload.img_size,
            payload.frame_stride,
            payload.use_demo_telemetry,
        ),
        daemon=True,
    )
    worker.start()
    return {
        "status": "started",
        "job_id": payload.job_id,
        "backend": payload.backend,
        "message": "Streaming detection job queued.",
    }


@router.post("/detection/stop")
def stop_detection(payload: StopDetectionRequest):
    stopped = request_stop_job(payload.job_id)
    return {"job_id": payload.job_id, "stop_requested": stopped}
