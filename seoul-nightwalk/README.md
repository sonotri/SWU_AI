# 달빛 귀갓길 — 서울시 안심 귀갓길 지도

서울의 법정동을 고르면 실제 도로 위에 야간 보행 관련 공공데이터를 색으로 보여주는 모바일 웹앱입니다. 선택한 동만 보이도록 경계 밖을 가립니다. 처음에는 근거가 모인 부분을 확대하고, **동 전체 보기**로 경계 전체를 확인할 수 있습니다.

| 동네 선택 | 확대된 길 | 동 전체 |
| --- | --- | --- |
| ![동네 검색 화면](docs/selection.png) | ![모바일 지도 화면](docs/preview.png) | ![동 전체 지도](docs/dong-only.png) |

## 실행과 배포

```bash
python3 -m http.server 8000
```

`http://localhost:8000`에서 열 수 있습니다. `index.html`을 직접 열면 브라우저가 JSON을 읽지 못할 수 있습니다. GitHub Pages에는 이 폴더의 내용을 저장소 루트에 올리고 **Settings → Pages → Deploy from a branch → main → / (root)**를 선택하면 됩니다. 서버나 API 키 없이 정적 파일로 동작합니다. 실제 바탕 지도 타일은 사용자의 브라우저가 OpenStreetMap에서 불러옵니다.

## 표시 범위와 색

현재 데이터로 **25개 자치구, 439개 법정동, 24,649개 도로 조각**에 위치 근거가 있습니다. 서울시 지정 안심귀갓길만 그리던 이전 버전은 183개 동, 388개 표시 구간이었습니다. 실제 OpenStreetMap 도로 중심선을 법정동 경계로 자르고 약 100m 단위로 나눠 시설과 사고다발지역을 연결했습니다. 동네 목록의 숫자는 공식 안심귀갓길 수가 아니라 **근거가 연결된 도로 조각 수**입니다. 색이 없는 길은 데이터가 없거나 연결되지 않은 길이며, 안전하거나 위험하다고 판정한 길이 아닙니다.

- **연한 초록 → 진한 초록:** CCTV, 안심벨, 보안등, 가로등, 보행등, 공식 안심귀갓길과 겹침을 합친 **시설 근거 점수**가 커집니다. CCTV 3점, 안심벨 2점, 보안등 1.5점, 가로등 1점, 보행등 0.5점, 공식 길 1.5점입니다. 점수 구간은 0~2, 2~4, 4~8, 8 이상입니다. 시설 하나만 있어도 연한 초록으로 표시합니다.
- **연한 분홍 → 진한 분홍:** 2026년 자료 ID의 **보행자 교통사고 다발지역**과 겹치는 도로 조각입니다. 해당 다발지역 사고건수 7~8, 9~10, 11~13, 14건 이상 순으로 진해집니다. 그 길에서 그 사고가 발생했다는 뜻은 아닙니다. 시설 근거와 사고다발지역이 둘 다 있으면 분홍색을 먼저 표시하고 상세 정보에 두 근거를 모두 보여줍니다.
- **노란 네모(노원구만):** 스마트보안등의 2026년 5월 4~8일 기록 중 기기별 마지막 측정값이 `불량여부=1`인 위치 72곳입니다. 점검을 받지 않은 시설이나 현재 고장난 시설을 뜻하지 않습니다. 도로의 초록·분홍 점수에는 반영하지 않았습니다.

동을 고르면 **2025년 그 자치구 전체의 5대 범죄 발생 건수**도 별도로 볼 수 있습니다. 경찰청의 지역별 통계에서 살인(기수·미수 등), 강도, 강간·강제추행 등, 절도, 폭력을 합한 값입니다. 선택한 동 또는 도로의 범죄 건수가 아니며, 도로 색 점수와 안전 순위에 사용하지 않습니다. 단순 발생 건수여서 인구나 유동인구로 나눈 발생률도 아닙니다.

시설 위치는 가장 가까운 도로 중심선 하나에 연결했습니다. 허용 거리는 안심귀갓길 시설 32m, 가로등 35m, 보행등 30m입니다. 실제 도로 양쪽 보도, 건널목 접근성, CCTV 촬영 방향, 조명의 현재 점등 상태를 반영한 경로 추천은 아닙니다. 도로 중심선에 시설을 연결한 결과이므로 현장 위치와 다를 수 있습니다. **초록색이 개인의 안전을 보증하지 않고, 분홍색이 범죄 위험을 뜻하지 않습니다.**

지도에서 길을 누르면 시설별 연결 건수와 사고다발지역 겹침을 봅니다. 아래 목록은 근거가 큰 28구간만 요약하지만 지도에는 해당 동의 모든 근거 있는 구간이 표시됩니다. 키패드 **+ / −**와 일반 키보드 **+ / −**, 지도 버튼으로 확대·축소할 수 있습니다.

## 사용한 데이터

| 자료 | 활용 | 출처 |
| --- | --- | --- |
| 서울시 안심귀갓길 경로 | 공식 지정 길과 겹침 | [서울 열린데이터광장 OA-21695](https://data.seoul.go.kr/dataList/OA-21695/S/1/datasetView.do) |
| 서울시 안심귀갓길 안전시설물 | CCTV, 안심벨, 보안등 위치 | [서울 열린데이터광장 OA-21696](https://data.seoul.go.kr/dataList/OA-21696/S/1/datasetView.do) |
| 서울특별시 가로등 위치 정보 | 가로등 위치, 2022-11-08 파일 | [공공데이터포털 15107934](https://www.data.go.kr/data/15107934/fileData.do) |
| 서울특별시 보행등 위치좌표 현황 | 보행등 위치, 2022-12-23 파일 | [공공데이터포털 15124272](https://www.data.go.kr/data/15124272/fileData.do) |
| 한국도로교통공단 보행자 교통사고 다발지역 | 2026 자료 ID의 다발지역 폴리곤과 사고건수 | [한국도로교통공단 CSV](https://opendata.koroad.or.kr/api/selectPedstriansDataSet.do) |
| 경찰청 범죄 발생 지역별 통계 | 2025년 서울 25개 자치구의 5대 범죄 발생 건수, 길 색과 별도 표시 | [공공데이터포털 3074462](https://www.data.go.kr/data/3074462/fileData.do) |
| 노원구 스마트보안등(IoT) 측정정보 | 2026-05-04~08 기기별 마지막 불량 신호 72곳의 위치 | [서울 열린데이터광장 OA-15972](https://data.seoul.go.kr/dataList/OA-15972/S/1/datasetView.do) |
| OpenStreetMap 서울 추출본 | 실제 도로 중심선 및 바탕 지도 | [OSM Korea 추출본](https://tiles.osm.kr/download/) · [ODbL](https://www.openstreetmap.org/copyright) |
| 서울 법정동 경계 | 동별 자르기 및 지도 가림 | [국가공간정보포털 기반 가공 자료](https://github.com/KnellBalm/kr-admin-geojson) |

아이디어 PDF에 있던 [서울시 자치구 CCTV 설치현황](https://data.seoul.go.kr/dataList/OA-21097/S/1/datasetView.do)은 구별 집계여서 개별 도로 위치에 연결하지 않았습니다. 대신 안심귀갓길 안전시설물의 CCTV 좌표를 썼습니다. [범죄주의구간 API](https://www.safemap.go.kr/opna/data/dataViewRenew.do?objtId=205)는 현재 데이터 제공 준비 중으로 안내되어 있어 범죄 발생 구간을 표시하지 않았습니다. [서울시 5대 범죄 발생현황 통계](https://data.seoul.go.kr/dataList/OA-759/S/1/datasetView.do)는 구별 값도 경찰관서 주소지 기준이어서 선택한 동의 발생 빈도로 사용할 수 없습니다. 이에 별도 경찰청 2025년 지역별 통계의 자치구 집계를 사용했습니다. [가로등 점소등 시간](https://data.seoul.go.kr/dataList/OA-22308/S/1/datasetView.do)은 개별 가로등의 실시간 점등 상태가 아니므로 시간대별 밝기 판정에 쓰지 않았습니다. 노원구 스마트보안등 자료는 고장 **관측** 데이터이며 시설 **점검 이력**이 아닙니다. 공개 CSV는 2026년 5월 8일 측정까지만 있어 현재 상태로 표현하지 않았습니다.

## 재생성과 구조

웹앱은 가공된 `data/`의 JSON만 읽습니다. 처음부터 다시 만들 때는 Python 의존성을 설치한 뒤 아래 순서로 실행합니다.

```bash
python3 -m pip install -r requirements.txt
python3 scripts/build_data.py
python3 scripts/build_boundaries.py
python3 scripts/build_street_evidence.py
python3 scripts/build_crime_context.py
python3 scripts/build_nowon_smart_light_history.py
```

도로 스크립트는 서울 OSM PBF, 법정동 경계, 가로등·보행등 CSV, 보행자 사고다발지역 CSV를 임시 캐시에 다운로드하고 `data/street-index.json`, `data/street-evidence/*.json`, `data/seoul-dong-boundaries.json`을 생성합니다. 이미 받은 OSM 파일이 있다면 `--osm-file /path/to/seoul.osm.pbf`를 사용할 수 있습니다. 원본 자료가 갱신되면 결과도 달라질 수 있습니다.

노원구 스크립트는 서울 열린데이터광장의 `NOWON_SMART_LIGHT_2026.05.04-05.10.csv`를 받아 기기별 마지막 관측만 남기고 법정동 경계와 연결해 `data/nowon-smart-light-history.json`을 만듭니다. 원본 CSV는 `scripts/.cache/`에 저장되며 Git에는 포함하지 않습니다. 파일 이름은 5월 10일까지지만 CSV의 마지막 실제 관측은 5월 8일입니다.

범죄 스크립트는 경찰청의 2025년 지역별 CSV에서 서울 25개 자치구 열과 5대 범죄에 해당하는 행만 골라 `data/seoul-2025-crime-by-gu.json`을 만듭니다. 도로 위치와 결합하지 않습니다.

```text
seoul-nightwalk/
├── index.html, styles.css, app.js     모바일 정적 웹앱
├── data/street-index.json             동네 목록과 건수
├── data/street-evidence/*.json        동별 도로 구간과 연결 근거
├── data/seoul-dong-boundaries.json    표시할 동 경계
├── data/nowon-smart-light-history.json 노원구 보안등 과거 불량 신호
├── data/seoul-2025-crime-by-gu.json  구 전체 범죄 발생 통계
├── data/seoul-safe-routes.json        서울시 공식 원본 가공 자료
├── data/seoul-map-routes.json         공식 경로의 동별 구간
├── scripts/                         데이터 재생성 코드
├── assets/                          고양이와 글꼴
├── vendor/leaflet/                  지도 라이브러리
└── docs/                            화면 이미지
```

Leaflet 1.9.4는 [BSD 2-Clause](vendor/leaflet/LICENSE), Nanum Gothic과 Galmuri는 각 글꼴 폴더의 OFL, OpenStreetMap 데이터는 ODbL을 따릅니다.

## 수업 보고서와의 관계

이 웹앱은 해결 아이디어의 시제품입니다. 보고서의 분석 질문·차트·발견·AI 사용 기록은 실제 분석에 맞춰 별도로 작성해야 합니다. 시설 위치와 사고다발지역의 겹침만으로 범죄 위험이나 실제 귀갓길 안전을 결론 내릴 수 없습니다.
