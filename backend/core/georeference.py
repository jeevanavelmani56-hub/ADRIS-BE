import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import numpy as np
from pyproj import Geod, Transformer


WGS84_GEOD = Geod(ellps="WGS84")


@dataclass
class CameraIntrinsics:
    fx: float = 960.0
    fy: float = 960.0
    cx: float = 640.0
    cy: float = 360.0


@dataclass
class TelemetrySample:
    timestamp_sec: float
    latitude: float
    longitude: float
    altitude_m: float
    heading_deg: float = 0.0   # 0 = North, 90 = East (clockwise)
    pitch_deg: float = -65.0   # -90 = straight down (nadir), 0 = horizon
    roll_deg: float = 0.0
    fx: float | None = None
    fy: float | None = None
    cx: float | None = None
    cy: float | None = None


def rotation_matrix_x(rad: float) -> np.ndarray:
    c, s = math.cos(rad), math.sin(rad)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]], dtype=np.float64)


def rotation_matrix_y(rad: float) -> np.ndarray:
    c, s = math.cos(rad), math.sin(rad)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]], dtype=np.float64)


def rotation_matrix_z(rad: float) -> np.ndarray:
    c, s = math.cos(rad), math.sin(rad)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)


def enu_offset_to_wgs84(ref_lat: float, ref_lon: float, east_m: float, north_m: float) -> tuple[float, float]:
    """
    Convert local tangent-plane East/North offsets (meters) at (ref_lat, ref_lon)
    into WGS84 (latitude, longitude) using a local Azimuthal Equidistant projection
    backed by pyproj (accurate for UAV local footprints without UTM zone edge bugs).
    """
    aeqd_proj = f"+proj=aeqd +lat_0={ref_lat} +lon_0={ref_lon} +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs"
    transformer = Transformer.from_crs(aeqd_proj, "EPSG:4326", always_xy=True)
    lon, lat = transformer.transform(east_m, north_m)
    return round(float(lat), 7), round(float(lon), 7)


def project_bbox_to_gps(
    bbox_xyxy: tuple[float, float, float, float],
    telemetry: TelemetrySample,
    intrinsics: CameraIntrinsics,
    convention: str = "opencv_ned",
) -> dict[str, Any]:
    """
    Project the bottom-center ground contact point of a detection bounding box
    from image pixel space onto the local flat ground plane (U = -altitude_m)
    and convert the ENU intersection point to WGS84 latitude/longitude.

    Coordinate conventions:
    - 'opencv_ned':
        Camera optical frame: +X right, +Y down, +Z forward (along optical axis).
        At heading=0 (North), pitch=0 (horizontal forward), roll=0:
          Camera +X (right) -> World East (+E)
          Camera +Y (down)  -> World -Up (-U)
          Camera +Z (fwd)   -> World North (+N)
        Pitching down (negative pitch_deg, e.g. -60 deg, or nadir -90 deg) tilts
        the optical axis downward toward -U.
    - 'enu_gimbal':
        Applies pitch around local East axis, roll around optical forward axis,
        and clockwise heading around Up axis.
    """
    x1, _, x2, y2 = bbox_xyxy
    # Bottom-center pixel approximates ground contact of standing person or vehicle tires
    u = 0.5 * (x1 + x2)
    v = y2

    fx = telemetry.fx or intrinsics.fx
    fy = telemetry.fy or intrinsics.fy
    cx = telemetry.cx or intrinsics.cx
    cy = telemetry.cy or intrinsics.cy

    if fx <= 0 or fy <= 0 or telemetry.altitude_m <= 0:
        return {"ok": False, "reason": "Invalid focal length or non-positive UAV AGL altitude."}

    # Step 1: Pixel -> Normalized camera ray
    ray_cam = np.array([(u - cx) / fx, (v - cy) / fy, 1.0], dtype=np.float64)
    ray_cam /= np.linalg.norm(ray_cam)

    # Step 2: Camera frame -> Base local ENU frame at heading=0 (North), pitch=0, roll=0
    # cam_X (right) -> +E, cam_Y (down) -> -U, cam_Z (forward) -> +N
    C_cam_to_enu_level = np.array(
        [
            [1.0, 0.0, 0.0],   # East  = +cam_X
            [0.0, 0.0, 1.0],   # North = +cam_Z
            [0.0, -1.0, 0.0],  # Up    = -cam_Y
        ],
        dtype=np.float64,
    )

    pitch_rad = math.radians(telemetry.pitch_deg)
    roll_rad = math.radians(telemetry.roll_deg)
    heading_rad = math.radians(telemetry.heading_deg)

    if convention == "enu_gimbal":
        # Roll around cam Z, pitch around cam X (negative pitch points cam Z toward +cam_Y = down)
        ray_gimbal = rotation_matrix_x(pitch_rad) @ rotation_matrix_z(roll_rad) @ ray_cam
        ray_level_enu = C_cam_to_enu_level @ ray_gimbal
    else:
        # Default 'opencv_ned': negative pitch rotates optical axis downward toward +cam_Y (ground)
        ray_gimbal = rotation_matrix_x(pitch_rad) @ rotation_matrix_z(roll_rad) @ ray_cam
        ray_level_enu = C_cam_to_enu_level @ ray_gimbal

    # Rotate around local Up (+U) by clockwise heading from North (which is -heading_rad in CCW math)
    ray_world_enu = rotation_matrix_z(-heading_rad) @ ray_level_enu

    d_east, d_north, d_up = float(ray_world_enu[0]), float(ray_world_enu[1]), float(ray_world_enu[2])

    # Step 3: Ray-to-ground intersection (ground plane is at U = -altitude_m relative to UAV)
    if d_up >= -1e-4:
        return {
            "ok": False,
            "reason": "Ray points above or parallel to horizon; no ground intersection.",
        }

    t = -telemetry.altitude_m / d_up
    east_m = t * d_east
    north_m = t * d_north

    # Reject extreme oblique projections > 1500m from UAV nadir as physically unreliable
    slant_range_m = math.hypot(east_m, north_m)
    if slant_range_m > 1500.0:
        return {
            "ok": False,
            "reason": f"Projected ground offset ({slant_range_m:.1f}m) exceeds reliable horizon limit.",
        }

    # Step 4 & 5: ENU -> WGS84
    lat, lon = enu_offset_to_wgs84(telemetry.latitude, telemetry.longitude, east_m, north_m)
    return {
        "ok": True,
        "latitude": lat,
        "longitude": lon,
        "east_m": round(east_m, 3),
        "north_m": round(north_m, 3),
        "slant_range_m": round(slant_range_m, 2),
        "convention": convention,
    }


def load_telemetry_file(path: Path) -> list[TelemetrySample]:
    """Load timestamp-synchronized UAV telemetry from JSON or CSV."""
    if not path.exists():
        raise FileNotFoundError(f"Telemetry file not found: {path}")

    samples: list[TelemetrySample] = []
    if path.suffix.lower() == ".json":
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        rows = raw.get("telemetry", raw) if isinstance(raw, dict) else raw
        for r in rows:
            samples.append(
                TelemetrySample(
                    timestamp_sec=float(r["timestamp_sec"]),
                    latitude=float(r["latitude"]),
                    longitude=float(r["longitude"]),
                    altitude_m=float(r["altitude_m"]),
                    heading_deg=float(r.get("heading_deg", 0.0)),
                    pitch_deg=float(r.get("pitch_deg", -65.0)),
                    roll_deg=float(r.get("roll_deg", 0.0)),
                    fx=float(r["fx"]) if r.get("fx") is not None else None,
                    fy=float(r["fy"]) if r.get("fy") is not None else None,
                    cx=float(r["cx"]) if r.get("cx") is not None else None,
                    cy=float(r["cy"]) if r.get("cy") is not None else None,
                )
            )
    else:
        with open(path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for r in reader:
                samples.append(
                    TelemetrySample(
                        timestamp_sec=float(r["timestamp_sec"]),
                        latitude=float(r["latitude"]),
                        longitude=float(r["longitude"]),
                        altitude_m=float(r["altitude_m"]),
                        heading_deg=float(r.get("heading_deg") or 0.0),
                        pitch_deg=float(r.get("pitch_deg") or -65.0),
                        roll_deg=float(r.get("roll_deg") or 0.0),
                        fx=float(r["fx"]) if r.get("fx") else None,
                        fy=float(r["fy"]) if r.get("fy") else None,
                        cx=float(r["cx"]) if r.get("cx") else None,
                        cy=float(r["cy"]) if r.get("cy") else None,
                    )
                )

    samples.sort(key=lambda s: s.timestamp_sec)
    return samples


def interpolate_telemetry(samples: list[TelemetrySample], timestamp_sec: float) -> TelemetrySample | None:
    """Linearly interpolate UAV GPS, altitude, and attitude for exact frame timestamps."""
    if not samples:
        return None
    if timestamp_sec <= samples[0].timestamp_sec:
        return samples[0]
    if timestamp_sec >= samples[-1].timestamp_sec:
        return samples[-1]

    for i in range(len(samples) - 1):
        a, b = samples[i], samples[i + 1]
        if a.timestamp_sec <= timestamp_sec <= b.timestamp_sec:
            span = b.timestamp_sec - a.timestamp_sec
            alpha = (timestamp_sec - a.timestamp_sec) / span if span > 1e-6 else 0.0
            # Shortest-angle interpolation for heading
            dh = ((b.heading_deg - a.heading_deg + 540.0) % 360.0) - 180.0
            return TelemetrySample(
                timestamp_sec=timestamp_sec,
                latitude=a.latitude + alpha * (b.latitude - a.latitude),
                longitude=a.longitude + alpha * (b.longitude - a.longitude),
                altitude_m=a.altitude_m + alpha * (b.altitude_m - a.altitude_m),
                heading_deg=(a.heading_deg + alpha * dh) % 360.0,
                pitch_deg=a.pitch_deg + alpha * (b.pitch_deg - a.pitch_deg),
                roll_deg=a.roll_deg + alpha * (b.roll_deg - a.roll_deg),
                fx=a.fx,
                fy=a.fy,
                cx=a.cx,
                cy=a.cy,
            )
    return samples[-1]


def evaluate_georeferencing_accuracy(
    pairs: list[dict[str, float]],
) -> dict[str, Any]:
    """
    Compute positional error statistics (meters) between predicted (pred_lat, pred_lon)
    and ground-truth (gt_lat, gt_lon) points. Never claims 10m accuracy unless p95 <= 10m.
    """
    if not pairs:
        raise ValueError("At least one predicted/ground-truth coordinate pair is required.")

    errors_m: list[float] = []
    detailed: list[dict[str, Any]] = []
    for idx, p in enumerate(pairs):
        _, _, dist_m = WGS84_GEOD.inv(
            float(p["pred_lon"]),
            float(p["pred_lat"]),
            float(p["gt_lon"]),
            float(p["gt_lat"]),
        )
        dist_m = abs(float(dist_m))
        errors_m.append(dist_m)
        detailed.append(
            {
                "point_id": p.get("id", f"pt_{idx + 1}"),
                "pred_lat": float(p["pred_lat"]),
                "pred_lon": float(p["pred_lon"]),
                "gt_lat": float(p["gt_lat"]),
                "gt_lon": float(p["gt_lon"]),
                "error_m": round(dist_m, 3),
            }
        )

    arr = np.array(errors_m, dtype=np.float64)
    mean_err = float(np.mean(arr))
    median_err = float(np.median(arr))
    rmse = float(np.sqrt(np.mean(arr ** 2)))
    p95 = float(np.percentile(arr, 95))
    max_err = float(np.max(arr))
    meets_10m_target = bool(p95 <= 10.0)

    return {
        "sample_count": len(errors_m),
        "mean_error_m": round(mean_err, 3),
        "median_error_m": round(median_err, 3),
        "rmse_m": round(rmse, 3),
        "p95_error_m": round(p95, 3),
        "max_error_m": round(max_err, 3),
        "meets_10m_p95_threshold": meets_10m_target,
        "validation_note": (
            "Validated p95 error <= 10.0m on provided ground-truth points."
            if meets_10m_target
            else f"Unvalidated or above 10m target (p95={p95:.2f}m). Refine gimbal pitch/intrinsics calibration."
        ),
        "points": detailed,
    }
