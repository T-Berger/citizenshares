(() => {
  const get = id => document.getElementById(id);
  const form = get("planner-form");
  const fields = {
    focus: get("proposal-focus"),
    place: get("proposal-place"),
    need: get("proposal-need"),
    step: get("proposal-step"),
  };
  const title = get("draft-title");
  const body = get("draft-body");
  const status = get("planner-status");
  const plannerKey = "citizenshares.proposalPlan.v1";
  const legacyKey = "citizenshares.squarePlan.v1";
  const ideaKey = "citizenshares.squareDraft.v1";
  const ideasUrl = "/ideas#composer-title";
  const topics = new Map([
    ["grocery", ["a village grocery", "village groceries"]],
    ["greenhouse", ["a shared greenhouse", "shared greenhouses"]],
    ["workshop", ["a repair workshop", "repair workshops"]],
    ["hall", ["a village hall", "village halls"]],
    ["solar", ["a solar canopy", "solar canopies"]],
    ["orchard", ["a community orchard", "community orchards"]],
  ]);
  let edited = null;
  let savedInTab = false;

  function values() {
    return Object.fromEntries(Object.entries(fields).map(([name, input]) => [name, input.value]));
  }

  function hasMaterial(inputs) {
    return Object.values(inputs).some(value => value.trim());
  }

  function ideaFrom(inputs) {
    const place = inputs.place.trim();
    const topic = topics.get(inputs.focus)?.[0];
    const heading = topic ? topic[0].toUpperCase() + topic.slice(1) : "Local project proposal";
    const fullTitle = place ? heading + " at " + place : heading;
    const paragraphs = [];
    if (topic) paragraphs.push("I’d like to explore " + topic + ".");
    if (place) paragraphs.push("Possible location\n" + place);
    if (inputs.need.trim()) paragraphs.push("Local need\n" + inputs.need.trim());
    if (inputs.step.trim()) paragraphs.push("Suggested first step\n" + inputs.step.trim());
    if (!paragraphs.length) paragraphs.push("I’d like to explore a new project for our community.");
    return {
      title: fullTitle.length <= title.maxLength ? fullTitle : "Proposal for " + place,
      body: paragraphs.join("\n\n"),
    };
  }

  function isDraft(value) {
    return typeof value?.title === "string" && typeof value.body === "string";
  }

  function parseStored(raw) {
    try { return JSON.parse(raw); } catch { return null; }
  }

  function restoreFields(inputs) {
    if (!inputs || !Object.keys(fields).every(name => typeof inputs[name] === "string")) return false;
    fields.focus.value = topics.has(inputs.focus) || inputs.focus === "other" ? inputs.focus : "";
    for (const name of ["place", "need", "step"]) fields[name].value = inputs[name].slice(0, fields[name].maxLength);
    return true;
  }

  function restoreEdited(draft, basis) {
    if (isDraft(draft)) {
      edited = { title: draft.title.slice(0, title.maxLength), body: draft.body.slice(0, body.maxLength), basis };
    }
  }

  function loadSaved(state) {
    if (!restoreFields(state?.inputs)) return false;
    savedInTab = true;
    edited = null;
    if (typeof state.edited?.basis === "string") restoreEdited(state.edited, state.edited.basis);
    return true;
  }

  function remember() {
    try {
      sessionStorage.setItem(plannerKey, JSON.stringify({ inputs: values(), edited }));
      savedInTab = true;
      return true;
    } catch {
      savedInTab = false;
      status.textContent = "This tab could not save your changes. Copy your draft before leaving.";
      return false;
    }
  }

  function migrate(previous) {
    if (!previous || !Array.isArray(previous.plots)) return;
    const uses = previous.plots.slice(0, 3).filter(use => topics.has(use));
    if (!uses.length && !(previous.draft?.edited && isDraft(previous.draft))) return;
    const counts = new Map();
    for (const use of uses) counts.set(use, (counts.get(use) || 0) + 1);
    const categories = [...counts.keys()];
    fields.focus.value = categories.length === 1 ? categories[0] : categories.length ? "other" : "";
    if (uses.length > 1) {
      const descriptions = categories.map(use => {
        const [singular, plural] = topics.get(use);
        const count = counts.get(use);
        return count === 1 ? singular : (count === 2 ? "two " : "three ") + plural;
      });
      const list = new Intl.ListFormat("en", { type: "conjunction" }).format(descriptions);
      fields.need.value = "Could " + list + " serve local needs?";
    }
    if (previous.draft?.edited === true) restoreEdited(previous.draft, JSON.stringify(values()));
    if (remember()) sessionStorage.removeItem(legacyKey);
  }

  function restore() {
    try {
      const state = parseStored(sessionStorage.getItem(plannerKey));
      if (!loadSaved(state)) migrate(parseStored(sessionStorage.getItem(legacyKey)));
    } catch {
      // The form and draft editor also work without browser storage.
    }
  }

  function hideFeedback() {
    status.textContent = "";
    get("copy-text").value = "";
    get("manual-copy").hidden = true;
    get("draft-conflict").hidden = true;
  }

  function render() {
    const inputs = values();
    const material = hasMaterial(inputs);
    if (!material && !edited?.title.trim() && !edited?.body.trim()) edited = null;
    const visible = material || Boolean(edited);
    get("draft-placeholder").hidden = visible;
    get("draft-content").hidden = !visible;
    get("regenerate-draft").hidden = !material || !edited || edited.basis === JSON.stringify(inputs);
    const draft = edited ?? (material ? ideaFrom(inputs) : { title: "", body: "" });
    if (title.value !== draft.title) title.value = draft.title;
    if (body.value !== draft.body) body.value = draft.body;
  }

  function inputsChanged() {
    hideFeedback();
    render();
    remember();
  }

  function editDraft() {
    const inputs = values();
    const generated = ideaFrom(inputs);
    if ((title.value === generated.title && body.value === generated.body) ||
        (!hasMaterial(inputs) && !title.value && !body.value)) {
      edited = null;
    } else {
      edited = { title: title.value, body: body.value, basis: edited?.basis ?? JSON.stringify(inputs) };
    }
    hideFeedback();
    render();
    remember();
  }

  function resetPlanner() {
    edited = null;
    form.reset();
    hideFeedback();
    render();
  }

  function currentIdea() {
    for (const [input, label, min, max] of [[title, "title", 3, 100], [body, "suggestion", 10, 1500]]) {
      const length = Array.from(input.value.trim()).length;
      if (length < min || length > max) {
        status.textContent = "Write a " + label + " between " + min + " and " + max + " characters.";
        input.focus();
        return null;
      }
    }
    return { title: title.value.trim(), body: body.value.trim() };
  }

  function openIdeas(replace) {
    hideFeedback();
    const idea = currentIdea();
    if (!idea) return;
    let transferred = false;
    try {
      const previous = parseStored(sessionStorage.getItem(ideaKey));
      if (!replace && isDraft(previous) && (previous.title || previous.body) &&
          (previous.title !== idea.title || previous.body !== idea.body)) {
        get("draft-conflict").hidden = false;
        get("open-existing").focus();
        return;
      }
      sessionStorage.setItem(ideaKey, JSON.stringify(idea));
      transferred = true;
      sessionStorage.removeItem(legacyKey);
      sessionStorage.removeItem(plannerKey);
    } catch {
      status.textContent = transferred
        ? "Village ideas received your draft, but this tab could not clear the planner."
        : "This tab could not pass your draft to Village ideas. You can still copy it.";
      return;
    }
    resetPlanner();
    location.assign(ideasUrl);
  }

  form.addEventListener("submit", event => event.preventDefault());
  fields.focus.addEventListener("change", inputsChanged);
  for (const input of [fields.place, fields.need, fields.step]) input.addEventListener("input", inputsChanged);
  for (const input of [title, body]) input.addEventListener("input", editDraft);
  get("regenerate-draft").addEventListener("click", () => {
    edited = null;
    inputsChanged();
    title.focus();
  });
  get("use-example").addEventListener("click", () => {
    if (edited || hasMaterial(values())) return;
    fields.focus.value = "workshop";
    fields.place.value = "Mill Lane village hall";
    fields.need.value = "Neighbors need a place to mend household items and borrow tools.";
    fields.step.value = "Ask the hall committee about a monthly repair morning.";
    inputsChanged();
    fields.place.focus();
  });
  get("copy-proposal").addEventListener("click", async () => {
    hideFeedback();
    const idea = currentIdea();
    if (!idea) return;
    const text = idea.title + "\n\n" + idea.body;
    let copied = true;
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      copied = false;
    }
    if (title.value.trim() !== idea.title || body.value.trim() !== idea.body) return;
    if (copied) {
      status.textContent = "Proposal copied.";
    } else {
      const manual = get("copy-text");
      manual.value = text;
      get("manual-copy").hidden = false;
      manual.focus();
      manual.select();
      status.textContent = "Your proposal is selected. Use your device’s Copy command.";
    }
  });
  get("open-ideas").addEventListener("click", () => openIdeas(false));
  get("replace-draft").addEventListener("click", () => openIdeas(true));
  get("open-existing").addEventListener("click", () => location.assign(ideasUrl));
  window.addEventListener("pageshow", event => {
    if (!event.persisted || !savedInTab) return;
    try {
      const state = parseStored(sessionStorage.getItem(plannerKey));
      if (loadSaved(state)) {
        hideFeedback();
        render();
      } else resetPlanner();
    } catch { /* In-memory edits remain usable when storage is unavailable. */ }
  });
  restore();
  render();
})();
