import json
import time
import uuid
from typing import Any
from sqlalchemy import func
from sqlalchemy.orm import Session

from agents.damage_agent import run_damage_agent
from agents.priority_agent import run_priority_agent
from agents.response_agent import run_response_agent
from core.gis_engine import evaluate_facilities_and_accessibility
from core.ws_manager import ws_manager
from database.models import AgentRunRecord, DetectionRecord
from database.repository import get_geospatial_features, get_latest_damage_analysis


async def execute_agent_pipeline(db: Session, model_override: str | None = None) -> dict[str, Any]:
    """
    Sequential multi-agent orchestrator:
      1. Damage Assessment Agent
      2. Priority Assessment Agent
      3. Emergency Response Planning Agent
    Persists each agent run with input evidence, output JSON, timing, and fallback status.
    """
    run_id = f"run_{uuid.uuid4().hex[:10]}"

    # Gather real evidence from SQLite
    class_counts_rows = (
        db.query(DetectionRecord.class_name, func.count(DetectionRecord.id))
        .group_by(DetectionRecord.class_name)
        .all()
    )
    detection_counts = {row[0]: int(row[1]) for row in class_counts_rows}

    georef_dets = (
        db.query(DetectionRecord)
        .filter(DetectionRecord.latitude.isnot(None), DetectionRecord.longitude.isnot(None))
        .limit(200)
        .all()
    )
    det_coords = [(d.latitude, d.longitude) for d in georef_dets]

    latest_damage = get_latest_damage_analysis(db)
    damage_summary = None
    if latest_damage:
        damage_summary = {
            "analysis_id": latest_damage.id,
            "registration_status": latest_damage.registration_status,
            "visual_change_pct": latest_damage.visual_change_pct,
            "flood_area_pct": latest_damage.flood_area_pct,
            "flood_area_sq_m": latest_damage.flood_area_sq_m,
            "potentially_affected_buildings": latest_damage.potentially_affected_buildings,
            "estimated_buildings_total": latest_damage.estimated_buildings_total,
            "is_demo": latest_damage.is_demo,
        }

    gis_features = get_geospatial_features(db)
    gis_eval = evaluate_facilities_and_accessibility(gis_features, det_coords)

    has_demo = bool(
        (latest_damage and latest_damage.is_demo)
        or any(d.is_demo for d in georef_dets)
        or any(f.is_demo for f in gis_features)
    )

    # --- STEP 1: Damage Assessment Agent ---
    await ws_manager.broadcast(
        {
            "channel": "agent_status",
            "run_id": run_id,
            "agent": "damage_agent",
            "status": "running",
            "message": "Agent 1 (Damage Assessment) analyzing detections, imagery & GIS...",
        }
    )
    damage_evidence = {
        "detection_counts": detection_counts,
        "georeferenced_detections_count": len(det_coords),
        "damage_analysis": damage_summary,
        "gis_summary": {
            "road_status_summary": gis_eval["road_status_summary"],
            "flood_zone_count": len(gis_eval["flood_zones"]),
            "building_footprint_count": len(gis_eval["buildings"]),
        },
        "is_demo_data_present": has_demo,
    }
    t0 = time.perf_counter()
    res1 = await run_damage_agent(damage_evidence, model_override=model_override)
    dt1 = round((time.perf_counter() - t0) * 1000.0, 1)

    rec1 = AgentRunRecord(
        run_id=run_id,
        agent_name="damage_agent",
        status="fallback" if res1["used_fallback"] else "completed",
        model_used=res1["model_used"],
        used_fallback=res1["used_fallback"],
        input_evidence_json=json.dumps(damage_evidence),
        output_result_json=json.dumps(res1["output"]),
        reasoning_summary=res1["output"].get("reasoning_summary", ""),
        error_message=res1["error"],
        execution_ms=dt1,
        is_demo=has_demo,
    )
    db.add(rec1)
    db.commit()

    await ws_manager.broadcast(
        {
            "channel": "agent_status",
            "run_id": run_id,
            "agent": "damage_agent",
            "status": rec1.status,
            "message": f"Damage Assessment Agent finished ({rec1.status}).",
        }
    )

    # --- STEP 2: Priority Assessment Agent ---
    await ws_manager.broadcast(
        {
            "channel": "agent_status",
            "run_id": run_id,
            "agent": "priority_agent",
            "status": "running",
            "message": "Agent 2 (Priority Assessment) ranking emergency zones...",
        }
    )
    people_hotspots = [
        {"latitude": d.latitude, "longitude": d.longitude, "confidence": d.confidence}
        for d in georef_dets
        if d.class_name == "person"
    ][:20]
    priority_evidence = {
        "damage_assessment": res1["output"],
        "people_detected": detection_counts.get("person", 0),
        "vehicles_detected": (
            detection_counts.get("car", 0)
            + detection_counts.get("bus", 0)
            + detection_counts.get("truck", 0)
        ),
        "people_hotspots": people_hotspots,
        "flood_zones": [
            {
                "id": fz["id"],
                "name": fz["name"],
                "latitude": fz["latitude"],
                "longitude": fz["longitude"],
                "properties": fz["properties"],
            }
            for fz in gis_eval["flood_zones"]
        ],
        "critical_facilities": [
            {
                "name": fac["name"],
                "type": fac["feature_type"],
                "status": fac["status"],
                "distance_m": fac["distance_from_incident_m"],
            }
            for fac in gis_eval["facilities"]
        ],
        "damage_analysis_present": latest_damage is not None,
        "population_data_available": False,
    }
    t0 = time.perf_counter()
    res2 = await run_priority_agent(priority_evidence, model_override=model_override)
    dt2 = round((time.perf_counter() - t0) * 1000.0, 1)

    rec2 = AgentRunRecord(
        run_id=run_id,
        agent_name="priority_agent",
        status="fallback" if res2["used_fallback"] else "completed",
        model_used=res2["model_used"],
        used_fallback=res2["used_fallback"],
        input_evidence_json=json.dumps(priority_evidence),
        output_result_json=json.dumps(res2["output"]),
        reasoning_summary=res2["output"].get("reasoning_summary", ""),
        error_message=res2["error"],
        execution_ms=dt2,
        is_demo=has_demo,
    )
    db.add(rec2)
    db.commit()

    await ws_manager.broadcast(
        {
            "channel": "agent_status",
            "run_id": run_id,
            "agent": "priority_agent",
            "status": rec2.status,
            "message": f"Priority Assessment Agent finished ({rec2.status}).",
        }
    )

    # --- STEP 3: Emergency Response Planning Agent ---
    await ws_manager.broadcast(
        {
            "channel": "agent_status",
            "run_id": run_id,
            "agent": "response_agent",
            "status": "running",
            "message": "Agent 3 (Emergency Response Planning) evaluating facilities & passable roads...",
        }
    )
    response_evidence = {
        "priority_assessment": res2["output"],
        "facilities": [
            {
                "name": fac["name"],
                "feature_type": fac["feature_type"],
                "status": fac["status"],
                "distance_from_incident_m": fac["distance_from_incident_m"],
                "properties": fac["properties"],
            }
            for fac in gis_eval["facilities"]
        ],
        "road_status_summary": gis_eval["road_status_summary"],
        "available_resources": None,
    }
    t0 = time.perf_counter()
    res3 = await run_response_agent(response_evidence, model_override=model_override)
    dt3 = round((time.perf_counter() - t0) * 1000.0, 1)

    rec3 = AgentRunRecord(
        run_id=run_id,
        agent_name="response_agent",
        status="fallback" if res3["used_fallback"] else "completed",
        model_used=res3["model_used"],
        used_fallback=res3["used_fallback"],
        input_evidence_json=json.dumps(response_evidence),
        output_result_json=json.dumps(res3["output"]),
        reasoning_summary=res3["output"].get("reasoning_summary", ""),
        error_message=res3["error"],
        execution_ms=dt3,
        is_demo=has_demo,
    )
    db.add(rec3)
    db.commit()

    await ws_manager.broadcast(
        {
            "channel": "agent_status",
            "run_id": run_id,
            "agent": "response_agent",
            "status": rec3.status,
            "message": "All 3 ADRIS AI Agents completed.",
        }
    )

    return {
        "run_id": run_id,
        "is_demo": has_demo,
        "agents": [
            _serialize_agent_record(rec1),
            _serialize_agent_record(rec2),
            _serialize_agent_record(rec3),
        ],
    }


def _serialize_agent_record(rec: AgentRunRecord) -> dict[str, Any]:
    return {
        "id": rec.id,
        "run_id": rec.run_id,
        "agent_name": rec.agent_name,
        "status": rec.status,
        "model_used": rec.model_used,
        "used_fallback": rec.used_fallback,
        "input_evidence": json.loads(rec.input_evidence_json or "{}"),
        "output_result": json.loads(rec.output_result_json or "{}"),
        "reasoning_summary": rec.reasoning_summary,
        "error_message": rec.error_message,
        "execution_ms": rec.execution_ms,
        "is_demo": rec.is_demo,
        "created_at": rec.created_at.isoformat(),
    }
