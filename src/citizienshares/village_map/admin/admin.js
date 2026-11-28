import { cafeExample } from "./cafe-example.js";

const form = document.getElementById("offer-form");
const project = document.getElementById("project");
const terms = document.getElementById("terms");
const fields = Array.from(terms.querySelectorAll("[name]"));
const example = document.getElementById("fill-example");
const exampleStatus = document.getElementById("example-status");
const contextStatus = document.getElementById("context-status");
const retry = document.getElementById("retry");
const publish = document.getElementById("publish");
const submitError = document.getElementById("submit-error");
const drafts = new Map();
let activeProject = "";
let csrfToken = "";
let cafeAvailable = false;

function changeProject() {
  if (activeProject) {
    drafts.set(activeProject, Object.fromEntries(fields.map(field => [field.name, field.value])));
  }
  activeProject = project.value;
  const draft = drafts.get(activeProject);
  for (const field of fields) field.value = draft?.[field.name] ?? field.defaultValue;
  terms.disabled = !activeProject;
  example.hidden = !cafeAvailable || (activeProject !== "" && activeProject !== "cafe-bakery");
  exampleStatus.textContent = "";
  submitError.textContent = "";
}

function fillExample() {
  if (!cafeAvailable || (project.value && project.value !== "cafe-bakery")) return;
  if (!project.value) {
    project.value = "cafe-bakery";
    changeProject();
  }
  let filled = 0;
  for (const field of fields) {
    if (field.value === "") {
      field.value = cafeExample[field.name];
      filled += 1;
    }
  }
  exampleStatus.textContent = filled
    ? "Empty fields filled with the café example. Review the terms below."
    : "All fields already have a value.";
}

async function loadProjects() {
  retry.hidden = true;
  contextStatus.textContent = "Loading available projects…";
  try {
    const response = await fetch("/admin/offers/context", { cache: "no-store" });
    if (!response.ok) throw new Error("Project list unavailable");
    const context = await response.json();
    if (!Array.isArray(context.projects) || !context.csrf_token) throw new Error("Missing context");
    if (!context.projects.length) {
      contextStatus.textContent = "There are no village projects available for a new offer.";
      return;
    }
    csrfToken = context.csrf_token;
    cafeAvailable = context.projects.some(item => item.id === "cafe-bakery");
    for (const item of context.projects) project.add(new Option(item.name, item.id));
    changeProject();
    form.hidden = false;
    contextStatus.textContent = "";
  } catch {
    contextStatus.textContent = "The available projects could not be loaded.";
    retry.hidden = false;
  }
}

async function publishOffer(event) {
  event.preventDefault();
  if (publish.disabled) return;
  const payload = Object.fromEntries(new FormData(form));
  publish.disabled = true;
  publish.textContent = "Publishing…";
  form.inert = true;
  submitError.textContent = "";
  try {
    const response = await fetch("/admin/offers", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
      body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (response.status !== 201) {
      submitError.textContent = result.error || "The offer could not be published.";
      return;
    }
    document.getElementById("published-offer").href = result.offer_url;
    document.getElementById("published-project").href = "/projects/" + encodeURIComponent(project.value);
    document.getElementById("published-comparison").href = result.compare_url;
    form.hidden = true;
    document.getElementById("result").hidden = false;
    document.getElementById("result-title").focus();
  } catch {
    submitError.textContent = "The server response could not be read. Check the project directory to see whether the offer was published.";
  } finally {
    form.inert = false;
    publish.disabled = false;
    publish.textContent = "Publish offer";
    if (submitError.textContent) submitError.focus();
  }
}

project.addEventListener("change", changeProject);
example.addEventListener("click", fillExample);
retry.addEventListener("click", loadProjects);
form.addEventListener("submit", publishOffer);
loadProjects();
