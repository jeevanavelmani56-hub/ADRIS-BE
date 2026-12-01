import json
from typing import Any
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from database.models import (
    AgentRunRecord,
    DamageAnalysisRecord,
    DetectionRecord,
    GeospatialFeature,
    VideoJob,
)


def get_latest_video_job(db: Session) -> VideoJob | None:
    return db.query(VideoJob).order_by(desc(VideoJob.created_at)).first()


def get_video_job(db: Session, job_id: str) -> VideoJob | None:
    return db.query(VideoJob).filter(VideoJob.id == job_id).first()


def list_video_jobs(db: Session, limit: int = 20) -> list[VideoJob]:
    return db.query(VideoJob).order_by(desc(VideoJob.created_at)).limit(limit).all()


def get_detections(
    db: Session,
    job_id: str | None = None,
    class_name: str | None = None,
    limit: int = 500,
) -> list[DetectionRecord]:
    query = db.query(DetectionRecord)
    if job_id:
        query = query.filter(DetectionRecord.job_id == job_id)
    if class_name:
        query = query.filter(DetectionRecord.class_name == class_name)
    return query.order_by(desc(DetectionRecord.created_at), DetectionRecord.frame_number).limit(limit).all()


def get_latest_damage_analysis(db: Session) -> DamageAnalysisRecord | None:
    return db.query(DamageAnalysisRecord).order_by(desc(DamageAnalysisRecord.created_at)).first()


def get_latest_agent_runs(db: Session) -> list[AgentRunRecord]:
    latest = db.query(AgentRunRecord).order_by(desc(AgentRunRecord.created_at)).first()
    if not latest:
        return []
    return (
        db.query(AgentRunRecord)
        .filter(AgentRunRecord.run_id == latest.run_id)
        .order_by(AgentRunRecord.id)
        .all()
    )


def get_geospatial_features(db: Session, feature_type: str | None = None) -> list[GeospatialFeature]:
    query = db.query(GeospatialFeature)
    if feature_type:
        query = query.filter(GeospatialFeature.feature_type == feature_type)
    return query.all()


def get_dashboard_summary(db: Session) -> dict[str, Any]:
    """Compute live dashboard metrics strictly from database state (no hardcoded metrics)."""
    total_detections = db.query(func.count(DetectionRecord.id)).scalar() or 0
    class_counts_rows = (
        db.query(DetectionRecord.class_name, func.count(DetectionRecord.id))
        .group_by(DetectionRecord.class_name)
        .all()
    )
    class_counts = {row[0]: row[1] for row in class_counts_rows}

    people_count = class_counts.get("person", 0)
    vehicle_count = (
        class_counts.get("car", 0)
        + class_counts.get("bus", 0)
        + class_counts.get("truck", 0)
    )

    building_features = db.query(GeospatialFeature).filter(GeospatialFeature.feature_type == "building").all()
    buildings_detected = len(building_features)
    affected_buildings = sum(
        1 for b in building_features if b.status in ("potentially_affected", "damaged", "flooded")
    )

    latest_damage = get_latest_damage_analysis(db)
    if latest_damage and latest_damage.estimated_buildings_total > buildings_detected:
        buildings_detected = latest_damage.estimated_buildings_total
        affected_buildings = max(affected_buildings, latest_damage.potentially_affected_buildings)

    flood_area_sq_m = latest_damage.flood_area_sq_m if latest_damage else 0.0
    flood_area_pct = latest_damage.flood_area_pct if latest_damage else 0.0

    # Also aggregate flood zones from GIS features if no image damage analysis was run yet
    flood_zones = db.query(GeospatialFeature).filter(GeospatialFeature.feature_type == "flood_zone").all()
    if flood_area_sq_m == 0.0 and flood_zones:
        for fz in flood_zones:
            props = json.loads(fz.properties_json or "{}")
            flood_area_sq_m += float(props.get("area_sq_m", 0.0))

    latest_job = get_latest_video_job(db)
    recent_detections = get_detections(db, limit=12)
    agent_runs = get_latest_agent_runs(db)

    priority_distribution = []
    ai_summary = None
    has_demo_data = bool(
        (latest_job and latest_job.is_demo)
        or (latest_damage and latest_damage.is_demo)
        or any(fz.is_demo for fz in flood_zones)
        or any(r.is_demo for r in recent_detections)
    )

    for run in agent_runs:
        output = json.loads(run.output_result_json or "{}")
        if run.agent_name == "priority_agent" and output.get("priority_zones"):
            counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
            for zone in output["priority_zones"]:
                sev = str(zone.get("severity", "MEDIUM")).upper()
                counts[sev] = counts.get(sev, 0) + 1
            priority_distribution = [{"level": k, "count": v} for k, v in counts.items()]
        if run.agent_name == "response_agent" and output:
            ai_summary = {
                "headline": output.get("executive_summary") or run.reasoning_summary,
                "used_fallback": run.used_fallback,
                "model_used": run.model_used,
                "generated_at": run.created_at.isoformat(),
                "human_verification_required": True,
            }

    return {
        "metrics": {
            "total_objects_detected": total_detections,
            "people_detected": people_count,
            "vehicles_detected": vehicle_count,
            "buildings_detected": buildings_detected,
            "potentially_affected_buildings": affected_buildings,
            "flood_affected_area_sq_m": round(flood_area_sq_m, 2),
            "flood_affected_area_pct": round(flood_area_pct, 2),
        },
        "class_breakdown": class_counts,
        "priority_distribution": priority_distribution,
        "processing_status": {
            "latest_job_id": latest_job.id if latest_job else None,
            "filename": latest_job.filename if latest_job else None,
            "status": latest_job.status if latest_job else "idle",
            "progress": latest_job.progress if latest_job else 0.0,
            "inference_backend": latest_job.inference_backend if latest_job else None,
        },
        "recent_detections": [
            {
                "id": d.id,
                "job_id": d.job_id,
                "frame_number": d.frame_number,
                "timestamp_sec": d.timestamp_sec,
                "class_name": d.class_name,
                "confidence": round(d.confidence, 3),
                "latitude": d.latitude,
                "longitude": d.longitude,
                "is_demo": d.is_demo,
            }
            for d in recent_detections
        ],
        "ai_summary": ai_summary,
        "has_demo_data": has_demo_data,
        "building_detection_note": "Standard YOLOv8n COCO weights detect people & vehicles only; buildings come from GIS footprints or custom building segmentation hooks.",
    }
