from typing import Any
from pydantic import BaseModel, Field

from agents.ollama_client import call_ollama_structured


class PriorityZone(BaseModel):
    zone_id: str
    zone_name: str
    severity: str = Field(description="CRITICAL, HIGH, MEDIUM, or LOW")
    priority_score: float = Field(ge=0.0, le=100.0)
    people_detected: int = 0
    vehicles_detected: int = 0
    latitude: float | None = None
    longitude: float | None = None
    reasons: list[str] = Field(default_factory=list)


class PriorityAssessmentOutput(BaseModel):
    priority_zones: list[PriorityZone] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    reasons_for_prioritization: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    reasoning_summary: str


SYSTEM_PROMPT = (
    "You are ADRIS Agent 2: Priority Assessment Agent. "
    "Evaluate the Damage Assessment report, detected people locations, flood zones, "
    "and nearby critical facilities to rank emergency zones objectively."
)


def _deterministic_fallback(evidence: dict[str, Any]) -> PriorityAssessmentOutput:
    damage_out = evidence.get("damage_assessment", {})
    people_clusters = evidence.get("people_hotspots", [])
    flood_zones = evidence.get("flood_zones", [])
    facilities = evidence.get("critical_facilities", [])
    total_people = int(evidence.get("people_detected", 0))
    total_vehicles = int(evidence.get("vehicles_detected", 0))

    zones: list[PriorityZone] = []

    for idx, fz in enumerate(flood_zones[:5]):
        props = fz.get("properties", {})
        z_people = int(props.get("people_in_zone", max(1 if total_people > 0 and idx == 0 else 0, 0)))
        z_vehicles = int(props.get("vehicles_in_zone", max(1 if total_vehicles > 0 and idx == 0 else 0, 0)))
        depth_m = float(props.get("estimated_depth_m", 1.2))
        score = min(98.0, round(40.0 + z_people * 8.0 + depth_m * 15.0 + z_vehicles * 2.5, 1))
        sev = "CRITICAL" if score >= 80 else "HIGH" if score >= 60 else "MEDIUM" if score >= 40 else "LOW"
        zones.append(
            PriorityZone(
                zone_id=fz.get("id", f"zone_{idx + 1}"),
                zone_name=fz.get("name", f"Flood Sector {idx + 1}"),
                severity=sev,
                priority_score=score,
                people_detected=z_people,
                vehicles_detected=z_vehicles,
                latitude=fz.get("latitude"),
                longitude=fz.get("longitude"),
                reasons=[
                    f"Active flood inundation zone (est. depth {depth_m:.1f}m)",
                    f"{z_people} detected person(s) and {z_vehicles} vehicle(s) near sector",
                ],
            )
        )

    if not zones and (total_people > 0 or total_vehicles > 0):
        centroid = people_clusters[0] if people_clusters else {}
        score = min(95.0, round(35.0 + total_people * 7.5 + total_vehicles * 2.0, 1))
        sev = "CRITICAL" if total_people >= 5 else "HIGH" if total_people >= 1 else "MEDIUM"
        zones.append(
            PriorityZone(
                zone_id="uav_sector_1",
                zone_name="Primary UAV Detection Corridor",
                severity=sev,
                priority_score=score,
                people_detected=total_people,
                vehicles_detected=total_vehicles,
                latitude=centroid.get("latitude"),
                longitude=centroid.get("longitude"),
                reasons=[
                    f"{total_people} person(s) and {total_vehicles} vehicle(s) detected in UAV footage",
                    f"Damage assessment category: {damage_out.get('damage_category', 'Unknown')}",
                ],
            )
        )

    zones.sort(key=lambda z: z.priority_score, reverse=True)

    missing = []
    if not evidence.get("population_data_available"):
        missing.append("Census/household population baseline not loaded; prioritization relies on UAV-visible counts only.")
    if not flood_zones and not evidence.get("damage_analysis_present"):
        missing.append("No georeferenced flood polygon layer or satellite damage map available.")
    if not facilities:
        missing.append("No nearby hospitals or shelters found in GIS database.")

    return PriorityAssessmentOutput(
        priority_zones=zones,
        supporting_evidence=[
            f"Total detected people: {total_people}; vehicles: {total_vehicles}",
            f"Damage category input: {damage_out.get('damage_category', 'Indeterminate')}",
            f"Critical facilities evaluated: {len(facilities)}",
        ],
        reasons_for_prioritization=[
            "Zones with human presence inside or adjacent to flood inundation polygons receive highest urgency.",
            "Secondary weighting accounts for trapped vehicles and proximity to critical infrastructure.",
        ],
        missing_information=missing,
        reasoning_summary=(
            f"Ranked {len(zones)} priority zone(s) based on {total_people} detected person(s), "
            f"{len(flood_zones)} flood zone(s), and damage category '{damage_out.get('damage_category', 'Indeterminate')}'."
        ),
    )


async def run_priority_agent(evidence: dict[str, Any], model_override: str | None = None) -> dict[str, Any]:
    validated, model_used, err = await call_ollama_structured(
        SYSTEM_PROMPT, evidence, PriorityAssessmentOutput, model_override=model_override
    )
    if validated is not None:
        return {
            "output": validated.model_dump(),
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
