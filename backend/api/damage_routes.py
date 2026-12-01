import shutil
import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from core.config import settings
from core.validation import sanitize_filename, validate_image_file
from database.database import get_db
from database.repository import get_latest_damage_analysis
from services.demo_service import create_demo_imagery_pair
from services.satellite_service import run_damage_analysis_service, serialize_damage_record

router = APIRouter(prefix="/api/damage", tags=["damage"])


@router.post("/analyze")
async def analyze_damage(
    before_image: UploadFile = File(...),
    after_image: UploadFile = File(...),
    gsd_meters_per_pixel: float = Form(0.35),
    db: Session = Depends(get_db),
):
    if not before_image.filename or not after_image.filename:
        raise HTTPException(status_code=400, detail="Both before and after imagery files are required.")
    if not (0.01 <= gsd_meters_per_pixel <= 100.0):
        raise HTTPException(status_code=400, detail="gsd_meters_per_pixel must be between 0.01 and 100.0.")

    img_dir = settings.uploads_dir / "imagery"
    img_dir.mkdir(parents=True, exist_ok=True)
    b_path = img_dir / f"{uuid.uuid4().hex[:8]}_before_{sanitize_filename(before_image.filename, 'before.png')}"
    a_path = img_dir / f"{uuid.uuid4().hex[:8]}_after_{sanitize_filename(after_image.filename, 'after.png')}"

    with open(b_path, "wb") as bf:
        shutil.copyfileobj(before_image.file, bf)
    validate_image_file(before_image, b_path)
    with open(a_path, "wb") as af:
        shutil.copyfileobj(after_image.file, af)
    validate_image_file(after_image, a_path)

    try:
        analysis = await run_damage_analysis_service(
            db=db,
            before_path=b_path,
            after_path=a_path,
            gsd_meters_per_pixel=gsd_meters_per_pixel,
            is_demo=False,
        )
        return {"analysis": analysis}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Damage analysis failed: {exc}")


@router.post("/demo")
async def analyze_demo_damage(db: Session = Depends(get_db)):
    before_path, after_path = create_demo_imagery_pair()
    analysis = await run_damage_analysis_service(
        db=db,
        before_path=before_path,
        after_path=after_path,
        gsd_meters_per_pixel=0.35,
        is_demo=True,
    )
    return {"analysis": analysis}


@router.get("/latest")
def get_latest_damage(db: Session = Depends(get_db)):
    rec = get_latest_damage_analysis(db)
    return {"analysis": serialize_damage_record(rec) if rec else None}

