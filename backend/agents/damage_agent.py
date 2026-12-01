from typing import Any
from pydantic import BaseModel, Field

from agents.ollama_client import call_ollama_structured


class DamageAssessmentOutput(BaseModel):
    damage_category: str = Field(description="Overall category: None, Minor, Moderate, Severe, or Indeterminate")
    affected_objects: dict[str, int] = Field(default_factory=dict)
    affected_infrastructure: list[str] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    uncertainties: list[str] = Field(default_factory=list)
    reasoning_summary: str


SYSTEM_PROMPT = (
    "You are ADRIS Agent 1: Damage Assessment Agent for disaster response. "
    "Analyze UAV object detections, before/after satellite change metrics, flood segmentation, "
    "and geospatial infrastructure records to produce a grounded damage assessment."
)


def _deterministic_fallback(evidence: dict[str, Any]) -> DamageAssessmentOutput:
    det_counts = evidence.get("detection_counts", {})
    damage = evidence.get("damage_analysis") or {}
    gis = evidence.get("gis_summary") or {}

    flood_pct = float(damage.get("flood_area_pct", 0.0))
    flood_sqm = float(damage.get("flood_area_sq_m", 0.0))
    affected_bldgs = int(damage.get("potentially_affected_buildings", 0))
    flooded_roads = int(gis.get("road_status_summary", {}).get("flooded", 0))
    flood_zones = int(gis.get("flood_zone_count", 0))

    if flood_pct >= 25.0 or affected_bldgs >= 5 or flooded_roads >= 2:
        category = "Severe"
    elif flood_pct >= 8.0 or affected_bldgs >= 1 or flood_zones >= 1:
        category = "Moderate"
    elif sum(det_counts.values()) > 0 or damage:
        category = "Minor"
    else:
        category = "Indeterminate"

    affected_infra: list[str] = []
    if affected_bldgs > 0:
        affected_infra.append(f"{affected_bldgs} potentially affected building footprints")
    if flooded_roads > 0:
        affected_infra.append(f"{flooded_roads} flooded road segments")
    if flood_zones > 0:
        affected_infra.append(f"{flood_zones} mapped flood inundation zones")
    if not affected_infra:
        affected_infra.append("No confirmed damaged infrastructure observed in current inputs")

    supporting = [
        f"Drone detections observed: {det_counts}" if det_counts else "No drone object detections recorded yet.",
    ]
    if damage:
        supporting.append(
            f"Before/after imagery: {damage.get('visual_change_pct', 0)}% visual change, "
            f"{flood_pct}% ({flood_sqm} m²) estimated flood coverage, "
            f"registration status='{damage.get('registration_status', 'unknown')}'."
        )
    else:
        supporting.append("No before/after satellite pair analyzed yet.")

    uncertainties = [
        "Standard COCO YOLOv8n detects people and vehicles only; building damage relies on before/after proxy footprints or GIS overlays.",
        "Visual change percentage includes illumination/shadow differences until verified by field teams.",
    ]
    if not damage:
        uncertainties.append("Missing before/after imagery limits structural damage classification.")

    conf = 0.72 if (det_counts and damage) else 0.52 if (det_counts or damage or flood_zones) else 0.25

    return DamageAssessmentOutput(
        damage_category=category,
        affected_objects={k: int(v) for k, v in det_counts.items()},
        affected_infrastructure=affected_infra,
        supporting_evidence=supporting,
        confidence=conf,
        uncertainties=uncertainties,
        reasoning_summary=(
            f"Classified disaster impact as {category} based on {sum(det_counts.values())} detected objects, "
            f"{flood_pct}% estimated flood area, and {flooded_roads} flooded roads."
        ),
    )


async def run_damage_agent(evidence: dict[str, Any], model_override: str | None = None) -> dict[str, Any]:
    validated, model_used, err = await call_ollama_structured(
        SYSTEM_PROMPT, evidence, DamageAssessmentOutput, model_override=model_override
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
