import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session

from agents.orchestrator import _serialize_agent_record
from core.config import settings
from database.repository import (
    get_dashboard_summary,
    get_latest_agent_runs,
    get_latest_damage_analysis,
)
from services.geospatial_service import build_geospatial_payload
from services.satellite_service import serialize_damage_record


def build_emergency_response_report(db: Session) -> dict[str, Any]:
    summary = get_dashboard_summary(db)
    gis_data = build_geospatial_payload(db)
    agent_runs = [_serialize_agent_record(r) for r in get_latest_agent_runs(db)]
    damage = get_latest_damage_analysis(db)

    priority_out = {}
    response_out = {}
    damage_out = {}
    for run in agent_runs:
        if run["agent_name"] == "damage_agent":
            damage_out = run["output_result"]
        elif run["agent_name"] == "priority_agent":
            priority_out = run["output_result"]
        elif run["agent_name"] == "response_agent":
            response_out = run["output_result"]

    report = {
        "report_title": "ADRIS Emergency Disaster Response & Assessment Report",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "is_demo_data": summary.get("has_demo_data", False),
        "human_verification_notice": (
            "DECISION SUPPORT ONLY: All AI detections, georeferenced coordinates, flood extents, "
            "and response recommendations require verification by authorized emergency commanders."
        ),
        "metrics_summary": summary["metrics"],
        "damage_assessment": damage_out,
        "damage_imagery_stats": serialize_damage_record(damage) if damage else None,
        "priority_assessment": priority_out,
        "response_plan": response_out,
        "geospatial_facilities": gis_data.get("facilities", []),
        "road_status_summary": gis_data.get("road_status_summary", {}),
        "recommended_passable_route": gis_data.get("recommended_route"),
    }

    out_path = settings.output_dir / "reports" / "adris_emergency_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    return report
