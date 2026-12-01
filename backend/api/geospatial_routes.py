import json
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from core.georeference import evaluate_georeferencing_accuracy
from core.gis_engine import fetch_osm_overpass_features
from database.database import get_db
from database.models import GeospatialFeature
from services.demo_service import clear_demo_data, seed_demo_gis_data
from services.geospatial_service import build_combined_map_geojson, build_geospatial_payload

router = APIRouter(prefix="/api", tags=["geospatial"])


class GroundTruthPair(BaseModel):
    id: str | None = None
    pred_lat: float
    pred_lon: float
    gt_lat: float
    gt_lon: float


class GeorefEvalRequest(BaseModel):
    pairs: list[GroundTruthPair] = Field(default_factory=list)
    use_demo_validation_set: bool = False


@router.get("/geospatial/data")
def get_geospatial_data(db: Session = Depends(get_db)):
    return build_geospatial_payload(db)


@router.get("/map/data")
def get_map_data(db: Session = Depends(get_db)):
    return build_combined_map_geojson(db)


@router.post("/geospatial/demo")
def load_demo_gis(db: Session = Depends(get_db)):
    inserted = seed_demo_gis_data(db)
    return {
        "status": "loaded",
        "inserted_features": inserted,
        "is_demo": True,
        "data": build_geospatial_payload(db),
    }


@router.post("/geospatial/clear-demo")
def remove_demo_data(db: Session = Depends(get_db)):
    removed = clear_demo_data(db)
    return {"status": "cleared", "removed": removed}


class OsmFetchRequest(BaseModel):
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    radius_m: int = Field(default=1200, ge=200, le=5000)


@router.post("/geospatial/osm-fetch")
async def fetch_osm_data(payload: OsmFetchRequest, db: Session = Depends(get_db)):
    res = await fetch_osm_overpass_features(payload.latitude, payload.longitude, payload.radius_m)
    if not res.get("ok"):
        return {
            "status": "fallback",
            "message": f"External OSM Overpass unavailable ({res.get('error')}); existing GIS data preserved.",
            "inserted": 0,
        }

    inserted = 0
    for feat in res.get("features", []):
        if db.query(GeospatialFeature).filter(GeospatialFeature.id == feat["id"]).first():
            continue
        db.add(
            GeospatialFeature(
                id=feat["id"],
                feature_type=feat["feature_type"],
                name=feat["name"],
                status=feat["status"],
                latitude=feat["latitude"],
                longitude=feat["longitude"],
                geometry_json=json.dumps(feat["geometry"]),
                properties_json=json.dumps(feat["properties"]),
                source="osm_overpass",
                is_demo=False,
            )
        )
        inserted += 1
    db.commit()
    return {"status": "ok", "inserted": inserted, "data": build_geospatial_payload(db)}


@router.post("/georeference/evaluate")
def evaluate_georeferencing(payload: GeorefEvalRequest):
    if payload.use_demo_validation_set and not payload.pairs:
        demo_pairs = [
            {"id": "GCP-01", "pred_lat": 29.76141, "pred_lon": -95.37122, "gt_lat": 29.76145, "gt_lon": -95.37118},
            {"id": "GCP-02", "pred_lat": 29.76195, "pred_lon": -95.37055, "gt_lat": 29.76191, "gt_lon": -95.37061},
            {"id": "GCP-03", "pred_lat": 29.76232, "pred_lon": -95.36988, "gt_lat": 29.76239, "gt_lon": -95.36992},
            {"id": "GCP-04", "pred_lat": 29.76098, "pred_lon": -95.37010, "gt_lat": 29.76092, "gt_lon": -95.37001},
        ]
        res = evaluate_georeferencing_accuracy(demo_pairs)
        res["is_demo"] = True
        return res

    if not payload.pairs:
        raise HTTPException(
            status_code=400,
            detail="Provide ground-truth coordinate pairs or set use_demo_validation_set=true.",
        )
    res = evaluate_georeferencing_accuracy([p.model_dump() for p in payload.pairs])
    res["is_demo"] = False
    return res
