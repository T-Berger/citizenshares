import {dateTime, disclosure, el, facts, field, input, report, sectionHeader, select, submit} from "./scic-controls.js";

export function mountStatutes(section, context) {
  const {status, refresh} = sectionHeader(section, "Statutes",
    "Record the text considered by members, its adviser review and a reference to the signed copy.");
  const list = el("div");
  section.append(list);
  let generation = 0;

  function publisher(data) {
    const box = disclosure(list, "Add a statute version");
    const form = el("form");
    box.append(form);
    const title = field(form, "Edition title", input(160), "title");
    const body = field(form, "Statute text for this edition", el("textarea"), "body");
    body.rows = 8;
    body.required = true;
    body.maxLength = 32000;
    const reviewer = field(form, "Project participant to review this edition", select([
      ["", "No in-app reviewer"], ...data.reviewers.map(name => [name, name]),
    ]), "reviewer");
    const base = data.versions[0]?.version || 0;
    submit(form, "Save new version", context, async () => {
      const response = await context.request("/statutes", "POST", {
        base_version: base, title: title.value, body: body.value, reviewer: reviewer.value,
      });
      await load("Version " + response.version + " saved.");
    });
  }

  function showEdition(entry, currentVersion) {
    const summary = "Version " + entry.version + " · " + entry.title;
    const box = disclosure(list, summary);
    const label = entry.decision === "approved" ? "Approved" :
      entry.decision === "returned" ? "Returned for revision" :
      entry.reviewer ? "Awaiting review" : "No reviewer assigned";
    const info = [
      ["Saved", dateTime(entry.created_at) + " by " + entry.author],
      ["Adviser review", entry.reviewer ? label + " · " + entry.reviewer : label],
    ];
    if (entry.review_note) info.push(["Review decision", dateTime(entry.reviewed_at) + " · " + entry.review_note]);
    if (entry.signature_ref) info.push(["Signed-copy reference", entry.signature_ref + " · recorded by " +
      entry.recorder + " on " + dateTime(entry.recorded_at)]);
    box.append(facts(info));
    const textBox = disclosure(box, "Read statute text");
    const text = el("p", "", "coop-prose");
    textBox.append(text);
    let loaded = false;
    textBox.addEventListener("toggle", async () => {
      if (!textBox.open || loaded) return;
      loaded = true;
      text.textContent = "Loading…";
      try {
        const result = await context.request("/statutes/" + entry.version);
        if (context.current()) text.textContent = result.body;
      } catch (error) {
        loaded = false;
        if (!context.current()) return;
        if (error.status === 401) context.onError(error);
        else if (error.status === 403 || error.status === 404) load();
        else text.textContent = error.message;
      }
    });
    if (entry.version !== currentVersion || entry.signature_ref) return;
    const route = "/statutes/" + entry.version;
    if (entry.reviewer === context.username && !entry.decision) {
      const review = el("form");
      const choice = field(review, "Review decision", select([
        ["", "Choose a decision"], ["approved", "Approve this edition"], ["returned", "Return for revision"],
      ]), "decision");
      choice.required = true;
      const note = field(review, "Review note", input(300), "note");
      submit(review, "Record review", context, async () => {
        await context.request(route + "/review", "POST", {decision:choice.value, note:note.value});
        await load("Review saved for version " + entry.version + ".");
      });
      box.append(review);
    }
    if (context.manager && (!entry.reviewer || entry.decision === "approved")) {
      const evidence = el("form");
      const reference = field(evidence, "Reference to externally signed copy", input(300), "reference");
      evidence.append(el("p", "Keep the signed original in restricted storage. Project participants can read this reference.", "coop-muted"));
      submit(evidence, "Record signed-copy reference", context, async () => {
        await context.request(route + "/signature", "POST", {reference:reference.value});
        await load("Signed-copy reference saved.");
      });
      box.append(evidence);
    }
  }

  async function load(message = "") {
    const requested = ++generation;
    try {
      const data = await context.request("/statutes");
      if (!context.current() || requested !== generation) return;
      list.replaceChildren();
      for (const entry of data.versions) showEdition(entry, data.versions[0].version);
      if (context.manager) publisher(data);
      report(status, message || (data.versions.length ? "" : "No statute versions recorded."));
    } catch (error) {
      if (!context.current() || requested !== generation) return;
      if (error.status === 401) { context.onError(error); return; }
      if (error.status === 403 || error.status === 404) list.replaceChildren();
      report(status, error.message, true);
    }
  }
  refresh.addEventListener("click", () => load());
  load();
}
