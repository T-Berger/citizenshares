(() => {
  const studio = document.getElementById("square-studio");
  const el = id => studio.querySelector("#" + id);
  const builderKey = "citizenshares.squarePlan.v1";
  const ideaKey = "citizenshares.squareDraft.v1";
  const letters = ["A", "B", "C"];
  const pieces = new Map([
    ["grocery", { name: "Grocery", phrase: "a village grocery", use: "pick up everyday food close to home" }],
    ["greenhouse", { name: "Greenhouse", phrase: "a shared greenhouse", use: "grow seedlings and swap spare plants" }],
    ["workshop", { name: "Workshop", phrase: "a repair workshop", use: "mend household items and borrow tools" }],
    ["hall", { name: "Village hall", phrase: "a village hall", use: "host meetings, classes and shared meals" }],
    ["solar", { name: "Solar canopy", phrase: "a solar canopy", use: "meet under shade while the roof generates power" }],
    ["orchard", { name: "Orchard", phrase: "a community orchard", use: "tend fruit trees and share the harvest" }],
  ]);
  let plots = [null, null, null];
  let selected = 0;
  let draft = null;
  const editor = el("square-editor");
  const title = el("square-idea-title");
  const body = el("square-idea-body");
  const copyText = el("square-copy-text");
  const plotButtons = [...studio.querySelectorAll("[data-plot]")];
  const pieceButtons = new Map();
  const hitAreas = [];
  let placementFrame;
  const signature = () => JSON.stringify(plots);
  function readPlan(saved) {
    if (!Array.isArray(saved?.plots) || saved.plots.length !== 3 ||
        !saved.plots.every(value => value === null || pieces.has(value))) return;
    plots = [...saved.plots];
    selected = Number.isInteger(saved.selected) && saved.selected >= 0 && saved.selected < 3 ? saved.selected : 0;
    const text = saved.draft;
    draft = text && typeof text.title === "string" && typeof text.body === "string" &&
      typeof text.layout === "string" ? {
        title: text.title.slice(0, 100), body: text.body.slice(0, 1500),
        layout: text.layout, edited: text.edited === true,
      } : null;
  }
  function remember() {
    const state = { plots: [...plots], selected, draft };
    try { sessionStorage.setItem(builderKey, JSON.stringify(state)); } catch { /* Editing still works in memory. */ }
  }
  function render() {
    cancelAnimationFrame(placementFrame);
    const centers = drawVillageSquare(el("square-scene"), plots, selected);
    const descriptions = plots.map((id, i) => {
      const name = pieces.get(id)?.name || "Empty plot";
      const label = "Plot " + letters[i] + ", " + name;
      plotButtons[i].querySelector("strong").textContent = name;
      plotButtons[i].setAttribute("aria-label", label);
      plotButtons[i].setAttribute("aria-pressed", String(i === selected));
      hitAreas[i].style.left = (centers[i].x * 100) + "%";
      hitAreas[i].style.top = (centers[i].y * 100) + "%";
      hitAreas[i].title = label;
      return label;
    });
    el("square-scene").setAttribute("aria-label", "Illustrated village square. " + descriptions.join(". "));
    el("square-palette-title").textContent = (plots[selected] ? "Change plot " : "Place on plot ") + letters[selected];
    for (const [id, button] of pieceButtons) button.setAttribute("aria-pressed", String(plots[selected] === id));
    el("square-clear").disabled = plots[selected] === null;
    el("square-review").disabled = !plots.some(Boolean) && !draft?.edited;
    if (!editor.hidden) updateDraftNote();
  }
  function animatePlacement(index) {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const start = performance.now();
    const canvas = el("square-scene");
    function frame(now) {
      const progress = Math.min(1, Math.max(0, (now - start) / 320));
      drawVillageSquare(canvas, plots, selected, { index, progress });
      if (progress < 1) placementFrame = requestAnimationFrame(frame);
    }
    frame(start);
  }
  function changePlot(index) {
    selected = index;
    render();
    el("square-status").textContent = "Choosing a building for plot " + letters[index] + ".";
    remember();
  }
  function place(id) {
    const target = selected;
    const wasEmpty = plots[target] === null;
    plots[target] = id;
    if (wasEmpty && id) {
      const next = plots.findIndex(value => value === null);
      if (next >= 0) selected = next;
    }
    const label = id ? pieces.get(id).name + " placed on plot " : "Cleared plot ";
    el("square-status").textContent = label + letters[target] + "." +
      (selected !== target ? " Now choosing for plot " + letters[selected] + "." : "");
    if (!plots.some(Boolean) && !draft?.edited) {
      editor.hidden = true;
      draft = null;
    } else if (!editor.hidden && !draft.edited) {
      fillDraft();
    }
    render();
    if (id) animatePlacement(target);
    remember();
  }
  plotButtons.forEach((button, i) => {
    button.addEventListener("click", () => changePlot(i));
    const hit = document.createElement("span");
    hit.className = "square-hit";
    hit.addEventListener("click", () => changePlot(i));
    studio.querySelector(".square-hits").append(hit);
    hitAreas.push(hit);
  });
  for (const [id, piece] of pieces) {
    const button = document.createElement("button");
    const illustration = document.createElement("canvas");
    const name = document.createElement("strong");
    button.type = "button";
    button.className = "square-piece";
    button.dataset.piece = id;
    illustration.setAttribute("aria-hidden", "true");
    drawVillagePiece(illustration, id);
    name.textContent = piece.name;
    button.append(illustration, name);
    button.addEventListener("click", () => place(id));
    el("square-pieces").append(button);
    pieceButtons.set(id, button);
  }
  el("square-clear").addEventListener("click", () => place(null));
  function fillDraft() {
    const entries = plots.flatMap((id, index) => id ? [{ ...pieces.get(id), letter: letters[index] }] : []);
    const uses = [...new Set(entries.map(entry => entry.phrase))];
    const ideaTitle = "A village square with " + new Intl.ListFormat("en", { style: "long" }).format(uses);
    const suggestion = entries.map(entry =>
      "On plot " + entry.letter + ", we could add " + entry.phrase + " so neighbors can " + entry.use + "."
    ).join(" ");
    draft = {
      title: ideaTitle,
      body: suggestion + (uses.length === 1
        ? "\n\nCould we meet at the square and ask who would use it and when?"
        : "\n\nCould we walk the square together and ask neighbors which of these uses they would try first?"),
      layout: signature(), edited: false,
    };
    title.value = draft.title;
    body.value = draft.body;
    updateDraftNote();
  }
  function updateDraftNote() {
    const changed = draft && draft.layout !== signature();
    const canGenerate = plots.some(Boolean);
    el("square-regenerate").hidden = !changed || !canGenerate;
    el("square-draft-note").textContent = changed
      ? "Your layout has changed. Your previous wording is still here."
      : "Edit the draft in your own words.";
  }
  function hideExtras() {
    el("square-existing").hidden = true;
    el("square-manual").hidden = true;
    el("square-editor-status").textContent = "";
  }
  function showEditor() {
    if (!draft || (!draft.edited && draft.layout !== signature())) fillDraft();
    title.value = draft.title;
    body.value = draft.body;
    hideExtras();
    editor.hidden = false;
    updateDraftNote();
    title.focus();
    remember();
  }
  el("square-review").addEventListener("click", showEditor);
  el("square-regenerate").addEventListener("click", () => { fillDraft(); hideExtras(); remember(); });
  el("square-back").addEventListener("click", () => {
    editor.hidden = true;
    plotButtons[selected].focus();
  });
  for (const input of [title, body]) input.addEventListener("input", () => {
    draft.title = title.value;
    draft.body = body.value;
    draft.edited = true;
    hideExtras();
    remember();
  });
  function currentIdea() {
    const idea = { title: title.value.trim(), body: body.value.trim() };
    const invalidTitle = [...idea.title].length < 3;
    if (invalidTitle || [...idea.body].length < 10) {
      el("square-editor-status").textContent = invalidTitle
        ? "Give your idea a title of at least 3 characters." : "Write a suggestion of at least 10 characters.";
      (invalidTitle ? title : body).focus();
      return null;
    }
    return idea;
  }
  el("square-copy").addEventListener("click", async () => {
    hideExtras();
    const idea = currentIdea();
    if (!idea) return;
    const text = idea.title + "\n\n" + idea.body;
    try {
      await navigator.clipboard.writeText(text);
      el("square-editor-status").textContent = "Idea copied.";
    } catch {
      copyText.value = text;
      el("square-manual").hidden = false;
      copyText.focus(); copyText.select();
      el("square-editor-status").textContent = "Your idea is selected. Use your device’s Copy command.";
    }
  });
  function openIdeas(replace) {
    hideExtras();
    const idea = currentIdea();
    if (!idea) return;
    try {
      const raw = sessionStorage.getItem(ideaKey);
      let previous = null;
      try { previous = JSON.parse(raw); } catch { /* Ignore an invalid draft. */ }
      if (!replace && previous && (previous.title || previous.body) &&
          (previous.title !== idea.title || previous.body !== idea.body)) {
        el("square-existing").hidden = false;
        el("square-keep").focus();
        return;
      }
      sessionStorage.setItem(ideaKey, JSON.stringify(idea));
    } catch {
      el("square-editor-status").textContent = "This browser couldn’t keep your draft. Use Copy idea to take it with you.";
      return;
    }
    draft = null;
    editor.hidden = true;
    remember();
    location.assign("/ideas#composer-title");
  }
  try { readPlan(JSON.parse(sessionStorage.getItem(builderKey))); } catch { /* Start with an empty square. */ }
  el("square-open-ideas").addEventListener("click", () => openIdeas(false));
  el("square-replace").addEventListener("click", () => openIdeas(true));
  el("square-keep").addEventListener("click", () => location.assign("/ideas#composer-title"));
  render();
})();
