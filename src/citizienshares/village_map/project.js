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
  const location = [project.village, project.region, project.country].filter(Boolean).join(", ");
  get("project-village").textContent = location;
  if (project.source_note?.location_note) {
    get("location-note").textContent = project.source_note.location_note;
    get("location-note").hidden = false;
  }
  get("project-map").setAttribute("aria-label", "Project location in " + location +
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
  const maxZoom = project.location_precision === "town" || project.source === "public_reference" ? 13 : 16;
  map.fitBounds(feature.getBounds(), { padding: [36, 36], maxZoom, animate: false });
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

function showSource(note) {
  const data = note.open_data;
  get("source-fact").textContent = [note.fact, data?.fact].filter(Boolean).join(" ");
  const citations = get("source-citation");
  citations.append(note.publisher);
  const sources = [[note.title, note.url], [note.additional_title, note.additional_url]];
  if (data) sources.push([data.publisher + " · " + data.title, data.url], [data.license, data.license_url]);
  for (const [title, href] of sources) {
    if (!title) continue;
    const url = URL.canParse(href) ? new URL(href) : null;
    const citation = document.createElement(url?.protocol === "https:" ? "a" : "span");
    if (citation.tagName === "A") citation.href = url.href;
    citation.textContent = title;
    citations.append(" · ", citation);
  }
  get("project-source").hidden = false;
}

const conversationPath = accountPath + projectPath + "/suggestions";

const demandTimers = new Map();

function demandTime(timestamp, zone) {
  try {
    const time = new Intl.DateTimeFormat("en-GB", {timeZone: zone, dateStyle: "medium", timeStyle: "short"});
    return time.format(new Date(timestamp)) + " (" + zone + ")";
  } catch {
    // A browser with older time-zone data can still show the exact instant.
    return timestamp + " (project time zone " + zone + ")";
  }
}

function connectDemandCheck(item, suggestion, listing) {
  const find = name => item.querySelector(".demand-" + name);
  const create = find("create");
  const createForm = create.querySelector("form");
  const decision = find("decision");
  const interest = find("interest");
  const login = find("login");
  const status = find("status");
  const retry = find("retry");
  const path = conversationPath + "/" + suggestion.id + "/demand";
  let check;
  let viewer;
  let writing = false;
  let refreshAfterWrite = false;
  let requestNumber = 0;

  createForm.elements.time_zone.value = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  createForm.elements.deadline.addEventListener("input", () => {
    createForm.elements.decision_date.min = createForm.elements.deadline.value.slice(0, 10);
  });
  login.href = "/account?" + new URLSearchParams({next: "demand", project_id: projectId, idea: suggestion.id});

  function display(data, current = data.suggestions.find(entry => entry.id === suggestion.id)) {
    clearTimeout(demandTimers.get(suggestion.id));
    demandTimers.delete(suggestion.id);
    if (!current) {
      item.remove();
      return;
    }
    check = current.demand;
    viewer = data.viewer;
    create.hidden = !data.can_reply || Boolean(check);
    find("check").hidden = !check;
    retry.hidden = true;
    if (!check) return;

    const dateOnly = new Intl.DateTimeFormat("en-GB", {timeZone: "UTC", dateStyle: "medium"});
    find("question").textContent = check.question;
    find("count").textContent = (check.closed ? "Final count · " : "") + check.count + " interested · Target " + check.target;
    find("timing").textContent = (check.closed ? "Responses closed " : "Responses close ") +
      demandTime(check.deadline, check.time_zone) + ". Decision expected " +
      dateOnly.format(new Date(check.decision_date + "T00:00:00Z")) + ".";
    find("purpose").hidden = check.closed;
    const personal = find("mine");
    personal.hidden = !viewer || !check.closed;
    personal.textContent = "";
    if (!personal.hidden) {
      personal.textContent = check.my_interest
        ? "Your interest is included in the final count." : "You had no registered interest at closing.";
    }
    interest.hidden = check.closed || !viewer;
    login.hidden = check.closed || Boolean(viewer);
    interest.textContent = check.my_interest ? "Withdraw my interest" : "Register my interest";
    find("pending").hidden = !check.closed || Boolean(check.decision);
    decision.hidden = !check.closed || !data.can_reply || Boolean(check.decision);
    find("result").hidden = !check.decision;
    if (check.decision) {
      const result = check.decision;
      const outcomes = {proceed: "Proceed", revise: "Revise", pause: "Pause"};
      find("outcome").textContent = "Decision · " + outcomes[result.outcome] + " · " +
        demandTime(result.published_at, check.time_zone);
      find("reason").textContent = result.reason;
      find("next").textContent = "Next action · " + result.next_action;
      find("contributions").hidden = result.outcome === "pause" || get("trial-contributions").hidden;
      find("report").hidden = get("trial-report-public").hidden;
    }
    if (!check.closed) {
      const remaining = Date.parse(check.deadline) - Date.parse(data.server_now);
      // Recheck distant deadlines before the browser's maximum timer delay.
      demandTimers.set(suggestion.id, setTimeout(() => {
        if (!item.isConnected) return;
        if (remaining <= 2147483647) {
          interest.hidden = login.hidden = true;
          status.textContent = "Checking the final count…";
        }
        if (writing) refreshAfterWrite = true;
        else refresh();
      }, Math.min(2147483647, Math.max(0, remaining))));
    }
  }

  async function refresh() {
    const number = ++requestNumber;
    retry.disabled = true;
    try {
      const response = await fetch(conversationPath, {cache: "no-store"});
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (!item.isConnected || number !== requestNumber) return;
      display(data);
      status.textContent = "";
    } catch {
      if (number !== requestNumber) return;
      status.textContent = "Could not load the latest demand check.";
      retry.hidden = false;
    } finally {
      retry.disabled = false;
    }
  }

  async function write(suffix, method, body, button, message) {
    if (writing) return;
    writing = true;
    ++requestNumber;
    button.disabled = true;
    retry.hidden = true;
    status.textContent = "";
    try {
      const headers = {"Content-Type": "application/json", "X-CSRF-Protection": "1"};
      if (viewer) headers["X-Draft-Owner"] = viewer;
      const response = await fetch(path + suffix, {method, headers, body: JSON.stringify(body)});
      const data = await response.json();
      if (!response.ok) {
        status.textContent = data.error || "The change could not be saved.";
        retry.hidden = false;
        return;
      }
      if (!item.isConnected) return;
      display(data);
      status.textContent = message;
      if (button.closest("[hidden]")) find("question").focus();
    } catch {
      status.textContent = "Could not confirm the change. Refresh the demand check or try again.";
      retry.hidden = false;
    } finally {
      writing = false;
      button.disabled = false;
      if (refreshAfterWrite) {
        refreshAfterWrite = false;
        refresh();
      }
    }
  }

  createForm.addEventListener("submit", event => {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(createForm));
    fields.target = Number(fields.target);
    write("", "PUT", fields, event.submitter || createForm.querySelector("button"), "The demand check is open.");
  });
  interest.addEventListener("click", () => {
    const withdrawing = check.my_interest;
    write("/interest", withdrawing ? "DELETE" : "PUT", {}, interest,
      withdrawing ? "Your interest was withdrawn." : "Your interest was registered.");
  });
  decision.addEventListener("submit", event => {
    event.preventDefault();
    write("/decision", "PUT", Object.fromEntries(new FormData(decision)),
      event.submitter || decision.querySelector("button"), "The decision was published.");
  });
  retry.addEventListener("click", refresh);
  display(listing, suggestion);
}

function suggestionItem(suggestion, listing) {
  const item = get("project-suggestion").content.firstElementChild.cloneNode(true);
  item.id = "suggestion-" + suggestion.id;
  connectDemandCheck(item, suggestion, listing);
  item.querySelector(".suggestion-title").textContent = suggestion.title;
  item.querySelector(".suggestion-author").textContent = "Suggested by " + suggestion.username;
  item.querySelector(".suggestion-body").textContent = suggestion.body;
  const share = item.querySelector(".suggestion-share");
  share.href = "/ideas/" + encodeURIComponent(suggestion.id);
  share.setAttribute("aria-label", "Share idea “" + suggestion.title + "”");
  if (suggestion.reply) {
    item.querySelector(".reply-author").textContent = "By " + suggestion.reply.username;
    item.querySelector(".reply-body").textContent = suggestion.reply.body;
    item.querySelector(".organizer-reply").hidden = false;
  } else if (listing.can_reply) {
    const form = item.querySelector(".reply-form");
    form.hidden = false;
    form.addEventListener("submit", async event => {
      event.preventDefault();
      const input = form.elements.body;
      const body = input.value.trim();
      if (!body) {
        form.querySelector(".reply-status").textContent = "Enter your reply before publishing.";
        input.focus();
        return;
      }
      const button = form.querySelector("button");
      if (button.disabled) return;
      button.disabled = true;
      input.readOnly = true;
      const status = form.querySelector(".reply-status");
      status.textContent = "Publishing reply…";
      try {
        const response = await fetch(conversationPath + "/" + encodeURIComponent(suggestion.id) + "/reply", {
          method: "PUT",
          headers: { "Content-Type": "application/json", "X-CSRF-Protection": "1" },
          body: JSON.stringify({ body }),
        });
        if (response.status === 401 || response.status === 403) {
          status.textContent = "Sign in as the project organizer to publish this reply.";
          return;
        }
        if (!response.ok) throw new Error();
        const updated = await response.json();
        const saved = updated.suggestions.find(entry => entry.id === suggestion.id);
        if (!saved?.reply) throw new Error();
        const replacement = suggestionItem(saved, updated);
        item.replaceWith(replacement);
        replacement.querySelector(".organizer-reply h4").focus();
      } catch {
        status.textContent = "Publication could not be confirmed. Your reply is here to retry.";
      } finally {
        input.readOnly = false;
        button.disabled = false;
      }
    });
  }
  return item;
}

async function loadConversation() {
  const section = get("conversation");
  const status = get("conversation-status");
  const retry = get("conversation-retry");
  section.hidden = false;
  retry.hidden = true;
  status.textContent = "Loading suggestions…";
  try {
    const response = await fetch(conversationPath, { cache: "no-store" });
    if (!response.ok) throw new Error();
    const listing = await response.json();
    const items = listing.suggestions.map(suggestion => suggestionItem(suggestion, listing));
    get("project-suggestions").replaceChildren(...items);
    status.textContent = items.length ? "" : "No suggestions have been shared for this project yet.";
  } catch {
    status.textContent = "Project suggestions could not be loaded.";
    retry.hidden = false;
  }
  if (location.hash === "#conversation") section.scrollIntoView();
  else if (/^#suggestion-[1-9][0-9]*$/.test(location.hash)) {
    (get(location.hash.slice(1)) || section).scrollIntoView();
  }
}

function showProject(project) {
  if (project.id !== projectId) throw new Error("Unexpected project");
  const { profile } = project;
  get("project-title").textContent = project.name;
  get("purpose").textContent = profile.purpose || project.detail;
  const resident = project.source === "resident";
  const reference = project.source === "public_reference";
  get("proposal-type").textContent = resident ? "Resident proposal" : "Project concept";
  if (reference) {
    get("proposal-type").textContent = "Documented project · no CitizenShares offer";
    get("operations-title").textContent = "How it works";
    get("risk-title").textContent = "Project considerations";
    get("participation-title").textContent = "Community participation";
    get("milestones-title").textContent = "Project notes";
    get("measure-title").textContent = "A measure to consider";
    if (project.source_note) showSource(project.source_note);
  }
  if (resident) {
    window.showTrialContributions?.(projectId);
    window.showTrialReport?.(projectId);
  }
  if (project.submitted_by) {
    get("project-author").textContent = "Proposed by " + project.submitted_by;
    get("project-author").hidden = false;
    get("conversation-retry").addEventListener("click", loadConversation);
    window.addEventListener("pageshow", event => {
      if (event.persisted) {
        get("project-suggestions").replaceChildren();
        loadConversation();
      }
    });
    loadConversation();
  }
  for (const id of ["operations", "benefit", "risk", "participation"]) {
    get(id).textContent = profile[id] || "";
    get(id).parentElement.hidden = !profile[id];
  }
  const story = get("project-story");
  story.hidden = !story.querySelector("section:not([hidden])");
  document.title = project.name + " · CitizenShares";
  get("project-category").textContent = project.category_label;
  const milestones = profile.milestones || [];
  for (const milestone of milestones) {
    const item = document.createElement("li");
    item.textContent = milestone;
    get("milestones").append(item);
  }
  get("milestones").hidden = get("milestones-title").hidden = !milestones.length;
  get("metric").textContent = profile.metric || "";
  get("metric").parentElement.hidden = !profile.metric;
  const plan = get("project-plan");
  plan.hidden = !milestones.length && !profile.metric;
  plan.setAttribute("aria-labelledby", milestones.length ? "milestones-title" : "measure-title");
  if (!reference && project.appeal) {
    get("project-donate-off").hidden = true;
    const donate = get("project-donate");
    donate.href = project.appeal.href;
    donate.setAttribute("aria-label", "Donate in practice for " + project.name);
    donate.hidden = false;
  }
  if (!reference && project.offer_version) {
    get("agreement-link").href = projectPath + "/agreement";
    get("agreement-link").hidden = false;
    get("share-offer").href = projectPath + "/offer";
    get("share-offer").hidden = false;
  }
  get("project-content").hidden = story.hidden && plan.hidden && !project.offer_version;
  get("view-portfolio").hidden = !get("project-portfolio");
  drawProject(project);
  if (location.hash === "#practice-funding" && !get("practice-funding").hidden) {
    get("practice-funding").scrollIntoView();
  } else if (location.hash === "#investor-profiles") {
    get("investor-profiles")?.scrollIntoView();
  } else if (location.hash === "#project-portfolio") {
    get("project-portfolio")?.scrollIntoView();
  }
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
    status.textContent = "The project could not be loaded. Return to the project map to choose a project.";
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
