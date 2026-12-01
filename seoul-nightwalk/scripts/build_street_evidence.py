"""Join public night-walk evidence to real Seoul street centre lines.

The source CSVs and OSM extract are downloaded outside the web bundle. Run
``python3 scripts/build_street_evidence.py`` to regenerate the static files.
This is a map of *observed evidence*, not a prediction of personal safety.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import osmium
import requests
from pyproj import Transformer
from shapely.geometry import LineString, Point, shape
from shapely.ops import substring, transform
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[1]
OSM_URL = "https://tiles.osm.kr/download/seoul-non-military.osm.pbf"
BOUNDARY_URL = "https://raw.githubusercontent.com/KnellBalm/kr-admin-geojson/main/emd.geojson"
LAMP_DATASET = ("15107934", "uddi:20b10130-21ed-43f3-8e58-b8692fb8a2ff")
SIGNAL_DATASET = ("15124272", "uddi:4da4045d-49f8-4da6-bfda-eaabcbe13711")
HOTSPOT_URL = "https://opendata.koroad.or.kr/api/down/pedstriansdown.jsp"
TO_METERS = Transformer.from_crs(4326, 5186, always_xy=True).transform
TO_WGS84 = Transformer.from_crs(5186, 4326, always_xy=True).transform
WALKABLE = {
    "residential", "living_street", "footway", "pedestrian", "path", "steps",
    "service", "unclassified", "tertiary", "secondary", "primary", "track",
}
TYPE_NAMES = {
    "footway": "보행로", "pedestrian": "보행자도로", "path": "산책로", "steps": "계단길",
    "residential": "주택가 길", "living_street": "생활도로", "service": "진입로",
    "unclassified": "도로", "tertiary": "도로", "secondary": "큰길", "primary": "큰길",
    "track": "오솔길",
}
CODE_INDEX = {"302": 0, "301": 1, "305": 2}


def download_portal_csv(dataset: tuple[str, str], cache: Path) -> Path:
    pk, detail = dataset
    target = cache / f"data-go-{pk}.csv"
    if target.exists():
        return target
    session = requests.Session()
    page = f"https://www.data.go.kr/data/{pk}/fileData.do"
    session.get(page, timeout=30).raise_for_status()
    response = session.post(
        "https://www.data.go.kr/tcs/dss/selectFileDataDownload.do",
        data={"publicDataDetailPk": detail, "publicDataPk": pk,
              "atchFileId": "", "fileDetailSn": "1", "publicDataTyCode": "PR0051"},
        headers={"Referer": page, "X-Requested-With": "XMLHttpRequest"}, timeout=30,
    )
    response.raise_for_status()
    result = response.json()
    if not result.get("status"):
        raise RuntimeError(f"공공데이터포털 {pk} 다운로드 준비 실패: {result.get('error')}")
    info = result["dataSetFileDetailInfo"]
    response = session.get(
        "https://www.data.go.kr/cmm/cmm/fileDownload.do",
        params={"atchFileId": result["atchFileId"], "fileDetailSn": result["fileDetailSn"],
                "dataNm": info.get("dataNm") or info["publicDataSj"]},
        headers={"Referer": page}, timeout=60,
    )
    response.raise_for_status()
    if len(response.content) < 1000:
        raise RuntimeError(f"공공데이터포털 {pk} 파일이 비어 있습니다")
    target.write_bytes(response.content)
    return target


def download_file(url: str, target: Path) -> Path:
    if target.exists():
        return target
    response = requests.get(url, timeout=90)
    response.raise_for_status()
    target.write_bytes(response.content)
    return target


def load_boundaries(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    features = [f for f in data["features"] if f["properties"].get("CTPRVN_CD") == "11"]
    geometries = [transform(TO_METERS, shape(f["geometry"])) for f in features]
    return features, geometries, STRtree(geometries)


def line_parts(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "LineString":
        return [geometry]
    if hasattr(geometry, "geoms"):
        return [line for part in geometry.geoms for line in line_parts(part)]
    return []


class StreetCollector(osmium.SimpleHandler):
    def __init__(self, features, polygons, polygon_tree):
        super().__init__()
        self.features = features
        self.polygons = polygons
        self.polygon_tree = polygon_tree
        self.by_dong = defaultdict(list)
        self.lines = []
        self.entries = []

    def way(self, way):
        kind = way.tags.get("highway")
        if kind not in WALKABLE:
            return
        if way.tags.get("foot") in {"no", "private"} or way.tags.get("access") in {"no", "private"}:
            return
        if way.tags.get("motorroad") == "yes":
            return
        if kind == "service" and way.tags.get("service") in {"driveway", "parking_aisle"}:
            return
        try:
            points = [(node.lon, node.lat) for node in way.nodes if node.location.valid()]
            if len(points) < 2:
                return
            line = transform(TO_METERS, LineString(points))
        except (ValueError, RuntimeError):
            return
        if line.length < 15:
            return
        name = way.tags.get("name:ko") or way.tags.get("name") or TYPE_NAMES[kind]
        for polygon_index in self.polygon_tree.query(line):
            polygon_index = int(polygon_index)
            polygon = self.polygons[polygon_index]
            if not polygon.intersects(line):
                continue
            code = self.features[polygon_index]["properties"]["EMD_CD"]
            for fragment in line_parts(line.intersection(polygon)):
                if fragment.length < 15:
                    continue
                chunks = math.ceil(fragment.length / 100)
                for chunk in range(chunks):
                    piece = substring(fragment, chunk * fragment.length / chunks,
                                      (chunk + 1) * fragment.length / chunks)
                    if piece.length < 12:
                        continue
                    simplified = piece.simplify(1.1, preserve_topology=False)
                    coords = [[round(lon, 6), round(lat, 6)] for lon, lat in
                              transform(TO_WGS84, simplified).coords]
                    if len(coords) < 2 or coords[0] == coords[-1]:
                        continue
                    entry = {
                        "id": f"w{way.id}-{code}-{len(self.by_dong[code])}",
                        "road": name, "kind": kind, "length_m": round(piece.length),
                        "parts": [coords], "counts": [0, 0, 0, 0, 0],
                        "official": False, "accident": 0,
                    }
                    self.by_dong[code].append(entry)
                    self.entries.append(entry)
                    self.lines.append(piece)


def assign_point(tree, lines, entries, x, y, count_index, max_distance):
    if not (math.isfinite(x) and math.isfinite(y)):
        return False
    point = Point(x, y)
    index = int(tree.nearest(point))
    if lines[index].distance(point) <= max_distance:
        entries[index]["counts"][count_index] += 1
        return True
    return False


def read_csv(path: Path):
    try:
        content = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        content = path.read_text(encoding="cp949")
    yield from csv.DictReader(content.splitlines())


def add_public_facilities(tree, collector):
    routes = json.loads((ROOT / "data/seoul-safe-routes.json").read_text(encoding="utf-8"))["routes"]
    seen = set()
    matched = Counter()
    for route in routes:
        for code, lon, lat in route["facilities"]:
            if code not in CODE_INDEX:
                continue
            key = (code, round(lon, 6), round(lat, 6))
            if key in seen:
                continue
            seen.add(key)
            x, y = TO_METERS(lon, lat)
            if assign_point(tree, collector.lines, collector.entries, x, y, CODE_INDEX[code], 32):
                matched[code] += 1
    print("안심귀갓길 시설 연결", dict(matched))


def add_lamps(tree, collector, path):
    matched = 0
    for row in read_csv(path):
        try:
            x, y = TO_METERS(float(row["경도"]), float(row["위도"]))
            matched += assign_point(tree, collector.lines, collector.entries, x, y, 3, 35)
        except (ValueError, KeyError):
            pass
    print("가로등 연결", matched)


def add_signals(tree, collector, path):
    matched = 0
    seen = set()
    for row in read_csv(path):
        try:
            x, y = float(row["X좌표"]), float(row["Y좌표"])
            if (x, y) in seen:
                continue
            seen.add((x, y))
            matched += assign_point(tree, collector.lines, collector.entries, x, y, 4, 30)
        except (ValueError, KeyError):
            pass
    print("보행등 연결", matched)


def add_official_routes(tree, collector):
    routes = json.loads((ROOT / "data/seoul-map-routes.json").read_text(encoding="utf-8"))["routes"]
    marked = set()
    for route in routes:
        for part in route["parts"]:
            line = transform(TO_METERS, LineString(part))
            area = line.buffer(14)
            for index in tree.query(area):
                index = int(index)
                piece = collector.lines[index]
                if piece.intersection(area).length >= min(18, piece.length * .55):
                    collector.entries[index]["official"] = True
                    marked.add(index)
    print("공식 안심귀갓길과 겹치는 도로 조각", len(marked))


def add_hotspots(tree, collector, path):
    rows = [row for row in read_csv(path)
            if row["시도시군구명"].startswith("서울") and row["사고다발지id"].startswith("2026")]
    affected = set()
    for row in rows:
        polygon = transform(TO_METERS, shape(json.loads(row["다발지역폴리곤"])))
        accidents = int(row["사고건수"])
        for index in tree.query(polygon):
            index = int(index)
            if collector.lines[index].intersects(polygon):
                collector.entries[index]["accident"] = max(
                    collector.entries[index]["accident"], accidents)
                affected.add(index)
    print("2026 보행자 사고다발지", len(rows), "곳, 겹치는 도로 조각", len(affected))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--osm-file", type=Path, help="이미 받은 서울 OSM PBF")
    parser.add_argument("--cache", type=Path, default=Path(tempfile.gettempdir()) / "seoul-nightwalk-sources")
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    osm_file = args.osm_file or download_file(OSM_URL, args.cache / "seoul-non-military.osm.pbf")
    boundary_file = download_file(BOUNDARY_URL, args.cache / "emd.geojson")
    lamp_file = download_portal_csv(LAMP_DATASET, args.cache)
    signal_file = download_portal_csv(SIGNAL_DATASET, args.cache)
    hotspot_file = download_file(HOTSPOT_URL, args.cache / "koroad-pedestrian-hotspots.csv")

    features, polygons, polygon_tree = load_boundaries(boundary_file)
    collector = StreetCollector(features, polygons, polygon_tree)
    collector.apply_file(str(osm_file), locations=True)
    print("서울 도로 조각", len(collector.entries), "법정동", len(collector.by_dong))
    tree = STRtree(collector.lines)
    add_public_facilities(tree, collector)
    add_lamps(tree, collector, lamp_file)
    add_signals(tree, collector, signal_file)
    add_official_routes(tree, collector)
    add_hotspots(tree, collector, hotspot_file)

    target_dir = ROOT / "data/street-evidence"
    target_dir.mkdir(parents=True, exist_ok=True)
    locations = []
    boundaries = {}
    for feature in features:
        props = feature["properties"]
        code = props["EMD_CD"]
        gu, dong = props["SGG_NM"], props["EMD_KOR_NM"]
        key = f"{gu}/{dong}"
        streets = [entry for entry in collector.by_dong[code]
                   if entry["official"] or entry["accident"] or any(entry["counts"])]
        if not streets:
            continue
        streets.sort(key=lambda entry: entry["id"])
        (target_dir / f"{code}.json").write_text(
            json.dumps({"segments": streets}, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        boundaries[key] = feature["geometry"]
        locations.append({"key": key, "gu": gu, "dong": dong, "file": f"{code}.json",
                          "count": len(streets),
                          "official": sum(entry["official"] for entry in streets),
                          "hotspot": sum(entry["accident"] > 0 for entry in streets)})
    locations.sort(key=lambda item: (-item["count"], item["gu"], item["dong"]))
    (ROOT / "data/seoul-dong-boundaries.json").write_text(
        json.dumps(boundaries, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (ROOT / "data/street-index.json").write_text(
        json.dumps({"locations": locations, "hotspot_id_year": 2026}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    print("출력", len(locations), "법정동, 증거 있는 도로 조각", sum(x["count"] for x in locations))


if __name__ == "__main__":
    main()
