const byId = id => document.getElementById(id);
const desk = "/admin/practice";
const money = cents => new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR" }).format(cents / 100);
const paymentForm = byId("payment-form");
const returnsForm = byId("return-form");
const closeForm = byId("closing-form");
const states = { missing: "Missing payment", short: "Short payment", overpaid: "Overpaid", reversed: "Reversed", matched: "Matched", unmatched: "Unknown receipt" };
let token = "";
let snapshot;
let generation = 0;

function element(tag, value) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  return node;
}

async function readJson(path, options = {}) {
  const response = await fetch(path, { cache: "no-store", ...options });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "The organizer desk could not complete the request.");
  return data;
}

function addRow(table, cells) {
  const line = element("tr");
  for (const content of cells) {
    const cell = element("td");
    if (content instanceof Node) cell.append(content);
    else cell.textContent = content;
    line.append(cell);
  }
  table.append(line);
}

function emptyRow(table, columns, text) {
  const row = element("tr");
  const cell = element("td", text);
  cell.colSpan = columns;
  row.append(cell);
  table.append(row);
}

function fillFromRow(form, row, amount) {
  form.elements.namedItem("reference").value = row.reference;
  form.elements.namedItem("amount_minor").value = amount || "";
  form.elements.namedItem("event_id").value = "";
  if (form === paymentForm) {
    form.elements.namedItem("payment_id").value = "";
    form.elements.namedItem("kind").value = "cleared";
  }
  form.querySelector(".desk-message").textContent = "";
  form.querySelector("input").focus();
}

function actionButton(label, callback, reference) {
  const button = element("button", label);
  button.type = "button";
  button.className = "row-action secondary";
  button.setAttribute("aria-label", label + " for " + reference);
  button.addEventListener("click", callback);
  return button;
}

function showRecords() {
  if (!snapshot) return;
  const table = byId("records");
  table.replaceChildren();
  const records = [...snapshot.subscriptions, ...snapshot.unmatched];
  const filter = byId("review-filter").value;
  const displayed = records.filter(row => {
    if (filter === "review") return row.status !== "matched" || row.return?.pending_minor > 0;
    if (filter === "returns") return row.return?.pending_minor > 0;
    return true;
  });
  byId("count").textContent = displayed.length + " of " + records.length + " records shown.";
  for (const row of displayed) {
    const subject = element("span", row.reference);
    if (row.project_id) subject.append(element("small", row.project_id + " · version " + row.version));
    if (row.withdrawn_at) subject.append(element("small", "Withdrawn " + row.withdrawn_at));
    else if (row.withdrawal_deadline) subject.append(element("small", "Withdrawal deadline " + row.withdrawal_deadline));
    const pending = row.return?.pending_minor || 0;
    const paidBack = row.return?.confirmed_minor || 0;
    const returns = [pending && money(pending) + " due", paidBack && money(paidBack) + " returned"].filter(Boolean).join(" · ") || "—";
    const actions = element("div");
    actions.append(actionButton("Payment", () => fillFromRow(paymentForm, row,
      Math.max((row.expected_minor || 0) - row.cleared_minor, 0)), row.reference));
    if (pending > 0) actions.append(actionButton("Return", () => fillFromRow(returnsForm, row, pending), row.reference));
    addRow(table, [subject, states[row.status], row.expected_minor === null ? "—" : money(row.expected_minor),
      money(row.cleared_minor), money(row.reversed_minor), returns, actions]);
  }
  if (!displayed.length) emptyRow(table, 7, records.length ? "No records match this filter." : "No practice receipts or payment events yet.");
}

function showHistory() {
  const table = byId("events");
  table.replaceChildren();
  for (const item of snapshot.events) addRow(table, [item.event_id, item.payment_id, item.reference, item.kind, money(item.amount_minor)]);
  if (!snapshot.events.length) emptyRow(table, 5, "No provider events recorded.");
  const holder = byId("closings");
  holder.replaceChildren();
  for (const close of snapshot.closings) {
    const item = element("article");
    item.append(element("h4", close.project_id + " · version " + close.version + " · " + close.decision));
    item.append(element("p", "Closed " + close.closed_at + " · Originally committed " + money(close.committed_minor) +
      " · Withdrawn " + money(close.withdrawn_minor) + " · Closing proceeds " + money(close.proceeds_minor) + "."));
    if (close.decision === "successful") {
      const link = element("a", "Download registrar handoff (JSON)");
      link.href = desk + "/allotments?" + new URLSearchParams({ project_id: close.project_id, version: close.version });
      item.append(link);
    }
    holder.append(item);
  }
  if (!snapshot.closings.length) holder.textContent = "No closing decisions recorded.";
  for (const [id, values] of [
    ["references", [...snapshot.subscriptions, ...snapshot.unmatched].map(row => row.reference)],
    ["payment-ids", snapshot.events.map(row => row.payment_id)],
  ]) {
    byId(id).replaceChildren(...[...new Set(values)].map(value => new Option(value, value)));
  }
}

async function refresh() {
  const serial = ++generation;
  const data = await readJson(desk + "/report");
  if (serial !== generation) return;
  snapshot = data;
  showRecords();
  showHistory();
  byId("desk-error").textContent = "";
}

async function initialize() {
  try {
    const [context, offers] = await Promise.all([readJson("/admin/offers/context"), readJson("/api/v1/offers")]);
    token = context.csrf_token;
    const projects = closeForm.elements.namedItem("project_id");
    const previous = projects.value;
    projects.replaceChildren(...offers.map(offer => {
      const option = new Option(offer.project_name + " (" + offer.project_id + ")", offer.project_id);
      option.dataset.current = offer.version;
      return option;
    }));
    if (previous && offers.some(o => o.project_id === previous)) projects.value = previous;
    if (!closeForm.elements.namedItem("version").value) chooseEdition();
    await refresh();
    for (const form of [paymentForm, returnsForm, closeForm]) form.querySelector("[type=submit]").disabled = false;
  } catch (error) { byId("desk-error").textContent = error.message; }
}

function chooseEdition() {
  closeForm.elements.namedItem("version").value = closeForm.elements.namedItem("project_id").selectedOptions[0]?.dataset.current || "";
}

async function submit(form, action) {
  const button = form.querySelector("[type=submit]");
  if (button.disabled || !token) return;
  button.disabled = true;
  const message = form.querySelector(".desk-message");
  message.dataset.failed = "false";
  message.textContent = "Saving…";
  const data = Object.fromEntries(new FormData(form));
  if (action === "payment") data.currency = "EUR";
  for (const field of ["version", "amount_minor"]) if (field in data) data[field] = Number(data[field]);
  try {
    const result = await readJson(desk + "/" + action, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": token }, body: JSON.stringify(data) });
    if (action === "payment") message.textContent = "Recorded " + result.event.kind + " event " + result.event.event_id + " for " + money(result.event.amount_minor) + ".";
    if (action === "return") message.textContent = "Return confirmed for " + money(result.return.amount_minor) + " on " + result.return.reference + ".";
    if (action === "close") message.textContent = "Recorded " + result.closing.decision + " close. Closing proceeds " + money(result.closing.proceeds_minor) + ".";
    try { await refresh(); } catch { byId("desk-error").textContent = "Your instruction was saved. Refresh to reload the records."; }
  } catch (error) {
    message.dataset.failed = "true";
    message.textContent = error.message;
  } finally { button.disabled = false; }
}

for (const [form, action] of [[paymentForm, "payment"], [returnsForm, "return"], [closeForm, "close"]]) {
  form.addEventListener("submit", event => { event.preventDefault(); submit(form, action); });
}
closeForm.elements.namedItem("project_id").addEventListener("change", chooseEdition);
byId("review-filter").addEventListener("change", showRecords);
byId("refresh").addEventListener("click", initialize);
initialize();
