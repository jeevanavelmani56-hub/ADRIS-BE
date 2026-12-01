import csv
import json
import re
from pathlib import Path
from fastapi import HTTPException, UploadFile

MAX_VIDEO_BYTES = 100 * 1024 * 1024     # 100 MB
MAX_IMAGE_BYTES = 20 * 1024 * 1024      # 20 MB
MAX_TELEMETRY_BYTES = 5 * 1024 * 1024   # 5 MB

ALLOWED_VIDEO_EXTS = {".mp4", ".mov", ".avi"}
ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}
ALLOWED_TELEMETRY_EXTS = {".csv", ".json"}


def sanitize_filename(raw_name: str, fallback: str = "upload.bin") -> str:
    """Strip directory traversal and unsafe characters from user-supplied filenames."""
    base = Path(raw_name or fallback).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).lstrip(".")
    return cleaned or fallback


def validate_upload_size(file_path: Path, max_bytes: int, label: str) -> int:
    size = file_path.stat().st_size if file_path.exists() else 0
    if size <= 0:
        file_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Uploaded {label} file is empty.")
    if size > max_bytes:
        file_path.unlink(missing_ok=True)
        mb = max_bytes // (1024 * 1024)
        raise HTTPException(status_code=413, detail=f"{label} exceeds maximum upload limit of {mb} MB.")
    return size


def validate_video_file(file: UploadFile, saved_path: Path) -> None:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTS:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Unsupported video extension. Allowed: MP4, MOV, AVI.")
    validate_upload_size(saved_path, MAX_VIDEO_BYTES, "video")

    with open(saved_path, "rb") as f:
        header = f.read(16)
    # Basic container signature check (MP4/MOV ftyp or moov/mdat, AVI RIFF)
    is_mp4_mov = b"ftyp" in header or b"moov" in header or b"mdat" in header
    is_avi = header.startswith(b"RIFF")
    if not (is_mp4_mov or is_avi):
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Invalid video file content (header mismatch).")


def validate_image_file(file: UploadFile, saved_path: Path) -> None:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Unsupported image format. Allowed: PNG, JPG, TIF, WEBP.")
    validate_upload_size(saved_path, MAX_IMAGE_BYTES, "image")

    with open(saved_path, "rb") as f:
        sig = f.read(12)
    valid_sig = (
        sig.startswith(b"\x89PNG\r\n\x1a\n")
        or sig.startswith(b"\xff\xd8\xff")
        or sig.startswith(b"II*\x00")
        or sig.startswith(b"MM\x00*")
        or (sig.startswith(b"RIFF") and sig[8:12] == b"WEBP")
    )
    if not valid_sig:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Invalid image content signature.")


def validate_telemetry_file(file: UploadFile, saved_path: Path) -> None:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_TELEMETRY_EXTS:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Telemetry must be CSV or JSON.")
    validate_upload_size(saved_path, MAX_TELEMETRY_BYTES, "telemetry")

    try:
        if ext == ".json":
            with open(saved_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            rows = data.get("telemetry", data) if isinstance(data, dict) else data
            if not isinstance(rows, list) or len(rows) == 0:
                raise ValueError("JSON telemetry must contain a non-empty list of samples.")
            required = {"timestamp_sec", "latitude", "longitude", "altitude_m"}
            if not required.issubset(rows[0].keys()):
                raise ValueError(f"Missing required telemetry fields: {sorted(required)}")
        else:
            with open(saved_path, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                fields = set(reader.fieldnames or [])
                required = {"timestamp_sec", "latitude", "longitude", "altitude_m"}
                if not required.issubset(fields):
                    raise ValueError(f"CSV missing required columns: {sorted(required)}")
                first_row = next(reader, None)
                if first_row is None:
                    raise ValueError("Telemetry CSV contains no data rows.")
    except HTTPException:
        raise
    except Exception as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Invalid telemetry file: {exc}")
