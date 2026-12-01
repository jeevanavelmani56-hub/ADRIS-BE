import json
import threading
import uuid
from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session

from core.config import settings
from core.detector import DisasterObjectDetector
from core.georeference import (
    CameraIntrinsics,
    TelemetrySample,
    interpolate_telemetry,
    load_telemetry_file,
    project_bbox_to_gps,
)
from core.ws_manager import ws_manager
from database.database import SessionLocal
from database.models import DetectionRecord, VideoJob


_ACTIVE_STOP_FLAGS: dict[str, threading.Event] = {}
_DETECTOR = DisasterObjectDetector()


def generate_demo_uav_telemetry(
    duration_sec: float,
    center_lat: float = 29.7604,
    center_lon: float = -95.3698,
    altitude_m: float = 65.0,
) -> list[TelemetrySample]:
    """
    Generate clearly labeled DEMO SIMULATED UAV telemetry along a short flood-corridor
    flight path when the user explicitly opts into Demo Telemetry mode.
    """
    steps = max(2, int(duration_sec) + 2)
    samples = []
    for i in range(steps):
        t = float(i)
        samples.append(
            TelemetrySample(
                timestamp_sec=t,
                latitude=center_lat + (i * 0.00012),
                longitude=center_lon + (i * 0.00015),
                altitude_m=altitude_m,
                heading_deg=42.0,
                pitch_deg=-65.0,
                roll_deg=0.0,
            )
        )
    return samples


def request_stop_job(job_id: str) -> bool:
    ev = _ACTIVE_STOP_FLAGS.get(job_id)
    if ev is not None:
        ev.set()
        return True
    return False


def create_video_job(
    db: Session,
    filename: str,
    file_path: Path,
    telemetry_path: Path | None = None,
    is_demo: bool = False,
) -> VideoJob:
    job_id = f"vid_{uuid.uuid4().hex[:10]}"
    job = VideoJob(
        id=job_id,
        filename=filename,
        file_path=str(file_path),
        telemetry_path=str(telemetry_path) if telemetry_path else None,
        status="uploaded",
        progress=0.0,
        is_demo=is_demo,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def run_video_detection_job(
    job_id: str,
    backend: str = "pytorch",
    conf_threshold: float = 0.35,
    img_size: int = 640,
    frame_stride: int = 2,
    use_demo_telemetry: bool = False,
) -> None:
    """Background worker that runs streaming YOLO/ONNX detection and optional georeferencing."""
    stop_event = threading.Event()
    _ACTIVE_STOP_FLAGS[job_id] = stop_event
    db = SessionLocal()

    try:
        job = db.query(VideoJob).filter(VideoJob.id == job_id).first()
        if not job:
            return

        job.status = "processing"
        job.progress = 1.0
        job.inference_backend = backend
        job.confidence_threshold = conf_threshold
        job.img_size = img_size
        job.frame_stride = frame_stride
        job.error_message = None
        db.commit()

        # Clear prior detections for re-runs on the same job_id
        db.query(DetectionRecord).filter(DetectionRecord.job_id == job_id).delete()
        db.commit()

        ws_manager.broadcast_sync(
            {
                "channel": "detection_progress",
                "job_id": job_id,
                "status": "processing",
                "progress": 1.0,
                "message": f"Starting {backend.upper()} streaming inference on {job.filename}...",
            }
        )

        video_path = Path(job.file_path)
        annotated_path = settings.output_dir / "videos" / f"{job_id}_annotated.mp4"

        def on_progress(frame_idx: int, total_frames: int, pct: float) -> None:
            ws_manager.broadcast_sync(
                {
                    "channel": "detection_progress",
                    "job_id": job_id,
                    "status": "processing",
                    "progress": round(pct, 1),
                    "frame": frame_idx,
                    "total_frames": total_frames,
                    "message": f"Detecting objects: frame {frame_idx}/{total_frames or '?'} ({pct:.1f}%)",
                }
            )

        detections, edge_stats, meta = _DETECTOR.process_video_stream(
            video_path=video_path,
            output_video_path=annotated_path,
            backend=backend,
            conf_threshold=conf_threshold,
            img_size=img_size,
            frame_stride=frame_stride,
            progress_callback=on_progress,
            should_stop=stop_event.is_set,
        )

        # Load UAV telemetry if uploaded, or simulated DEMO telemetry if explicitly requested
        telemetry_samples: list[TelemetrySample] = []
        georef_source = "unavailable"
        is_demo_georef = job.is_demo

        if job.telemetry_path and Path(job.telemetry_path).exists():
            telemetry_samples = load_telemetry_file(Path(job.telemetry_path))
            georef_source = "uav_telemetry_file"
        elif use_demo_telemetry:
            telemetry_samples = generate_demo_uav_telemetry(meta.get("duration_sec", 10.0))
            georef_source = "DEMO_SIMULATED_TELEMETRY"
            is_demo_georef = True

        intrinsics = CameraIntrinsics(
            fx=float(meta["width"]) * 0.85,
            fy=float(meta["width"]) * 0.85,
            cx=float(meta["width"]) * 0.5,
            cy=float(meta["height"]) * 0.5,
        )

        records: list[DetectionRecord] = []
        for det in detections:
            lat, lon, alt_m = None, None, None
            det_georef_src = "unavailable"
            if telemetry_samples:
                sample = interpolate_telemetry(telemetry_samples, det.timestamp_sec)
                if sample:
                    proj = project_bbox_to_gps(
                        (det.bbox_x1, det.bbox_y1, det.bbox_x2, det.bbox_y2),
                        sample,
                        intrinsics,
                        convention=settings.CAMERA_CONVENTION,
                    )
                    if proj.get("ok"):
                        lat = proj["latitude"]
                        lon = proj["longitude"]
                        alt_m = round(sample.altitude_m, 2)
                        det_georef_src = georef_source

            records.append(
                DetectionRecord(
                    job_id=job_id,
                    frame_number=det.frame_number,
                    timestamp_sec=det.timestamp_sec,
                    class_id=det.class_id,
                    class_name=det.class_name,
                    confidence=det.confidence,
                    bbox_x1=det.bbox_x1,
                    bbox_y1=det.bbox_y1,
                    bbox_x2=det.bbox_x2,
                    bbox_y2=det.bbox_y2,
                    latitude=lat,
                    longitude=lon,
                    altitude_m=alt_m,
                    georef_source=det_georef_src,
                    is_demo=is_demo_georef,
                )
            )

        if records:
            db.bulk_save_objects(records)

        edge_dict = {
            "backend": edge_stats.backend,
            "img_size": edge_stats.img_size,
            "frame_stride": edge_stats.frame_stride,
            "model_size_mb": edge_stats.model_size_mb,
            "frames_read": edge_stats.frames_read,
            "frames_inferred": edge_stats.frames_inferred,
            "avg_inference_ms": edge_stats.avg_inference_ms,
            "avg_fps": edge_stats.avg_fps,
            "peak_rss_mb": edge_stats.peak_rss_mb,
            "codec_used": meta.get("codec_used"),
            "georef_source": georef_source,
            "notes": edge_stats.notes,
        }

        job.annotated_video_path = str(annotated_path)
        job.total_frames = int(meta.get("total_frames", 0))
        job.processed_frames = edge_stats.frames_read
        job.fps = float(meta.get("fps", 0.0))
        job.duration_sec = float(meta.get("duration_sec", 0.0))
        job.edge_metrics_json = json.dumps(edge_dict)
        job.status = "stopped" if meta.get("stopped_early") else "completed"
        job.progress = 100.0 if job.status == "completed" else round(
            (edge_stats.frames_read / max(1, job.total_frames)) * 100.0, 1
        )
        db.commit()

        ws_manager.broadcast_sync(
            {
                "channel": "detection_progress",
                "job_id": job_id,
                "status": job.status,
                "progress": job.progress,
                "detections_count": len(records),
                "message": f"Video analysis {job.status}: {len(records)} objects detected.",
            }
        )
    except Exception as exc:
        db.rollback()
        job = db.query(VideoJob).filter(VideoJob.id == job_id).first()
        if job:
            job.status = "failed"
            job.error_message = str(exc)
            db.commit()
        ws_manager.broadcast_sync(
            {
                "channel": "error",
                "job_id": job_id,
                "status": "failed",
                "message": f"Video processing error: {exc}",
            }
        )
    finally:
        _ACTIVE_STOP_FLAGS.pop(job_id, None)
        db.close()


def serialize_video_job(job: VideoJob, db: Session) -> dict[str, Any]:
    counts: dict[str, int] = {}
    rows = db.query(DetectionRecord.class_name).filter(DetectionRecord.job_id == job.id).all()
    for (cname,) in rows:
        counts[cname] = counts.get(cname, 0) + 1

    annotated_url = None
    if job.annotated_video_path and Path(job.annotated_video_path).exists():
        annotated_url = f"/output/videos/{Path(job.annotated_video_path).name}"

    uploaded_url = None
    if job.file_path and Path(job.file_path).exists():
        uploaded_url = f"/uploads/videos/{Path(job.file_path).name}"

    return {
        "id": job.id,
        "filename": job.filename,
        "uploaded_video_url": uploaded_url,
        "annotated_video_url": annotated_url,
        "has_telemetry": bool(job.telemetry_path),
        "status": job.status,
        "progress": job.progress,
        "inference_backend": job.inference_backend,
        "confidence_threshold": job.confidence_threshold,
        "img_size": job.img_size,
        "frame_stride": job.frame_stride,
        "total_frames": job.total_frames,
        "processed_frames": job.processed_frames,
        "fps": job.fps,
        "duration_sec": job.duration_sec,
        "detection_counts": counts,
        "total_detections": sum(counts.values()),
        "edge_metrics": json.loads(job.edge_metrics_json or "{}"),
        "error_message": job.error_message,
        "is_demo": job.is_demo,
        "created_at": job.created_at.isoformat(),
    }
