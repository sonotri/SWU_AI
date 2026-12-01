"""Extract the last recorded May 2026 fault flag per Nowon smart lamp.

The Seoul portal stopped publishing these measurements after 2026-05-08.
This historical observation must never be presented as a live fault report.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

import requests
from shapely.geometry import Point, shape


ROOT = Path(__file__).resolve().parents[1]
SOURCE_PAGE = "https://data.seoul.go.kr/dataList/OA-15972/S/1/datasetView.do?tab=A"
DOWNLOAD_URL = "https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false"
CACHE = ROOT / "scripts/.cache/nowon-smart-light-2026-05-04_10.csv"
OUTPUT = ROOT / "data/nowon-smart-light-history.json"


def download() -> None:
    if CACHE.exists():
        return
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.get(SOURCE_PAGE, timeout=30).raise_for_status()
    response = session.post(
        DOWNLOAD_URL,
        data={"infId": "OA-15972", "infSeq": "3", "seq": "20260518", "seqNo": ""},
        headers={"Referer": SOURCE_PAGE}, timeout=90,
    )
    response.raise_for_status()
    if len(response.content) < 1000 or not response.content.startswith(b"\xb1\xe2\xb0\xfc"):
        raise RuntimeError("노원구 스마트보안등 CSV 다운로드를 확인할 수 없습니다")
    CACHE.write_bytes(response.content)


def build() -> None:
    download()
    latest = {}
    with CACHE.open(encoding="cp949", newline="") as handle:
        for row in csv.DictReader(handle):
            serial = row.get("시리얼")
            timestamp = row.get("등록일자")
            if not serial or not timestamp:
                continue
            if serial not in latest or timestamp > latest[serial]["등록일자"]:
                latest[serial] = row

    boundaries = json.loads((ROOT / "data/seoul-dong-boundaries.json").read_text(encoding="utf-8"))
    nowon = [(key, shape(geometry)) for key, geometry in boundaries.items()
             if key.startswith("노원구/")]
    by_dong = {key: [] for key, _ in nowon}
    skipped = Counter()
    for row in latest.values():
        if row["불량여부(정상:0, 불량:1)"] != "1":
            continue
        try:
            lon, lat = float(row["경도"]), float(row["위도"])
        except ValueError:
            skipped["좌표 오류"] += 1
            continue
        if not (126.9 < lon < 127.2 and 37.5 < lat < 37.8):
            skipped["서울 밖 좌표"] += 1
            continue
        point = Point(lon, lat)
        for key, polygon in nowon:
            if polygon.covers(point):
                by_dong[key].append([round(lon, 6), round(lat, 6), row["등록일자"]])
                break
        else:
            skipped["노원구 법정동 밖"] += 1

    payload = {
        "source": SOURCE_PAGE,
        "observation_period": "2026-05-04~2026-05-08",
        "meaning": "주간 파일에서 기기별 마지막 측정의 불량여부가 1인 시설; 현재 상태가 아님",
        "dongs": {key: points for key, points in by_dong.items() if points},
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("기기", len(latest), "마지막 측정 불량", sum(map(len, by_dong.values())), "제외", dict(skipped))
    print("동별", {key: len(points) for key, points in by_dong.items() if points})


if __name__ == "__main__":
    build()
