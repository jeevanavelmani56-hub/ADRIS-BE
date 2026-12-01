"""Module alias exposing GIS primitives from core.gis_engine."""
from core.gis_engine import (  # noqa: F401
    evaluate_facilities_and_accessibility,
    fetch_osm_overpass_features,
    find_passable_route,
    geodesic_distance_m,
)
