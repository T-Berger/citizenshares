const shapeKinds = { Point: "site", LineString: "route", Polygon: "area" };
let projects = [];

const documentedOnly = document.getElementById("documented-only");
const countrySelect = document.querySelector("#country");
const regionSelect = document.querySelector("#region");
const categorySelect = document.querySelector("#category");
const categoryPills = document.querySelector("#category-pills");
const filterCount = document.getElementById("filter-count");
const instrumentSelect = document.querySelector("#instrument");
const stageSelect = document.querySelector("#offer-stage");
const count = document.querySelector("#count");
const directory = document.querySelector("#project-cards");
const catalogStatus = document.querySelector("#catalog-status");
const clearEmptySearch = document.querySelector("#clear-empty-search");
const mapStatus = document.querySelector("#map-status");
const resetView = document.querySelector("#reset-view");
const searchArea = document.querySelector("#search-map-area");
const mapSearchHint = document.querySelector("#map-search-hint");
const clearArea = document.querySelector("#clear-map-area");
const mapElement = document.querySelector("#map");
const cards = new Map();
const layers = new Map();
const offerFilters = new Map();
const budgetSelect = document.querySelector("#budget");
const sortSelect = document.querySelector("#sort");
budgetSelect.disabled = true;
const mobile = window.matchMedia("(max-width: 760px)");
let searchText = "";
let recommended = [];
let accountUser;
let savedProjects = new Set();
let map;
let group;
let selectedId = null;
let areaIds = null;
let searchedMapBounds = null;
let fitOnReveal = false;

function makeNode(tag, className, text) {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}

function locationLabel(project) {
  return [project.village, project.region, project.country].filter(Boolean).join(", ");
}

function searchNames(project) {
  return [project.name, project.village, project.region, project.country].filter(Boolean);
}

function searchKey(text) {
  return (text || "").trim().normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase();
}

function matchesCountry(project) {
  return !countrySelect.value || searchKey(project.country) === countrySelect.value;
}

function matchesLocation(project) {
  return matchesCountry(project) && (!regionSelect.value || searchKey(project.region) === regionSelect.value);
}

function searchTerms(value) {
  const text = searchKey(value);
  return text.match(/[\p{L}\p{N}]+/gu) || (text ? [text] : []);
}

function matchesSearch(names, terms) {
  const text = searchKey(names.join(" "));
  return terms.every(term => text.includes(term));
}

function projectStatus(project, offerLabel = "Practice offer") {
  if (project.source === "public_reference") return "Documented project · no CitizenShares offer";
  if (project.offer_version) {
    return project.source === "concept" && project.submitted_by
      ? "Project concept · " + offerLabel : offerLabel;
  }
  return project.source === "resident" ? "Resident proposal" : "Project concept";
}

function createFundingPanel(project, category) {
  const offer = offerFilters.get(project.id);
  const popup = makeNode("article", "map-card-popup map-funding-popup", "");
  const reference = project.source === "public_reference";
  const hero = makeNode("header", "popup-hero", "");
  const location = makeNode("div", "popup-location", "");
  location.append(icon("pin"), makeNode("span", "", locationLabel(project)));
  popup.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      event.preventDefault();
      map.closePopup();
      layers.get(project.id)?.getElement()?.focus({ preventScroll: true });
    }
  });
  hero.append(
    makeNode("span", "popup-eyebrow", category.label + " · " + projectStatus(project)),
    makeNode("h3", "popup-title", project.name),
    location
  );
  popup.append(hero);
  if (project.location_precision === "town") popup.append(makeNode("p", "popup-summary", project.shape));
  popup.append(makeNode("p", "popup-summary", (reference && project.source_note?.fact) || project.detail));
  if (project.geometry.type === "Point") {
    const point = layers.get(project.id).getLatLng();
    const neighbors = projects.filter(other => other.geometry.type === "Point" &&
      group.hasLayer(layers.get(other.id)) && layers.get(other.id).getLatLng().equals(point));
    if (neighbors.length > 1) {
      const label = makeNode("label", "popup-project-picker", "Projects at this pin");
      const select = document.createElement("select");
      for (const other of neighbors) select.add(new Option(other.name, other.id));
      select.value = project.id;
      select.addEventListener("change", () => {
        const layer = layers.get(select.value);
        layer.openPopup();
        layer.getPopup().getElement()?.querySelector(".popup-project-picker select")?.focus({ preventScroll: true });
      });
      label.append(select);
      popup.append(label);
    }
  }

  const links = makeNode("div", "popup-project-links", "");
  const offerLink = addProjectLinks(links, project);
  if (offerLink && project.id === "valley-cycle-lockers") {
    offerLink.textContent = offer
      ? "Read the " + offer.price.replace(/\.00$/, "") + " practice offer"
      : "Read the practice offer";
    offerLink.removeAttribute("aria-label");
    offerLink.classList.add("popup-terms");
    hero.after(offerLink);
  }
  const cardLink = makeNode("a", "offer-link", "Show project card");
  cardLink.href = "#card-" + project.id;
  links.append(cardLink);
  if (reference) {
    popup.append(links);
    return popup;
  }

  const choices = makeNode("div", "funding-choices", "");
  choices.setAttribute("role", "group");
  choices.setAttribute("aria-label", "Possible funding routes");
  const shares = makeNode("button", "funding-choice", "Invest in shares");
  const giving = makeNode("button", "funding-choice", "Support a cause");
  for (const button of [shares, giving]) button.type = "button";
  shares.setAttribute("aria-pressed", "true");
  giving.setAttribute("aria-pressed", "false");

  const details = makeNode("div", "funding-description", "");
  details.setAttribute("aria-live", "polite");
  const setRoute = investment => {
    shares.setAttribute("aria-pressed", String(investment));
    giving.setAttribute("aria-pressed", String(!investment));
    if (investment && project.offer_version) {
      details.replaceChildren(
        makeNode("strong", "funding-description-title", offer ? offer.price + " per share" : "Published practice offer"),
        makeNode("p", "", offer ? "Minimum subscription: " + offer.minimumLabel + "." : "Read the versioned offer for the price and minimum subscription.")
      );
      if (offer?.singleShareUrl) {
        const link = makeNode("a", "popup-practice", "Buy one practice share · " + offer.price);
        link.href = offer.singleShareUrl;
        details.append(link);
      }
      return;
    }
    if (!investment && project.appeal) {
      details.replaceChildren(
        makeNode("strong", "funding-description-title", "Practice donation"),
        makeNode("p", "", "Choose Donate to read the appeal and try a €5 gift. No money changes hands.")
      );
      return;
    }
    details.replaceChildren(
      makeNode("strong", "funding-description-title", investment ? "A possible investment route" : "A separate way to help"),
      makeNode("p", "", investment
        ? "If eligible, residents could review a share offer and subscribe through an authorised crowdfunding partner and its approved payment provider."
        : "For a separate local cause, a registered charity could run its own appeal through an approved provider. Donors would receive no shares or financial return."),
      makeNode("p", "funding-disclaimer", investment
        ? "Concept only · no share offer is available here."
        : "Concept only · no donation or payment is available here.")
    );
  };
  shares.addEventListener("click", () => setRoute(true));
  giving.addEventListener("click", () => setRoute(false));
  choices.append(shares, giving);
  setRoute(true);

  const ideasLink = makeNode("a", "popup-ideas-link", "Suggest an idea ↗");
  ideasLink.href = "https://github.com/T-Berger/citizenshares/issues/new";
  ideasLink.target = "_blank";
  ideasLink.rel = "noopener noreferrer";

  popup.append(choices, details, links, ideasLink);
  return popup;
}

function addCardFact(list, label, value, quantity) {
  const term = document.createElement("div");
  const description = document.createElement("dd");
  description.append(value);
  if (quantity) description.append(" ", makeNode("span", "card-quantity", "(" + quantity + ")"));
  term.append(makeNode("dt", "", label), description);
  list.append(term);
}

function citationLink(label, href) {
  if (!URL.canParse(href) || new URL(href).protocol !== "https:") return document.createTextNode(label);
  const link = makeNode("a", "offer-link", label);
  link.href = href;
  return link;
}

function addProjectLinks(container, project, cardFacts) {
  const path = "/projects/" + encodeURIComponent(project.id);
  const reference = project.source === "public_reference";
  const label = cardFacts ? "Project profile" : "View project details";
  const detailLink = makeNode("a", "offer-link", label);
  detailLink.href = path;
  detailLink.setAttribute("aria-label", label + " for " + project.name);
  const appeal = !reference && project.appeal;
  const donate = makeNode(appeal ? "a" : "button", "offer-link donate-action", "Donate");
  donate.setAttribute("aria-label", "Donate in practice for " + project.name);
  if (appeal) {
    donate.href = appeal.href;
  } else {
    donate.type = "button";
    donate.disabled = true;
    donate.title = "Donations are off for this project.";
  }
  container.append(donate, detailLink);
  if (reference) {
    const note = project.source_note;
    let source = note?.publisher || note?.title;
    if (URL.canParse(note?.url) && new URL(note.url).protocol === "https:") {
      const link = makeNode("a", "offer-link", (cardFacts && source) || "Original project page");
      link.href = note.url;
      link.setAttribute("aria-label", (cardFacts && source ? source + ", source for " : "Original project page for ") + project.name);
      if (!cardFacts) container.append(link);
      source = link;
    }
    if (cardFacts && source) {
      const citation = document.createDocumentFragment();
      citation.append(source);
      if (note?.title && note.publisher && note.title !== note.publisher) {
        citation.append(" ", makeNode("cite", "card-source-title", note.title));
      }
      addCardFact(cardFacts, "Source", citation);
      cardFacts.hidden = false;
    }
    if (cardFacts && note?.open_data) {
      const data = note.open_data;
      const citation = document.createDocumentFragment();
      citation.append(data.fact, " ", citationLink(data.publisher, data.url), " · ", citationLink(data.license, data.license_url));
      addCardFact(cardFacts, "Open data", citation);
      cardFacts.hidden = false;
    }
    return;
  }
  if (project.offer_version) {
    const offerLink = makeNode("a", "offer-link", "Read the share offer");
    offerLink.href = path + "/offer?version=" + project.offer_version;
    offerLink.setAttribute("aria-label", "Read the share offer for " + project.name);
    container.append(offerLink);
    return offerLink;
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

function updateBookmark(project, button) {
  const saved = savedProjects.has(project.id);
  const label = (saved ? "Remove saved project: " : "Save project: ") + project.name;
  button.setAttribute("aria-pressed", String(saved));
  button.setAttribute("aria-label", label);
  button.title = label;
}

async function readAccount() {
  const response = await fetch("/api/v1/account", { cache: "no-store" });
  if (response.status === 401) return { user: null, saved_projects: [] };
  if (!response.ok) throw new Error("Account unavailable");
  return response.json();
}

async function refreshAccount() {
  const account = await readAccount();
  accountUser = account.user?.username || null;
  savedProjects = new Set(accountUser ? account.saved_projects : []);
  for (const { project, bookmark } of cards.values()) updateBookmark(project, bookmark);
  const label = document.getElementById("resident-access");
  if (label) label.textContent = accountUser ? "My account" : "Sign in";
}

async function toggleBookmark(project, button, status) {
  if (button.disabled) return;
  button.disabled = true;
  status.textContent = "";
  const id = encodeURIComponent(project.id);
  try {
    if (accountUser === undefined) await refreshAccount();
    if (!accountUser) {
      location.assign("/account?project=" + id);
      return;
    }
    const user = accountUser;
    const remove = savedProjects.has(project.id);
    const response = await fetch("/api/v1/account/saved/" + id, {
      method: remove ? "DELETE" : "PUT",
      headers: { "Content-Type": "application/json", "X-CSRF-Protection": "1" },
      body: "{}",
    });
    if (response.status === 401) {
      location.assign("/account?project=" + id);
      return;
    }
    if (!response.ok) throw new Error("Save failed");
    if (accountUser !== user) return;
    if (remove) savedProjects.delete(project.id);
    else savedProjects.add(project.id);
    updateBookmark(project, button);
    status.textContent = remove ? "Removed from your saved projects." : "Added to your saved projects.";
  } catch {
    status.textContent = "Your saved projects could not be updated. Try again.";
  } finally {
    button.disabled = false;
  }
}

const directoryPhotos = new Map([
  ["exelby-green-dragon", {
    src: "/directory-feature.webp",
    caption: "The stone-fronted Green Dragon in Exelby.",
    width: 1280, height: 852,
    photographer: "Ian S",
    source: "https://www.geograph.org.uk/photo/6619269",
    licence: "CC BY-SA 2.0",
    licenceUrl: "https://creativecommons.org/licenses/by-sa/2.0/",
  }],
  ["cloughjordan-community-farm", {
    src: "/directory-cloughjordan-community-farm.webp",
    caption: "A guided walk at Cloughjordan Community Farm.",
    width: 752, height: 436,
    photographer: "CODECS, Practice Abstract 21, p. 4",
    source: "https://www.horizoncodecs.eu/wp-content/uploads/2026/10/CODECS-WP5_PA21_ON-FARM-DEMO_Cloughjordan-Food-Hub.pdf#page=4",
    licence: "CC BY",
    licenceUrl: "https://creativecommons.org/licenses/by/",
  }],
]);

function cardPhoto(photo) {
  const figure = makeNode("figure", "card-photo", "");
  const image = document.createElement("img");
  image.loading = "lazy";
  image.decoding = "async";
  image.width = photo.width;
  image.height = photo.height;
  image.alt = "";
  image.src = photo.src;
  const credit = makeNode("a", "", photo.photographer);
  credit.href = photo.source;
  const licence = makeNode("a", "", photo.licence);
  licence.href = photo.licenceUrl;
  const caption = document.createElement("figcaption");
  caption.append(makeNode("span", "card-photo-caption", photo.caption), credit, " · ", licence);
  figure.append(image, caption);
  return figure;
}

// Fit the catalog's mapped route or boundary in a north-up drawing at a uniform scale.
function cardSiteOutline(geometry) {
  const polygon = geometry.type === "Polygon";
  if (!window.L || (!polygon && geometry.type !== "LineString")) return null;
  const rings = polygon ? geometry.coordinates : [geometry.coordinates];
  if (!Array.isArray(rings) || !rings.length || !rings.every(ring =>
    Array.isArray(ring) && ring.length >= 2 && ring.every(position =>
      Array.isArray(position) && Number.isFinite(position[0]) && Number.isFinite(position[1])))) return null;
  const paths = rings.map(ring => ring.map(([lon, lat]) => L.CRS.EPSG3857.project(L.latLng(lat, lon))));
  const bounds = L.bounds(paths.flat());
  const size = bounds.getSize();
  if (!size.x && !size.y) return null;
  const canvas = document.createElement("canvas");
  canvas.width = 160;
  canvas.height = 96;
  canvas.setAttribute("aria-hidden", "true");
  const pen = canvas.getContext("2d");
  if (!pen) return null;
  const scale = Math.min(144 / size.x, 80 / size.y);
  const center = bounds.getCenter();
  pen.beginPath();
  for (const path of paths) {
    path.forEach((point, i) => {
      const x = 80 + (point.x - center.x) * scale;
      const y = 48 - (point.y - center.y) * scale;
      if (i === 0) pen.moveTo(x, y);
      else pen.lineTo(x, y);
    });
    if (polygon) pen.closePath();
  }
  if (polygon) {
    pen.fillStyle = "#dae5db";
    pen.fill("evenodd");
  }
  pen.lineWidth = 3;
  pen.lineJoin = "round";
  pen.lineCap = "round";
  pen.strokeStyle = "#395b50";
  pen.stroke();
  return canvas;
}

function createCard(project, category) {
  const item = makeNode("li", "project", "");
  item.dataset.category = category.id;
  const reference = project.source === "public_reference";
  item.dataset.kind = reference ? "documented" : project.offer_version ? "offer" : "proposal";
  const header = makeNode("header", "card-header", "");
  const symbol = icon(document.getElementById("icon-" + category.id) ? category.id : "pin");
  symbol.classList.add("card-symbol");
  const topline = makeNode("p", "card-topline", "");
  const stage = makeNode("span", "card-stage", projectStatus(project));
  const bookmark = makeNode("button", "card-save", "");
  bookmark.type = "button";
  bookmark.append(icon("bookmark"));
  updateBookmark(project, bookmark);
  const saveStatus = makeNode("p", "card-save-status", "");
  saveStatus.setAttribute("role", "status");
  bookmark.addEventListener("click", () => toggleBookmark(project, bookmark, saveStatus));
  topline.append(symbol, makeNode("span", "card-category", category.label), " · ", stage);

  const body = makeNode("article", "card-body", "");
  const village = makeNode("p", "card-village", locationLabel(project));
  const heading = makeNode("h3", "card-heading", "");
  const button = makeNode("button", "project-name", "");
  button.append(makeNode("span", "", project.name));
  button.type = "button";
  button.id = "card-" + project.id;
  heading.append(button);
  const sentenceEnd = project.detail.indexOf(". ") + 1;
  const summary = makeNode("p", "card-summary", sentenceEnd ? project.detail.slice(0, sentenceEnd) : project.detail);

  const detail = makeNode("div", "project-detail", "");
  detail.id = project.id + "-detail";
  detail.hidden = true;
  if (sentenceEnd) detail.append(makeNode("p", "", project.detail.slice(sentenceEnd).trim()));
  const mapLink = makeNode("a", "card-map-link", "Show on project map");
  mapLink.href = "#map";
  mapLink.setAttribute("aria-label", "Show " + project.name + " on the project map");
  mapLink.addEventListener("click", () => {
    setView("map");
    requestAnimationFrame(() => selectProject(project.id));
  });
  detail.append(mapLink);
  button.setAttribute("aria-controls", detail.id);
  button.setAttribute("aria-expanded", "false");
  button.addEventListener("click", () => selectProject(selectedId === project.id ? null : project.id));

  const offerTerms = makeNode("dl", reference ? "card-terms card-source" : "card-terms", "");
  offerTerms.hidden = true;
  const links = makeNode("div", "card-links", "");
  addProjectLinks(links, project, offerTerms);
  header.append(heading, village, topline, bookmark);
  const copy = makeNode("div", "card-copy", "");
  copy.append(summary);
  if (!reference && hasText(project.shape) && project.shape !== "Proposed site") {
    const site = makeNode("figure", "card-site", "");
    const outline = cardSiteOutline(project.geometry);
    if (outline) site.append(outline);
    site.append(makeNode("figcaption", "", project.shape));
    copy.append(site);
  }
  if (!reference && hasText(project.next_step)) {
    const next = makeNode("p", "card-next-step", "");
    next.append(makeNode("strong", "", "First step"), " ", project.next_step);
    if (project.offer_version) detail.insertBefore(next, mapLink);
    else copy.append(next);
  }
  const photo = reference && directoryPhotos.get(project.id);
  body.append(header);
  if (photo) body.append(cardPhoto(photo));
  body.append(copy, offerTerms, detail, links, saveStatus);
  item.append(body);
  directory.append(item);
  cards.set(project.id, { project, item, button, detail, offerTerms, stage, bookmark });
  function highlightPin() {
    layers.get(project.id)?.getElement()?.classList.toggle("highlighted-pin", item.matches(":hover, :focus-within"));
  }
  for (const event of ["pointerenter", "pointerleave", "focusin", "focusout"]) item.addEventListener(event, highlightPin);
}

function setUpCategories(categories) {
  for (const category of categories) {
    categorySelect.add(new Option(category.label, category.id));
  }
  for (const option of categorySelect.options) {
    const pill = makeNode("button", "category-pill", "");
    pill.append(icon(option.value), makeNode("span", "", option.label));
    pill.type = "button";
    pill.value = option.value;
    pill.setAttribute("aria-pressed", "false");
    pill.addEventListener("click", () => {
      categorySelect.value = option.value;
      showProjects();
    });
    categoryPills.append(pill);
  }
}

async function displayOfferTerms() {
  const published = projects.filter(project => project.offer_version && project.source !== "public_reference");
  if (!published.length) return;
  const { formatDate, formatEuros, formatMinimum, formatShares } = await import("./offer-format.js");
  let current = new Map();
  try {
    const offers = await readCatalogFile("/api/v1/offers");
    current = new Map(offers.map(offer => [offer.project_id, offer]));
  } catch {
    // Each catalog entry also has a permanent version URL.
  }
  const today = new Date().toISOString().slice(0, 10);
  const results = await Promise.allSettled(published.map(async project => {
    let offer = current.get(project.id);
    if (offer?.version !== project.offer_version) {
      const path = "/api/v1/projects/" + encodeURIComponent(project.id) + "/offer/versions/";
      offer = await readCatalogFile(path + project.offer_version);
    }
    if (offer.project_id !== project.id || offer.version !== project.offer_version || offer.currency !== "EUR" ||
        !Number.isSafeInteger(offer.minimum_units) || offer.minimum_units < 1 ||
        !Number.isSafeInteger(offer.unit_price_minor) || offer.unit_price_minor < 1 || !hasText(offer.share_class)) {
      throw new Error("Unexpected offer record");
    }
    const closingDate = hasText(offer.closes_on) ? formatDate(offer.closes_on) : null;
    let stage = null;
    if (closingDate && hasText(offer.published_on)) {
      stage = offer.closes_on < today ? "past" : offer.published_on > today ? "upcoming" : "current";
    }
    const minimum = BigInt(offer.minimum_units) * BigInt(offer.unit_price_minor);
    const card = cards.get(project.id);
    const details = makeNode("dl", "card-terms card-dated-terms", "");
    if (hasText(offer.issuer)) addCardFact(details, "Issuer", offer.issuer);
    if (closingDate) addCardFact(details, "Closing date", closingDate);
    if (details.childElementCount) card.detail.prepend(details);
    const entry = formatEuros(minimum).replace(/\.00$/, "");
    addCardFact(card.offerTerms, "Minimum subscription", entry, formatShares(offer.minimum_units));
    if (Number.isSafeInteger(offer.target_minor) && offer.target_minor > 0) {
      addCardFact(card.offerTerms, "Capital target", formatEuros(offer.target_minor).replace(/\.00$/, ""));
    }
    card.offerTerms.hidden = false;
    const labels = { past: "Past practice offer", upcoming: "Upcoming practice offer", current: "Current practice offer" };
    card.stage.textContent = projectStatus(project, labels[stage]);
    const versionQuery = new URLSearchParams({ offer_id: offer.offer_id, version: offer.version, units: 1 });
    offerFilters.set(project.id, {
      instrument: offer.share_class, stage, minimum, minimumLabel: formatMinimum(offer),
      price: formatEuros(offer.unit_price_minor), entry,
      singleShareUrl: offer.minimum_units === 1
        ? "/projects/" + encodeURIComponent(project.id) + "/offer/provider?" + versionQuery : null,
    });
    if (project.geometry.type === "Point") layers.get(project.id)?.setIcon(projectIcon(project));
  }));
  const instruments = new Set([...offerFilters.values()].map(offer => offer.instrument));
  for (const name of [...instruments].sort()) instrumentSelect.add(new Option(name, name));
  instrumentSelect.disabled = !offerFilters.size;
  budgetSelect.disabled = !offerFilters.size;
  if (results.some(record => record.status === "rejected")) {
    document.getElementById("offer-filter-status").textContent =
      "Some offer terms could not be loaded. You can still open the published offers.";
  }
  showProjects({ refit: false });
}

function isTownMarker(project) {
  return project.location_precision === "town" || project.source === "public_reference";
}

function projectBounds(records) {
  const bounds = L.latLngBounds([]);
  for (const project of records) {
    const layer = layers.get(project.id);
    bounds.extend(layer.getBounds ? layer.getBounds() : layer.getLatLng());
  }
  return bounds;
}

function fitVisible() {
  if (!map) return;
  fitOnReveal = !mapElement.clientWidth;
  if (fitOnReveal) return;
  let visible = projects.filter(project => group.hasLayer(layers.get(project.id)));
  // Keep the chosen geography in view even if another filter removes its last pin.
  if (!visible.length && (countrySelect.value || regionSelect.value || map.getZoom() === undefined)) {
    visible = projects.filter(matchesLocation);
  }
  if (!visible.length) return;
  const bounds = projectBounds(visible);
  const maxZoom = visible.every(isTownMarker) ? 13 : 16;
  if (bounds.isValid()) map.fitBounds(bounds, { padding: [35, 35], maxZoom, animate: false });
}

function selectProject(id, refit = true) {
  if (!id || !layers.get(id)?.isPopupOpen()) map?.closePopup();
  selectedId = id;
  for (const [projectId, card] of cards) {
    const active = projectId === id;
    card.button.setAttribute("aria-expanded", String(active));
    card.detail.hidden = !active;
    card.item.classList.toggle("selected-card", active);
    layers.get(projectId)?.getElement()?.classList.toggle("selected-pin", active);
    if (!active) layers.get(projectId)?.closeTooltip();
  }

  const layer = layers.get(id);
  if (refit && layer && mapElement.clientWidth) {
    const project = cards.get(id).project;
    const bounds = projectBounds([project]);
    const maxZoom = isTownMarker(project) ? 13 : 17;
    map.fitBounds(bounds, { padding: [45, 45], maxZoom, animate: false });
    layer.openPopup();
  } else if (refit) {
    fitVisible();
  }
}

function orderedProjects() {
  if (sortSelect.value === "recommended") return recommended;
  return [...recommended].sort((a, b) => {
    if (sortSelect.value === "minimum") {
      const first = offerFilters.get(a.id)?.minimum;
      const second = offerFilters.get(b.id)?.minimum;
      if (first !== second) {
        if (first === undefined) return 1;
        if (second === undefined) return -1;
        return first < second ? -1 : 1;
      }
    }
    return a.name.localeCompare(b.name) || a.id.localeCompare(b.id);
  });
}

function setupFilterDisclosure() {
  const compact = window.matchMedia("(max-width: 1100px)");
  const toggle = document.getElementById("filter-toggle");
  const fields = document.getElementById("filter-fields");
  const title = document.getElementById("filter-title");
  let expanded = false;

  function update() {
    title.hidden = compact.matches;
    toggle.hidden = !compact.matches;
    fields.hidden = compact.matches && !expanded;
    toggle.setAttribute("aria-expanded", String(!fields.hidden));
  }
  toggle.addEventListener("click", () => {
    expanded = !expanded;
    if (!expanded && fields.contains(document.activeElement)) toggle.focus();
    update();
  });
  compact.addEventListener("change", () => {
    if (compact.matches && fields.contains(document.activeElement)) expanded = true;
    if (!compact.matches && document.activeElement === toggle) {
      document.getElementById("reset-filters").focus();
    }
    update();
  });
  update();
}

function updateFilterCount() {
  const active = [
    countrySelect.value, regionSelect.value, documentedOnly.checked, instrumentSelect.value, stageSelect.value,
  ].filter(Boolean).length;
  filterCount.textContent = active ? active + " active" : "";
}

function showProjects({ clearSelection = false, refit = true } = {}) {
  updateFilterCount();
  group?.clearLayers();
  const category = categorySelect.value;
  for (const pill of categoryPills.children) {
    pill.setAttribute("aria-pressed", String(pill.value === category));
  }
  const budget = budgetSelect.value ? BigInt(budgetSelect.value) * 100n : null;
  const terms = searchTerms(searchText);
  let total = 0;
  for (const project of orderedProjects()) {
    const offer = offerFilters.get(project.id);
    const stage = project.offer_version ? offer?.stage : "proposal";
    const visible = (!areaIds || areaIds.has(project.id)) &&
      (category === "all" || project.category === category) &&
      matchesLocation(project) && (!documentedOnly.checked || project.source === "public_reference") &&
      (!instrumentSelect.value || offer?.instrument === instrumentSelect.value) &&
      (!stageSelect.value || stage === stageSelect.value) &&
      (budget === null || (offer && offer.minimum <= budget)) &&
      matchesSearch(searchNames(project), terms);
    const { item } = cards.get(project.id);
    item.hidden = !visible;
    directory.append(item);
    if (visible) {
      total++;
      if (group) group.addLayer(layers.get(project.id));
    }
  }
  count.textContent = total + (total === 1 ? " project" : " projects") + (areaIds ? " in the searched map area" : "");
  clearArea.hidden = !areaIds;
  updateMapAreaHint();
  catalogStatus.hidden = total > 0;
  clearEmptySearch.hidden = total > 0 || !searchText;
  const emptyMessage = searchText
    ? `No projects match "${searchText}". Try a country, region, town or project name, or clear the search.`
    : "No projects match these filters.";
  catalogStatus.textContent = total ? "" : areaIds ? "No matching projects in this map area. Move the map and search again, or clear the map area." : emptyMessage;
  const selected = cards.get(selectedId);
  selectProject(!clearSelection && selected && !selected.item.hidden ? selectedId : null, refit && !areaIds);
}

function initialiseSearch() {
  const control = document.querySelector("#village-control");
  const clear = document.querySelector("#clear-village");
  function apply(value) {
    searchText = (value || "").trim();
    clear.hidden = !searchText;
    showProjects({ clearSelection: true });
  }
  if (window.accessibleAutocomplete) {
    control.replaceChildren();
    window.accessibleAutocomplete({
      element: control, id: "village", confirmOnBlur: false, showNoOptionsFound: false,
      source: (query, populate) => {
        const terms = searchTerms(query);
        const suggestions = new Set();
        for (const project of projects) {
          const names = searchNames(project);
          if (!matchesSearch(names, terms)) continue;
          const fields = names.filter(name => matchesSearch([name], terms));
          for (const name of fields.length ? fields : [project.name]) suggestions.add(name);
        }
        populate([...suggestions].sort());
      },
      onConfirm: value => { if (typeof value === "string") apply(value); },
      templates: { suggestion: name => makeNode("span", "", name).innerHTML },
    });
  }
  const input = control.querySelector("#village");
  input.placeholder = "Place or project name";
  input.addEventListener("input", () => apply(input.value));
  const clearSearch = () => {
    input.value = "";
    input.dispatchEvent(new Event("input", { bubbles: true }));
  };
  clear.addEventListener("click", () => { clearSearch(); input.focus(); });
  clearEmptySearch.addEventListener("click", () => {
    clearSearch();
    if (!catalogStatus.hidden) catalogStatus.focus();
    else if (document.body.dataset.view === "map" && map) mapElement.focus();
    else document.getElementById("directory-title").focus();
  });
  document.getElementById("project-search").addEventListener("submit", event => {
    event.preventDefault();
    apply(input.value);
    history.replaceState(null, "", "#map");
    setView("map");
    (catalogStatus.hidden ? mapElement : catalogStatus).focus();
  });
  document.querySelector("#reset-filters").addEventListener("click", () => {
    areaIds = null;
    categorySelect.value = "all";
    documentedOnly.checked = false;
    countrySelect.value = regionSelect.value = instrumentSelect.value = stageSelect.value = budgetSelect.value = "";
    updateRegions();
    writeDirectoryUrl();
    sortSelect.value = "recommended";
    selectedId = null;
    clearSearch();
  });
  document.querySelector("#village-search").hidden = false;
}

function setView(view) {
  document.body.dataset.view = view;
  document.querySelector("#list-view").setAttribute("aria-pressed", String(view === "list"));
  document.querySelector("#map-view").setAttribute("aria-pressed", String(view === "map"));
  if (map && (view === "map" || !mobile.matches)) {
    requestAnimationFrame(() => {
      const center = map.getZoom() === undefined ? null : map.getCenter();
      map.invalidateSize({ pan: false });
      if (!center || fitOnReveal) {
        fitOnReveal = false;
        selectProject(selectedId);
      } else map.setView(center, map.getZoom(), { animate: false });
    });
  }
}

function viewFromHash() {
  const requested = location.hash;
  setView(requested === "#map" ? "map" : "list");
  if (requested === "#map" && mobile.matches) mapElement.scrollIntoView({ block: "start" });
  if (requested.startsWith("#card-")) {
    const card = cards.get(requested.slice(6));
    if (card && !card.item.hidden) {
      selectProject(card.project.id);
      card.button.focus();
    }
  }
}

function setupViews() {
  for (const view of ["list", "map"]) {
    document.getElementById(view + "-view").addEventListener("click", () => {
      const hash = view === "map" ? "#map" : "#projects";
      if (location.hash !== hash) history.pushState(null, "", hash);
      setView(view);
    });
  }
  window.addEventListener("hashchange", viewFromHash);
  mobile.addEventListener("change", viewFromHash);
  viewFromHash();
}

function showStatus(message) {
  mapStatus.textContent = message;
  mapStatus.hidden = !message;
}

function projectIcon(project) {
  const offer = offerFilters.get(project.id);
  const pin = makeNode("span", "pin-content" + (project.offer_version ? " offer-pin" : ""), "");
  if (offer) pin.textContent = "min " + offer.entry;
  else pin.append(icon(document.getElementById("icon-" + project.category) ? project.category : "pin"));
  pin.setAttribute("aria-hidden", "true");
  return L.divIcon({ className: "project-pin", html: pin, iconSize: null, iconAnchor: [0, 0] });
}

function geometryInView(geometry, bounds) {
  const projectPoint = ([lng, lat]) => map.project([lat, lng]);
  if (geometry.type === "Point") return bounds.contains(projectPoint(geometry.coordinates));
  const polygon = geometry.type === "Polygon";
  const paths = polygon ? geometry.coordinates : [geometry.coordinates];
  const center = bounds.getCenter();
  let inside = false;
  for (const path of paths) {
    const points = path.map(projectPoint);
    for (let i = 1; i < points.length; i++) {
      const a = points[i - 1], b = points[i];
      if (L.LineUtil.clipSegment(a, b, bounds)) return true;
      // When no edge enters the viewport, its center decides inclusion in an area or a hole.
      if (polygon && (a.y > center.y) !== (b.y > center.y) &&
          center.x < a.x + (center.y - a.y) * (b.x - a.x) / (b.y - a.y)) inside = !inside;
    }
  }
  return inside;
}

function updateMapAreaHint() {
  if (!areaIds) searchedMapBounds = null;
  if (searchedMapBounds && !mapElement.clientWidth) return;
  const changed = searchedMapBounds && !searchedMapBounds.equals(map.getBounds());
  const hint = changed ? "Results are for your previous map area. Search this area to update them." : "";
  if (mapSearchHint.textContent !== hint) mapSearchHint.textContent = hint;
}

function initialiseMap(categoryById) {
  map = L.map(mapElement, { minZoom: 1, maxZoom: 19, scrollWheelZoom: false });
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
    const color = getComputedStyle(cards.get(project.id).item).getPropertyValue("--category-color").trim() ||
      styles.getPropertyValue("--" + kind).trim();
    const layer = L.geoJSON(project.geometry, {
      pane: kind,
      style: kind === "site" ? undefined : {
        color,
        weight: kind === "route" ? 6 : 3,
        dashArray: kind === "route" ? "11 7" : null,
        fillOpacity: 0.25,
      },
      pointToLayer: (_, latlng) => L.marker(latlng, {
        pane: kind, icon: projectIcon(project), title: project.name, alt: project.name,
        riseOnHover: true, zIndexOffset: project.offer_version ? 100 : 0,
      }),
    }).getLayers()[0];
    layer.bindTooltip(document.createTextNode(project.name), { className: "project-tip", direction: "top" });
    layer.on("click", () => selectProject(project.id, false));
    layer.on("mouseover", () => cards.get(project.id).item.classList.add("map-hovered"));
    layer.on("mouseout remove", () => cards.get(project.id).item.classList.remove("map-hovered"));
    layer.on("add", () => {
      const element = layer.getElement();
      element.setAttribute("aria-label", project.name);
      element.setAttribute("tabindex", "0");
      element.setAttribute("role", "button");
      element.onkeydown = event => {
        if (event.key !== "Enter" && event.key !== " ") return;
        event.preventDefault();
        selectProject(project.id, false);
        layer.openPopup();
        layer.getPopup().getElement()?.querySelector("select, .funding-choice, a")?.focus({ preventScroll: true });
      };
    });
    layer.bindPopup(() => createFundingPanel(project, categoryById.get(project.category)), {
      className: "project-funding-popup",
      maxWidth: 380,
      minWidth: 260,
      autoPanPadding: [24, 24],
    });
    layer.on("popupopen", () => {
      layer.closeTooltip();
      if (selectedId !== project.id) selectProject(project.id, false);
    });
    layers.set(project.id, layer);
  }
  resetView.hidden = false;
  resetView.addEventListener("click", () => selectProject(null));
  map.on("moveend resize", () => requestAnimationFrame(updateMapAreaHint));
  searchArea.hidden = false;
  searchArea.addEventListener("click", () => {
    const bounds = map.getPixelBounds();
    searchedMapBounds = map.getBounds();
    areaIds = new Set(projects.filter(project => geometryInView(project.geometry, bounds)).map(project => project.id));
    showProjects({ clearSelection: true, refit: false });
    if (!catalogStatus.hidden) catalogStatus.focus();
  });
  clearArea.addEventListener("click", () => {
    areaIds = null;
    showProjects({ clearSelection: true });
    if (!catalogStatus.hidden) catalogStatus.focus();
    else (mapElement.clientWidth ? searchArea : document.getElementById("directory-title")).focus();
  });
}

async function readCatalogFile(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error("Catalog request failed");
  return response.json();
}

function hasText(value) {
  return typeof value === "string" && value.trim().length > 0;
}

function firstByPlace(records, labelFor) {
  const places = new Map();
  for (const project of records) {
    const key = searchKey(labelFor(project));
    if (key && !places.has(key)) places.set(key, project);
  }
  return places;
}

function regionLabel(project) {
  return project.region && [project.region, project.country].filter(Boolean).join(", ");
}

function rankWithinSource(records, categories) {
  // Let projects with open data also represent their countries, regions and towns.
  const openData = records.filter(p => p.source_note?.open_data);
  const candidates = [...openData, ...records];
  const firstInCategory = categories.map(category => candidates.find(p => p.category === category.id)).filter(Boolean);
  return [...new Set([
    ...openData,
    ...firstByPlace(candidates, p => p.country).values(),
    ...firstByPlace(candidates, regionLabel).values(),
    ...firstByPlace(candidates, locationLabel).values(),
    ...firstInCategory,
    ...records,
  ])];
}

function populatePlaces(select, records, field) {
  const previous = select.value;
  const places = firstByPlace(records, project => project[field]);
  const keys = [...places.keys()].sort((a, b) => a.localeCompare(b));
  select.replaceChildren(select.options[0], ...keys.map(key => new Option(places.get(key)[field], key)));
  select.value = places.has(previous) ? previous : "";
  select.disabled = !places.size;
  return places;
}

function updateRegions() {
  const regionalProjects = projects.filter(project =>
    matchesCountry(project) && (!documentedOnly.checked || project.source === "public_reference")
  );
  populatePlaces(regionSelect, regionalProjects, "region");
}

function readDirectoryUrl() {
  const params = new URLSearchParams(location.search);
  documentedOnly.checked = params.get("source") === "documented";
  countrySelect.value = searchKey(params.get("country"));
  if (countrySelect.selectedIndex < 0) countrySelect.value = "";
  updateRegions();
  regionSelect.value = searchKey(params.get("region"));
  if (regionSelect.selectedIndex < 0) regionSelect.value = "";
}

function writeDirectoryUrl() {
  const url = new URL(location.href);
  if (documentedOnly.checked) url.searchParams.set("source", "documented");
  else url.searchParams.delete("source");
  for (const select of [countrySelect, regionSelect]) {
    if (select.value) url.searchParams.set(select.id, select.value);
    else url.searchParams.delete(select.id);
  }
  history.replaceState(null, "", url);
}

function changeLocation() {
  // Choosing a new place supersedes the last manually searched map area.
  areaIds = null;
  updateRegions();
  writeDirectoryUrl();
  showProjects({ clearSelection: true });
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

  const countries = populatePlaces(countrySelect, projects, "country").size;
  const regions = firstByPlace(projects, regionLabel).size;
  readDirectoryUrl();
  document.getElementById("community-count").textContent = projects.length +
    (projects.length === 1 ? " project" : " projects") +
    (regions ? " · " + regions + (regions === 1 ? " region" : " regions") : "") +
    (countries ? " · " + countries + (countries === 1 ? " country" : " countries") : "");
  setupViews();
  if (projects.length === 0) {
    updateFilterCount();
    catalogStatus.textContent = "There are no projects to display.";
    catalogStatus.hidden = false;
    count.textContent = "0 projects";
    return;
  }

  setUpCategories(categories);
  const categoryById = new Map(categories.map(category => [category.id, category]));
  recommended = [
    ...rankWithinSource(projects.filter(p => p.source === "public_reference"), categories),
    ...rankWithinSource(projects.filter(p => p.source !== "public_reference"), categories),
  ];
  for (const project of recommended) createCard(project, categoryById.get(project.category));
  import("./directory-investment.js").then(({ showDirectoryInvestment }) =>
    showDirectoryInvestment(cards, readCatalogFile)
  ).catch(() => {
    document.getElementById("offer-filter-status").textContent = "Investment figures are unavailable.";
  });
  if (window.L) {
    initialiseMap(categoryById);
  } else {
    showStatus("The map is unavailable. Explore the projects in the directory.");
  }
  categorySelect.disabled = false;
  stageSelect.disabled = false;
  sortSelect.disabled = false;
  documentedOnly.disabled = false;
  documentedOnly.addEventListener("change", () => {
    updateRegions();
    writeDirectoryUrl();
    showProjects({ clearSelection: true });
  });
  countrySelect.addEventListener("change", changeLocation);
  regionSelect.addEventListener("change", changeLocation);
  window.addEventListener("popstate", () => {
    const previousCountry = countrySelect.value, previousRegion = regionSelect.value;
    const previousSource = documentedOnly.checked;
    readDirectoryUrl();
    if (previousCountry !== countrySelect.value || previousRegion !== regionSelect.value || previousSource !== documentedOnly.checked) {
      areaIds = null;
      showProjects({ clearSelection: true });
    }
  });
  for (const control of [categorySelect, instrumentSelect, stageSelect, budgetSelect, sortSelect]) {
    control.addEventListener("change", showProjects);
  }
  initialiseSearch();
  showProjects();
  displayOfferTerms().catch(() => {
    document.getElementById("offer-filter-status").textContent = "Offer details are unavailable. You can still browse projects.";
  });
  viewFromHash();
}

setupFilterDisclosure();
start();

window.addEventListener("pageshow", () => {
  refreshAccount().catch(() => {
    accountUser = undefined;
    savedProjects.clear();
    for (const { project, bookmark } of cards.values()) updateBookmark(project, bookmark);
    const label = document.getElementById("resident-access");
    if (label) label.textContent = "My account";
  });
});
