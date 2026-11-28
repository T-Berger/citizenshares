import { createAdminPlanner } from "./project-admin-plan.js";

const $ = id => document.getElementById(id);
const form = $("project-form");
const namesByStep = [
  ["name", "category", "purpose"],
  ["village", "region", "country", "latitude", "longitude"],
  ["operations", "benefit", "risk", "participation", "metric", "milestone1", "milestone2", "milestone3"],
];
const fields = namesByStep.flat();
const steps = Array.from(form.querySelectorAll(".step"));
const limits = {
  name: [3, 100], purpose: [10, 500], village: [2, 80], region: [0, 80], country: [0, 80], operations: [10, 700],
  benefit: [10, 700], risk: [0, 700], participation: [0, 700], metric: [0, 700],
  milestone1: [0, 180], milestone2: [0, 180], milestone3: [0, 180],
};
const input = name => form.elements.namedItem(name);
const categories = new Map();
const countryBounds = new Map([
  ["france", [[41.33, -5.15], [51.09, 9.57]]],
  ["germany", [[47.27, 5.87], [55.06, 15.04]]],
  ["ireland", [[51.42, -10.68], [55.44, -5.99]]],
  ["united kingdom", [[49.86, -8.65], [60.87, 1.77]]],
]);
const guideCountries = new Map([
  ["france", "france"], ["fr", "france"], ["germany", "germany"], ["deutschland", "germany"],
  ["de", "germany"], ["ireland", "ireland"], ["éire", "ireland"], ["ie", "ireland"],
  ["united kingdom", "uk"], ["uk", "uk"], ["gb", "uk"], ["great britain", "uk"],
  ["england", "uk"], ["scotland", "uk"], ["wales", "uk"], ["northern ireland", "uk"],
]);
const ideaParam = new URLSearchParams(location.search).get("idea");
const ideaId = /^[1-9]\d{0,18}$/.test(ideaParam ?? "") ? ideaParam : null;
$("sign-in").href = "/account?next=project-new" + (ideaId ? "&idea=" + ideaId : "");

let username;
let storageKey;
let step = 0;
let draftStarted = false;
let editingReview = false;
let submission = null;
let busy = false;
let map;
let marker;
const adminPlanner = createAdminPlanner(projectJurisdiction, saveDraft);

function say(id, message) {
  if ($(id).textContent !== message) $(id).textContent = message;
}

function values() {
  return Object.fromEntries(fields.map(name => [name, input(name).value]));
}

function projectJurisdiction() {
  const country = input("country").value.trim().toLowerCase();
  return country ? guideCountries.get(country) || "other" : "undecided";
}

function updateLegalGuideLink() {
  const jurisdiction = projectJurisdiction();
  $("draft-legal-guide").href = jurisdiction === "undecided" ? "/legal-guide" : "/legal-guide?jurisdiction=" + jurisdiction;
}

function saveDraft() {
  if (!draftStarted || !storageKey) return;
  $("discard").hidden = false;
  try {
    localStorage.setItem(storageKey, JSON.stringify({ values: values(), step, submission, adminPlan: adminPlanner.snapshot() }));
    say("draft-status", "Draft saved on this device for " + username + ".");
  } catch {
    say("draft-status", "This browser could not save your draft. Keep this tab open.");
  }
}

function restoreDraft() {
  let saved;
  try {
    const raw = localStorage.getItem(storageKey);
    if (!raw) return false;
    saved = JSON.parse(raw);
    if (!saved || !saved.values || typeof saved.values !== "object") throw new Error();
  } catch {
    say("draft-status", "Browser storage is unavailable or the draft could not be read.");
    $("discard").hidden = false;
    return true;
  }
  for (const name of fields) {
    if (typeof saved.values[name] === "string") input(name).value = saved.values[name];
  }
  adminPlanner.restore(saved.adminPlan);
  $("optional-plan").open = namesByStep[2].slice(2).some(name => input(name).value.trim());
  step = Number.isInteger(saved.step) && saved.step >= 0 && saved.step <= 3 ? saved.step : 0;
  if (typeof saved.submission?.payload === "string" && typeof saved.submission?.id === "string") {
    submission = saved.submission;
  }
  draftStarted = true;
  $("discard").hidden = false;
  say("draft-status", "Draft restored for " + username + ".");
  return true;
}

function coordinate(name) {
  const text = input(name).value.trim();
  const bound = name === "latitude" ? 90 : 180;
  if (!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(text)) return null;
  const number = Number(text);
  return Number.isFinite(number) && Math.abs(number) <= bound ? number : null;
}

function mapStatus(message) {
  say("site-map-status", message);
  $("site-map-status").hidden = !message;
}

function placeMarker(pan) {
  if (!map) return;
  const lat = coordinate("latitude");
  const lon = coordinate("longitude");
  if (lat === null || lon === null) {
    marker?.remove();
    marker = null;
    return;
  }
  const point = [lat, lon];
  if (marker) marker.setLatLng(point);
  else marker = L.circleMarker(point, { radius: 10, color: "#fffef9", weight: 3, fillColor: "#865816", fillOpacity: 1 }).addTo(map);
  if (pan) map.setView(point, Math.max(map.getZoom() ?? 14, 14), { animate: false });
}

function showCountryArea() {
  if (!map || marker) return;
  const country = input("country").value.trim().toLowerCase();
  const bounds = country ? countryBounds.get(country) : [...countryBounds.values()].flat();
  if (bounds) map.fitBounds(bounds, { animate: false });
  else map.fitWorld({ animate: false });
}

function openMap() {
  if (!window.L) {
    mapStatus("The map is unavailable. Enter the coordinates below.");
    return;
  }
  if (map) {
    map.invalidateSize();
    placeMarker(true);
    return;
  }
  map = L.map("site-map", { scrollWheelZoom: false, minZoom: 2, maxZoom: 19 });
  placeMarker(true);
  showCountryArea();
  const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
  }).addTo(map);
  tiles.on("tileerror", event => {
    event.tile.classList.add("unavailable");
    mapStatus("Some street tiles are unavailable. You can enter the coordinates below.");
  });
  tiles.on("load", () => {
    if (!$("site-map").querySelector(".leaflet-tile.unavailable")) mapStatus("");
  });
  map.on("click", event => {
    if (busy) return;
    const point = event.latlng.wrap();
    input("latitude").value = point.lat.toFixed(6);
    input("longitude").value = point.lng.toFixed(6);
    for (const name of ["latitude", "longitude"]) clearError(name);
    placeMarker(false);
    draftStarted = true;
    saveDraft();
  });
}

function clearError(name) {
  const field = input(name);
  field.removeAttribute("aria-invalid");
  const error = $("error-" + name);
  if (error) error.textContent = "";
}

function errorFor(name) {
  const value = input(name).value.trim().normalize("NFC");
  if (name === "category") return categories.has(value) ? "" : "Choose a category.";
  if (name === "latitude" || name === "longitude") {
    if (coordinate(name) !== null) return "";
    const limit = name === "latitude" ? 90 : 180;
    return "Enter a decimal number from −" + limit + " to " + limit + ", or select a point on the map.";
  }
  const [min, max] = limits[name];
  const length = Array.from(value).length;
  if (length >= min && length <= max) return "";
  return min ? "Enter " + min + "–" + max + " characters." : "Use at most " + max + " characters.";
}

function checkStep(index) {
  let first = null;
  for (const name of namesByStep[index]) {
    const message = errorFor(name);
    clearError(name);
    if (!message) continue;
    const field = input(name);
    const id = "error-" + name;
    let error = $(id);
    if (!error) {
      error = document.createElement("p");
      error.className = "field-error";
      error.id = id;
      field.after(error);
      field.setAttribute("aria-describedby", [field.getAttribute("aria-describedby"), id].filter(Boolean).join(" "));
    }
    error.textContent = message;
    field.setAttribute("aria-invalid", "true");
    const optional = field.closest("details");
    if (optional) optional.open = true;
    first ??= field;
  }
  return first;
}

function payload() {
  const data = Object.fromEntries(fields.map(name => [name, input(name).value.trim().normalize("NFC")]));
  const { milestone1, milestone2, milestone3, ...project } = data;
  // Match a pending older draft's fingerprint when newer location fields are blank.
  if (!project.region) delete project.region;
  if (!project.country) delete project.country;
  return {
    ...project,
    latitude: coordinate("latitude"),
    longitude: coordinate("longitude"),
    milestones: [milestone1, milestone2, milestone3].filter(Boolean),
  };
}

function renderReview() {
  const p = payload();
  const target = $("review-fields");
  target.replaceChildren();
  say("public-disclosure", "Publishing adds this proposal, its map point and the details below to the public project directory under your username, " + username + ".");
  const groups = [
    ["Basics", [["Project name", p.name], ["Category", categories.get(p.category)], ["Purpose", p.purpose]]],
    ["Location", [["Village or town", p.village], ["Region or state", p.region || ""], ["Country", p.country || ""],
      ["Latitude", String(p.latitude)], ["Longitude", String(p.longitude)]]],
    ["Plan", [["Operations", p.operations], ["Community benefit", p.benefit], ["Main risk", p.risk],
      ["Resident participation", p.participation], ["Progress measure", p.metric], ["Milestones", p.milestones]]],
  ];
  groups.forEach(([label, rows], index) => {
    const block = document.createElement("section");
    block.className = "review-block";
    const heading = document.createElement("div");
    heading.className = "review-heading";
    const title = document.createElement("h3");
    title.textContent = label;
    const edit = document.createElement("button");
    edit.type = "button";
    edit.className = "text-button";
    edit.textContent = "Edit " + label.toLowerCase();
    edit.addEventListener("click", () => {
      if (busy) return;
      editingReview = true;
      showStep(index);
    });
    heading.append(title, edit);
    const details = document.createElement("dl");
    for (const [name, value] of rows) {
      if (!value.length) continue;
      const term = document.createElement("dt");
      term.textContent = name;
      const description = document.createElement("dd");
      if (Array.isArray(value) && value.length) {
        const list = document.createElement("ol");
        for (const milestone of value) {
          const item = document.createElement("li");
          item.textContent = milestone;
          list.append(item);
        }
        description.append(list);
      } else {
        description.textContent = value;
      }
      details.append(term, description);
    }
    block.append(heading, details);
    target.append(block);
  });
}

function showStep(index, focus = true) {
  if (index === 2) adminPlanner.syncContext();
  else adminPlanner.cancelRequest();
  step = index;
  say("form-status", "");
  steps.forEach((panel, i) => {
    panel.hidden = i !== step;
    const item = $("steps").children[i];
    if (i === step) item.setAttribute("aria-current", "step");
    else item.removeAttribute("aria-current");
  });
  $("back").hidden = !step;
  $("continue").textContent = step === 3 ? "Publish project" : editingReview ? "Return to review" : "Continue";
  if (step === 1) openMap();
  if (step === 3) renderReview();
  if (focus) steps[step].querySelector("h2").focus();
}

function validateThrough(last) {
  for (let i = 0; i <= last; i++) {
    const field = checkStep(i);
    if (field) {
      if (step !== i) showStep(i, false);
      say("form-status", "Check the highlighted fields before continuing.");
      field.focus();
      return false;
    }
  }
  return true;
}

async function readJson(url) {
  const response = await fetch(url, { cache: "no-store" });
  if (!response.ok) throw new Error("Request failed");
  return response.json();
}

async function prefillIdea() {
  if (!ideaId) return;
  try {
    const { idea } = await readJson("/api/v1/account/ideas/" + ideaId);
    if (!idea.mine || idea.username !== username || String(idea.id) !== ideaId) return;
    input("name").value = idea.title;
    input("purpose").value = idea.body;
    draftStarted = true;
    saveDraft();
    say("page-status", "Your public idea has been copied into this draft. You can edit it before publishing.");
  } catch {
    say("page-status", "The idea could not be loaded. You can still start a project here.");
  }
}

function askToSignIn(message) {
  adminPlanner.reset();
  say("page-status", message);
  $("wizard").hidden = true;
  $("guest").hidden = false;
  $("legal-guide-intro").hidden = false;
}

async function load() {
  adminPlanner.reset();
  $("retry-load").hidden = true;
  $("guest").hidden = true;
  say("page-status", "Loading your project workspace…");
  try {
    const { user } = await readJson("/api/v1/account");
    if (!user) {
      askToSignIn("");
      return;
    }
    username = user.username;
    storageKey = "citizenshares.project-draft.v1." + username;
    const taxonomy = await readJson("/categories.json");
    for (const { id, label } of taxonomy) {
      if (!categories.has(id)) input("category").add(new Option(label, id));
      categories.set(id, label);
    }
    say("page-status", "");
    say("draft-status", "Drafts are kept in this browser for " + username + ".");
    if (!restoreDraft()) await prefillIdea();
    updateLegalGuideLink();
    $("legal-guide-intro").hidden = true;
    $("wizard").hidden = false;
    if (step > 0 && !validateThrough(step - 1)) return;
    showStep(step, false);
  } catch {
    say("page-status", "The project workspace could not be loaded. Check your connection and try again.");
    $("retry-load").hidden = false;
  }
}

function freezeReview(locked) {
  busy = locked;
  for (const control of document.querySelectorAll("#wizard button")) control.disabled = locked;
}

async function publish() {
  if (busy || !validateThrough(2)) return;
  freezeReview(true);
  say("form-status", "Publishing…");
  try {
    const account = await readJson("/api/v1/account");
    if (account.user?.username !== username) {
      saveDraft();
      askToSignIn("Sign in as " + username + " to continue this draft.");
      $("sign-in").focus();
      return;
    }
    const project = payload();
    const fingerprint = JSON.stringify(project);
    if (submission?.payload !== fingerprint) {
      submission = { payload: fingerprint, id: crypto.randomUUID() };
    }
    saveDraft();
    const response = await fetch("/api/v1/account/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Protection": "1", "X-Draft-Owner": username },
      body: JSON.stringify({ ...project, request_id: submission.id }),
    });
    if (response.status === 401) {
      askToSignIn("Your session expired. Sign in as " + username + " to continue.");
      $("sign-in").focus();
      return;
    }
    const result = await response.json();
    if (!response.ok) {
      say("form-status", result.error || "The project could not be published. Review your entries and try again.");
      return;
    }
    const path = "/projects/" + encodeURIComponent(result.id);
    if (!result.id || typeof result.name !== "string" || result.project_url !== path) throw new Error();
    $("public-project").href = path;
    say("result-name", result.name + " is now listed on the project map.");
    try {
      localStorage.removeItem(storageKey);
      say("page-status", "");
    } catch {
      say("page-status", "The project was published, but the browser could not remove its local draft.");
    }
    $("wizard").hidden = true;
    $("success").hidden = false;
    $("success-title").focus();
  } catch {
    say("form-status", "Publication could not be confirmed. Retry with the same details when your connection is available.");
  } finally {
    freezeReview(false);
  }
}

form.addEventListener("input", event => {
  const name = event.target.name;
  if (busy || !fields.includes(name)) return;
  draftStarted = true;
  clearError(name);
  if (name === "country") updateLegalGuideLink();
  if (name === "country" || name === "purpose") adminPlanner.syncContext();
  if (name === "latitude" || name === "longitude") placeMarker(false);
  saveDraft();
});
for (const name of ["latitude", "longitude"]) input(name).addEventListener("change", () => placeMarker(true));
input("country").addEventListener("change", showCountryArea);
form.addEventListener("submit", event => {
  event.preventDefault();
  if (busy) return;
  if (step === 3) {
    publish();
    return;
  }
  if (!validateThrough(editingReview ? 2 : step)) return;
  const next = editingReview ? 3 : step + 1;
  editingReview = false;
  showStep(next);
  saveDraft();
});
$("back").addEventListener("click", () => {
  editingReview = false;
  showStep(Math.max(0, step - 1));
  saveDraft();
});
$("discard").addEventListener("click", () => {
  $("discard").hidden = true;
  $("discard-confirm").hidden = false;
  $("keep-draft").focus();
});
$("keep-draft").addEventListener("click", () => {
  $("discard-confirm").hidden = true;
  $("discard").hidden = false;
  $("discard").focus();
});
$("confirm-discard").addEventListener("click", () => {
  try {
    localStorage.removeItem(storageKey);
  } catch {
    say("draft-status", "The browser could not remove the stored draft.");
    return;
  }
  draftStarted = false;
  submission = null;
  editingReview = false;
  form.reset();
  adminPlanner.reset();
  updateLegalGuideLink();
  map?.remove();
  map = null;
  marker = null;
  $("optional-plan").open = false;
  fields.forEach(clearError);
  $("discard-confirm").hidden = true;
  $("discard").hidden = true;
  say("page-status", "");
  say("draft-status", "Draft discarded.");
  if (ideaId) {
    const url = new URL(location.href);
    url.searchParams.delete("idea");
    history.replaceState(null, "", url);
  }
  showStep(0);
});
$("retry-load").addEventListener("click", load);
load();
