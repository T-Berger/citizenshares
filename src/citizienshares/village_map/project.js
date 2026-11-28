const projectId = location.pathname.match(/^\/projects\/([a-zA-Z0-9_-]+)$/)?.[1];
const projectPath = "/projects/" + encodeURIComponent(projectId);
const accountPath = "/api/v1/account";
const get = id => document.getElementById(id);

function locationStatus(message) {
  const status = get("location-status");
  status.textContent = message;
  status.hidden = !message;
}

function drawProject(project) {
  get("geometry-label").textContent = project.shape;
  get("project-village").textContent = project.village;
  get("project-map").setAttribute("aria-label", "Project location in " + project.village +
    ". Use arrow keys to pan and plus or minus to zoom.");
  get("location").hidden = false;
  if (!window.L) {
    locationStatus("The interactive map is unavailable.");
    return;
  }

  const map = L.map("project-map", { minZoom: 3, maxZoom: 19, scrollWheelZoom: false });
  const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
  }).addTo(map);
  tiles.on("tileerror", event => {
    event.tile.classList.add("unavailable");
    locationStatus("Street tiles are unavailable. The project shape is still visible.");
  });
  tiles.on("load", () => {
    if (!get("project-map").querySelector(".leaflet-tile.unavailable")) locationStatus("");
  });
  L.control.scale({ imperial: false }).addTo(map);

  const palette = getComputedStyle(document.documentElement);
  const route = project.geometry.type === "LineString";
  const kind = route ? "--route" : "--area";
  const feature = L.geoJSON(project.geometry, {
    style: project.geometry.type === "Point" ? undefined : {
      color: palette.getPropertyValue(kind).trim(),
      weight: route ? 6 : 3,
      dashArray: route ? "11 7" : null,
      fillOpacity: 0.28,
    },
    pointToLayer: (_, latlng) => L.circleMarker(latlng, {
      radius: 12,
      weight: 3,
      color: "#fffef9",
      fillColor: palette.getPropertyValue("--site").trim(),
      fillOpacity: 1,
    }),
  }).addTo(map);
  map.fitBounds(feature.getBounds(), { padding: [36, 36], maxZoom: 16, animate: false });
}

function showAnonymous() {
  get("save-project").hidden = true;
  get("sign-in").href = "/account?project=" + encodeURIComponent(projectId);
  get("sign-in").hidden = false;
}

function showSaved(saved) {
  const button = get("save-project");
  button.textContent = saved ? "Remove from saved projects" : "Save project";
  button.dataset.saved = String(saved);
  button.disabled = false;
  button.hidden = false;
  get("sign-in").hidden = true;
}

async function loadSavedState() {
  const response = await fetch(accountPath, { cache: "no-store" });
  if (response.status === 401) {
    showAnonymous();
    return;
  }
  if (!response.ok) throw new Error("Account unavailable");
  const account = await response.json();
  if (account.user) showSaved(account.saved_projects.includes(projectId));
  else showAnonymous();
}

async function changeSavedState() {
  const button = get("save-project");
  const saving = button.dataset.saved !== "true";
  button.disabled = true;
  const status = get("save-status");
  status.textContent = "";
  try {
    const response = await fetch(accountPath + "/saved/" + encodeURIComponent(projectId), {
      method: saving ? "PUT" : "DELETE",
      headers: { "Content-Type": "application/json", "X-CSRF-Protection": "1" },
      body: JSON.stringify({}),
    });
    if (response.status === 401) {
      showAnonymous();
      status.textContent = "Sign in again to change saved projects.";
      get("sign-in").focus();
      return;
    }
    if (!response.ok) throw new Error("Save request failed");
    showSaved(saving);
    status.textContent = saving ? "Added to your saved projects." : "Removed from your saved projects.";
  } catch {
    button.disabled = false;
    status.textContent = "The change could not be confirmed. Try again.";
  }
}

function showProject(project) {
  if (project.id !== projectId) throw new Error("Unexpected project");
  const { profile } = project;
  const fields = {
    "project-title": project.name,
    purpose: profile.purpose,
    operations: profile.operations,
    benefit: profile.benefit,
    risk: profile.risk,
    metric: profile.metric,
    participation: profile.participation,
  };
  for (const [id, text] of Object.entries(fields)) get(id).textContent = text;
  document.title = project.name + " · CitizenShares";
  get("project-category").textContent = project.category_label;
  for (const milestone of profile.milestones) {
    const item = document.createElement("li");
    item.textContent = milestone;
    get("milestones").append(item);
  }
  if (project.offer_version) {
    get("share-offer").href = projectPath + "/offer";
    get("share-offer").hidden = false;
  }
  get("project-content").hidden = false;
  drawProject(project);
}

async function loadProject() {
  const status = get("page-status");
  status.textContent = "Loading project…";
  try {
    if (!projectId) throw new Error("Invalid project");
    const response = await fetch("/api/v1" + projectPath);
    if (!response.ok) throw new Error("Project unavailable");
    showProject(await response.json());
    status.textContent = "";
  } catch {
    status.textContent = "The project could not be loaded. Return to the village map to choose a project.";
    return;
  }

  get("save-project").addEventListener("click", changeSavedState);
  try {
    await loadSavedState();
  } catch {
    get("save-status").textContent = "Your saved projects are temporarily unavailable.";
  }
}

loadProject();
