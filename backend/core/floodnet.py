from pathlib import Path
from typing import Any

from core.config import BASE_DIR, settings
from core.floodnet_dataset import FLOODNET_CLASSES, FloodNetDataset


def inspect_floodnet_availability() -> dict[str, Any]:
    """
    Detect whether the FloodNet dataset or a trained FloodNet ONNX/PyTorch model exists locally.
    Never downloads large datasets automatically and never treats ground-truth masks as predictions.
    """
    cfg = settings.load_model_config().get("flood_segmentation_model", {})
    weights_path = cfg.get("weights_path", "")
    model_ready = False
    if cfg.get("enabled") and weights_path:
        p = Path(weights_path)
        if not p.is_absolute():
            p = BASE_DIR / p
        model_ready = p.exists()

    dataset = FloodNetDataset(settings.floodnet_dataset_dir)
    dataset_counts = dataset.counts()

    return {
        "model_ready": model_ready,
        "dataset_present": dataset_counts["available"],
        "dataset_root": dataset_counts["root"],
        "dataset_samples": dataset_counts["sample_count"],
        "semantic_classes": list(FLOODNET_CLASSES.values()),
        "integration_mode": "trained_floodnet_model" if model_ready else "spectral_change_heuristic_with_floodnet_schema",
        "note": (
            "FloodNet model weights loaded."
            if model_ready
            else "FloodNet dataset/weights not bundled to keep repository lightweight. Using spectral/texture heuristic mapped to FloodNet semantic concepts without claiming FloodNet benchmark accuracy."
        ),
    }
