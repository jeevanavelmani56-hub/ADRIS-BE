from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import cv2
import numpy as np

from core.floodnet_dataset import FLOODNET_CLASSES

# Distinct BGR colors for overlay
CLASS_COLORS: Dict[int, Tuple[int, int, int]] = {
    0: (40, 40, 40),
    1: (0, 0, 220),       # building flooded - red
    2: (0, 180, 0),       # building non-flooded - green
    3: (0, 120, 255),     # road flooded - orange
    4: (200, 200, 0),     # road non-flooded - cyan-ish
    5: (200, 100, 0),     # water - blue
    6: (0, 120, 60),      # tree - dark green
    7: (220, 220, 220),  # vehicle - light gray
    8: (200, 0, 200),     # pool - magenta
    9: (60, 180, 60),     # grass - green
}


def _mask_to_int(mask: np.ndarray) -> np.ndarray:
    if mask.ndim == 3:
        mask = cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
    return mask.astype(np.int32)


def build_overlay(image: np.ndarray, mask: np.ndarray, alpha: float = 0.45) -> np.ndarray:
    h, w = image.shape[:2]
    if mask.shape[:2] != (h, w):
        mask = cv2.resize(mask.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST).astype(np.int32)
    color = np.zeros_like(image)
    for cls_id, bgr in CLASS_COLORS.items():
        color[mask == cls_id] = bgr
    blended = cv2.addWeighted(image, 1 - alpha, color, alpha, 0)
    # keep background mostly original
    blended[mask == 0] = image[mask == 0]
    return blended


def class_statistics(mask: np.ndarray) -> Dict[str, Any]:
    m = _mask_to_int(mask)
    total = max(1, m.size)
    counts: Dict[str, int] = {}
    percentages: Dict[str, float] = {}
    for cls_id, name in FLOODNET_CLASSES.items():
        c = int(np.count_nonzero(m == cls_id))
        counts[name] = c
        percentages[name] = round((c / total) * 100.0, 2)
    return {
        "total_pixels": int(total),
        "counts": counts,
        "percentages": percentages,
    }


def damage_summary_from_mask(mask: np.ndarray) -> Dict[str, Any]:
    m = _mask_to_int(mask)
    total = max(1, m.size)
    def pct(cls_id: int) -> float:
        return round((int(np.count_nonzero(m == cls_id)) / total) * 100.0, 2)
    def px(cls_id: int) -> int:
        return int(np.count_nonzero(m == cls_id))

    flooded_building_pct = pct(1)
    nonflooded_building_pct = pct(2)
    flooded_road_pct = pct(3)
    nonflooded_road_pct = pct(4)
    water_pct = pct(5)

    # Explainable damage assessment: flooded building pixels are inundated footprint,
    # not verified structural destruction.
    building_pixels = px(1) + px(2)
    flooded_building_share = round((px(1) / max(1, building_pixels)) * 100.0, 2) if building_pixels else 0.0

    return {
        "flooded_building_area_px": px(1),
        "flooded_building_area_pct_image": flooded_building_pct,
        "non_flooded_building_area_px": px(2),
        "non_flooded_building_area_pct_image": nonflooded_building_pct,
        "flooded_road_area_px": px(3),
        "flooded_road_area_pct_image": flooded_road_pct,
        "non_flooded_road_area_px": px(4),
        "non_flooded_road_area_pct_image": nonflooded_road_pct,
        "water_area_px": px(5),
        "water_area_pct_image": water_pct,
        "flooded_share_of_building_pixels_pct": flooded_building_share,
        "interpretation": (
            "Pixel-level inundation of building footprints indicates flooded buildings, "
            "not verified structural collapse or destruction. Requires human verification."
        ),
    }


def heuristic_segmentation(image: np.ndarray) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Clearly labeled fallback when no trained model/ground-truth mask is available."""
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    b, g, r = cv2.split(image.astype(np.float32))
    h, w = image.shape[:2]
    mask = np.zeros((h, w), dtype=np.int32)  # background

    # Water: blue-ish or low-texture muddy water
    blue_water = (b > r + 14) & (b >= g - 8) & (hsv[:, :, 2] > 35)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    lap = np.abs(cv2.Laplacian(gray, cv2.CV_32F))
    smooth = lap < 9.0
    turbid = smooth & (b >= r * 0.72) & (gray < 185)
    water = blue_water | turbid
    mask[water] = 5  # Water

    # Vegetation/grass: green dominant
    green = (g > r + 15) & (g > b + 15) & (hsv[:, :, 1] > 40)
    grass = green & (hsv[:, :, 2] > 60) & (hsv[:, :, 2] <= 170)
    tree = green & (hsv[:, :, 2] > 170)
    mask[grass] = 9
    mask[tree] = 6

    # Buildings: gray-ish, low saturation, medium brightness
    sat = hsv[:, :, 1]
    val = hsv[:, :, 2]
    grayish = (sat < 40) & (val > 90) & (val < 210)
    # exclude already water/veg
    grayish = grayish & (mask == 0)
    mask[grayish] = 2  # treat as non-flooded building (heuristic, unverified)

    # Roads: dark gray
    dark_gray = (sat < 35) & (val >= 40) & (val <= 95)
    dark_gray = dark_gray & (mask == 0)
    mask[dark_gray] = 4  # road non-flooded heuristic

    meta = {
        "method": "heuristic_color_texture_fallback",
        "model_used": False,
        "note": "No trained FloodNet model or ground-truth mask available. Output is a clearly labeled heuristic approximation, not a model prediction.",
    }
    return mask, meta


def segment_image(
    image: np.ndarray,
    mask: Optional[np.ndarray] = None,
    output_path: Optional[Path] = None,
    method: str = "auto",
) -> Dict[str, Any]:
    """
    Segment an aerial image.
    - If a ground-truth mask is supplied, use it (labeled ground_truth).
    - Else if method == 'heuristic', use color/texture fallback.
    - (Trained model interface is provided separately; not faked here.)
    """
    if mask is not None:
        m = _mask_to_int(mask)
        source = "ground_truth_mask"
        method_used = "floodnet_ground_truth_mask"
        model_used = False
        extra_note = "Segmentation derived from dataset ground-truth mask; not a model prediction."
    elif method == "heuristic":
        m, meta = heuristic_segmentation(image)
        source = "heuristic_fallback"
        method_used = meta["method"]
        model_used = False
        extra_note = meta["note"]
    else:
        # auto: heuristic fallback
        m, meta = heuristic_segmentation(image)
        source = "heuristic_fallback"
        method_used = meta["method"]
        model_used = False
        extra_note = meta["note"]

    stats = class_statistics(m)
    damage = damage_summary_from_mask(m)
    overlay = build_overlay(image, m)

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(output_path), overlay)
        # also save mask
        mask_path = output_path.with_name(output_path.stem + "_mask.png")
        cv2.imwrite(str(mask_path), m.astype(np.uint8))

    return {
        "source": source,
        "method": method_used,
        "model_used": model_used,
        "note": extra_note,
        "overlay_path": str(output_path) if output_path else None,
        "mask_path": str(output_path.with_name(output_path.stem + "_mask.png")) if output_path else None,
        "statistics": stats,
        "damage_summary": damage,
        "legend": [{"id": k, "name": v, "color_bgr": list(CLASS_COLORS.get(k, (128, 128, 128)))} for k, v in FLOODNET_CLASSES.items()],
    }
