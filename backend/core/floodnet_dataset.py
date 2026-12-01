from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from core.config import BASE_DIR, settings

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}
MASK_DIR_HINTS = {"mask", "masks", "label", "labels", "annotation", "annotations", "gt", "groundtruth", "ground_truth"}
SPLIT_HINTS = {"train": "train", "training": "train", "val": "val", "valid": "val", "validation": "val", "test": "test", "testing": "test"}

FLOODNET_CLASSES: Dict[int, str] = {
    0: "Background",
    1: "Building Flooded",
    2: "Building Non-Flooded",
    3: "Road Flooded",
    4: "Road Non-Flooded",
    5: "Water",
    6: "Tree",
    7: "Vehicle",
    8: "Pool",
    9: "Grass",
}

# Compatibility alias used by some FloodNet distributions.
FLOODNET_CLASSES_ALT: Dict[int, str] = {
    0: "Background",
    1: "Building-Flooded",
    2: "Building-Non-Flooded",
    3: "Road-Flooded",
    4: "Road-Non-Flooded",
    5: "Water",
    6: "Tree",
    7: "Vehicle",
    8: "Pool",
    9: "Grass",
}


def floodnet_root() -> Path:
    # Project root is the parent of backend/
    return BASE_DIR.parent / "datasets" / "FloodNet"


def _is_image(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_EXTS


def _split_from_parts(parts: List[str]) -> Optional[str]:
    for part in parts:
        key = part.lower().strip().strip("_-")
        if key in SPLIT_HINTS:
            return SPLIT_HINTS[key]
    # Fall back to exact-ish directory names only (avoid matching arbitrary paths)
    for part in parts:
        key = part.lower().strip().strip("_-")
        for hint, split in SPLIT_HINTS.items():
            if key == hint or key.startswith(hint + "_") or key.endswith("_" + hint):
                return split
    return None


def _is_mask_path(path: Path) -> bool:
    lower_parts = [p.lower() for p in path.parts]
    if any(any(hint in part for hint in MASK_DIR_HINTS) for part in lower_parts):
        return True
    stem = path.stem.lower()
    return any(stem.endswith(suffix) for suffix in ("_mask", "_label", "_seg", "_gt", "_annotation"))


def _mask_candidates(image_path: Path, all_masks: List[Path]) -> List[Path]:
    stem = image_path.stem
    parent_name = image_path.parent.name.lower()
    candidates: List[Path] = []
    for m in all_masks:
        mstem = m.stem
        # Exact stem match
        if mstem == stem:
            candidates.append(m)
            continue
        # Mask stem with suffix
        for suffix in ("_mask", "_label", "_seg", "_gt", "_annotation", "-mask", "-label"):
            if mstem == stem + suffix:
                candidates.append(m)
                break
        # Image stem contained in mask stem
        if stem in mstem and len(mstem) <= len(stem) + 12:
            if m not in candidates:
                candidates.append(m)
    # Prefer masks whose directory context matches the image split
    img_split = _split_from_parts(list(image_path.parts))
    if img_split:
        same_split = [m for m in candidates if _split_from_parts(list(m.parts)) == img_split]
        if same_split:
            candidates = same_split + [m for m in candidates if m not in same_split]
    return candidates


class FloodNetSample:
    def __init__(self, image_path: Path, mask_path: Optional[Path], split: Optional[str]):
        self.image_path = image_path
        self.mask_path = mask_path
        self.split = split or "unknown"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.image_path.stem,
            "image_path": str(self.image_path),
            "mask_path": str(self.mask_path) if self.mask_path else None,
            "has_mask": self.mask_path is not None and self.mask_path.exists(),
            "split": self.split,
        }


class FloodNetDataset:
    def __init__(self, root: Optional[Path] = None):
        self.root = Path(root) if root else floodnet_root()
        self._images: List[Path] = []
        self._masks: List[Path] = []
        self._samples: List[FloodNetSample] = []
        self._scanned = False

    def is_available(self) -> bool:
        return self.root.exists() and self.root.is_dir()

    def scan(self) -> None:
        if self._scanned:
            return
        self._images = []
        self._masks = []
        if self.is_available():
            for p in self.root.rglob("*"):
                if not p.is_file() or not _is_image(p):
                    continue
                if _is_mask_path(p):
                    self._masks.append(p)
                else:
                    self._images.append(p)
        # Build samples
        samples: List[FloodNetSample] = []
        for img in sorted(self._images):
            cands = _mask_candidates(img, self._masks)
            mask = cands[0] if cands else None
            if mask is not None and not mask.exists():
                mask = None
            split = _split_from_parts(list(img.parts))
            samples.append(FloodNetSample(img, mask, split))
        self._samples = samples
        self._scanned = True

    def available_splits(self) -> List[str]:
        self.scan()
        return sorted({s.split for s in self._samples})

    def list_samples(self, split: Optional[str] = None, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        self.scan()
        samples = self._samples
        if split:
            samples = [s for s in samples if s.split == split]
        out = []
        for s in samples[offset: offset + limit]:
            out.append(s.to_dict())
        return out

    def find_sample(self, sample_id: str) -> Optional[FloodNetSample]:
        self.scan()
        for s in self._samples:
            if s.image_path.stem == sample_id or s.image_path.name == sample_id:
                return s
        # search by full relative path fragment
        for s in self._samples:
            if sample_id in str(s.image_path):
                return s
        return None

    def counts(self) -> Dict[str, Any]:
        self.scan()
        by_split: Dict[str, int] = {}
        with_mask = 0
        for s in self._samples:
            by_split[s.split] = by_split.get(s.split, 0) + 1
            if s.mask_path is not None and s.mask_path.exists():
                with_mask += 1
        return {
            "root": str(self.root),
            "available": self.is_available(),
            "image_count": len(self._images),
            "mask_count": len(self._masks),
            "sample_count": len(self._samples),
            "samples_with_mask": with_mask,
            "by_split": by_split,
        }

    def validate(self) -> Dict[str, Any]:
        self.scan()
        issues: List[str] = []
        pairs_checked = 0
        bad_masks = 0
        for s in self._samples:
            if s.mask_path is None:
                continue
            pairs_checked += 1
            try:
                img = cv2.imread(str(s.image_path))
                msk = cv2.imread(str(s.mask_path), cv2.IMREAD_UNCHANGED)
                if img is None:
                    issues.append(f"Unreadable image: {s.image_path}")
                    continue
                if msk is None:
                    issues.append(f"Unreadable mask: {s.mask_path}")
                    bad_masks += 1
                    continue
                if msk.shape[:2] != img.shape[:2]:
                    issues.append(
                        f"Shape mismatch: {s.image_path.name} {img.shape[:2]} vs {s.mask_path.name} {msk.shape[:2]}"
                    )
                    bad_masks += 1
                    # check mask values
                if msk.ndim == 3:
                    msk = cv2.cvtColor(msk, cv2.COLOR_BGR2GRAY)
                vals = set(int(v) for v in np.unique(msk))
                unknown = [v for v in vals if v not in FLOODNET_CLASSES]
                if unknown:
                    issues.append(f"Unexpected mask values {unknown} in {s.mask_path.name}")
            except Exception as exc:
                issues.append(f"Error validating {s.image_path.name}: {exc}")
                bad_masks += 1
        return {
            "pairs_checked": pairs_checked,
            "bad_masks": bad_masks,
            "issues": issues[:50],
            "issue_count": len(issues),
            "valid": len(issues) == 0,
        }

    def load_sample(self, sample: FloodNetSample) -> Tuple[np.ndarray, Optional[np.ndarray], Dict[str, Any]]:
        img = cv2.imread(str(sample.image_path))
        if img is None:
            raise ValueError(f"Could not read image: {sample.image_path}")
        mask = None
        if sample.mask_path is not None and sample.mask_path.exists():
            m = cv2.imread(str(sample.mask_path), cv2.IMREAD_UNCHANGED)
            if m is not None:
                if m.ndim == 3:
                    m = cv2.cvtColor(m, cv2.COLOR_BGR2GRAY)
                if m.shape[:2] != img.shape[:2]:
                    # attempt resize nearest
                    m = cv2.resize(m, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_NEAREST)
                mask = m.astype(np.int32)
        meta = {
            "id": sample.image_path.stem,
            "image_path": str(sample.image_path),
            "mask_path": str(sample.mask_path) if sample.mask_path else None,
            "split": sample.split,
            "has_mask": mask is not None,
            "width": img.shape[1],
            "height": img.shape[0],
        }
        return img, mask, meta


def download_instructions() -> str:
    return (
        "FloodNet dataset is not present. Download manually from the official source: "
        "https://www.dropbox.com/scl/fo/k33qdif15ns2qv2jdxvhx/ANGaa8iPRhvlrvcKXjnmNRc?rlkey=ao2493wzl1cltonowjdbrnp7f&e=2&dl=0 "
        "Extract into datasets/FloodNet/ so that images/masks are discoverable. "
        "Repository documentation: https://github.com/BinaLab/FloodNet-Supervised_v1.0"
    )
