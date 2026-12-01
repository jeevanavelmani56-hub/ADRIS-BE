import shutil
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from core.config import settings
from core.validation import sanitize_filename, validate_image_file
from core.floodnet_dataset import FloodNetDataset, download_instructions, FLOODNET_CLASSES
from core.floodnet_segmentation import segment_image

router = APIRouter(prefix="/api/floodnet", tags=["floodnet"])

_dataset = FloodNetDataset()


class AnalyzeSampleRequest(BaseModel):
    sample_id: str
    method: Optional[str] = "auto"


@router.get("/status")
def floodnet_status(split: Optional[str] = None, limit: int = 20):
    _dataset.scan()
    counts = _dataset.counts()
    validation = _dataset.validate() if counts["available"] else None
    resp = {
        "dataset": counts,
        "classes": FLOODNET_CLASSES,
        "validation": validation,
    }
    if not counts["available"]:
        resp["instructions"] = download_instructions()
    if counts["available"]:
        resp["samples"] = _dataset.list_samples(split=split, limit=limit)
    return resp


@router.get("/samples")
def list_samples(split: Optional[str] = None, limit: int = 50, offset: int = 0):
    _dataset.scan()
    if not _dataset.is_available():
        raise HTTPException(status_code=404, detail=download_instructions())
    return {"samples": _dataset.list_samples(split=split, limit=limit, offset=offset), "splits": _dataset.available_splits()}


@router.post("/analyze")
async def analyze_image(
    image: UploadFile = File(...),
    mask: Optional[UploadFile] = File(None),
    method: str = Form("auto"),
):
    if not image.filename:
        raise HTTPException(status_code=400, detail="Image file is required.")
    img_dir = settings.uploads_dir / "floodnet"
    img_dir.mkdir(parents=True, exist_ok=True)
    out_dir = settings.output_dir / "floodnet"
    out_dir.mkdir(parents=True, exist_ok=True)

    clean_name = sanitize_filename(image.filename, "aerial_image.png")
    img_path = img_dir / f"{uuid.uuid4().hex[:8]}_{clean_name}"
    with open(img_path, "wb") as f:
        shutil.copyfileobj(image.file, f)
    validate_image_file(image, img_path)

    mask_arr = None
    if mask is not None and mask.filename:
        clean_mask = sanitize_filename(mask.filename, "mask.png")
        mask_path = img_dir / f"{uuid.uuid4().hex[:8]}_{clean_mask}"
        with open(mask_path, "wb") as f:
            shutil.copyfileobj(mask.file, f)
        validate_image_file(mask, mask_path)
        import cv2
        mask_arr = cv2.imread(str(mask_path), cv2.IMREAD_UNCHANGED)

    import cv2
    img = cv2.imread(str(img_path))
    if img is None:
        raise HTTPException(status_code=400, detail="Could not read uploaded image.")

    out_path = out_dir / f"{img_path.stem}_overlay.png"
    result = segment_image(img, mask=mask_arr, output_path=out_path, method=method)

    # Convert absolute paths to /output relative URLs
    overlay_url = None
    mask_url = None
    if result.get("overlay_path"):
        try:
            overlay_url = "/output/" + Path(result["overlay_path"]).relative_to(settings.output_dir).as_posix()
        except Exception:
            overlay_url = None
    if result.get("mask_path"):
        try:
            mask_url = "/output/" + Path(result["mask_path"]).relative_to(settings.output_dir).as_posix()
        except Exception:
            mask_url = None

    return {
        "image_url": "/uploads/" + img_path.relative_to(settings.uploads_dir).as_posix(),
        "overlay_url": overlay_url,
        "mask_url": mask_url,
        "width": img.shape[1],
        "height": img.shape[0],
        **result,
    }


@router.post("/analyze-sample")
def analyze_sample(req: AnalyzeSampleRequest):
    _dataset.scan()
    sample = _dataset.find_sample(req.sample_id)
    if sample is None:
        raise HTTPException(status_code=404, detail="Sample not found in dataset.")
    img, mask, meta = _dataset.load_sample(sample)
    out_dir = settings.output_dir / "floodnet"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{meta['id']}_overlay.png"
    result = segment_image(img, mask=mask, output_path=out_path, method="auto")
    overlay_url = None
    mask_url = None
    try:
        overlay_url = "/output/" + Path(result["overlay_path"]).relative_to(settings.output_dir).as_posix()
    except Exception:
        pass
    try:
        mask_url = "/output/" + Path(result["mask_path"]).relative_to(settings.output_dir).as_posix()
    except Exception:
        pass
    image_url = None
    # copy image to output? serve from uploads? Instead encode? We'll save original preview to output for URL access
    orig_path = out_dir / f"{meta['id']}_original.png"
    import cv2
    cv2.imwrite(str(orig_path), img)
    try:
        image_url = "/output/" + orig_path.relative_to(settings.output_dir).as_posix()
    except Exception:
        image_url = None
    return {
        "sample": meta,
        "image_url": image_url,
        "overlay_url": overlay_url,
        "mask_url": mask_url,
        **result,
    }


