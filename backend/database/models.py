from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from database.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class VideoJob(Base):
    __tablename__ = "video_jobs"

    id = Column(String(64), primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)
    annotated_video_path = Column(String(512), nullable=True)
    telemetry_path = Column(String(512), nullable=True)
    status = Column(String(32), default="uploaded", nullable=False)  # uploaded, processing, completed, stopped, failed
    progress = Column(Float, default=0.0, nullable=False)
    inference_backend = Column(String(32), default="pytorch", nullable=False)
    confidence_threshold = Column(Float, default=0.35, nullable=False)
    img_size = Column(Integer, default=640, nullable=False)
    frame_stride = Column(Integer, default=2, nullable=False)
    total_frames = Column(Integer, default=0, nullable=False)
    processed_frames = Column(Integer, default=0, nullable=False)
    fps = Column(Float, default=0.0, nullable=False)
    duration_sec = Column(Float, default=0.0, nullable=False)
    edge_metrics_json = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    detections = relationship("DetectionRecord", back_populates="video_job", cascade="all, delete-orphan")


class DetectionRecord(Base):
    __tablename__ = "detection_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = Column(String(64), ForeignKey("video_jobs.id"), index=True, nullable=False)
    frame_number = Column(Integer, nullable=False)
    timestamp_sec = Column(Float, nullable=False)
    class_id = Column(Integer, nullable=False)
    class_name = Column(String(64), index=True, nullable=False)
    confidence = Column(Float, nullable=False)
    bbox_x1 = Column(Float, nullable=False)
    bbox_y1 = Column(Float, nullable=False)
    bbox_x2 = Column(Float, nullable=False)
    bbox_y2 = Column(Float, nullable=False)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    altitude_m = Column(Float, nullable=True)
    georef_source = Column(String(64), nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    video_job = relationship("VideoJob", back_populates="detections")


class DamageAnalysisRecord(Base):
    __tablename__ = "damage_analyses"

    id = Column(String(64), primary_key=True, index=True)
    before_image_path = Column(String(512), nullable=False)
    after_image_path = Column(String(512), nullable=False)
    aligned_after_path = Column(String(512), nullable=True)
    diff_heatmap_path = Column(String(512), nullable=True)
    flood_overlay_path = Column(String(512), nullable=True)
    building_overlay_path = Column(String(512), nullable=True)
    registration_status = Column(String(64), default="pending", nullable=False)
    registration_inliers = Column(Integer, default=0, nullable=False)
    registration_confidence = Column(Float, default=0.0, nullable=False)
    visual_change_pct = Column(Float, default=0.0, nullable=False)
    flood_area_pct = Column(Float, default=0.0, nullable=False)
    flood_area_sq_m = Column(Float, default=0.0, nullable=False)
    estimated_buildings_total = Column(Integer, default=0, nullable=False)
    potentially_affected_buildings = Column(Integer, default=0, nullable=False)
    damage_summary_json = Column(Text, nullable=True)
    uncertainty_notes = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)


class AgentRunRecord(Base):
    __tablename__ = "agent_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(64), index=True, nullable=False)
    agent_name = Column(String(64), index=True, nullable=False)  # damage_agent, priority_agent, response_agent
    status = Column(String(32), nullable=False)  # running, completed, failed, fallback
    model_used = Column(String(128), nullable=True)
    used_fallback = Column(Boolean, default=False, nullable=False)
    input_evidence_json = Column(Text, nullable=True)
    output_result_json = Column(Text, nullable=True)
    reasoning_summary = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    execution_ms = Column(Float, default=0.0, nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)


class GeospatialFeature(Base):
    __tablename__ = "geospatial_features"

    id = Column(String(64), primary_key=True, index=True)
    feature_type = Column(String(32), index=True, nullable=False)  # road, hospital, clinic, shelter, fire_station, flood_zone, building
    name = Column(String(255), nullable=False)
    status = Column(String(64), default="unknown", nullable=False)  # passable, flooded, blocked, operational, unknown, potentially_affected
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    geometry_json = Column(Text, nullable=False)
    properties_json = Column(Text, nullable=True)
    source = Column(String(64), default="osm_local", nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)
