import csv
import json
from pathlib import Path
from typing import Any

from core.config import settings
from database.models import DetectionRecord


def export_detections_csv(detections: list[DetectionRecord], output_name: str = "detections.csv") -> Path:
    out_path = settings.output_dir / "exports" / output_name
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "id",
        "job_id",
        "frame_number",
        "timestamp_sec",
        "class_id",
        "class_name",
        "confidence",
        "bbox_x1",
        "bbox_y1",
        "bbox_x2",
        "bbox_y2",
        "latitude",
        "longitude",
        "altitude_m",
        "georef_source",
        "is_demo",
    ]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for d in detections:
            writer.writerow(
                {
                    "id": d.id,
                    "job_id": d.job_id,
                    "frame_number": d.frame_number,
                    "timestamp_sec": d.timestamp_sec,
                    "class_id": d.class_id,
                    "class_name": d.class_name,
                    "confidence": d.confidence,
                    "bbox_x1": d.bbox_x1,
                    "bbox_y1": d.bbox_y1,
                    "bbox_x2": d.bbox_x2,
                    "bbox_y2": d.bbox_y2,
                    "latitude": d.latitude if d.latitude is not None else "",
                    "longitude": d.longitude if d.longitude is not None else "",
                    "altitude_m": d.altitude_m if d.altitude_m is not None else "",
                    "georef_source": d.georef_source or "unavailable",
                    "is_demo": d.is_demo,
                }
            )
    return out_path


def detections_to_geojson_dict(detections: list[DetectionRecord]) -> dict[str, Any]:
    features: list[dict[str, Any]] = []
    skipped_unreferenced = 0

    for d in detections:
        if d.latitude is None or d.longitude is None:
            skipped_unreferenced += 1
            continue
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [float(d.longitude), float(d.latitude)],
                },
                "properties": {
                    "detection_id": d.id,
                    "job_id": d.job_id,
                    "feature_type": "detection",
                    "class_name": d.class_name,
                    "confidence": round(float(d.confidence), 4),
                    "frame_number": d.frame_number,
                    "timestamp_sec": d.timestamp_sec,
                    "altitude_m": d.altitude_m,
                    "georef_source": d.georef_source or "unknown",
                    "is_demo": bool(d.is_demo),
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "metadata": {
            "georeferenced_count": len(features),
            "unreferenced_omitted_count": skipped_unreferenced,
        },
        "features": features,
    }


def export_detections_geojson(detections: list[DetectionRecord], output_name: str = "detections.geojson") -> Path:
    out_path = settings.output_dir / "exports" / output_name
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = detections_to_geojson_dict(detections)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return out_path
