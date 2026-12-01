import json
from typing import Any
from sqlalchemy.orm import Session

from core.exporter import detections_to_geojson_dict
from core.gis_engine import evaluate_facilities_and_accessibility, find_passable_route
from database.models import DetectionRecord, GeospatialFeature
from database.repository import get_detections, get_geospatial_features


def build_geospatial_payload(db: Session) -> dict[str, Any]:
    features = get_geospatial_features(db)
    detections = get_detections(db, limit=1000)
    det_coords = [(d.latitude, d.longitude) for d in detections if d.latitude is not None and d.longitude is not None]
    gis_eval = evaluate_facilities_and_accessibility(features, det_coords)

    # Calculate optional passable route from incident centroid to nearest passable hospital
    recommended_route = None
    centroid = gis_eval.get("incident_centroid")
    hospitals = [f for f in gis_eval["facilities"] if f["feature_type"] == "hospital"]
    if centroid and hospitals:
        target_hosp = hospitals[0]
        recommended_route = find_passable_route(
            gis_eval["roads"],
            centroid["latitude"],
            centroid["longitude"],
            target_hosp["latitude"],
            target_hosp["longitude"],
        )
        recommended_route["target_hospital"] = target_hosp["name"]

    return {
        **gis_eval,
        "recommended_route": recommended_route,
    }


def build_combined_map_geojson(db: Session) -> dict[str, Any]:
    detections = get_detections(db, limit=1000)
    det_geojson = detections_to_geojson_dict(detections)
    gis_features = get_geospatial_features(db)

    all_features = list(det_geojson["features"])
    for gf in gis_features:
        props = json.loads(gf.properties_json or "{}")
        all_features.append(
            {
                "type": "Feature",
                "geometry": json.loads(gf.geometry_json),
                "properties": {
                    "id": gf.id,
                    "feature_type": gf.feature_type,
                    "name": gf.name,
                    "status": gf.status,
                    "source": gf.source,
                    "is_demo": gf.is_demo,
                    **props,
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "metadata": {
            **det_geojson["metadata"],
            "gis_features_count": len(gis_features),
        },
        "features": all_features,
    }
