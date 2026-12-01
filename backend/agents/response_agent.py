from typing import Any
from pydantic import BaseModel, Field

from agents.ollama_client import call_ollama_structured


class RecommendedAction(BaseModel):
    action_id: str
    target_zone: str
    priority: str
    action: str
    rationale: str


class SuggestedDestination(BaseModel):
    facility_name: str
    facility_type: str
    distance_m: float | None = None
    status: str
    route_status: str


class ResponsePlanningOutput(BaseModel):
    executive_summary: str
    recommended_actions: list[RecommendedAction] = Field(default_factory=list)
    suggested_destinations: list[SuggestedDestination] = Field(default_factory=list)
    resource_requirements: list[str] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    safety_warnings: list[str] = Field(default_factory=list)
    human_verification_required: bool = True
    reasoning_summary: str


SYSTEM_PROMPT = (
    "You are ADRIS Agent 3: Emergency Response Planning Agent. "
    "Based on Priority Assessment zones, hospital/shelter GIS data, and verified road accessibility, "
    "produce actionable, explainable decision-support recommendations. Never invent resources or assume unverified roads are passable."
)


def _deterministic_fallback(evidence: dict[str, Any]) -> ResponsePlanningOutput:
    priority_out = evidence.get("priority_assessment", {})
    zones = priority_out.get("priority_zones", [])
    facilities = evidence.get("facilities", [])
    road_summary = evidence.get("road_status_summary", {})
    available_resources = evidence.get("available_resources")

    actions: list[RecommendedAction] = []
    for idx, z in enumerate(zones[:4]):
        sev = z.get("severity", "MEDIUM")
        actions.append(
            RecommendedAction(
                action_id=f"ACT-{idx + 1:02d}",
                target_zone=z.get("zone_name", z.get("zone_id", "Sector")),
                priority=sev,
                action=(
                    "Deploy swift-water / UAV reconnaissance rescue team to verify trapped individuals and establish safe extraction point."
                    if sev in ("CRITICAL", "HIGH")
                    else "Conduct structural & access verification sweep and monitor water levels."
                ),
                rationale="; ".join(z.get("reasons", ["Prioritized by risk score"])),
            )
        )

    if not actions:
        actions.append(
            RecommendedAction(
                action_id="ACT-01",
                target_zone="Area of Operations",
                priority="INFO",
                action="Acquire UAV telemetry and before/after imagery to establish baseline hazard map before dispatch.",
                rationale="No high-priority hazard zones or detections are currently populated.",
            )
        )

    destinations: list[SuggestedDestination] = []
    for fac in facilities[:5]:
        destinations.append(
            SuggestedDestination(
                facility_name=fac.get("name", "Unnamed Facility"),
                facility_type=fac.get("feature_type", "facility"),
                distance_m=fac.get("distance_from_incident_m"),
                status=fac.get("status", "unknown"),
                route_status=(
                    "Verify passable corridor on GIS map"
                    if road_summary.get("passable", 0) > 0
                    else "Road passability unverified"
                ),
            )
        )

    flooded_cnt = int(road_summary.get("flooded", 0)) + int(road_summary.get("potentially_flooded", 0))
    unknown_cnt = int(road_summary.get("unknown", 0))
    warnings = [
        "All ADRIS AI recommendations are decision support only and require human incident commander verification.",
    ]
    if flooded_cnt > 0:
        warnings.append(f"{flooded_cnt} road segment(s) are flooded or intersect flood zones; do NOT route ground ambulances through them.")
    if unknown_cnt > 0:
        warnings.append(f"{unknown_cnt} road segment(s) have unverified passability; field scouting required before convoy routing.")
    if not available_resources:
        warnings.append("Live rescue unit inventory was not provided; resource requirements below are planning estimates only.")

    reqs = [
        "Swift-water rescue / inflatable boat unit for flood-isolated sectors",
        "Medical triage & EMS staging near nearest operational hospital",
        "UAV follow-up thermal/optical sweep for unmapped road verification",
    ]

    top_zone = zones[0]["zone_name"] if zones else "target sector"
    summary = (
        f"Prepared {len(actions)} response recommendation(s) prioritizing '{top_zone}' with "
        f"{len(destinations)} nearby hospital/shelter destination(s). "
        f"Road status: {road_summary.get('passable', 0)} passable, {flooded_cnt} flooded/at-risk, {unknown_cnt} unverified."
    )

    return ResponsePlanningOutput(
        executive_summary=summary,
        recommended_actions=actions,
        suggested_destinations=destinations,
        resource_requirements=reqs,
        supporting_evidence=[
            f"Priority zones evaluated: {len(zones)}",
            f"Nearest facilities ranked by WGS84 geodesic distance: {len(destinations)}",
            f"Road accessibility counts: {road_summary}",
        ],
        safety_warnings=warnings,
        human_verification_required=True,
        reasoning_summary=summary,
    )


async def run_response_agent(evidence: dict[str, Any], model_override: str | None = None) -> dict[str, Any]:
    validated, model_used, err = await call_ollama_structured(
        SYSTEM_PROMPT, evidence, ResponsePlanningOutput, model_override=model_override
    )
    if validated is not None:
        out = validated.model_dump()
        out["human_verification_required"] = True
        return {
            "output": out,
            "model_used": model_used,
            "used_fallback": False,
            "error": None,
        }
    fallback = _deterministic_fallback(evidence)
    return {
        "output": fallback.model_dump(),
        "model_used": f"deterministic_fallback ({model_used} unavailable)",
        "used_fallback": True,
        "error": err,
    }
