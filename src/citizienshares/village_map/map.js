// All projects and geometries are fictional. GeoJSON positions are [longitude, latitude].
const projects = [
  {
    id: "mill-roof",
    sector: "solar",
    name: "Mill roof solar",
    shape: "Installation site",
    detail: "A village company would sell electricity from a shared rooftop array. Roof repairs or lower generation could reduce its income.",
    geometry: { type: "Point", coordinates: [12.81817, 52.0125] },
  },
  {
    id: "heat-loop",
    sector: "heating",
    name: "Village heat loop",
    shape: "Proposed pipe route",
    detail: "Insulated pipes would bring shared heat to nearby buildings. The business would depend on enough households connecting.",
    geometry: {
      type: "LineString",
      coordinates: [[12.81947, 52.01375], [12.81945, 52.01279], [12.81930, 52.01193], [12.81930, 52.01154], [12.82145, 52.01148], [12.82153, 52.01054]],
    },
  },
  {
    id: "fieldlink",
    sector: "broadband",
    name: "Fieldlink broadband",
    shape: "Proposed service area",
    detail: "A local operator would connect homes within this area to fibre. Subscription income would depend on how many neighbors sign up.",
    geometry: {
      type: "Polygon",
      coordinates: [[[12.8200, 52.0107], [12.8218, 52.0103], [12.8240, 52.0091], [12.8230, 52.0084], [12.8194, 52.0093], [12.8200, 52.0107]]],
    },
  },
];

const sector = document.querySelector("#sector");
const count = document.querySelector("#count");
const directory = document.querySelector("#projects");
const mapStatus = document.querySelector("#map-status");
const resetView = document.querySelector("#reset-view");
const mapElement = document.querySelector("#map");
const cards = new Map();
const layers = new Map();
let map;
let group;
let selectedId = null;

function makeNode(tag, className, text) {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}

function createCard(project) {
  const item = makeNode("li", "project", "");
  const button = document.createElement("button");
  button.type = "button";
  const key = makeNode("span", "key key-" + project.sector, "");
  key.setAttribute("aria-hidden", "true");
  const label = document.createElement("span");
  label.append(makeNode("span", "project-name", project.name), makeNode("span", "project-type", project.shape));
  button.append(key, label);

  const detail = makeNode("p", "project-detail", project.detail);
  detail.id = project.id + "-detail";
  detail.hidden = true;
  button.setAttribute("aria-controls", detail.id);
  button.setAttribute("aria-expanded", "false");
  button.addEventListener("click", () => selectProject(selectedId === project.id ? null : project.id));
  item.append(button, detail);
  directory.append(item);
  cards.set(project.id, { item, button, detail });
}

function fitVisible() {
  if (map) {
    const bounds = group.getBounds();
    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [35, 35], maxZoom: 16, animate: false });
    }
  }
}

function selectProject(id) {
  selectedId = id;
  for (const [projectId, card] of cards) {
    const active = projectId === id;
    card.button.setAttribute("aria-expanded", String(active));
    card.detail.hidden = !active;
    if (!active) layers.get(projectId)?.closeTooltip();
  }

  const layer = layers.get(id);
  if (layer) {
    const bounds = L.featureGroup([layer]).getBounds();
    map.fitBounds(bounds, { padding: [45, 45], maxZoom: 17, animate: false });
    layer.openTooltip();
  } else {
    fitVisible();
  }
}

function showSector() {
  group?.clearLayers();
  const visible = projects.filter(project => sector.value === "all" || project.sector === sector.value);
  for (const project of projects) {
    cards.get(project.id).item.hidden = !visible.includes(project);
  }
  for (const project of visible) {
    if (group) group.addLayer(layers.get(project.id));
  }
  count.textContent = visible.length + (visible.length === 1 ? " project" : " projects");
  selectProject(null);
}

function showStatus(message) {
  mapStatus.textContent = message;
  mapStatus.hidden = !message;
}

function initialiseMap() {
  map = L.map(mapElement, { minZoom: 3, maxZoom: 19, scrollWheelZoom: false });
  group = L.featureGroup().addTo(map);
  const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
  }).addTo(map);
  tiles.on("tileerror", event => {
    event.tile.classList.add("unavailable");
    showStatus("Some street map tiles are unavailable. Project shapes remain visible.");
  });
  tiles.on("load", () => {
    if (!mapElement.querySelector(".leaflet-tile.unavailable")) showStatus("");
  });
  L.control.scale({ imperial: false }).addTo(map);

  const styles = getComputedStyle(document.documentElement);
  for (const project of projects) {
    const color = styles.getPropertyValue("--" + project.sector).trim();
    const layer = L.geoJSON(project.geometry, {
      style: project.geometry.type === "Point" ? undefined : {
        color,
        weight: project.sector === "heating" ? 6 : 3,
        dashArray: project.sector === "heating" ? "11 7" : null,
        fillOpacity: 0.25,
      },
      pointToLayer: (_, latlng) => L.circleMarker(latlng, {
        radius: 11, color: "#fffdf6", weight: 3, fillColor: color, fillOpacity: 1,
      }),
    }).getLayers()[0];
    layer.bindTooltip(project.name, { className: "project-tip", direction: "top" });
    layer.on("click", () => selectProject(project.id));
    layers.set(project.id, layer);
  }
  resetView.hidden = false;
  resetView.addEventListener("click", () => selectProject(null));
}

projects.forEach(createCard);
if (window.L) {
  initialiseMap();
} else {
  showStatus("The map is unavailable. Explore the projects in the directory.");
}
sector.addEventListener("change", showSector);
showSector();
