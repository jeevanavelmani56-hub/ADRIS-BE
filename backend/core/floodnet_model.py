from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np

from core.config import BASE_DIR, settings


class FloodNetInferenceInterface:
    """Inference interface for a trained FloodNet segmentation model.

    This does NOT fabricate predictions. If weights are not configured/present,
    callers must use the clearly labeled heuristic fallback in floodnet_segmentation.
    """

    def __init__(self, weights_path: Optional[str] = None):
        cfg = settings.load_model_config().get("flood_segmentation_model", {})
        self.weights_path = weights_path or cfg.get("weights_path", "")
        self.enabled = bool(cfg.get("enabled", False)) and bool(self.weights_path)
        if self.weights_path:
            p = Path(self.weights_path)
            if not p.is_absolute():
                p = BASE_DIR / p
            self.weights_path = str(p)
            self.enabled = self.enabled and p.exists()

    def is_ready(self) -> bool:
        return self.enabled and Path(self.weights_path).exists()

    def predict(self, image: np.ndarray) -> np.ndarray:
        if not self.is_ready():
            raise RuntimeError(
                "No trained FloodNet segmentation weights are configured. "
                "Use heuristic fallback or supply ground-truth masks."
            )
        # Extension point: load ONNX/PyTorch weights and run inference.
        # Intentionally not implemented to avoid inventing predictions.
        raise NotImplementedError(
            "Trained-model inference hook is not implemented. "
            "Plug in your ONNX/PyTorch runtime here when weights are available."
        )
