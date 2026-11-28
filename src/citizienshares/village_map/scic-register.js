import {dateTime, disclosure, el, facts, field, input, report, sectionHeader, select, submit} from "./scic-controls.js";

const categories = {
  beneficiary: "Regular beneficiary", employee: "Employee", producer: "Producer", contributor: "Other contributor",
};
const events = {
  admitted: "Admitted", mandate_granted: "Mandate granted", mandate_replaced: "Representative changed",
  mandate_revoked: "Mandate revoked", exited: "Exited", readmitted: "Readmitted",
};

function voterOptions(candidates, emptyLabel) {
  return [["", emptyLabel], ...candidates.map(username => [username, username])];
}

function evidenceField(form) {
  return field(form, "Decision or mandate reference", input(250), "evidence");
}

function historyBox(parent, member) {
  const box = disclosure(parent, "Membership history");
  const list = el("ol", undefined, "scic-history");
  for (const record of member.history) {
    const item = el("li");
    item.append(el("strong", (events[record.event] || record.event) + (record.voter ? " · " + record.voter : "")));
    item.append(el("p", dateTime(record.recorded_at) + " · Recorded by " + record.actor, "coop-muted"));
    item.append(el("p", record.evidence));
    list.append(item);
  }
  box.append(list);
}

export function mountRegister(section, context) {
  const {status, refresh} = sectionHeader(section, "SCIC member register",
    "Record admissions, exits and voting mandates for this cooperative project. Use a reference to the supporting decision.");
  const add = disclosure(section, "Record an admission");
  const form = el("form");
  add.append(form);
  const kind = field(form, "Member type", select([["organization", "Organization"], ["person", "Individual"]]), "kind");
  const name = field(form, "Member name", input(120), "name");
  const reference = field(form, "Membership reference", input(80), "reference");
  const category = field(form, "Membership category", select(Object.entries(categories)), "category");
  const voter = field(form, "Voting account", select([]), "voter");
  const hint = el("p", "", "coop-muted");
  form.append(hint);
  const evidence = evidenceField(form);
  const records = el("div", undefined, "scic-records");
  section.append(records);
  let candidates = [];
  let members = [];
  let version = 0;

  function fillVoter() {
    const previous = voter.value;
    const org = kind.value === "organization";
    voter.replaceChildren();
    for (const [key, label] of voterOptions(candidates, org ? "No representative assigned" : "Choose the member’s account")) {
      voter.add(new Option(label, key));
    }
    if (candidates.includes(previous)) voter.value = previous;
    voter.required = !org;
    hint.textContent = org
      ? "Choose the organization’s authorized representative from the project accounts, or record the mandate later."
      : "Choose the individual’s own project account. Invite them to the workspace first if it is missing.";
  }
  kind.addEventListener("change", fillVoter);

  function memberAction(parent, member, path, heading, buttonLabel) {
    const box = disclosure(parent, heading);
    const editor = el("form");
    box.append(editor);
    let representative;
    if (path === "mandate") {
      representative = field(editor, "Authorized voting account",
        select(voterOptions(candidates, "Revoke the current mandate")), "voter");
      representative.value = member.voter || "";
      editor.append(el("p", "A replacement can use the organization’s remaining votes on open ballots.", "coop-muted"));
    }
    if (path === "exit") editor.append(el("p", "Recording an exit ends the member’s voting eligibility.", "coop-muted"));
    const ref = evidenceField(editor);
    submit(editor, buttonLabel, context, async () => {
      const data = {revision: member.revision, evidence: ref.value.trim()};
      if (representative) data.voter = representative.value || null;
      const result = await context.request("/register/" + member.id + "/" + path, "POST", data);
      if (!context.current()) return;
      replaceRecord(result.member, member.id);
      report(status, member.name + " updated.");
      context.refreshBallots?.();
    });
  }

  function record(member) {
    const row = el("article", undefined, "scic-record");
    row.id = "scic-member-" + member.id;
    const heading = el("h3", member.name);
    heading.tabIndex = -1;
    row.append(heading);
    row.append(facts([
      ["Membership", member.status === "active" ? "Active" : "Exited"],
      ["Reference", member.reference], ["Category", categories[member.category]],
      [member.kind === "organization" ? "Representative" : "Individual account", member.voter || "None"],
    ]));
    historyBox(row, member);
    if (member.status === "exited") {
      memberAction(row, member, "readmit", "Record readmission", "Readmit member");
    } else {
      if (member.kind === "organization") memberAction(row, member, "mandate", "Change voting mandate", "Save mandate");
      memberAction(row, member, "exit", "Record an exit", "Record member exit");
    }
    return row;
  }

  function replaceRecord(member, oldId) {
    version++;
    refresh.disabled = false;
    records.inert = false;
    const index = members.findIndex(entry => entry.id === member.id);
    const row = record(member);
    if (index < 0) {
      members.push(member);
      if (members.length === 1) records.replaceChildren();
      records.prepend(row);
    } else {
      members[index] = member;
      document.getElementById("scic-member-" + (oldId || member.id)).replaceWith(row);
    }
    row.querySelector("h3").focus();
  }

  submit(form, "Admit member", context, async () => {
    const result = await context.request("/register", "POST", {
      reference: reference.value.trim(), name: name.value.trim(), category: category.value,
      kind: kind.value, voter: voter.value || null, evidence: evidence.value.trim(),
    });
    if (!context.current()) return;
    form.reset();
    fillVoter();
    add.open = false;
    replaceRecord(result.member);
    report(status, result.member.name + " admitted.");
    context.refreshBallots?.();
  });

  async function load() {
    const seq = ++version;
    refresh.disabled = true;
    records.inert = true;
    report(status, "Loading register…");
    try {
      const result = await context.request("/register");
      if (!context.current() || seq !== version) return;
      candidates = result.candidates;
      members = result.members;
      fillVoter();
      records.replaceChildren(...members.map(record));
      if (!members.length) records.append(el("p", "No admissions recorded yet.", "coop-muted"));
      add.hidden = false;
      report(status, "");
    } catch (error) {
      if (!context.current() || seq !== version) return;
      if (error.status === 401) { context.onError(error); return; }
      if ([403, 404].includes(error.status)) { records.replaceChildren(); add.hidden = true; }
      report(status, error.message, true);
    } finally {
      if (context.current() && seq === version) {
        refresh.disabled = false;
        records.inert = false;
      }
    }
  }
  add.hidden = true;
  refresh.addEventListener("click", load);
  load();
}
