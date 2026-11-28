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
const donationSettings = document.getElementById("donation-settings");
const donationProject = document.getElementById("donation-project");
const donationToggle = document.getElementById("donation-toggle");
const donationState = document.getElementById("donation-state");
const donationError = document.getElementById("donation-error");
const donationLink = document.getElementById("donation-project-link");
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

function showDonationSetting() {
  const option = donationProject.selectedOptions[0];
  const active = option.dataset.active === "true";
  donationState.textContent = "Practice donations are " + (active ? "active" : "inactive") + " for " + option.text + ".";
  donationToggle.textContent = active ? "Deactivate donations" : "Activate donations";
  donationToggle.hidden = false;
  donationLink.href = "/projects/" + encodeURIComponent(option.value);
  donationLink.hidden = false;
  donationError.textContent = "";
}

async function saveDonationSetting(event) {
  event.preventDefault();
  if (donationToggle.disabled || !donationProject.value) return;
  const option = donationProject.selectedOptions[0];
  const active = option.dataset.active !== "true";
  donationToggle.disabled = donationProject.disabled = true;
  donationError.textContent = "";
  donationState.textContent = "Saving the donation setting…";
  try {
    const response = await fetch("/admin/projects/" + encodeURIComponent(option.value) + "/donations", {
      method: "PUT",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
      body: JSON.stringify({ active }),
    });
    const result = await response.json();
    if (!response.ok) {
      donationState.textContent = "";
      donationError.textContent = result.error || "The donation setting could not be saved.";
      return;
    }
    option.dataset.active = String(result.active);
    showDonationSetting();
  } catch {
    donationState.textContent = "";
    donationError.textContent = "The change could not be confirmed. Try again or reload the page to check the current setting.";
  } finally {
    donationToggle.disabled = donationProject.disabled = false;
  }
}

async function loadProjects() {
  retry.hidden = true;
  contextStatus.textContent = "Loading available projects…";
  try {
    const response = await fetch("/admin/offers/context", { cache: "no-store" });
    if (!response.ok) throw new Error("Project list unavailable");
    const context = await response.json();
    if (!Array.isArray(context.projects) || !Array.isArray(context.donation_projects) || !context.csrf_token) throw new Error("Missing context");
    csrfToken = context.csrf_token;
    for (const item of context.donation_projects) {
      const option = new Option(item.name, item.id);
      option.dataset.active = String(item.active);
      donationProject.add(option);
    }
    donationSettings.hidden = !context.donation_projects.length;
    document.getElementById("donations-paused").hidden = !context.donations_paused;
    if (!context.projects.length) {
      contextStatus.textContent = "There are no village projects available for a new offer.";
      return;
    }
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
donationProject.addEventListener("change", showDonationSetting);
donationSettings.addEventListener("submit", saveDonationSetting);
loadProjects();
