"""Build the static Seoul safe-return map dataset from official SHP downloads.

Run: python3 -m pip install -r requirements.txt && python3 scripts/build_data.py
"""

from __future__ import annotations

import io
import json
import zipfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import requests
import shapefile


ROOT = Path(__file__).resolve().parents[1]
DOWNLOAD_URL = "https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false"
SOURCES = {
    "routes": ("OA-21695", "7", "https://data.seoul.go.kr/dataList/OA-21695/S/1/datasetView.do"),
    "facilities": ("OA-21696", "10", "https://data.seoul.go.kr/dataList/OA-21696/S/1/datasetView.do"),
}
FACILITY_NAMES = {
    "301": "안심벨", "302": "CCTV", "303": "안내표지판", "304": "노면표기",
    "305": "보안등", "306": "서비스 안내판", "307": "112 위치신고 안내", "308": "기타",
}


def get_shapefile(dataset: str) -> shapefile.Reader:
    dataset_id, sequence, _ = SOURCES[dataset]
    response = requests.post(
        DOWNLOAD_URL,
        data={"infId": dataset_id, "infSeq": "3", "seq": sequence},
        timeout=45,
    )
    response.raise_for_status()
    if not response.content.startswith(b"PK"):
        raise RuntimeError(f"Official download failed for {dataset_id}")
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    files = {name.rsplit(".", 1)[-1].lower(): archive.read(name) for name in archive.namelist()}
    return shapefile.Reader(
        shp=io.BytesIO(files["shp"]),
        shx=io.BytesIO(files["shx"]),
        dbf=io.BytesIO(files["dbf"]),
        encoding="cp949",
    )


def path_parts(shape: shapefile.Shape) -> list[list[list[float]]]:
    offsets = list(shape.parts) + [len(shape.points)]
    return [
        [[round(lon, 6), round(lat, 6)] for lon, lat in shape.points[start:end]]
        for start, end in zip(offsets, offsets[1:])
        if end - start > 1
    ]


def clean_int(value: object) -> int:
    try:
        return int(float(str(value).strip()))
    except (ValueError, TypeError):
        return 0


def main() -> None:
    routes_reader = get_shapefile("routes")
    facilities_reader = get_shapefile("facilities")
    facilities: dict[str, list[list[object]]] = defaultdict(list)
    for item in facilities_reader.iterShapeRecords():
        record = item.record.as_dict()
        route_id = str(record["안심귀갓길"]).strip()
        code = str(record["시설코드"]).strip()
        if route_id and code in FACILITY_NAMES and item.shape.points:
            lon, lat = item.shape.points[0]
            facilities[route_id].append([code, round(lon, 6), round(lat, 6)])

    routes = []
    for item in routes_reader.iterShapeRecords():
        record = item.record.as_dict()
        route_id = str(record["안심귀갓_3"]).strip()
        parts = path_parts(item.shape)
        if not route_id or not parts:
            continue
        routes.append({
            "id": route_id,
            "name": str(record["안심귀갓_4"]).strip() or route_id,
            "gu": str(record["시군구명"]).replace("서울특별시 ", "").strip(),
            "dong": str(record["읍면동명"]).strip(),
            "road": str(record["세부위치"]).strip(),
            "length_m": clean_int(record["길이"]),
            "survey_date": str(record["데이터 기"]).strip(),
            "parts": parts,
            "facilities": facilities.get(route_id, []),
        })
    routes.sort(key=lambda item: (item["gu"], item["dong"], item["name"]))

    payload = {
        "generated_at": date.today().isoformat(),
        "sources": {key: value[2] for key, value in SOURCES.items()},
        "facility_names": FACILITY_NAMES,
        "routes": routes,
    }
    target = ROOT / "data" / "seoul-safe-routes.json"
    target.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    counts = Counter(route["gu"] for route in routes)
    print(f"Wrote {target.relative_to(ROOT)}: {len(routes)} routes, "
          f"{sum(len(route['facilities']) for route in routes)} facilities, "
          f"{len(counts)} districts, {target.stat().st_size / 1024:.0f} KiB")


if __name__ == "__main__":
    main()
