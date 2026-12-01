from pathlib import Path
from typing import Any
import cv2
import numpy as np

from core.detector import CustomBuildingDetectorHook
from core.flood_segmentation import segment_flood_regions
from core.image_registration import register_before_after_images


def analyze_before_after_damage(
    before_path: Path,
    after_path: Path,
    output_dir: Path,
    job_prefix: str,
    gsd_meters_per_pixel: float = 0.35,
) -> dict[str, Any]:
    """
    Full before/after disaster imagery comparison pipeline:
    1. Image registration (ORB + RANSAC homography)
    2. Visual change heatmap calculation (explicitly distinguished from structural damage!)
    3. Flood segmentation overlay & area estimation
    4. Building footprint / damage classification integration (custom model hook or morphological proxy)
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    aligned_after_path = output_dir / f"{job_prefix}_aligned_after.png"
    diff_heatmap_path = output_dir / f"{job_prefix}_diff_heatmap.png"
    flood_overlay_path = output_dir / f"{job_prefix}_flood_overlay.png"
    building_overlay_path = output_dir / f"{job_prefix}_building_overlay.png"

    reg = register_before_after_images(before_path, after_path, aligned_after_path)

    before_img = cv2.imread(str(before_path))
    aligned_after = cv2.imread(str(aligned_after_path))
    h, w = before_img.shape[:2]

    # Step 2: Visual Change Detection (NOT structural damage by itself!)
    diff_bgr = cv2.absdiff(before_img, aligned_after)
    diff_gray = cv2.cvtColor(diff_bgr, cv2.COLOR_BGR2GRAY)
    _, change_mask = cv2.threshold(diff_gray, 32, 255, cv2.THRESH_BINARY)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    change_mask = cv2.morphologyEx(change_mask, cv2.MORPH_OPEN, kernel)

    visual_change_pct = round((np.count_nonzero(change_mask) / max(1, h * w)) * 100.0, 2)
    heatmap_color = cv2.applyColorMap(cv2.normalize(diff_gray, None, 0, 255, cv2.NORM_MINMAX), cv2.COLORMAP_INFERNO)
    heatmap_blend = cv2.addWeighted(aligned_after, 0.45, heatmap_color, 0.55, 0)
    cv2.imwrite(str(diff_heatmap_path), heatmap_blend)

    # Step 3: Flood Segmentation
    flood_res = segment_flood_regions(
        before_img,
        aligned_after,
        flood_overlay_path,
        gsd_meters_per_pixel=gsd_meters_per_pixel,
    )
    flood_mask = flood_res.pop("flood_mask")

    # Step 4: Building Footprint & Damage Classification Integration
    building_hook = CustomBuildingDetectorHook()
    building_overlay = aligned_after.copy()
    damage_classes = {"no_damage": 0, "minor_damage": 0, "major_damage": 0, "destroyed_or_inundated": 0}
    building_records: list[dict[str, Any]] = []

    if building_hook.is_ready():
        # Hook for custom building segmentation weights
        building_method = "custom_building_segmentation_model"
    else:
        # Honest structural-proxy extraction from pre-disaster rectilinear contours
        # explicitly labeled as proxy footprints pending custom building model
        building_method = "pre_disaster_rectilinear_footprint_proxy"
        gray_b = cv2.cvtColor(before_img, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(cv2.GaussianBlur(gray_b, (5, 5), 0), 50, 140)
        edges = cv2.dilate(edges, kernel, iterations=1)
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        idx = 0
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < 450 or area > (h * w * 0.25):
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            aspect = bw / max(1, bh)
            if aspect < 0.25 or aspect > 4.5:
                continue
            idx += 1
            roi_flood = flood_mask[y : y + bh, x : x + bw]
            roi_change = change_mask[y : y + bh, x : x + bw]
            flood_overlap = float(np.count_nonzero(roi_flood)) / max(1, bw * bh)
            change_overlap = float(np.count_nonzero(roi_change)) / max(1, bw * bh)

            if flood_overlap >= 0.45:
                cls = "destroyed_or_inundated"
                color = (0, 0, 239)
            elif flood_overlap >= 0.18 or change_overlap >= 0.40:
                cls = "major_damage"
                color = (0, 120, 255)
            elif change_overlap >= 0.18:
                cls = "minor_damage"
                color = (0, 200, 255)
            else:
                cls = "no_damage"
                color = (80, 200, 120)

            damage_classes[cls] += 1
            cv2.rectangle(building_overlay, (x, y), (x + bw, y + bh), color, 2)
            cv2.putText(
                building_overlay,
                f"B{idx}:{cls.split('_')[0]}",
                (x, max(12, y - 4)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.4,
                color,
                1,
                cv2.LINE_AA,
            )
            building_records.append(
                {
                    "id": f"B{idx}",
                    "bbox": [x, y, x + bw, y + bh],
                    "flood_overlap_pct": round(flood_overlap * 100, 1),
                    "visual_change_pct": round(change_overlap * 100, 1),
                    "classification": cls,
                }
            )
            if idx >= 40:
                break

    cv2.imwrite(str(building_overlay_path), building_overlay)
    total_buildings = len(building_records)
    affected_buildings = (
        damage_classes["minor_damage"]
        + damage_classes["major_damage"]
        + damage_classes["destroyed_or_inundated"]
    )

    uncertainty_notes = [
        "Visual change percentage reflects pixel intensity differences (lighting, clouds, shadows, debris) and does NOT equate 1:1 with structural damage.",
        flood_res["uncertainty"],
    ]
    if not building_hook.is_ready():
        uncertainty_notes.append(
            "Custom building damage model is disabled in config/models.json; footprints shown are rectilinear pre-disaster proxy contours intersected with flood/change masks."
        )

    return {
        "registration": reg,
        "visual_change_pct": visual_change_pct,
        "flood": flood_res,
        "buildings": {
            "method": building_method,
            "custom_model_active": building_hook.is_ready(),
            "estimated_total": total_buildings,
            "potentially_affected": affected_buildings,
            "damage_breakdown": damage_classes,
            "records": building_records[:25],
        },
        "outputs": {
            "aligned_after_path": str(aligned_after_path),
            "diff_heatmap_path": str(diff_heatmap_path),
            "flood_overlay_path": str(flood_overlay_path),
            "building_overlay_path": str(building_overlay_path),
        },
        "uncertainty_notes": uncertainty_notes,
    }
