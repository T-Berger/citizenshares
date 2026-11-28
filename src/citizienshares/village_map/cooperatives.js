import { mountRegister } from "./scic-register.js";
import { mountBallots } from "./scic-ballots.js";
import { mountStatutes } from "./scic-statutes.js";

const byId = id => document.getElementById("coop-" + id);
const api = "/api/v1/account/cooperatives";
const statusNames = { planning: "Planning", active: "Active", paused: "Paused", completed: "Completed" };
const roleNames = { manager: "Manager", shareholder: "Project participant" };
const stepStatuses = { open: "Open", working: "In progress", blocked: "Blocked", done: "Done" };
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

let workspaceOwner = null;
let projects = [];
let selectedId = null;
let detail = null;
let editingId = null;
let readVersion = 0;
let writing = false;
let pendingRemoval = null;
let governanceView = null;

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function notify(message, error = false) {
  byId("notice").textContent = message;
  byId("notice").dataset.error = String(error);
}

function showPanel(panel) {
  for (const id of ["start", "editor", "join-panel", "detail"]) byId(id).hidden = id !== panel;
}

function clearCode() {
  byId("invite-result").hidden = true;
  byId("invite-code").value = "";
  byId("expires").textContent = "";
}

function closeConfirmation() {
  pendingRemoval = null;
  byId("confirm").hidden = true;
}

function clearGovernance() {
  governanceView = null;
  for (const name of ["register", "statutes", "ballots"]) {
    byId(name).hidden = true;
    byId(name).replaceChildren();
  }
}

function showGovernance(project) {
  const base = projectPath(project.id);
  if (governanceView && governanceView.baseUrl === api + base
      && governanceView.username === workspaceOwner && governanceView.manager === (project.role === "manager")) return;
  clearGovernance();
  const context = {
    manager: project.role === "manager",
    username: workspaceOwner,
    async request(suffix, method = "GET", data) {
      try {
        return await request(base + suffix, method, data);
      } catch (error) {
        const failedWorkspaceRead = method === "GET" && ["/register", "/ballots", "/statutes"].includes(suffix);
        if (context.current() && (error.status === 401 || (failedWorkspaceRead && [403, 404].includes(error.status)))) {
          showGuest();
          byId("retry").hidden = error.status === 401;
          notify(error.message, true);
        }
        throw error;
      }
    },
    baseUrl: api + base,
    onError,
    current: () => governanceView === context,
    notify,
    mutate,
  };
  governanceView = context;
  byId("register-link").hidden = !context.manager;
  if (context.manager) mountRegister(byId("register"), context);
  mountStatutes(byId("statutes"), context);
  mountBallots(byId("ballots"), context);
}

function resetForms() {
  clearGovernance();
  for (const name of ["project-form", "join-form", "update-form"]) byId(name).reset();
  byId("compose").open = false;
  clearCode();
  closeConfirmation();
}

function showGuest() {
  readVersion++;
  workspaceOwner = null;
  selectedId = null;
  detail = null;
  projects = [];
  resetForms();
  for (const id of ["projects", "updates", "members", "org", "project-title", "milestone", "description", "formation-steps", "formation-progress"]) {
    byId(id).replaceChildren();
  }
  showPanel(null);
  byId("workspace").hidden = byId("retry").hidden = true;
  byId("guest").hidden = byId("sign-in").hidden = false;
}

async function request(path = "", method = "GET", body) {
  const options = { method, cache: "no-store", credentials: "same-origin" };
  if (body !== undefined) {
    options.headers = {
      "Content-Type": "application/json", "X-CSRF-Protection": "1", "X-Draft-Owner": workspaceOwner,
    };
    options.body = JSON.stringify(body);
  }
  const response = await fetch(api + path, options);
  const result = await response.json().catch(() => ({}));
  if (response.ok) return result;
  const error = new Error(result.error || "The workspace request failed. Please try again.");
  error.status = response.status;
  error.currentStep = result.current_step;
  throw error;
}

function projectPath(id = selectedId) {
  return "/" + encodeURIComponent(id);
}

function onError(error) {
  if (error.status === 401) {
    showGuest();
    notify("Sign in to open your cooperative workspace.");
    return;
  }
  notify(error.message || "The workspace could not be reached. Please try again.", true);
}

function drawList() {
  const nav = byId("projects");
  nav.replaceChildren();
  byId("no-projects").hidden = projects.length > 0;
  for (const project of projects) {
    const button = node("button", "coop-project-choice");
    button.type = "button";
    button.append(node("span", "", project.name), node("small", "", project.cooperative));
    if (project.id === selectedId) button.setAttribute("aria-current", "true");
    button.addEventListener("click", () => openProject(project.id, true));
    nav.append(button);
  }
}

function readFields(form) {
  return Object.fromEntries(Array.from(new FormData(form), ([key, value]) => [key, value.trim()]));
}

function postMeta(item) {
  const meta = node("p", "coop-meta");
  const when = node("time", "", dateFormat.format(new Date(item.created_at)));
  when.dateTime = item.created_at;
  meta.append(item.author + " · " + roleNames[item.role] + " · ", when);
  return meta;
}

function drawUpdate(item) {
  const article = node("article", "coop-update");
  const heading = node("h3", "", item.title);
  heading.id = "coop-update-" + item.id;
  heading.tabIndex = -1;
  article.setAttribute("aria-labelledby", heading.id);
  article.append(heading, postMeta(item), node("p", "coop-prose", item.body));
  if (item.replies.length) {
    const list = node("ol", "coop-replies");
    list.setAttribute("aria-label", "Replies to " + item.title);
    for (const reply of item.replies) {
      const row = node("li", "coop-reply");
      row.append(postMeta(reply), node("p", "coop-prose", reply.body));
      list.append(row);
    }
    article.append(list);
  }
  const disclosure = node("details", "coop-disclosure");
  const summary = node("summary", "", "Reply to update");
  summary.setAttribute("aria-label", "Reply to " + item.title);
  const form = node("form");
  form.method = "post";
  const label = node("label", "", "Your reply");
  const message = node("textarea");
  message.name = "body";
  message.rows = 3;
  message.maxLength = 2000;
  message.required = true;
  label.append(message);
  const submit = node("button", "coop-button", "Post reply");
  submit.type = "submit";
  form.append(label, submit);
  form.addEventListener("submit", event => {
    event.preventDefault();
    mutate(async () => {
      await request(projectPath() + "/updates/" + encodeURIComponent(item.id) + "/replies", "POST", readFields(form));
      await refreshDetail();
      document.getElementById(heading.id)?.focus();
      notify("Your reply was posted.");
    });
  });
  disclosure.append(summary, form);
  article.append(disclosure);
  return article;
}

function prepareRemoval(username, trigger) {
  pendingRemoval = { username, trigger };
  byId("confirm-text").textContent = username
    ? "Remove " + username + "’s workspace access and organization voting mandates for this project?"
    : "Cancel all unused invitations to this project?";
  byId("approve").textContent = username ? "Remove access" : "Cancel unused codes";
  byId("keep").textContent = username ? "Keep access" : "Keep codes";
  byId("confirm").hidden = false;
  byId("keep").focus();
}

function drawAccess() {
  const count = detail.pending_invitations;
  byId("invite-count").textContent = count === 1 ? "1 unused invitation." : count + " unused invitations.";
  byId("cancel-invites").hidden = count === 0;
  byId("no-members").hidden = detail.members.length > 0;
  byId("members").replaceChildren(...detail.members.map(member => {
    const row = node("li", "coop-member");
    const remove = node("button", "coop-link-button", "Remove access");
    remove.type = "button";
    remove.setAttribute("aria-label", "Remove access for " + member.username);
    remove.addEventListener("click", () => prepareRemoval(member.username, remove));
    row.append(node("span", "", member.username), remove);
    return row;
  }));
}

function formationCount() {
  const steps = detail.formation?.steps || [];
  byId("formation-progress").textContent = steps.length
    ? steps.filter(step => step.status === "done").length + " of " + steps.length + " steps done."
    : "";
}

function showRecordedStep(row, step) {
  const status = row.querySelector(".coop-step-status");
  status.textContent = stepStatuses[step.status];
  status.dataset.status = step.status;
  for (const field of row.querySelectorAll("[data-field]")) field.textContent = step[field.dataset.field];
  row.querySelector("[data-saved-note]").hidden = row.querySelector('[data-field="note"]').hidden = !step.note;
}

function formationStep(step, project) {
  const row = byId("formation-step").content.firstElementChild.cloneNode(true);
  row.querySelector(".coop-step-title").textContent = step.title;
  showRecordedStep(row, step);
  const form = row.querySelector("form");
  if (project.role !== "manager") {
    form.remove();
    return row;
  }
  const status = form.elements.namedItem("status");
  status.id = "coop-step-status-" + step.id;
  form.querySelector(".coop-step-select-label").htmlFor = status.id;
  for (const [value, label] of Object.entries(stepStatuses)) status.add(new Option(label, value));
  status.value = step.status;
  const note = form.elements.namedItem("note");
  note.value = step.note;
  const hint = form.querySelector(".coop-step-hint");
  hint.id = "coop-step-hint-" + step.id;
  note.setAttribute("aria-describedby", hint.id);
  function noteHint() {
    note.required = ["done", "blocked"].includes(status.value);
    const guidance = {
      done: "Enter a brief reference to the evidence reviewed.",
      blocked: "Describe the obstacle and which role can resolve it.",
    };
    hint.textContent = (guidance[status.value] || "You can leave a short note for the next person.")
      + " Project members can read it. Keep names and original records in restricted storage.";
  }
  noteHint();
  status.addEventListener("change", noteHint);
  let revision = step.revision;
  form.addEventListener("submit", event => {
    event.preventDefault();
    mutate(async () => {
      const version = readVersion;
      const values = { ...readFields(form), revision };
      const path = projectPath(project.id) + "/formation/" + encodeURIComponent(step.id);
      try {
        const result = await request(path, "PUT", values);
        if (version !== readVersion) return;
        detail.formation = result.formation;
        const saved = result.formation.steps.find(item => item.id === step.id);
        const updated = formationStep(saved, project);
        updated.querySelector("details").open = true;
        row.replaceWith(updated);
        formationCount();
        updated.querySelector("summary").focus();
        notify(saved.title + " saved.");
      } catch (error) {
        if (version !== readVersion) return;
        if (error.status !== 409 || error.currentStep?.id !== step.id) throw error;
        const current = error.currentStep;
        detail.formation.steps = detail.formation.steps.map(item => item.id === step.id ? current : item);
        revision = current.revision;
        showRecordedStep(row, current);
        formationCount();
        const warning = form.querySelector(".coop-step-conflict");
        warning.hidden = false;
        warning.textContent = "Another edit was saved. Review the current status and handoff note above, then save your changes again.";
      }
    });
  });
  return row;
}

function drawFormation() {
  const { formation, project } = detail;
  const manager = project.role === "manager";
  byId("formation").hidden = !formation && !manager;
  byId("formation-offer").hidden = Boolean(formation) || !manager;
  byId("formation-access").hidden = !formation;
  byId("formation-steps").replaceChildren(...(formation?.steps || []).map(step => formationStep(step, project)));
  formationCount();
}

function drawProject() {
  const project = detail.project;
  const manager = project.role === "manager";
  byId("org").textContent = project.cooperative;
  byId("project-title").textContent = project.name;
  byId("description").textContent = project.description;
  byId("description").hidden = !project.description;
  byId("status").textContent = statusNames[project.status];
  byId("role").textContent = roleNames[project.role];
  byId("milestone").textContent = project.next_milestone || "No milestone set";
  byId("edit").hidden = byId("compose").hidden = byId("access").hidden = !manager;
  byId("updates").replaceChildren(...detail.updates.map(drawUpdate));
  byId("no-updates").hidden = detail.updates.length > 0;
  drawFormation();
  if (manager) drawAccess();
  showGovernance(project);
  showPanel("detail");
}

async function refreshDetail() {
  const version = ++readVersion;
  const result = await request(projectPath());
  if (version !== readVersion) return false;
  detail = result;
  drawProject();
  return true;
}

async function openProject(id, focus = false) {
  selectedId = id;
  detail = null;
  resetForms();
  drawList();
  showPanel(null);
  notify("Loading project…");
  byId("retry").hidden = true;
  const version = readVersion + 1;
  try {
    if (!await refreshDetail()) return;
    notify("");
    if (focus) byId("project-title").focus();
  } catch (error) {
    if (version !== readVersion) return;
    onError(error);
    if (error.status !== 401) byId("retry").hidden = false;
  }
}

async function load() {
  const version = ++readVersion;
  byId("retry").hidden = true;
  notify("Loading workspace…");
  try {
    const result = await request();
    if (version !== readVersion) return;
    workspaceOwner = result.username;
    projects = result.projects;
    byId("guest").hidden = byId("sign-in").hidden = true;
    byId("workspace").hidden = false;
    const selected = projects.find(project => project.id === selectedId) || projects[0];
    if (selected) {
      await openProject(selected.id);
    } else {
      selectedId = detail = null;
      resetForms();
      drawList();
      showPanel("start");
      notify("");
    }
  } catch (error) {
    if (version !== readVersion) return;
    if (error.status === 401) {
      showGuest();
      notify("");
    } else {
      onError(error);
      byId("retry").hidden = false;
    }
  }
}

function openForm(panel, project = null) {
  readVersion++;
  clearGovernance();
  notify("");
  clearCode();
  closeConfirmation();
  byId("retry").hidden = true;
  if (panel === "editor") {
    editingId = project?.id ?? null;
    const form = byId("project-form");
    form.reset();
    if (project) {
      for (const field of ["cooperative", "name", "description", "status", "next_milestone"]) {
        form.elements.namedItem(field).value = project[field];
      }
    }
    byId("editor-title").textContent = project ? "Edit project" : "Create a project";
    byId("save").textContent = project ? "Save changes" : "Create project";
  } else {
    byId("join-form").reset();
  }
  showPanel(panel);
  byId(panel === "editor" ? "editor-title" : "join-title").focus();
}

async function mutate(operation) {
  if (writing) return;
  writing = true;
  byId("workspace").setAttribute("aria-busy", "true");
  const controls = Array.from(byId("workspace").querySelectorAll("button:enabled"));
  for (const button of controls) button.disabled = true;
  try {
    await operation();
  } catch (error) {
    if (error.status === 409) {
      showGuest();
      await load();
    }
    if ([403, 404].includes(error.status) && selectedId && byId("join-panel").hidden) await load();
    onError(error);
  } finally {
    writing = false;
    byId("workspace").removeAttribute("aria-busy");
    for (const button of controls) button.disabled = false;
  }
}

function submitForm(name, operation) {
  const form = byId(name);
  form.addEventListener("submit", event => {
    event.preventDefault();
    mutate(() => operation(readFields(form)));
  });
}

async function selectSaved(project, message) {
  const index = projects.findIndex(existing => existing.id === project.id);
  if (index === -1) projects.unshift(project);
  else projects[index] = project;
  await openProject(project.id, true);
  if (detail?.project.id === project.id) notify(message);
}

byId("retry").addEventListener("click", load);
byId("formation-start").addEventListener("click", () => mutate(async () => {
  const version = readVersion;
  const result = await request(projectPath() + "/formation", "POST", {});
  if (version !== readVersion) return;
  detail.formation = result.formation;
  drawFormation();
  byId("formation-title").focus();
  notify("Formation checklist started.");
}));
byId("create").addEventListener("click", () => openForm("editor"));
byId("edit").addEventListener("click", () => openForm("editor", detail.project));
byId("join").addEventListener("click", () => openForm("join-panel"));
for (const button of document.querySelectorAll("[data-coop-cancel]")) {
  button.addEventListener("click", () => {
    notify("");
    if (selectedId) openProject(selectedId, true);
    else {
      showPanel("start");
      byId("list-title").focus();
    }
  });
}
submitForm("project-form", async values => {
  const editing = Boolean(editingId);
  const result = await request(editing ? projectPath(editingId) : "", editing ? "PUT" : "POST", values);
  await selectSaved(result.project, editing ? "Project changes saved." : "Project created.");
});
submitForm("join-form", async values => {
  const result = await request("/redeem", "POST", values);
  await selectSaved(result.project, "You joined the project.");
});
submitForm("update-form", async values => {
  await request(projectPath() + "/updates", "POST", values);
  byId("update-form").reset();
  byId("compose").open = false;
  await refreshDetail();
  byId("updates-title").focus();
  notify("Your update was posted.");
});
byId("invite").addEventListener("click", () => mutate(async () => {
  const { token, expires_at } = await request(projectPath() + "/invitations", "POST", {});
  byId("invite-code").value = token;
  byId("expires").textContent = "Expires " + dateFormat.format(new Date(expires_at)) + ". Share this code privately.";
  byId("invite-result").hidden = false;
  byId("invite-code").focus();
  byId("invite-code").select();
  await refreshDetail();
  notify("Invitation created. Copy the code before leaving this project.");
}));
byId("copy").addEventListener("click", async () => {
  const input = byId("invite-code");
  try {
    await navigator.clipboard.writeText(input.value);
    notify("Invitation code copied.");
  } catch {
    input.focus();
    input.select();
    notify("The code is selected. Use your device’s copy command.");
  }
});
byId("cancel-invites").addEventListener("click", event => prepareRemoval(null, event.currentTarget));
byId("keep").addEventListener("click", () => {
  const trigger = pendingRemoval?.trigger;
  closeConfirmation();
  trigger?.focus();
});
byId("approve").addEventListener("click", () => mutate(async () => {
  const { username } = pendingRemoval;
  const suffix = username ? "/members" : "/invitations";
  await request(projectPath() + suffix, "DELETE", username ? { username } : {});
  closeConfirmation();
  if (username) clearGovernance();
  if (!username) clearCode();
  await refreshDetail();
  byId("access-title").focus();
  notify(username ? "Workspace access removed." : "Unused invitations cancelled.");
}));
window.addEventListener("pageshow", event => {
  if (event.persisted) {
    showGuest();
    load();
  }
});
load();
