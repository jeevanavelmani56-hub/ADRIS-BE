import heapq
import json
from typing import Any
import httpx
from pyproj import Geod
from shapely.geometry import shape

from database.models import GeospatialFeature


WGS84_GEOD = Geod(ellps="WGS84")


async def fetch_osm_overpass_features(
    latitude: float,
    longitude: float,
    radius_m: int = 1200,
) -> dict[str, Any]:
    """
    Query OpenStreetMap Overpass API for roads, hospitals, clinics, shelters, and fire stations.
    Handles timeouts and external API failures gracefully.
    IMPORTANT: Roads fetched from OSM are always tagged status='unknown' (never assumed passable).
    """
    radius_m = max(200, min(5000, int(radius_m)))
    query = f"""
    [out:json][timeout:6];
    (
      way["highway"~"primary|secondary|tertiary|residential"](around:{radius_m},{latitude},{longitude});
      node["amenity"~"hospital|clinic|fire_station|shelter"](around:{radius_m},{latitude},{longitude});
      node["social_facility"="shelter"](around:{radius_m},{latitude},{longitude});
    );
    out body;
    >;
    out skel qt;
    """
    overpass_url = "https://overpass-api.de/api/interpreter"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(overpass_url, data={"data": query})
            if resp.status_code != 200:
                return {"ok": False, "error": f"Overpass HTTP {resp.status_code}", "features": []}
            data = resp.json()
    except Exception as exc:
        return {"ok": False, "error": f"Overpass unavailable ({type(exc).__name__})", "features": []}

    elements = data.get("elements", [])
    nodes = {el["id"]: (el["lat"], el["lon"]) for el in elements if el.get("type") == "node" and "lat" in el}
    parsed: list[dict[str, Any]] = []

    for el in elements:
        tags = el.get("tags", {})
        if el.get("type") == "node" and tags:
            amenity = tags.get("amenity") or ("shelter" if tags.get("social_facility") == "shelter" else None)
            if amenity in ("hospital", "clinic", "fire_station", "shelter"):
                parsed.append(
                    {
                        "id": f"osm_node_{el['id']}",
                        "feature_type": amenity,
                        "name": tags.get("name", f"OSM {amenity.title()}"),
                        "status": "unknown",
                        "latitude": el["lat"],
                        "longitude": el["lon"],
                        "geometry": {"type": "Point", "coordinates": [el["lon"], el["lat"]]},
                        "properties": {"osm_tags": tags},
                    }
                )
        elif el.get("type") == "way" and tags.get("highway"):
            coords = [
                [nodes[nid][1], nodes[nid][0]]
                for nid in el.get("nodes", [])
                if nid in nodes
            ]
            if len(coords) >= 2:
                mid = coords[len(coords) // 2]
                parsed.append(
                    {
                        "id": f"osm_way_{el['id']}",
                        "feature_type": "road",
                        "name": tags.get("name", f"OSM {tags.get('highway')} road"),
                        "status": "unknown",  # Never assume an OSM road is passable!
                        "latitude": mid[1],
                        "longitude": mid[0],
                        "geometry": {"type": "LineString", "coordinates": coords},
                        "properties": {"highway": tags.get("highway")},
                    }
                )

    return {"ok": True, "count": len(parsed), "features": parsed[:80]}


def geodesic_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    _, _, dist = WGS84_GEOD.inv(lon1, lat1, lon2, lat2)
    return abs(float(dist))


def evaluate_facilities_and_accessibility(
    features: list[GeospatialFeature],
    detections_coords: list[tuple[float, float]],
) -> dict[str, Any]:
    """
    Compute distances from affected detection centroid(s) / flood zones to critical
    facilities (hospitals, clinics, shelters, fire stations) and evaluate road accessibility.
    Never assumes an OSM road is passable unless explicitly marked passable; 'unknown' or
    'flooded'/'blocked' roads are flagged and excluded from safe routing.
    """
    facilities = []
    roads = []
    flood_zones = []
    buildings = []

    for f in features:
        props = json.loads(f.properties_json or "{}")
        geom = json.loads(f.geometry_json)
        entry = {
            "id": f.id,
            "feature_type": f.feature_type,
            "name": f.name,
            "status": f.status,
            "latitude": f.latitude,
            "longitude": f.longitude,
            "geometry": geom,
            "properties": props,
            "is_demo": f.is_demo,
            "source": f.source,
        }
        if f.feature_type in ("hospital", "clinic", "shelter", "fire_station"):
            facilities.append(entry)
        elif f.feature_type == "road":
            roads.append(entry)
        elif f.feature_type == "flood_zone":
            flood_zones.append(entry)
        elif f.feature_type == "building":
            buildings.append(entry)

    # Determine reference affected centroid from detections or flood zone centroids
    ref_lat, ref_lon = None, None
    if detections_coords:
        ref_lat = sum(c[0] for c in detections_coords) / len(detections_coords)
        ref_lon = sum(c[1] for c in detections_coords) / len(detections_coords)
    elif flood_zones:
        pts = []
        for fz in flood_zones:
            s = shape(fz["geometry"])
            c = s.centroid
            pts.append((c.y, c.x))
        if pts:
            ref_lat = sum(p[0] for p in pts) / len(pts)
            ref_lon = sum(p[1] for p in pts) / len(pts)

    # Check if flood polygons intersect any road segments to flag unverified/flooded roads
    flood_shapes = [shape(fz["geometry"]) for fz in flood_zones]
    road_summary = {"passable": 0, "flooded": 0, "blocked": 0, "unknown": 0}
    evaluated_roads = []

    for rd in roads:
        rd_shape = shape(rd["geometry"])
        effective_status = rd["status"]
        intersects_flood = any(rd_shape.intersects(fs) for fs in flood_shapes)
        if intersects_flood and effective_status == "unknown":
            effective_status = "potentially_flooded"
        if effective_status in road_summary:
            road_summary[effective_status] += 1
        else:
            road_summary["unknown"] += 1
        evaluated_roads.append(
            {
                **rd,
                "effective_status": effective_status,
                "intersects_flood_zone": intersects_flood,
                "passable_verified": effective_status == "passable",
            }
        )

    evaluated_facilities = []
    for fac in facilities:
        dist_m = None
        if ref_lat is not None and ref_lon is not None and fac["latitude"] is not None:
            dist_m = round(geodesic_distance_m(ref_lat, ref_lon, fac["latitude"], fac["longitude"]), 1)
        evaluated_facilities.append(
            {
                **fac,
                "distance_from_incident_m": dist_m,
            }
        )
    evaluated_facilities.sort(key=lambda x: x["distance_from_incident_m"] if x["distance_from_incident_m"] is not None else 1e9)

    return {
        "incident_centroid": {"latitude": ref_lat, "longitude": ref_lon} if ref_lat is not None else None,
        "facilities": evaluated_facilities,
        "roads": evaluated_roads,
        "road_status_summary": road_summary,
        "flood_zones": flood_zones,
        "buildings": buildings,
        "routing_caveat": (
            "Routing and evacuation corridors only consider roads explicitly verified as 'passable'. "
            "Roads with status 'unknown' or intersecting flood zones are excluded from safe dispatch."
        ),
    }


def find_passable_route(
    roads: list[dict[str, Any]],
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
) -> dict[str, Any]:
    """
    Dijkstra shortest-path search exclusively over roads with passable_verified=True.
    Returns explicit failure if no verified passable corridor connects start and destination.
    """
    passable_roads = [r for r in roads if r.get("status") == "passable" or r.get("passable_verified")]
    if not passable_roads:
        return {
            "route_found": False,
            "reason": "No verified passable road segments available in GIS layer.",
            "coordinates": [],
        }

    adj: dict[tuple[float, float], list[tuple[tuple[float, float], float, str]]] = {}
    all_nodes: set[tuple[float, float]] = set()

    for r in passable_roads:
        geom = r["geometry"]
        coords = geom.get("coordinates", [])
        if geom.get("type") != "LineString" or len(coords) < 2:
            continue
        for i in range(len(coords) - 1):
            u = (round(coords[i][1], 5), round(coords[i][0], 5))
            v = (round(coords[i + 1][1], 5), round(coords[i + 1][0], 5))
            d = geodesic_distance_m(u[0], u[1], v[0], v[1])
            adj.setdefault(u, []).append((v, d, r["name"]))
            adj.setdefault(v, []).append((u, d, r["name"]))
            all_nodes.add(u)
            all_nodes.add(v)

    if not all_nodes:
        return {"route_found": False, "reason": "Passable road network graph is empty.", "coordinates": []}

    start_node = min(all_nodes, key=lambda n: geodesic_distance_m(start_lat, start_lon, n[0], n[1]))
    end_node = min(all_nodes, key=lambda n: geodesic_distance_m(end_lat, end_lon, n[0], n[1]))

    dist_map: dict[tuple[float, float], float] = {start_node: 0.0}
    prev: dict[tuple[float, float], tuple[tuple[float, float], str] | None] = {start_node: None}
    pq: list[tuple[float, tuple[float, float]]] = [(0.0, start_node)]

    while pq:
        cur_d, u = heapq.heappop(pq)
        if u == end_node:
            break
        if cur_d > dist_map.get(u, float("inf")):
            continue
        for v, w, road_name in adj.get(u, []):
            nd = cur_d + w
            if nd < dist_map.get(v, float("inf")):
                dist_map[v] = nd
                prev[v] = (u, road_name)
                heapq.heappush(pq, (nd, v))

    if end_node not in dist_map:
        return {
            "route_found": False,
            "reason": "Destination is isolated by flooded/blocked or unverified roads.",
            "coordinates": [],
        }

    path_coords = []
    road_names = []
    cur: tuple[float, float] | None = end_node
    while cur is not None:
        path_coords.append([cur[0], cur[1]])
        step = prev.get(cur)
        if step is None:
            break
        if step[1] not in road_names:
            road_names.append(step[1])
        cur = step[0]
    path_coords.reverse()
    road_names.reverse()

    return {
        "route_found": True,
        "distance_m": round(dist_map[end_node], 1),
        "roads_used": road_names,
        "coordinates": path_coords,
    }
