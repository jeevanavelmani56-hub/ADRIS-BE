import json
import uuid
from pathlib import Path
from typing import Any
from sqlalchemy.orm import Session

from core.config import settings
from core.damage_analysis import analyze_before_after_damage
from core.ws_manager import ws_manager
from database.models import DamageAnalysisRecord


async def run_damage_analysis_service(
    db: Session,
    before_path: Path,
    after_path: Path,
    gsd_meters_per_pixel: float = 0.35,
    is_demo: bool = False,
) -> dict[str, Any]:
    analysis_id = f"dmg_{uuid.uuid4().hex[:10]}"
    await ws_manager.broadcast(
        {
            "channel": "damage_progress",
            "analysis_id": analysis_id,
            "status": "processing",
            "progress": 20.0,
            "message": "Aligning before/after imagery and segmenting flood zones...",
        }
    )

    result = analyze_before_after_damage(
        before_path=before_path,
        after_path=after_path,
        output_dir=settings.output_dir / "damage",
        job_prefix=analysis_id,
        gsd_meters_per_pixel=gsd_meters_per_pixel,
    )

    rec = DamageAnalysisRecord(
        id=analysis_id,
        before_image_path=str(before_path),
        after_image_path=str(after_path),
        aligned_after_path=result["outputs"]["aligned_after_path"],
        diff_heatmap_path=result["outputs"]["diff_heatmap_path"],
        flood_overlay_path=result["outputs"]["flood_overlay_path"],
        building_overlay_path=result["outputs"]["building_overlay_path"],
        registration_status=result["registration"]["status"],
        registration_inliers=result["registration"]["inliers"],
        registration_confidence=result["registration"]["confidence"],
        visual_change_pct=result["visual_change_pct"],
        flood_area_pct=result["flood"]["flood_area_pct"],
        flood_area_sq_m=result["flood"]["flood_area_sq_m"],
        estimated_buildings_total=result["buildings"]["estimated_total"],
        potentially_affected_buildings=result["buildings"]["potentially_affected"],
        damage_summary_json=json.dumps(
            {
                "registration": result["registration"],
                "flood": result["flood"],
                "buildings": result["buildings"],
            }
        ),
        uncertainty_notes=json.dumps(result["uncertainty_notes"]),
        is_demo=is_demo,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)

    await ws_manager.broadcast(
        {
            "channel": "damage_progress",
            "analysis_id": analysis_id,
            "status": "completed",
            "progress": 100.0,
            "message": f"Damage analysis completed: {rec.flood_area_pct}% estimated flood coverage.",
        }
    )
    return serialize_damage_record(rec)


def _to_public_url(path_str: str | None) -> str | None:
    if not path_str:
        return None
    p = Path(path_str)
    if not p.exists():
        return None
    try:
        rel_out = p.resolve().relative_to(settings.output_dir.resolve())
        return f"/output/{rel_out.as_posix()}"
    except ValueError:
        pass
    try:
        rel_up = p.resolve().relative_to(settings.uploads_dir.resolve())
        return f"/uploads/{rel_up.as_posix()}"
    except ValueError:
        return None


def serialize_damage_record(rec: DamageAnalysisRecord) -> dict[str, Any]:
    summary = json.loads(rec.damage_summary_json or "{}")
    return {
        "id": rec.id,
        "before_image_url": _to_public_url(rec.before_image_path),
        "after_image_url": _to_public_url(rec.after_image_path),
        "aligned_after_url": _to_public_url(rec.aligned_after_path),
        "diff_heatmap_url": _to_public_url(rec.diff_heatmap_path),
        "flood_overlay_url": _to_public_url(rec.flood_overlay_path),
        "building_overlay_url": _to_public_url(rec.building_overlay_path),
        "registration_status": rec.registration_status,
        "registration_inliers": rec.registration_inliers,
        "registration_confidence": rec.registration_confidence,
        "visual_change_pct": rec.visual_change_pct,
        "flood_area_pct": rec.flood_area_pct,
        "flood_area_sq_m": rec.flood_area_sq_m,
        "estimated_buildings_total": rec.estimated_buildings_total,
        "potentially_affected_buildings": rec.potentially_affected_buildings,
        "details": summary,
        "uncertainty_notes": json.loads(rec.uncertainty_notes or "[]"),
        "is_demo": rec.is_demo,
        "created_at": rec.created_at.isoformat(),
    }
