from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import httpx
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.config import settings
from database.database import get_db
from database.repository import get_dashboard_summary

router = APIRouter(prefix="/api", tags=["system"])


def _check_module(module_name: str) -> bool:
    return importlib.util.find_spec(module_name) is not None


async def check_ollama_status() -> dict:
    url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name") for m in data.get("models", []) if m.get("name")]
                return {
                    "connected": True,
                    "url": settings.OLLAMA_BASE_URL,
                    "configured_model": settings.OLLAMA_MODEL,
                    "available_models": models,
                }
            return {
                "connected": False,
                "url": settings.OLLAMA_BASE_URL,
                "configured_model": settings.OLLAMA_MODEL,
                "available_models": [],
                "error": f"HTTP {resp.status_code}",
            }
    except Exception as exc:
        return {
            "connected": False,
            "url": settings.OLLAMA_BASE_URL,
            "configured_model": settings.OLLAMA_MODEL,
            "available_models": [],
            "error": str(exc),
        }


@router.get("/health")
@router.get("/healthz")
async def health_check():
    ollama_status = await check_ollama_status()
    model_cfg = settings.load_model_config()
    weights_path = Path(settings.YOLO_WEIGHTS)
    if not weights_path.is_absolute():
        weights_path = Path(__file__).resolve().parent.parent / weights_path
    onnx_path = Path(settings.ONNX_MODEL_PATH)
    if not onnx_path.is_absolute():
        onnx_path = Path(__file__).resolve().parent.parent / onnx_path

    from core.floodnet import inspect_floodnet_availability

    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "capabilities": {
            "ultralytics": _check_module("ultralytics"),
            "onnxruntime": _check_module("onnxruntime"),
            "opencv": _check_module("cv2"),
            "geopandas": _check_module("geopandas"),
            "pyproj": _check_module("pyproj"),
            "shapely": _check_module("shapely"),
            "rasterio": _check_module("rasterio"),
        },
        "models": {
            "yolo_weights": Path(settings.YOLO_WEIGHTS).name,
            "yolo_weights_present": weights_path.exists(),
            "onnx_present": onnx_path.exists(),
            "default_backend": settings.DEFAULT_INFERENCE_BACKEND,
            "custom_building_detector_enabled": bool(
                model_cfg.get("custom_building_detector", {}).get("enabled", False)
            ),
            "custom_flood_model_enabled": bool(
                model_cfg.get("flood_segmentation_model", {}).get("enabled", False)
            ),
            "floodnet": inspect_floodnet_availability(),
        },
        "llm": {
            "external_api_configured": bool(settings.LLM_API_URL.strip() and settings.LLM_API_KEY.strip()),
            "external_model": settings.LLM_MODEL if settings.LLM_API_URL.strip() else None,
        },
        "ollama": ollama_status,
        "storage": {
            "database_backend": "sqlite",
            "uploads_configured": True,
            "output_configured": True,
        },
    }


@router.get("/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db)):
    return get_dashboard_summary(db)


@router.post("/edge/export-onnx")
def export_onnx_model(img_size: int = 640):
    from core.detector import DisasterObjectDetector

    detector = DisasterObjectDetector()
    out_path = detector.export_onnx(img_size=img_size)
    size_mb = round(out_path.stat().st_size / (1024 * 1024), 2) if out_path.exists() else 0.0
    return {
        "status": "exported",
        "onnx_path": str(out_path),
        "model_size_mb": size_mb,
        "img_size": img_size,
    }

