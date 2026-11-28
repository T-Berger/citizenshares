const shapeKinds = { Point: "site", LineString: "route", Polygon: "area" };
let projects = [];

const categorySelect = document.querySelector("#category");
const categorySections = new Map();
const count = document.querySelector("#count");
const directory = document.querySelector("#projects");
const catalogStatus = document.querySelector("#catalog-status");
const mapStatus = document.querySelector("#map-status");
const resetView = document.querySelector("#reset-view");
const mapElement = document.querySelector("#map");
const cards = new Map();
const layers = new Map();
let matchingVillages = null;
let map;
let group;
let selectedId = null;

function makeNode(tag, className, text) {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}

function addProjectLinks(container, project) {
  const path = "/projects/" + encodeURIComponent(project.id);
  const detailLink = makeNode("a", "offer-link", "View project details");
  detailLink.href = path;
  detailLink.setAttribute("aria-label", "View project details for " + project.name);
  container.append(document.createElement("br"), detailLink);
  if (project.offer_version) {
    const offerLink = makeNode("a", "offer-link", "Read the share offer");
    offerLink.href = path + "/offer";
    offerLink.setAttribute("aria-label", "Read the share offer for " + project.name);
    container.append(document.createElement("br"), offerLink);
  }
}

function createCard(project, list) {
  const item = makeNode("li", "project", "");
  const button = document.createElement("button");
  button.type = "button";
  const key = makeNode("span", "key key-" + shapeKinds[project.geometry.type], "");
  key.setAttribute("aria-hidden", "true");
  const label = document.createElement("span");
  label.append(makeNode("span", "project-name", project.name), makeNode("span", "project-type", project.shape));
  button.append(key, label);

  const detail = makeNode("p", "project-detail", project.detail);
  addProjectLinks(detail, project);
  detail.id = project.id + "-detail";
  detail.hidden = true;
  button.setAttribute("aria-controls", detail.id);
  button.setAttribute("aria-expanded", "false");
  button.addEventListener("click", () => selectProject(selectedId === project.id ? null : project.id));
  item.append(button, detail);
  list.append(item);
  cards.set(project.id, { item, button, detail });
}

function createCategorySection(category) {
  const section = makeNode("section", "project-group", "");
  const heading = makeNode("h3", "", category.label);
  heading.id = "category-" + category.id + "-title";
  section.setAttribute("aria-labelledby", heading.id);
  section.dataset.category = category.id;
  section.append(heading);

  const members = projects.filter(project => project.category === category.id);
  if (members.length) {
    const list = document.createElement("ul");
    list.setAttribute("role", "list");
    for (const project of members) createCard(project, list);
    section.append(list);
  } else {
    section.append(makeNode("p", "empty-category", "There are no project ideas in this category yet."));
  }
  directory.append(section);
  categorySections.set(category.id, section);
  categorySelect.add(new Option(category.label, category.id));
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
  map?.closePopup();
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

function showProjects() {
  directory.scrollTop = 0;
  group?.clearLayers();
  const selected = categorySelect.value;
  const visibleCategories = new Set();
  let total = 0;
  for (const project of projects) {
    const visible = (selected === "all" || project.category === selected) &&
      (matchingVillages === null || matchingVillages.has(project.village));
    cards.get(project.id).item.hidden = !visible;
    if (visible) {
      visibleCategories.add(project.category);
      total++;
      if (group) group.addLayer(layers.get(project.id));
    }
  }
  for (const [id, section] of categorySections) {
    section.hidden = (selected !== "all" && id !== selected) ||
      (matchingVillages !== null && !visibleCategories.has(id));
  }
  count.textContent = total + (total === 1 ? " project" : " projects");
  catalogStatus.hidden = total > 0 || matchingVillages === null;
  catalogStatus.textContent = catalogStatus.hidden ? "" : "No projects match these filters.";
  selectProject(null);
}

function initialiseVillageSearch() {
  const control = document.querySelector("#village-control");
  const clear = document.querySelector("#clear-village");
  const villages = [...new Set(projects.map(project => project.village))].sort();

  function suggestions(query) {
    const needle = query.trim().toLowerCase();
    return villages.filter(village => village.toLowerCase().includes(needle));
  }

  function applySearch(value, confirmed = false) {
    matchingVillages = value.trim() ? new Set(confirmed ? [value] : suggestions(value)) : null;
    clear.hidden = !value;
    showProjects();
  }

  if (window.accessibleAutocomplete) {
    control.replaceChildren();
    window.accessibleAutocomplete({
      element: control,
      id: "village",
      confirmOnBlur: false,
      showNoOptionsFound: false,
      source: (query, populate) => populate(suggestions(query)),
      onConfirm: village => applySearch(village, true),
      // The component expects HTML for options. Display catalog names as plain text.
      templates: { suggestion: village => makeNode("span", "", village).innerHTML },
    });
  }

  const input = control.querySelector("#village");
  input.addEventListener("input", () => applySearch(input.value));
  clear.addEventListener("click", () => {
    input.value = "";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.focus();
  });
  document.querySelector("#village-search").hidden = false;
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

  // Keep sites and routes selectable wherever a service area overlaps them.
  for (const [kind, order] of [["area", 400], ["route", 410], ["site", 420]]) {
    map.createPane(kind).style.zIndex = order;
  }
  const styles = getComputedStyle(document.documentElement);
  for (const project of projects) {
    const kind = shapeKinds[project.geometry.type];
    const color = styles.getPropertyValue("--" + kind).trim();
    const layer = L.geoJSON(project.geometry, {
      pane: kind,
      style: kind === "site" ? undefined : {
        color,
        weight: kind === "route" ? 6 : 3,
        dashArray: kind === "route" ? "11 7" : null,
        fillOpacity: 0.25,
      },
      pointToLayer: (_, latlng) => L.circleMarker(latlng, {
        pane: kind, radius: 11, color: "#fffdf6", weight: 3, fillColor: color, fillOpacity: 1,
      }),
    }).getLayers()[0];
    layer.bindTooltip(document.createTextNode(project.name), { className: "project-tip", direction: "top" });
    layer.on("click", () => {
      selectProject(project.id);
      const card = cards.get(project.id).item.getBoundingClientRect();
      const list = directory.getBoundingClientRect();
      if (card.top < list.top) directory.scrollTop += card.top - list.top;
      else if (card.bottom > list.bottom) directory.scrollTop += card.bottom - list.bottom;
    });
    const popup = document.createElement("div");
    popup.append(makeNode("strong", "", project.name));
    addProjectLinks(popup, project);
    layer.bindPopup(popup);
    layer.on("popupopen", () => layer.closeTooltip());
    layers.set(project.id, layer);
  }
  resetView.hidden = false;
  resetView.addEventListener("click", () => selectProject(null));
}

async function readCatalogFile(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error("Catalog request failed");
  return response.json();
}

function hasText(value) {
  return typeof value === "string" && value.trim().length > 0;
}

async function start() {
  let categories;
  try {
    const [catalog, taxonomy] = await Promise.all([
      readCatalogFile("./projects.json"),
      readCatalogFile("./categories.json"),
    ]);
    if (!Array.isArray(taxonomy) || !taxonomy.every(category =>
      category && hasText(category.id) && category.id !== "all" && hasText(category.label)
    )) throw new Error("Invalid category catalog");

    const categoryIds = new Set(taxonomy.map(category => category.id));
    if (categoryIds.size !== taxonomy.length || !Array.isArray(catalog) || !catalog.every(project =>
      project && categoryIds.has(project.category) && Object.hasOwn(shapeKinds, project.geometry?.type) &&
      [project.id, project.name, project.village, project.shape, project.detail].every(hasText)
    )) throw new Error("Invalid project catalog");
    if (new Set(catalog.map(project => project.id)).size !== catalog.length) {
      throw new Error("Duplicate project ID");
    }
    categories = taxonomy;
    projects = catalog;
  } catch {
    catalogStatus.textContent = "The project directory could not be loaded. Reload the page to try again.";
    catalogStatus.hidden = false;
    showStatus("Project locations are unavailable.");
    return;
  }

  if (projects.length === 0) {
    catalogStatus.textContent = "There are no projects to display.";
    catalogStatus.hidden = false;
    count.textContent = "0 projects";
    return;
  }

  categories.forEach(createCategorySection);
  if (window.L) {
    initialiseMap();
  } else {
    showStatus("The map is unavailable. Explore the projects in the directory.");
  }
  categorySelect.disabled = false;
  categorySelect.addEventListener("change", showProjects);
  initialiseVillageSearch();
  showProjects();
}

start();

window.addEventListener("pageshow", async () => {
  const link = document.getElementById("resident-access");
  try {
    const response = await fetch("/api/v1/account", { cache: "no-store" });
    if (!response.ok) throw new Error();
    link.textContent = (await response.json()).user ? "My account" : "Sign in";
  } catch {
    link.textContent = "My account";
  }
});
