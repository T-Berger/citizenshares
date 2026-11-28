function showTrialReport(projectId) {
  const get = id => document.getElementById(id);
  const section = get("trial-report");
  const editor = get("trial-report-editor");
  const form = get("trial-report-form");
  const submit = form.querySelector("button");
  const status = get("trial-report-status");
  const retry = get("trial-report-retry");
  const endpoint = "/api/v1/account/projects/" + encodeURIComponent(projectId) + "/trial-report";
  const fieldNames = ["expected_turnout", "actual_turnout", "budget_minor", "actual_cost_minor", "next_steps"];
  const numbers = new Intl.NumberFormat("en-IE");
  const dates = new Intl.DateTimeFormat("en-GB", {dateStyle: "medium", timeStyle: "short", timeZone: "UTC"});
  let report = null;
  let viewer;
  let operation = 0;

  function decimalEuros(cents) {
    const digits = String(cents).padStart(3, "0");
    return digits.slice(0, -2) + "." + digits.slice(-2);
  }

  function money(cents) {
    const [whole, fraction] = decimalEuros(cents).split(".");
    return "€" + numbers.format(Number(whole)) + "." + fraction;
  }

  function people(count) {
    return numbers.format(count) + (count === 1 ? " person" : " people");
  }

  function publicationTime(value) {
    const time = document.createElement("time");
    time.dateTime = value;
    time.textContent = dates.format(new Date(value)) + " UTC";
    return time;
  }

  function displayPublic(record) {
    get("trial-report-public").hidden = !record;
    for (const link of document.querySelectorAll(".trial-report-link")) link.hidden = !record;
    if (!record) return;
    const published = get("trial-report-dates");
    published.replaceChildren("Published ", publicationTime(record.published_at));
    if (record.revision > 1) published.append(" · Updated ", publicationTime(record.updated_at));

    get("report-expected").textContent = people(record.expected_turnout);
    get("report-actual").textContent = people(record.actual_turnout);
    const turnout = record.turnout_variance;
    get("report-turnout-difference").textContent = turnout === 0 ? "As expected" :
      numbers.format(Math.abs(turnout)) + (turnout > 0 ? " more than expected" : " fewer than expected");
    get("report-budget").textContent = money(record.budget_minor);
    get("report-cost").textContent = money(record.actual_cost_minor);
    const cost = record.cost_variance_minor;
    get("report-cost-difference").textContent = cost === 0 ? "On budget" :
      money(Math.abs(cost)) + (cost > 0 ? " over budget" : " under budget");
    get("report-next-steps").textContent = record.next_steps;
  }

  function fieldValue(name) {
    const raw = form.elements[name].value.trim();
    if (name === "next_steps") return raw || null;
    let digits = raw;
    if (name.endsWith("_minor")) {
      const parts = /^(\d+)(?:[.,](\d{1,2}))?$/.exec(raw);
      if (!parts) return null;
      digits = parts[1] + (parts[2] || "").padEnd(2, "0");
    } else if (!/^\d+$/.test(raw)) {
      return null;
    }
    const number = Number(digits);
    return Number.isSafeInteger(number) ? number : null;
  }

  function display(data, preserveDraft) {
    const sameOwner = data.can_manage && viewer === data.viewer;
    if (!sameOwner) {
      editor.open = false;
      form.reset();
    }
    for (const name of fieldNames) {
      const control = form.elements[name];
      control.setCustomValidity("");
      const unchanged = report ? fieldValue(name) === report[name] : control.value === "";
      if (sameOwner && preserveDraft && !unchanged) continue;
      const value = data.can_manage ? data.report?.[name] : undefined;
      control.value = value == null ? "" : name.endsWith("_minor") ? decimalEuros(value) : String(value);
    }
    viewer = data.viewer;
    report = data.report;
    displayPublic(report);
    editor.hidden = !data.can_manage;
    editor.querySelector("summary").textContent = report ? "Edit trial report" : "Write trial report";
    submit.textContent = report ? "Save changes" : "Publish report";
    section.hidden = !report && !data.can_manage;
  }

  function lock(busy) {
    section.setAttribute("aria-busy", String(busy));
    retry.disabled = submit.disabled = busy;
    for (const name of fieldNames) form.elements[name].readOnly = busy;
  }

  async function read() {
    const response = await fetch(endpoint, {cache: "no-store"});
    if (!response.ok) throw new Error();
    return response.json();
  }

  async function load(event) {
    const number = ++operation;
    lock(true);
    try {
      const data = await read();
      if (number !== operation) return;
      const oldRevision = report?.revision || 0;
      display(data, true);
      retry.hidden = true;
      status.textContent = "";
      if (event) {
        status.textContent = "The latest trial report is shown.";
        if (editor.open && (report?.revision || 0) !== oldRevision) {
          status.textContent = fieldNames.every(name => fieldValue(name) === report?.[name])
            ? "The published report matches your draft." : "Review your edits alongside the latest report before saving.";
        }
      }
      if (location.hash === "#trial-report" && !event && !section.hidden) section.scrollIntoView();
    } catch {
      if (number !== operation) return;
      section.hidden = retry.hidden = false;
      status.textContent = "Could not check for a trial report. Try refreshing.";
    } finally {
      if (number === operation) lock(false);
    }
  }

  form.addEventListener("input", event => event.target.setCustomValidity(""));
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (submit.disabled) return;
    const payload = {revision: report?.revision || 0};
    for (const name of fieldNames) {
      const value = fieldValue(name);
      if (value === null) {
        const control = form.elements[name];
        const error = name === "next_steps" ? "Enter the organizer’s next steps." :
          name.endsWith("_minor") ? "Enter an amount up to €90,071,992,547,409.91 with up to two decimal places." :
          "Enter a whole number from 0 to 9,007,199,254,740,991.";
        control.setCustomValidity(error);
        control.reportValidity();
        return;
      }
      payload[name] = value;
    }

    const number = ++operation;
    lock(true);
    status.textContent = "Saving the trial report…";
    retry.hidden = true;
    try {
      const response = await fetch(endpoint, {
        method: "PUT", headers: {"Content-Type": "application/json", "X-CSRF-Protection": "1", "X-Draft-Owner": viewer},
        body: JSON.stringify(payload),
      });
      const data = await response.json();
      if (number !== operation) return;
      if (!response.ok) {
        status.textContent = data.error || "The trial report could not be saved.";
        if ([401, 403, 409].includes(response.status)) {
          // Verify the current account before exposing the editor again.
          editor.hidden = true;
          const latest = await read();
          if (number !== operation) return;
          display(latest, true);
          if (latest.can_manage && response.status === 409) {
            status.textContent = "A newer report is shown above. Review your edits before saving again.";
          }
        }
        return;
      }
      display(data, false);
      editor.open = false;
      status.textContent = payload.revision ? "Trial report updated." : "Trial report published.";
      get("trial-report-title").focus();
    } catch {
      if (number !== operation) return;
      status.textContent = "Could not confirm the save. Refresh the trial report to check your changes.";
      retry.hidden = false;
    } finally {
      if (number === operation) lock(false);
    }
  });

  retry.addEventListener("click", load);
  window.addEventListener("pageshow", event => {
    if (!event.persisted) return;
    editor.hidden = true;
    load();
  });
  load();
}
