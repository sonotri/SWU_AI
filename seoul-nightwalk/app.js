"use strict";

const DATA_URL = "./data/street-index.json";
const BOUNDARY_URL = "./data/seoul-dong-boundaries.json";
const STREET_URL = "./data/street-evidence/";
const SMART_LIGHT_URL = "./data/nowon-smart-light-history.json";
const CRIME_CONTEXT_URL = "./data/seoul-2025-crime-by-gu.json";
const COLORS = {
  support: ["#b9f5d5", "#77e9b5", "#36d995", "#0fc67d"],
  accident: ["#ffd1df", "#ff9fbe", "#f76b9e", "#e64282"],
};
const KIND_NAMES = {footway: "보행로", pedestrian: "보행자도로", path: "산책로", steps: "계단길", residential: "주택가 길", living_street: "생활도로", service: "진입로", tertiary: "도로", secondary: "큰길", primary: "큰길"};
const ui = {
  chooser: document.querySelector("#chooser"),
  app: document.querySelector("#app-view"),
  search: document.querySelector("#dong-search"),
  clear: document.querySelector("#clear-search"),
  results: document.querySelector("#dong-results"),
  suggestTitle: document.querySelector("#suggest-title"),
  suggestCount: document.querySelector("#suggest-count"),
  changeDong: document.querySelector("#change-dong"),
  currentDong: document.querySelector("#current-dong"),
  routeTotal: document.querySelector("#route-total"),
  summary: document.querySelector("#summary"),
  sensorLegend: document.querySelector("#sensor-legend"),
  sensorNote: document.querySelector("#sensor-note"),
  crimeContext: document.querySelector("#crime-context"),
  crimeSummary: document.querySelector("#crime-summary"),
  crimeDetails: document.querySelector("#crime-details"),
  list: document.querySelector("#route-list"),
  fitAll: document.querySelector("#fit-all"),
  mapBadge: document.querySelector(".top-overlay span:last-child"),
};
const state = {
  data: null,
  boundaries: null,
  smartLightHistory: null,
  crimeByGu: null,
  locations: [],
  location: null,
  routes: [],
  selectedRoute: null,
  choiceToken: 0,
  map: null,
  tiles: null,
  layers: [],
  bounds: null,
  dongBounds: null,
  mask: null,
  boundaryLine: null,
  sensorMarkers: [],
};

const koreanCompare = (a, b) => a.localeCompare(b, "ko");
const formatNumber = n => Number(n || 0).toLocaleString("ko-KR");

function supportScore(route) {
  const [cctv, bell, securityLight, streetLight, signal] = route.counts;
  return cctv * 3 + bell * 2 + securityLight * 1.5 + streetLight + signal * .5 + Number(route.official) * 1.5;
}

function classify(route) {
  return route.accident > 0 ? "accident" : "support";
}

function colorFor(route) {
  const value = route.accident > 0 ? route.accident : supportScore(route);
  const level = route.accident > 0
    ? (value >= 14 ? 3 : value >= 11 ? 2 : value >= 9 ? 1 : 0)
    : (value >= 8 ? 3 : value >= 4 ? 2 : value >= 2 ? 1 : 0);
  return COLORS[classify(route)][level];
}

function setData(data) {
  state.data = data;
  state.locations = data.locations.sort((a, b) =>
    b.count - a.count || koreanCompare(a.gu + a.dong, b.gu + b.dong));
  renderLocations();
}

function renderLocations() {
  const query = ui.search.value.trim().replace(/\s+/g, "").toLowerCase();
  const matches = state.locations.filter(location =>
    !query || (location.gu + location.dong).replace(/\s+/g, "").toLowerCase().includes(query));
  const visible = matches.slice(0, query ? 30 : 10);
  ui.suggestTitle.textContent = query ? "검색 결과" : "표시 구간이 많은 동네";
  ui.suggestCount.textContent = `${matches.length}곳`;
  ui.clear.hidden = !query;
  ui.results.replaceChildren();
  if (!matches.length) {
    const empty = document.createElement("p");
    empty.className = "empty-results";
    empty.textContent = "해당 동을 찾지 못했어요. 자치구나 동 이름을 다시 입력해 주세요.";
    ui.results.append(empty);
    return;
  }
  for (const location of visible) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "dong-item";
    button.setAttribute("role", "listitem");
    const name = document.createElement("span");
    const title = document.createElement("strong");
    title.textContent = `${location.gu} ${location.dong}`;
    const description = document.createElement("small");
    description.textContent = `근거가 있는 도로 구간 ${formatNumber(location.count)}개`;
    name.append(title, description);
    const star = document.createElement("span");
    star.className = "item-star";
    star.setAttribute("aria-hidden", "true");
    star.textContent = "✦";
    button.append(name, star);
    button.addEventListener("click", () => chooseLocation(location));
    ui.results.append(button);
  }
  if (matches.length > visible.length) {
    const note = document.createElement("p");
    note.className = "empty-results";
    note.textContent = "검색 결과가 더 있어요. 동 이름을 조금 더 입력해 주세요.";
    ui.results.append(note);
  }
}

function initMap() {
  if (state.map) return;
  state.map = L.map("map", {
    zoomControl: false,
    attributionControl: false,
    minZoom: 10,
    maxZoom: 19,
    scrollWheelZoom: false,
    tap: true,
    preferCanvas: true,
  });
  state.tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    minZoom: 10,
    tileSize: 512,
    zoomOffset: -1,
    updateWhenIdle: true,
    keepBuffer: 1,
  }).addTo(state.map);
  L.control.zoom({position: "topright", zoomInTitle: "확대 · 키패드 +", zoomOutTitle: "축소 · 키패드 −"}).addTo(state.map);
  state.tiles.on("tileerror", () => { ui.mapBadge.textContent = "지도 타일 연결을 확인해 주세요"; });
  state.tiles.on("tileload", () => { ui.mapBadge.textContent = state.location ? `${state.location.dong}만 보기` : "실제 도로 지도"; });
}

function latLngParts(route) {
  return route.parts.map(part => part.map(([lon, lat]) => [lat, lon]));
}

function fitPadding() {
  if (window.matchMedia("(min-width: 820px)").matches) {
    return {paddingTopLeft: [26, 30], paddingBottomRight: [410, 30], maxZoom: 18};
  }
  const sheet = document.querySelector(".sheet").getBoundingClientRect();
  return {paddingTopLeft: [22, 65], paddingBottomRight: [22, sheet.height + 20], maxZoom: 18};
}

function fitAllRoutes() {
  if (!state.map || !state.dongBounds?.isValid()) return;
  state.selectedRoute = null;
  renderRouteList();
  styleLayers();
  state.map.fitBounds(state.dongBounds, {...fitPadding(), maxZoom: 16});
}

function styleLayers() {
  for (const entry of state.layers) {
    const active = state.selectedRoute?.id === entry.route.id;
    entry.outline.setStyle({weight: active ? 11 : 8, opacity: active ? 1 : .85});
    entry.line.setStyle({weight: active ? 7 : 5, opacity: active ? 1 : .88});
    if (active) { entry.outline.bringToFront(); entry.line.bringToFront(); }
  }
}

function exteriorRings(geometry) {
  const polygons = geometry.type === "MultiPolygon" ? geometry.coordinates : [geometry.coordinates];
  return polygons.map(polygon => polygon[0].map(([lon, lat]) => [lat, lon]));
}

function showDongBoundary() {
  if (state.mask) state.map.removeLayer(state.mask);
  if (state.boundaryLine) state.map.removeLayer(state.boundaryLine);
  const geometry = state.boundaries[state.location.key];
  const rings = exteriorRings(geometry);
  const outer = [[35, 124], [35, 130], [40, 130], [40, 124]];
  state.mask = L.polygon([outer, ...rings], {
    stroke: false, fillColor: "#101528", fillOpacity: 1, interactive: false,
  }).addTo(state.map);
  state.boundaryLine = L.geoJSON({type: "Feature", geometry}, {
    style: {color: "#ffc1ec", weight: 3, dashArray: "6 5", opacity: .96, fill: false, interactive: false},
  }).addTo(state.map);
  state.dongBounds = state.boundaryLine.getBounds();
}

function showRoutes() {
  for (const marker of state.sensorMarkers) state.map.removeLayer(marker);
  state.sensorMarkers = [];
  for (const entry of state.layers) {
    state.map.removeLayer(entry.line);
    state.map.removeLayer(entry.outline);
  }
  state.layers = [];
  state.bounds = L.latLngBounds([]);
  showDongBoundary();
  for (const route of state.routes) {
    const parts = latLngParts(route);
    const outline = L.polyline(parts, {color: "#16132d", weight: 8, opacity: .85, interactive: false, lineCap: "square"}).addTo(state.map);
    const line = L.polyline(parts, {color: colorFor(route), weight: 5, opacity: .88, lineCap: "square"}).addTo(state.map);
    line.on("click", () => selectRoute(route));
    state.layers.push({route, outline, line});
    state.bounds.extend(line.getBounds());
  }
  for (const [lon, lat, observedAt] of state.smartLightHistory?.dongs[state.location.key] || []) {
    const marker = L.marker([lat, lon], {
      icon: L.divIcon({className: "sensor-marker", html: "<span></span>", iconSize: [17, 17], iconAnchor: [8, 8]}),
      zIndexOffset: 500,
      title: "2026년 5월 보안등 불량 기록",
    }).addTo(state.map);
    const date = observedAt.slice(0, 16).replace("T", " ");
    const popup = document.createElement("div");
    const heading = document.createElement("strong");
    heading.textContent = "보안등 불량 기록";
    const reading = document.createElement("p");
    reading.textContent = `${date} 마지막 측정에서 불량(1)`;
    const caveat = document.createElement("p");
    caveat.textContent = "현재 상태는 확인되지 않았어요.";
    popup.append(heading, reading, caveat);
    marker.bindPopup(popup);
    state.sensorMarkers.push(marker);
  }
  renderRouteList();
  state.map.fitBounds(state.dongBounds, {...fitPadding(), maxZoom: 16});
  const focusRoutes = state.routes.some(route => route.accident) ? state.routes.filter(route => route.accident) : state.routes;
  const midpoints = focusRoutes.map(route => {
    const part = route.parts[0];
    return [(part[0][1] + part.at(-1)[1]) / 2, (part[0][0] + part.at(-1)[0]) / 2];
  });
  const middle = values => [...values].sort((a, b) => a - b)[Math.floor(values.length / 2)];
  const center = [middle(midpoints.map(point => point[0])), middle(midpoints.map(point => point[1]))];
  const zoom = Math.min(17, Math.max(15, state.map.getZoom() + 1));
  state.map.setView(center, zoom, {animate: false});
  if (window.matchMedia("(min-width: 820px)").matches) {
    state.map.panBy([195, 0], {animate: false});
  } else {
    state.map.panBy([0, document.querySelector(".sheet").getBoundingClientRect().height / 2], {animate: false});
  }
}

async function chooseLocation(location) {
  const choice = ++state.choiceToken;
  ui.suggestTitle.textContent = `${location.dong} 길 정보를 불러오는 중…`;
  let payload;
  try {
    const response = await fetch(`${STREET_URL}${location.file}`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    payload = await response.json();
    if (!Array.isArray(payload.segments)) throw new Error("도로 구간 데이터가 없습니다.");
  } catch (error) {
    ui.suggestTitle.textContent = "길 정보를 불러오지 못했어요";
    console.error(error);
    return;
  }
  if (choice !== state.choiceToken) return;
  state.location = location;
  state.routes = payload.segments.sort((a, b) =>
    b.accident - a.accident || supportScore(b) - supportScore(a) || koreanCompare(a.road, b.road));
  state.selectedRoute = null;
  ui.currentDong.textContent = `${location.gu} ${location.dong}`;
  ui.mapBadge.textContent = `${location.dong}만 보기`;
  ui.routeTotal.textContent = `${formatNumber(state.routes.length)}구간`;
  const cautionCount = state.routes.filter(route => route.accident > 0).length;
  ui.summary.textContent = `시설 근거 ${formatNumber(state.routes.length - cautionCount)}구간 · 보행사고 다발지와 겹침 ${formatNumber(cautionCount)}구간`;
  const crime = state.crimeByGu.boroughs[location.gu];
  ui.crimeContext.open = false;
  ui.crimeSummary.textContent = `2025년 ${location.gu} 5대 범죄 ${formatNumber(crime.total)}건 · 구 전체`;
  ui.crimeDetails.textContent = `살인 ${formatNumber(crime.murder)}건 · 강도 ${formatNumber(crime.robbery)}건 · 강간·강제추행 등 ${formatNumber(crime.sexual)}건 · 절도 ${formatNumber(crime.theft)}건 · 폭력 ${formatNumber(crime.violence)}건`;
  const observations = state.smartLightHistory?.dongs[location.key] || [];
  ui.sensorLegend.hidden = location.gu !== "노원구";
  ui.sensorNote.hidden = location.gu !== "노원구";
  if (location.gu === "노원구") {
    ui.sensorNote.textContent = `2026년 5월 4~8일 보안등 불량 기록 ${observations.length}개 · 현재 고장 여부 아님`;
  }
  ui.list.replaceChildren();
  ui.chooser.hidden = true;
  ui.app.hidden = false;
  initMap();
  requestAnimationFrame(() => {
    state.map.invalidateSize();
    showRoutes();
  });
}

function renderRouteList() {
  ui.list.replaceChildren();
  const caution = state.routes.filter(route => route.accident > 0).slice(0, 14);
  const support = state.routes.filter(route => !route.accident)
    .sort((a, b) => supportScore(b) - supportScore(a)).slice(0, 14);
  const visible = [...caution, ...support];
  if (state.selectedRoute && !visible.some(route => route.id === state.selectedRoute.id)) {
    visible.unshift(state.selectedRoute);
  }
  for (const route of visible) {
    const selected = state.selectedRoute?.id === route.id;
    const category = classify(route);
    const card = document.createElement("button");
    card.type = "button";
    card.className = "route-item";
    card.setAttribute("aria-pressed", String(selected));
    const main = document.createElement("span");
    main.className = "route-main";
    const title = document.createElement("strong");
    title.textContent = route.road || route.name;
    const tag = document.createElement("span");
    tag.className = `route-tag ${category}`;
    tag.textContent = category === "support" ? "시설 근거" : "보행사고 주의";
    main.append(title, tag);
    const mini = document.createElement("span");
    mini.className = "route-mini";
    mini.textContent = `${KIND_NAMES[route.kind] || "도로"} · 약 ${formatNumber(route.length_m)}m · ${category === "accident" ? `다발지역 사고 ${route.accident}건` : `근거 점수 ${supportScore(route).toFixed(1)}`}`;
    card.append(main, mini);
    if (selected) {
      const [cctv, bell, securityLight, streetLight, signal] = route.counts;
      const details = document.createElement("span");
      details.className = "route-expanded";
      details.textContent = `CCTV ${cctv} · 안심벨 ${bell} · 보안등 ${securityLight} · 가로등 ${streetLight} · 보행등 ${signal}${route.official ? " · 공식 안심귀갓길과 겹침" : ""}${route.accident ? ` · 보행자 사고다발지 ${route.accident}건` : ""}. 시설의 현재 작동 상태와 실제 길의 안전은 확인되지 않았어요.`;
      card.append(details);
    }
    card.addEventListener("click", () => selectRoute(route));
    ui.list.append(card);
  }
  if (state.routes.length > 28) {
    const note = document.createElement("p");
    note.className = "route-list-note";
    note.textContent = `지도에는 ${formatNumber(state.routes.length)}구간을 모두 표시했어요. 목록은 근거가 큰 28구간만 보여줍니다. 지도 위의 다른 길을 눌러 세부 정보를 확인하세요.`;
    ui.list.append(note);
  }
}

function selectRoute(route) {
  state.selectedRoute = route;
  renderRouteList();
  styleLayers();
  const selected = state.layers.find(entry => entry.route.id === route.id);
  if (selected) state.map.fitBounds(selected.line.getBounds(), fitPadding());
  const activeCard = ui.list.querySelector('[aria-pressed="true"]');
  activeCard?.scrollIntoView({block: "nearest", inline: "nearest"});
}

function backToChooser() {
  ui.app.hidden = true;
  ui.chooser.hidden = false;
  renderLocations();
  ui.search.focus();
}

function handleMapZoomKey(event) {
  if (ui.app.hidden || !state.map || event.ctrlKey || event.altKey || event.metaKey) return;
  const target = event.target;
  if (target instanceof Element && target.closest("input, textarea, select, [contenteditable='true']")) return;
  const zoomIn = event.code === "NumpadAdd" || event.key === "+";
  const zoomOut = event.code === "NumpadSubtract" || event.key === "-";
  if (!zoomIn && !zoomOut) return;
  event.preventDefault();
  event.stopPropagation();
  state.map.stop();
  state.map.setZoom(state.map.getZoom() + (zoomIn ? 1 : -1), {animate: false});
}

function bindEvents() {
  ui.search.addEventListener("input", renderLocations);
  ui.search.addEventListener("keydown", event => {
    if (event.key === "Enter") {
      event.preventDefault();
      ui.results.querySelector(".dong-item")?.click();
    }
  });
  ui.clear.addEventListener("click", () => { ui.search.value = ""; renderLocations(); ui.search.focus(); });
  ui.changeDong.addEventListener("click", backToChooser);
  ui.fitAll.addEventListener("click", fitAllRoutes);
  document.addEventListener("keydown", handleMapZoomKey, true);
  window.addEventListener("resize", () => {
    if (!ui.app.hidden && state.map) state.map.invalidateSize();
  });
}

async function start() {
  bindEvents();
  try {
    if (!window.L) throw new Error("지도 라이브러리를 불러오지 못했습니다.");
    const [routesResponse, boundariesResponse, smartLightResponse, crimeResponse] = await Promise.all([fetch(DATA_URL), fetch(BOUNDARY_URL), fetch(SMART_LIGHT_URL), fetch(CRIME_CONTEXT_URL)]);
    if (!routesResponse.ok || !boundariesResponse.ok || !smartLightResponse.ok || !crimeResponse.ok) throw new Error(`HTTP ${routesResponse.status}/${boundariesResponse.status}/${smartLightResponse.status}/${crimeResponse.status}`);
    const [data, boundaries, smartLightHistory, crimeByGu] = await Promise.all([routesResponse.json(), boundariesResponse.json(), smartLightResponse.json(), crimeResponse.json()]);
    if (!Array.isArray(data.locations) || data.locations.length === 0) throw new Error("도로 데이터가 비어 있습니다.");
    state.boundaries = boundaries;
    state.smartLightHistory = smartLightHistory;
    state.crimeByGu = crimeByGu;
    setData(data);
  } catch (error) {
    ui.results.replaceChildren();
    const message = document.createElement("p");
    message.className = "empty-results";
    message.textContent = `데이터를 불러오지 못했어요. 잠시 후 새로고침해 주세요. (${error.message})`;
    ui.results.append(message);
    console.error(error);
  }
}

start();
