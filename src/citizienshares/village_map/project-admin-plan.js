import { showJurisdiction, textElement } from "./guide-sources.js";

const byId = id => document.getElementById(id);
const countries = { france: "France", germany: "Germany", ireland: "Ireland", uk: "United Kingdom", other: "Another country", undecided: "Still deciding" };
const taskFields = { milestone: 180, owner: 50, preparation: 300, cost_to_check: 240 };
const bounded = (value, max) => typeof value === "string" && value.trim().length > 0 && Array.from(value).length <= max;
const key = value => value.trim().normalize("NFC").toLowerCase().replace(/\s+/g, " ");

function validResult(data) {
  const card = data?.jurisdiction;
  return ["local", "openai"].includes(data?.mode)
    && (data.intake_question === undefined || bounded(data.intake_question, 300))
    && Array.isArray(data.tasks) && data.tasks.length >= 2 && data.tasks.length <= 3
    && data.tasks.every(task => Object.entries(taskFields).every(([name, max]) => bounded(task?.[name], max)))
    && bounded(card?.title, 250) && bounded(card.action, 2000) && bounded(card.question, 1000)
    && Array.isArray(card.sources) && card.sources.length > 0 && card.sources.length <= 12
    && card.sources.every(source => bounded(source?.label, 300) && bounded(source.url, 2000));
}

export function createAdminPlanner(getJurisdiction, saveDraft) {
  const panel = byId("admin-planner");
  const description = byId("admin-description");
  const request = byId("request-admin-plan");
  const status = byId("admin-status");
  const result = byId("admin-result");
  const tasks = byId("admin-tasks");
  const slots = [1, 2, 3].map(i => byId("milestone-" + i));
  let country;
  let purpose;
  let saved = null;
  let pending;

  function cancelRequest() {
    pending?.abort();
    pending = undefined;
    request.disabled = false;
    panel.removeAttribute("aria-busy");
    status.textContent = "";
  }

  function clearPlan() {
    cancelRequest();
    saved = null;
    result.hidden = true;
    tasks.replaceChildren();
    byId("admin-mode").textContent = "";
    byId("admin-intake").querySelector("p").textContent = "";
    byId("admin-guidance").replaceChildren();
  }

  function syncContext() {
    const nextCountry = byId("country").value.trim();
    const nextPurpose = byId("purpose").value.trim();
    if (country === nextCountry && purpose === nextPurpose) return;
    clearPlan();
    if (purpose !== nextPurpose) description.value = nextPurpose;
    country = nextCountry;
    purpose = nextPurpose;
    byId("admin-country").textContent = countries[getJurisdiction()];
  }

  function syncMilestones() {
    const values = slots.map(field => key(field.value));
    for (const button of tasks.querySelectorAll("button")) {
      const added = values.includes(key(button.dataset.milestone));
      button.disabled = added || !values.includes("");
      button.textContent = added ? "Already in milestones" : button.disabled ? "All three milestone slots are filled" : "Add to milestones";
    }
  }

  function taskRow(task, index) {
    const row = document.createElement("li");
    const heading = textElement("h4", task.milestone);
    heading.id = "admin-task-" + index;
    const details = document.createElement("dl");
    for (const [label, value] of [["Suggested lead", task.owner], ["Prepare", task.preparation], ["Cost to check", task.cost_to_check]]) {
      details.append(textElement("dt", label), textElement("dd", value));
    }
    const add = document.createElement("button");
    add.type = "button";
    add.className = "secondary";
    add.setAttribute("aria-describedby", heading.id);
    add.dataset.milestone = task.milestone;
    add.addEventListener("click", () => {
      const empty = slots.find(field => !field.value.trim());
      if (!empty || slots.some(field => key(field.value) === key(task.milestone))) return;
      empty.value = task.milestone;
      byId("optional-plan").open = true;
      empty.dispatchEvent(new Event("input", { bubbles: true }));
      empty.focus();
    });
    row.append(heading, details, add);
    return row;
  }

  function render(data) {
    tasks.replaceChildren(...data.tasks.map(taskRow));
    syncMilestones();
    byId("admin-mode").textContent = data.mode === "openai" ? "Prepared with OpenAI" : "Prepared from the local guide";
    const intake = byId("admin-intake");
    intake.hidden = data.mode !== "openai" || !data.intake_question;
    intake.querySelector("p").textContent = intake.hidden ? "" : data.intake_question;
    const guidance = byId("admin-guidance");
    showJurisdiction(guidance, data.jurisdiction, "h4");
    for (const link of guidance.querySelectorAll("a")) {
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.append(" (opens in a new tab)");
    }
    result.hidden = false;
  }

  description.addEventListener("input", () => {
    const hadPlan = Boolean(saved);
    clearPlan();
    if (hadPlan) saveDraft();
  });
  for (const field of slots) field.addEventListener("input", syncMilestones);

  request.addEventListener("click", async () => {
    syncContext();
    const question = description.value.trim();
    if (!question) {
      status.textContent = "Describe the project before asking for tasks.";
      description.focus();
      return;
    }
    cancelRequest();
    const controller = new AbortController();
    pending = controller;
    request.disabled = true;
    panel.setAttribute("aria-busy", "true");
    status.textContent = "Preparing admin tasks…";
    const jurisdiction = getJurisdiction();
    try {
      const response = await fetch("/api/v1/legal-guide", {
        method: "POST", credentials: "omit", signal: controller.signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role: "organizer", jurisdiction, question, workflow: "project_plan" }),
      });
      const data = await response.json();
      if (controller.signal.aborted) return;
      if (!response.ok) {
        status.textContent = response.status === 400 && typeof data.error === "string"
          ? data.error : "Could not prepare tasks. Try again when you're ready.";
        return;
      }
      if (!validResult(data)) throw new Error("Incomplete plan");
      const { mode, intake_question, tasks, jurisdiction: card } = data;
      saved = { country, purpose, description: question, result: { mode, intake_question, tasks, jurisdiction: card } };
      render(saved.result);
      saveDraft();
      status.textContent = "Admin tasks are ready.";
      if (panel.open && (document.activeElement === document.body || panel.contains(document.activeElement))) {
        byId("admin-result-title").focus();
      }
    } catch {
      if (!controller.signal.aborted) status.textContent = "Could not load the admin tasks. You can try again or continue your project.";
    } finally {
      if (pending === controller) {
        pending = undefined;
        request.disabled = false;
        panel.removeAttribute("aria-busy");
      }
    }
  });

  return {
    syncContext, cancelRequest,
    snapshot: () => saved,
    restore(record) {
      syncContext();
      if (!record || record.country !== country || record.purpose !== purpose || !bounded(record.description, 800) || !validResult(record.result)) return;
      saved = record;
      description.value = record.description;
      render(record.result);
      panel.open = true;
    },
    reset() {
      clearPlan();
      country = purpose = undefined;
      description.value = "";
      panel.open = false;
    },
  };
}
