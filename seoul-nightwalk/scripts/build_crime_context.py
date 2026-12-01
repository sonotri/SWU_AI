"""Extract 2025 police crime counts for Seoul boroughs as context only.

The source has borough columns, not incident coordinates or legal-dong counts.
The output must not be joined to individual streets or used as a route score.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
PAGE = "https://www.data.go.kr/data/3074462/fileData.do"
PK = "3074462"
DETAIL = "uddi:c8238237-68dd-485b-a6ac-9d6981b48871"
CACHE = ROOT / "scripts/.cache/police-crime-by-region-2025.csv"
OUTPUT = ROOT / "data/seoul-2025-crime-by-gu.json"
SEXUAL_CRIME_ROWS = {"강간", "유사강간", "강제추행", "기타 강간/강제추행등"}


def download() -> None:
    if CACHE.exists():
        return
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.get(PAGE, timeout=30).raise_for_status()
    response = session.post(
        "https://www.data.go.kr/tcs/dss/selectFileDataDownload.do",
        data={"publicDataDetailPk": DETAIL, "publicDataPk": PK, "atchFileId": "",
              "fileDetailSn": "1", "publicDataTyCode": "PR0051"},
        headers={"Referer": PAGE, "X-Requested-With": "XMLHttpRequest"}, timeout=30,
    )
    response.raise_for_status()
    result = response.json()
    if not result.get("status"):
        raise RuntimeError("경찰청 범죄 지역별 파일 다운로드를 준비할 수 없습니다")
    detail = result["dataSetFileDetailInfo"]
    response = session.get(
        "https://www.data.go.kr/cmm/cmm/fileDownload.do",
        params={"atchFileId": result["atchFileId"], "fileDetailSn": result["fileDetailSn"],
                "dataNm": detail.get("dataNm") or detail["publicDataSj"]},
        headers={"Referer": PAGE}, timeout=60,
    )
    response.raise_for_status()
    if len(response.content) < 1000:
        raise RuntimeError("경찰청 범죄 지역별 파일이 비어 있습니다")
    CACHE.write_bytes(response.content)


def build() -> None:
    download()
    with CACHE.open(encoding="cp949", newline="") as handle:
        rows = list(csv.DictReader(handle))
    boroughs = [column for column in rows[0] if column.startswith("서울 ")]
    if len(boroughs) != 25:
        raise RuntimeError(f"서울 자치구 25개가 아닌 {len(boroughs)}개를 찾았습니다")

    output = {}
    for column in boroughs:
        counts = {"murder": 0, "robbery": 0, "sexual": 0, "theft": 0, "violence": 0}
        for row in rows:
            major, minor = row["범죄대분류"], row["범죄중분류"]
            category = None
            if minor.startswith("살인"):
                category = "murder"
            elif minor == "강도":
                category = "robbery"
            elif minor in SEXUAL_CRIME_ROWS:
                category = "sexual"
            elif major == "절도범죄":
                category = "theft"
            elif major == "폭력범죄":
                category = "violence"
            if category:
                counts[category] += int(row[column])
        counts["total"] = sum(counts.values())
        output[column.removeprefix("서울 ")] = counts
    payload = {
        "year": 2025,
        "source": PAGE,
        "unit": "자치구 전체 발생 건수; 동 또는 길의 발생 위치가 아님",
        "categories": {"murder": "살인", "robbery": "강도", "sexual": "강간·강제추행 등",
                       "theft": "절도", "violence": "폭력"},
        "boroughs": output,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("서울 자치구", len(output), "곳, 노원구", output["노원구"])


if __name__ == "__main__":
    build()
