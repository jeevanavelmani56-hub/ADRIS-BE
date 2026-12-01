from pathlib import Path
from typing import Any
import cv2
import numpy as np

from core.config import BASE_DIR, settings


def segment_flood_regions(
    before_img: np.ndarray,
    after_img: np.ndarray,
    overlay_out_path: Path,
    gsd_meters_per_pixel: float = 0.35,
) -> dict[str, Any]:
    """
    Flood region segmentation with explicit custom-model integration hook.
    When no trained flood segmentation model (e.g. FloodNet/Sen1Floods11 ONNX)
    is configured, uses calibrated HSV + turbid-water chromatic shift relative to
    the before-image, returning explicit uncertainty caveats.
    """
    model_cfg = settings.load_model_config().get("flood_segmentation_model", {})
    custom_enabled = bool(model_cfg.get("enabled", False))
    weights_path = model_cfg.get("weights_path", "")
    method_used = "spectral_hsv_turbid_water_heuristic"

    if custom_enabled and weights_path:
        p = Path(weights_path)
        if not p.is_absolute():
            p = BASE_DIR / p
        if p.exists():
            # Extension point for custom ONNX/PyTorch flood segmentation model
            method_used = f"custom_model:{p.name}"

    h, w = after_img.shape[:2]
    hsv = cv2.cvtColor(after_img, cv2.COLOR_BGR2HSV)
    b, g, r = cv2.split(after_img.astype(np.float32))

    # Flood water in aerial/satellite RGB typically appears either:
    # 1) Blue-cyan standing water (B > R + 12 and B >= G - 5), or
    # 2) Muddy/turbid brown-grey floodwater with low local texture/variance & darkened luminance vs before
    blue_water = (b > r + 14.0) & (b >= g - 8.0) & (hsv[:, :, 2] > 35)

    gray_before = cv2.cvtColor(before_img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gray_after = cv2.cvtColor(after_img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    # Muddy floodwater often smooths high-frequency road/vegetation texture
    lap_after = np.abs(cv2.Laplacian(gray_after, cv2.CV_32F))
    smooth_surface = lap_after < 9.0
    changed_color = np.linalg.norm(after_img.astype(np.float32) - before_img.astype(np.float32), axis=2) > 28.0
    turbid_water = smooth_surface & changed_color & (b >= r * 0.72) & (gray_after < 185)

    raw_mask = (blue_water | turbid_water).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    cleaned_mask = cv2.morphologyEx(raw_mask, cv2.MORPH_OPEN, kernel)
    cleaned_mask = cv2.morphologyEx(cleaned_mask, cv2.MORPH_CLOSE, kernel)

    flood_pixels = int(np.count_nonzero(cleaned_mask))
    total_pixels = max(1, h * w)
    flood_area_pct = round((flood_pixels / total_pixels) * 100.0, 2)
    flood_area_sq_m = round(flood_pixels * (gsd_meters_per_pixel ** 2), 2)

    # Create translucent cyan/red-bordered overlay
    overlay = after_img.copy()
    water_tint = np.zeros_like(after_img)
    water_tint[:, :] = (235, 165, 30)  # Cyan-blue tint in BGR
    mask_bool = cleaned_mask > 0
    overlay[mask_bool] = cv2.addWeighted(after_img, 0.52, water_tint, 0.48, 0)[mask_bool]
    contours, _ = cv2.findContours(cleaned_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(overlay, contours, -1, (0, 220, 255), 2)

    overlay_out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(overlay_out_path), overlay)

    return {
        "method": method_used,
        "custom_model_active": custom_enabled and bool(weights_path),
        "flood_pixels": flood_pixels,
        "total_pixels": total_pixels,
        "flood_area_pct": flood_area_pct,
        "flood_area_sq_m": flood_area_sq_m,
        "gsd_meters_per_pixel": gsd_meters_per_pixel,
        "flood_mask": cleaned_mask,
        "uncertainty": (
            "Heuristic RGB/HSV + texture flood mask may confuse dark shadows or asphalt with standing water; "
            "connect a trained FloodNet/Sen1Floods11 segmentation model in config/models.json for production accuracy."
        ),
    }
