import asyncio
import csv
import json
from pathlib import Path
import sys
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agents.agents import run_damage_agent, run_priority_agent, run_response_agent  # noqa: E402
from core.damage_analysis import analyze_before_after_damage  # noqa: E402
from core.detection import DisasterObjectDetector  # noqa: E402
from core.exports import detections_to_geojson_dict, export_detections_csv  # noqa: E402
from core.floodnet import inspect_floodnet_availability  # noqa: E402
from core.georeferencing import (  # noqa: E402
    CameraIntrinsics,
    TelemetrySample,
    evaluate_georeferencing_accuracy,
    interpolate_telemetry,
    project_bbox_to_gps,
)
from core.validation import sanitize_filename  # noqa: E402
from database.models import DetectionRecord  # noqa: E402
from main import app  # noqa: E402
from services.demo_service import create_demo_imagery_pair, create_demo_video_and_telemetry  # noqa: E402


def test_sanitize_filename():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("drone flight #1.mp4") == "drone_flight__1.mp4"


def test_georeferencing_nadir_and_horizon_rejection():
    intrinsics = CameraIntrinsics(fx=800.0, fy=800.0, cx=640.0, cy=360.0)
    # Straight down (nadir): center pixel (cx, cy) should project very close to UAV lat/lon
    nadir_tel = TelemetrySample(
        timestamp_sec=0.0,
        latitude=29.7604,
        longitude=-95.3698,
        altitude_m=50.0,
        heading_deg=0.0,
        pitch_deg=-90.0,
        roll_deg=0.0,
    )
    res = project_bbox_to_gps((620, 320, 660, 360), nadir_tel, intrinsics)
    assert res["ok"] is True
    assert abs(res["latitude"] - 29.7604) < 1e-4
    assert abs(res["longitude"] - (-95.3698)) < 1e-4

    # Horizon/upward ray (pitch = +15 deg) must be rejected instead of fabricating coords
    upward_tel = TelemetrySample(
        timestamp_sec=0.0,
        latitude=29.7604,
        longitude=-95.3698,
        altitude_m=50.0,
        heading_deg=0.0,
        pitch_deg=15.0,
        roll_deg=0.0,
    )
    res_bad = project_bbox_to_gps((620, 100, 660, 150), upward_tel, intrinsics)
    assert res_bad["ok"] is False


def test_telemetry_interpolation_and_accuracy_eval():
    samples = [
        TelemetrySample(timestamp_sec=0.0, latitude=29.7600, longitude=-95.3700, altitude_m=50.0, heading_deg=350.0),
        TelemetrySample(timestamp_sec=2.0, latitude=29.7602, longitude=-95.3698, altitude_m=60.0, heading_deg=10.0),
    ]
    mid = interpolate_telemetry(samples, 1.0)
    assert mid is not None
    assert abs(mid.latitude - 29.7601) < 1e-6
    assert abs(mid.altitude_m - 55.0) < 1e-6
    # Shortest angular interpolation across 350 -> 10 passes through 0
    assert abs(mid.heading_deg - 0.0) < 1e-4

    report = evaluate_georeferencing_accuracy(
        [
            {"id": "p1", "pred_lat": 29.76040, "pred_lon": -95.36980, "gt_lat": 29.76042, "gt_lon": -95.36981},
            {"id": "p2", "pred_lat": 29.76050, "pred_lon": -95.36990, "gt_lat": 29.76055, "gt_lon": -95.36992},
        ]
    )
    assert report["sample_count"] == 2
    assert report["mean_error_m"] > 0
    assert report["p95_error_m"] >= report["median_error_m"]


def test_csv_and_geojson_exports(tmp_path):
    records = [
        DetectionRecord(
            id=1,
            job_id="vid_test",
            frame_number=0,
            timestamp_sec=0.0,
            class_id=0,
            class_name="person",
            confidence=0.88,
            bbox_x1=100,
            bbox_y1=120,
            bbox_x2=140,
            bbox_y2=210,
            latitude=29.761,
            longitude=-95.371,
            altitude_m=60.0,
            georef_source="uav_telemetry_file",
            is_demo=False,
        ),
        DetectionRecord(
            id=2,
            job_id="vid_test",
            frame_number=2,
            timestamp_sec=0.1,
            class_id=2,
            class_name="car",
            confidence=0.77,
            bbox_x1=200,
            bbox_y1=220,
            bbox_x2=280,
            bbox_y2=290,
            latitude=None,
            longitude=None,
            altitude_m=None,
            georef_source="unavailable",
            is_demo=False,
        ),
    ]
    csv_path = export_detections_csv(records, output_name="test_detections.csv")
    assert csv_path.exists()
    with open(csv_path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2

    geojson = detections_to_geojson_dict(records)
    assert geojson["type"] == "FeatureCollection"
    assert geojson["metadata"]["georeferenced_count"] == 1
    assert geojson["metadata"]["unreferenced_omitted_count"] == 1


def test_damage_analysis_and_floodnet_inspection(tmp_path):
    floodnet_info = inspect_floodnet_availability()
    assert "Water" in floodnet_info["semantic_classes"]

    before_path, after_path = create_demo_imagery_pair()
    res = analyze_before_after_damage(
        before_path=before_path,
        after_path=after_path,
        output_dir=tmp_path / "dmg_out",
        job_prefix="pytest_dmg",
    )
    assert res["flood"]["flood_area_pct"] > 0.0
    assert res["visual_change_pct"] > 0.0
    assert Path(res["outputs"]["flood_overlay_path"]).exists()
    assert Path(res["outputs"]["diff_heatmap_path"]).exists()


def test_real_yolo_video_streaming_detection(tmp_path):
    video_path, _ = create_demo_video_and_telemetry()
    out_video = tmp_path / "annotated_test.mp4"
    detector = DisasterObjectDetector()
    detections, stats, meta = detector.process_video_stream(
        video_path=video_path,
        output_video_path=out_video,
        backend="pytorch",
        conf_threshold=0.25,
        img_size=416,
        frame_stride=5,
    )
    assert out_video.exists()
    assert out_video.stat().st_size > 1000
    assert stats.frames_read == meta["total_frames"]
    assert stats.frames_inferred > 0
    assert len(detections) > 0
    # Verify only supported COCO classes (no fake building class!)
    assert all(d.class_name in {"person", "car", "bus", "truck"} for d in detections)


def test_three_agents_fallback_and_schema():
    dmg = asyncio.run(
        run_damage_agent(
            {
                "detection_counts": {"person": 3, "car": 2},
                "damage_analysis": {"flood_area_pct": 18.5, "flood_area_sq_m": 2400.0, "potentially_affected_buildings": 2},
                "gis_summary": {"road_status_summary": {"flooded": 1, "passable": 1}, "flood_zone_count": 1},
            }
        )
    )
    assert dmg["output"]["damage_category"] in {"Moderate", "Severe", "Minor", "None", "Indeterminate"}

    prio = asyncio.run(
        run_priority_agent(
            {
                "damage_assessment": dmg["output"],
                "people_detected": 3,
                "vehicles_detected": 2,
                "flood_zones": [
                    {"id": "fz1", "name": "Sector A", "latitude": 29.76, "longitude": -95.37, "properties": {"estimated_depth_m": 1.4, "people_in_zone": 3}}
                ],
                "critical_facilities": [{"name": "Hospital A", "type": "hospital", "status": "operational", "distance_m": 950}],
            }
        )
    )
    assert len(prio["output"]["priority_zones"]) >= 1

    resp = asyncio.run(
        run_response_agent(
            {
                "priority_assessment": prio["output"],
                "facilities": [{"name": "Hospital A", "feature_type": "hospital", "status": "operational", "distance_from_incident_m": 950}],
                "road_status_summary": {"passable": 1, "flooded": 1, "unknown": 1},
            }
        )
    )
    assert resp["output"]["human_verification_required"] is True
    assert len(resp["output"]["recommended_actions"]) >= 1


def test_api_health_validation_and_end_to_end():
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        hdata = health.json()
        assert hdata["status"] == "ok"
        assert "database_url" not in hdata["storage"]  # Internal paths must not be exposed

        # Invalid video extension rejected
        bad_ext = client.post("/api/video/upload", files={"file": ("malware.exe", b"MZ...", "application/octet-stream")})
        assert bad_ext.status_code == 400

        # Fake MP4 header rejected
        bad_mp4 = client.post("/api/video/upload", files={"file": ("fake.mp4", b"not_a_real_mp4_header", "video/mp4")})
        assert bad_mp4.status_code == 400

        # End-to-end demo GIS + Damage + Agents + Report flow
        gis_res = client.post("/api/geospatial/demo")
        assert gis_res.status_code == 200

        dmg_res = client.post("/api/damage/demo")
        assert dmg_res.status_code == 200
        assert dmg_res.json()["analysis"]["flood_area_pct"] > 0

        agt_res = client.post("/api/agents/run")
        assert agt_res.status_code == 200
        assert len(agt_res.json()["agents"]) == 3

        rep_res = client.get("/api/report/export")
        assert rep_res.status_code == 200
        assert "response_plan" in rep_res.json()

        map_res = client.get("/api/map/data")
        assert map_res.status_code == 200
        assert map_res.json()["type"] == "FeatureCollection"
