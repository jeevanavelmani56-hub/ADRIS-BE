import csv
import json
from pathlib import Path
from typing import Any
import cv2
import numpy as np
from sqlalchemy.orm import Session

from core.config import settings
from database.models import (
    AgentRunRecord,
    DamageAnalysisRecord,
    DetectionRecord,
    GeospatialFeature,
    VideoJob,
)


DEMO_GIS_FEATURES = [
    # Flood zones
    {
        "id": "demo_flood_zone_1",
        "feature_type": "flood_zone",
        "name": "Buffalo Bayou West Overflow Sector (DEMO)",
        "status": "active_flood",
        "latitude": 29.7618,
        "longitude": -95.3712,
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [-95.3745, 29.7602],
                [-95.3685, 29.7602],
                [-95.3685, 29.7634],
                [-95.3745, 29.7634],
                [-95.3745, 29.7602],
            ]],
        },
        "properties": {"area_sq_m": 184500.0, "estimated_depth_m": 1.6, "people_in_zone": 4, "vehicles_in_zone": 3},
    },
    {
        "id": "demo_flood_zone_2",
        "feature_type": "flood_zone",
        "name": "Lowland Transit Basin (DEMO)",
        "status": "active_flood",
        "latitude": 29.7589,
        "longitude": -95.3665,
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [-95.3688, 29.7576],
                [-95.3642, 29.7576],
                [-95.3642, 29.7601],
                [-95.3688, 29.7601],
                [-95.3688, 29.7576],
            ]],
        },
        "properties": {"area_sq_m": 92000.0, "estimated_depth_m": 0.9, "people_in_zone": 2, "vehicles_in_zone": 2},
    },
    # Roads with explicit passability states (never assume OSM road is passable!)
    {
        "id": "demo_road_passable_1",
        "feature_type": "road",
        "name": "Memorial Elevated Corridor (DEMO)",
        "status": "passable",
        "latitude": 29.7642,
        "longitude": -95.3680,
        "geometry": {
            "type": "LineString",
            "coordinates": [[-95.3720, 29.7638], [-95.3675, 29.7646], [-95.3620, 29.7652]],
        },
        "properties": {"highway": "primary", "surface": "asphalt", "verified_by": "UAV_DEMO_SWEEP"},
    },
    {
        "id": "demo_road_passable_2",
        "feature_type": "road",
        "name": "North Ridge Evacuation Ave (DEMO)",
        "status": "passable",
        "latitude": 29.7662,
        "longitude": -95.3600,
        "geometry": {
            "type": "LineString",
            "coordinates": [[-95.3620, 29.7652], [-95.3585, 29.7670], [-95.3550, 29.7682]],
        },
        "properties": {"highway": "secondary", "surface": "asphalt", "verified_by": "UAV_DEMO_SWEEP"},
    },
    {
        "id": "demo_road_flooded_1",
        "feature_type": "road",
        "name": "Allen Parkway Underpass (DEMO)",
        "status": "flooded",
        "latitude": 29.7610,
        "longitude": -95.3700,
        "geometry": {
            "type": "LineString",
            "coordinates": [[-95.3740, 29.7612], [-95.3700, 29.7610], [-95.3660, 29.7606]],
        },
        "properties": {"highway": "primary", "water_depth_m": 1.4},
    },
    {
        "id": "demo_road_unknown_1",
        "feature_type": "road",
        "name": "Sabine Bridge Approach (DEMO)",
        "status": "unknown",
        "latitude": 29.7592,
        "longitude": -95.3735,
        "geometry": {
            "type": "LineString",
            "coordinates": [[-95.3755, 29.7585], [-95.3735, 29.7595], [-95.3720, 29.7604]],
        },
        "properties": {"highway": "tertiary", "note": "Unverified passability"},
    },
    # Critical Facilities
    {
        "id": "demo_hospital_1",
        "feature_type": "hospital",
        "name": "Metro Central Trauma Hospital (DEMO)",
        "status": "operational",
        "latitude": 29.7684,
        "longitude": -95.3548,
        "geometry": {"type": "Point", "coordinates": [-95.3548, 29.7684]},
        "properties": {"capacity_beds": 180, "er_status": "open", "helipad": True},
    },
    {
        "id": "demo_clinic_1",
        "feature_type": "clinic",
        "name": "Midtown Triage Clinic (DEMO)",
        "status": "operational",
        "latitude": 29.7565,
        "longitude": -95.3620,
        "geometry": {"type": "Point", "coordinates": [-95.3620, 29.7565]},
        "properties": {"capacity_beds": 24, "er_status": "limited"},
    },
    {
        "id": "demo_shelter_1",
        "feature_type": "shelter",
        "name": "Northside Civic Relief Shelter (DEMO)",
        "status": "operational",
        "latitude": 29.7654,
        "longitude": -95.3622,
        "geometry": {"type": "Point", "coordinates": [-95.3622, 29.7654]},
        "properties": {"capacity_people": 450, "power_backup": True},
    },
    {
        "id": "demo_fire_1",
        "feature_type": "fire_station",
        "name": "Station 08 Swift-Water Rescue (DEMO)",
        "status": "operational",
        "latitude": 29.7640,
        "longitude": -95.3722,
        "geometry": {"type": "Point", "coordinates": [-95.3722, 29.7640]},
        "properties": {"boats_available": 3},
    },
    # Sample Building Footprints (GIS layer — distinct from COCO YOLO!)
    {
        "id": "demo_bldg_1",
        "feature_type": "building",
        "name": "Bayou Warehouse Complex A (DEMO)",
        "status": "potentially_affected",
        "latitude": 29.7615,
        "longitude": -95.3718,
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [-95.3722, 29.7612],
                [-95.3714, 29.7612],
                [-95.3714, 29.7618],
                [-95.3722, 29.7618],
                [-95.3722, 29.7612],
            ]],
        },
        "properties": {"occupancy": "commercial", "source": "OSM_DEMO_FOOTPRINT"},
    },
    {
        "id": "demo_bldg_2",
        "feature_type": "building",
        "name": "Riverview Apartments Block (DEMO)",
        "status": "potentially_affected",
        "latitude": 29.7623,
        "longitude": -95.3698,
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [-95.3703, 29.7620],
                [-95.3694, 29.7620],
                [-95.3694, 29.7626],
                [-95.3703, 29.7626],
                [-95.3703, 29.7620],
            ]],
        },
        "properties": {"occupancy": "residential", "source": "OSM_DEMO_FOOTPRINT"},
    },
    {
        "id": "demo_bldg_3",
        "feature_type": "building",
        "name": "Highland School Campus (DEMO)",
        "status": "unaffected",
        "latitude": 29.7651,
        "longitude": -95.3635,
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [-95.3640, 29.7648],
                [-95.3630, 29.7648],
                [-95.3630, 29.7654],
                [-95.3640, 29.7654],
                [-95.3640, 29.7648],
            ]],
        },
        "properties": {"occupancy": "public_school", "source": "OSM_DEMO_FOOTPRINT"},
    },
]


def seed_demo_gis_data(db: Session) -> int:
    count = 0
    for item in DEMO_GIS_FEATURES:
        existing = db.query(GeospatialFeature).filter(GeospatialFeature.id == item["id"]).first()
        if existing:
            continue
        db.add(
            GeospatialFeature(
                id=item["id"],
                feature_type=item["feature_type"],
                name=item["name"],
                status=item["status"],
                latitude=item["latitude"],
                longitude=item["longitude"],
                geometry_json=json.dumps(item["geometry"]),
                properties_json=json.dumps(item["properties"]),
                source="DEMO_OSM_FLOOD_SCENARIO",
                is_demo=True,
            )
        )
        count += 1
    db.commit()
    return count


def create_demo_imagery_pair() -> tuple[Path, Path]:
    """Generate realistic synthetic before/after aerial flood imagery for testing registration & flood segmentation."""
    sample_dir = settings.sample_data_dir
    sample_dir.mkdir(parents=True, exist_ok=True)
    before_path = sample_dir / "demo_before_satellite.png"
    after_path = sample_dir / "demo_after_flood.png"

    w, h = 720, 480
    before = np.full((h, w, 3), (48, 76, 52), dtype=np.uint8)

    # Roads
    cv2.rectangle(before, (0, 210), (w, 248), (75, 78, 82), -1)
    cv2.rectangle(before, (320, 0), (356, h), (75, 78, 82), -1)
    # River channel at bottom-left
    cv2.fillPoly(before, [np.array([[0, 390], [260, 370], [420, 480], [0, 480]])], (110, 82, 45))

    # Buildings (clean rectangles)
    buildings = [
        (70, 80, 170, 155),
        (200, 95, 290, 165),
        (410, 70, 520, 150),
        (560, 90, 660, 175),
        (95, 280, 195, 355),
        (225, 275, 300, 350),
        (420, 290, 530, 370),
    ]
    for (x1, y1, x2, y2) in buildings:
        cv2.rectangle(before, (x1, y1), (x2, y2), (175, 180, 188), -1)
        cv2.rectangle(before, (x1, y1), (x2, y2), (110, 115, 120), 2)

    cv2.imwrite(str(before_path), before)

    # After image: expanded muddy-blue flood inundation + slight perspective/translation shift
    after = before.copy()
    flood_poly = np.array([[0, 225], [370, 200], [450, 360], [340, 480], [0, 480]])
    cv2.fillPoly(after, [flood_poly], (155, 118, 52))
    # Submerge lower-left buildings slightly
    cv2.rectangle(after, (95, 280), (195, 355), (145, 125, 85), -1)
    cv2.rectangle(after, (225, 275), (300, 350), (150, 128, 88), -1)

    # Slight 3-degree rotation + shift to exercise ORB registration
    M = cv2.getRotationMatrix2D((w / 2, h / 2), 2.5, 1.0)
    M[0, 2] += 10
    M[1, 2] -= 6
    after_warped = cv2.warpAffine(after, M, (w, h), borderMode=cv2.BORDER_REFLECT)
    cv2.imwrite(str(after_path), after_warped)

    return before_path, after_path


def create_demo_video_and_telemetry() -> tuple[Path, Path]:
    """
    Create a real MP4 video using Ultralytics bundled real-world photo assets (bus.jpg / zidane.jpg)
    panned across frames so YOLOv8n detects real people, buses, and vehicles in a genuine MP4 stream,
    paired with clearly labeled DEMO simulated UAV telemetry CSV.
    """
    sample_dir = settings.sample_data_dir
    sample_dir.mkdir(parents=True, exist_ok=True)
    video_path = sample_dir / "demo_uav_flood_corridor.mp4"
    telemetry_path = sample_dir / "demo_uav_telemetry.csv"

    # Try locating ultralytics bundled sample images (real photos with people & bus)
    asset_images: list[np.ndarray] = []
    try:
        import ultralytics

        assets_dir = Path(ultralytics.__file__).resolve().parent / "assets"
        for name in ("bus.jpg", "zidane.jpg"):
            p = assets_dir / name
            if p.exists():
                img = cv2.imread(str(p))
                if img is not None:
                    asset_images.append(img)
    except Exception:
        pass

    w, h = 960, 540
    fps = 15.0
    total_frames = 45  # 3 seconds fast demo stream

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(video_path), fourcc, fps, (w, h))

    for i in range(total_frames):
        canvas = np.full((h, w, 3), (38, 52, 68), dtype=np.uint8)
        if asset_images:
            base = asset_images[0] if i < 25 else asset_images[-1]
            # Pan smoothly across a resized canvas so bounding boxes move across frames
            bh, bw = base.shape[:2]
            scale = max(w / bw, h / bh) * 1.12
            resized = cv2.resize(base, (int(bw * scale), int(bh * scale)))
            max_dx = max(1, resized.shape[1] - w)
            max_dy = max(1, resized.shape[0] - h)
            dx = int((i / max(1, total_frames - 1)) * max_dx)
            dy = int((i / max(1, total_frames - 1)) * max_dy * 0.4)
            canvas = resized[dy : dy + h, dx : dx + w].copy()
        else:
            cv2.putText(canvas, "DEMO UAV VIDEO", (280, 270), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (245, 158, 11), 2)

        cv2.putText(
            canvas,
            f"DEMO UAV TELEMETRY STREAM | t={i / fps:.2f}s",
            (18, h - 18),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 220, 120),
            1,
            cv2.LINE_AA,
        )
        writer.write(canvas)

    writer.release()

    with open(telemetry_path, "w", newline="", encoding="utf-8") as f:
        fieldnames = ["timestamp_sec", "latitude", "longitude", "altitude_m", "heading_deg", "pitch_deg", "roll_deg"]
        csv_writer = csv.DictWriter(f, fieldnames=fieldnames)
        csv_writer.writeheader()
        for sec in range(5):
            csv_writer.writerow(
                {
                    "timestamp_sec": float(sec),
                    "latitude": round(29.7612 + sec * 0.00018, 6),
                    "longitude": round(-95.3718 + sec * 0.00022, 6),
                    "altitude_m": 62.0,
                    "heading_deg": 48.0,
                    "pitch_deg": -62.0,
                    "roll_deg": 0.0,
                }
            )

    return video_path, telemetry_path


def clear_demo_data(db: Session) -> dict[str, int]:
    det_del = db.query(DetectionRecord).filter(DetectionRecord.is_demo.is_(True)).delete()
    vid_del = db.query(VideoJob).filter(VideoJob.is_demo.is_(True)).delete()
    dmg_del = db.query(DamageAnalysisRecord).filter(DamageAnalysisRecord.is_demo.is_(True)).delete()
    agt_del = db.query(AgentRunRecord).filter(AgentRunRecord.is_demo.is_(True)).delete()
    gis_del = db.query(GeospatialFeature).filter(GeospatialFeature.is_demo.is_(True)).delete()
    db.commit()
    return {
        "detections_removed": det_del,
        "videos_removed": vid_del,
        "damage_analyses_removed": dmg_del,
        "agent_runs_removed": agt_del,
        "gis_features_removed": gis_del,
    }
