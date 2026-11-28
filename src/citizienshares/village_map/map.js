const shapeKinds = { Point: "site", LineString: "route", Polygon: "area" };
let projects = [];

const categorySelect = document.querySelector("#category");
const categoryPills = document.querySelector("#category-pills");
const instrumentSelect = document.querySelector("#instrument");
const stageSelect = document.querySelector("#offer-stage");
const count = document.querySelector("#count");
const directory = document.querySelector("#project-cards");
const catalogStatus = document.querySelector("#catalog-status");
const mapStatus = document.querySelector("#map-status");
const resetView = document.querySelector("#reset-view");
const mapElement = document.querySelector("#map");
const cards = new Map();
const layers = new Map();
const offerFilters = new Map();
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
  container.append(detailLink);
  if (project.offer_version) {
    const offerLink = makeNode("a", "offer-link", "Read the share offer");
    offerLink.href = path + "/offer?version=" + project.offer_version;
    offerLink.setAttribute("aria-label", "Read the share offer for " + project.name);
    container.append(offerLink);
  }
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", "#icon-" + name);
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}

function createCard(project, category) {
  const item = makeNode("li", "project", "");
  item.dataset.category = category.id;
  const art = makeNode("div", "card-art", "");
  const artIcon = document.getElementById("icon-" + category.id) ? category.id : "pin";
  art.append(icon(artIcon), makeNode("span", "card-category", category.label));

  const body = makeNode("div", "card-body", "");
  const village = makeNode("p", "card-village", project.village);
  village.prepend(icon("pin"));
  const heading = makeNode("h3", "card-heading", "");
  const button = makeNode("button", "project-name", project.name);
  button.type = "button";
  button.id = "card-" + project.id;
  heading.append(button);
  const sentenceEnd = project.detail.indexOf(". ") + 1;
  const summary = makeNode("p", "card-summary", sentenceEnd ? project.detail.slice(0, sentenceEnd) : project.detail);

  const detail = makeNode("div", "project-detail", "");
  detail.id = project.id + "-detail";
  detail.hidden = true;
  if (sentenceEnd) detail.append(makeNode("p", "", project.detail.slice(sentenceEnd).trim()));
  const mapLink = makeNode("a", "card-map-link", "Show on village map");
  mapLink.href = "#map";
  mapLink.setAttribute("aria-label", "Show " + project.name + " on the village map");
  detail.append(mapLink);
  button.setAttribute("aria-controls", detail.id);
  button.setAttribute("aria-expanded", "false");
  button.addEventListener("click", () => selectProject(selectedId === project.id ? null : project.id));

  const offerTerms = makeNode("dl", "card-terms", "");
  offerTerms.hidden = true;
  const links = makeNode("div", "card-links", "");
  addProjectLinks(links, project);
  body.append(village, heading, summary, detail, offerTerms, links);
  item.append(art, body);
  directory.append(item);
  cards.set(project.id, { item, button, detail, offerTerms });
}

function setUpCategories(categories) {
  for (const category of categories) {
    categorySelect.add(new Option(category.label, category.id));
  }
  for (const option of categorySelect.options) {
    const pill = makeNode("button", "category-pill", option.label);
    pill.type = "button";
    pill.value = option.value;
    pill.setAttribute("aria-pressed", "false");
    pill.addEventListener("click", () => {
      categorySelect.value = categorySelect.value === option.value ? "all" : option.value;
      showProjects();
    });
    categoryPills.append(pill);
  }
}

async function displayOfferTerms() {
  try {
    const [offers, { formatDate, formatEuros, formatMinimum }] = await Promise.all([
      readCatalogFile("/api/v1/offers"), import("./offer-format.js"),
    ]);
    const current = new Map(offers.map(offer => [offer.project_id, offer]));
    const published = projects.filter(project => project.offer_version);
    const records = await Promise.all(published.map(async project => {
      let offer = current.get(project.id);
      if (offer?.version !== project.offer_version) {
        // A revision may have appeared between the catalog and collection requests.
        const path = "/api/v1/projects/" + encodeURIComponent(project.id) + "/offer/versions/";
        offer = await readCatalogFile(path + project.offer_version);
      }
      if (offer.project_id !== project.id || offer.version !== project.offer_version || offer.currency !== "EUR") {
        throw new Error("Unexpected offer record");
      }
      return offer;
    }));
    const today = new Date().toISOString().slice(0, 10);
    const instruments = new Set();
    for (const offer of records) {
      let stage = "current";
      if (offer.closes_on < today) stage = "past";
      else if (offer.published_on > today) stage = "upcoming";
      offerFilters.set(offer.project_id, { instrument: offer.share_class, stage });
      instruments.add(offer.share_class);
      const card = cards.get(offer.project_id);
      const facts = [
        ["Issuer", offer.issuer], ["Closing date", formatDate(offer.closes_on)],
        ["Minimum subscription", formatMinimum(offer)], ["Capital target", formatEuros(offer.target_minor)],
      ];
      for (const [label, value] of facts) {
        const term = document.createElement("div");
        term.append(makeNode("dt", "", label), makeNode("dd", "", value));
        card.offerTerms.append(term);
      }
      card.offerTerms.hidden = false;
    }
    for (const name of [...instruments].sort()) instrumentSelect.add(new Option(name, name));
    instrumentSelect.disabled = instruments.size === 0;
    stageSelect.disabled = false;
    instrumentSelect.addEventListener("change", showProjects);
    stageSelect.addEventListener("change", showProjects);
  } catch {
    document.getElementById("offer-filter-status").textContent =
      "Offer terms could not be loaded. You can still browse projects and open their offers.";
  }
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
    card.item.classList.toggle("selected-card", active);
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
  group?.clearLayers();
  const selected = categorySelect.value;
  for (const pill of categoryPills.children) {
    pill.setAttribute("aria-pressed", String(pill.value === selected));
  }
  let total = 0;
  for (const project of projects) {
    const offer = offerFilters.get(project.id);
    const visible = (selected === "all" || project.category === selected) &&
      (matchingVillages === null || matchingVillages.has(project.village)) &&
      (!instrumentSelect.value || instrumentSelect.value === offer?.instrument) &&
      (!stageSelect.value || stageSelect.value === (offer?.stage ?? "proposal"));
    cards.get(project.id).item.hidden = !visible;
    if (visible) {
      total++;
      if (group) group.addLayer(layers.get(project.id));
    }
  }
  count.textContent = total + (total === 1 ? " project" : " projects");
  catalogStatus.hidden = total > 0;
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
  input.placeholder = "Enter a village name";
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
    layer.on("click", () => selectProject(project.id));
    const popup = makeNode("div", "map-card-popup", "");
    popup.append(makeNode("strong", "", project.name));
    addProjectLinks(popup, project);
    const cardLink = makeNode("a", "offer-link", "Show project card");
    cardLink.href = "#card-" + project.id;
    popup.append(cardLink);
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

  setUpCategories(categories);
  const categoryById = new Map(categories.map(category => [category.id, category]));
  // Begin with one project per sector so the first row shows the range of village proposals.
  const firstInCategory = categories.map(category => projects.find(project => project.category === category.id)).filter(Boolean);
  const ordered = new Set([...firstInCategory, ...projects]);
  for (const project of ordered) createCard(project, categoryById.get(project.category));
  if (window.L) {
    initialiseMap();
  } else {
    showStatus("The map is unavailable. Explore the projects in the directory.");
  }
  categorySelect.disabled = false;
  categorySelect.addEventListener("change", showProjects);
  initialiseVillageSearch();
  showProjects();
  displayOfferTerms();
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
