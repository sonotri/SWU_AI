"""Build dong-clipped display routes from public legal-dong boundaries.

The source route file is preserved unchanged. This derived file splits routes
crossing legal-dong boundaries so the browser never draws another dong's part.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import requests
from shapely.geometry import LineString, MultiLineString, Point, shape
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[1]
BOUNDARY_URL = "https://raw.githubusercontent.com/KnellBalm/kr-admin-geojson/main/emd.geojson"
MIN_SEGMENT_METERS = 20


def lines_from_geometry(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "LineString":
        return [geometry]
    if hasattr(geometry, "geoms"):
        return [line for part in geometry.geoms for line in lines_from_geometry(part)]
    return []


def rounded_parts(geometry):
    parts = []
    for line in lines_from_geometry(geometry):
        points = [[round(lon, 6), round(lat, 6)] for lon, lat in line.coords]
        if len(points) > 1 and len({tuple(point) for point in points}) > 1:
            parts.append(points)
    return parts


def main() -> None:
    routes = json.loads((ROOT / "data/seoul-safe-routes.json").read_text(encoding="utf-8"))["routes"]
    response = requests.get(BOUNDARY_URL, timeout=60)
    response.raise_for_status()
    features = [
        feature for feature in response.json()["features"]
        if feature["properties"].get("CTPRVN_CD") == "11"
    ]
    polygons = [shape(feature["geometry"]) for feature in features]
    tree = STRtree(polygons)
    boundaries = {}
    display_routes = []
    segment_counts = Counter()

    for route in routes:
        lines = [LineString(part) for part in route["parts"] if len(part) > 1]
        source_line = lines[0] if len(lines) == 1 else MultiLineString(lines)
        for index in tree.query(source_line):
            index = int(index)
            polygon = polygons[index]
            clipped = source_line.intersection(polygon)
            length_m = route["length_m"] * clipped.length / max(source_line.length, 1e-12)
            if length_m < MIN_SEGMENT_METERS:
                continue
            parts = rounded_parts(clipped)
            if not parts:
                continue
            properties = features[index]["properties"]
            gu, dong = properties["SGG_NM"], properties["EMD_KOR_NM"]
            key = f"{gu}/{dong}"
            boundaries[key] = features[index]["geometry"]
            facilities = [
                point for point in route["facilities"]
                if polygon.covers(Point(point[1], point[2]))
            ]
            display_routes.append({
                "id": f"{route['id']}@{properties['EMD_CD']}",
                "source_id": route["id"],
                "name": route["name"],
                "gu": gu,
                "dong": dong,
                "source_gu": route["gu"],
                "source_dong": route["dong"],
                "road": route["road"],
                "length_m": round(length_m),
                "survey_date": route["survey_date"],
                "parts": parts,
                "facilities": facilities,
            })
            segment_counts[route["id"]] += 1

    missing = {route["id"] for route in routes} - segment_counts.keys()
    if missing:
        raise RuntimeError(f"Routes with no dong segment: {sorted(missing)}")
    display_routes.sort(key=lambda route: (route["gu"], route["dong"], route["road"], route["id"]))
    boundary_target = ROOT / "data/seoul-dong-boundaries.json"
    route_target = ROOT / "data/seoul-map-routes.json"
    boundary_target.write_text(json.dumps(boundaries, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    route_target.write_text(json.dumps({"routes": display_routes}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(
        f"Wrote {len(display_routes)} dong-clipped segments from {len(routes)} official routes "
        f"across {len(boundaries)} legal dongs"
    )


if __name__ == "__main__":
    main()
