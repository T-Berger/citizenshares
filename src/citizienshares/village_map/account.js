import { formatEuros, formatShares } from "./offer-format.js";

const get = id => document.getElementById(id);
const projects = new Map();
let returnProject;
let returnPage;
let accountGeneration = 0;
let registering = false;
let withdrawalTimer;
let receiptClockOrigin;

function notify(message, error = false) {
  get("notice").textContent = message;
  get("notice").dataset.error = String(error);
}

async function accountResponse(path = "", method = "GET", values = {}, owner) {
  const options = { method, cache: "no-store" };
  if (method !== "GET") {
    options.headers = { "Content-Type": "application/json", "X-CSRF-Protection": "1" };
    if (owner) options.headers["X-Draft-Owner"] = owner;
    options.body = JSON.stringify(values);
  }
  const response = await fetch("/api/v1/account" + path, options);
  if (!response.ok) {
    const data = await response.json();
    if (response.status === 401 && !get("resident").hidden) {
      render({ user: null, saved_projects: [] });
    }
    const error = new Error(data.error || "The account request failed. Please try again.");
    error.status = response.status;
    throw error;
  }
  return response;
}

async function accountRequest(path, method, values) {
  const response = await accountResponse(path, method, values);
  return response.json();
}

function setFormMode(create) {
  registering = create;
  const label = create ? "Create account" : "Sign in";
  get("access-title").textContent = label;
  get("access-submit").textContent = label;
  get("switch-access").textContent = create ? "Sign in to an existing account" : "Create an account";
  let purpose = "share ideas, save projects and try a practice investment.";
  if (returnProject) purpose = "save " + returnProject.name + ".";
  else if (returnPage?.includes("?mollie_")) purpose = "return to this project’s Mollie test checkout.";
  else if (returnPage === "/ideas#composer-title") purpose = "share your idea with the village.";
  else if (returnPage === "/cooperatives") purpose = "open your cooperative workspace.";
  else if (returnPage?.includes("#suggestion-")) purpose = "respond to the project's demand check.";
  else if (returnPage?.endsWith("#community-support")) purpose = "participate in this project's community activities.";
  else if (returnPage?.endsWith("#trial-contributions")) purpose = "pledge time, equipment or materials for the trial.";
  else if (returnPage?.split("?")[0] === "/projects/new") purpose = "add your project to the village directory.";
  else if (returnPage?.includes("/offer/provider?")) purpose = "return to your selected quantity and confirm a practice investment.";
  else if (returnPage) purpose = "return to the offer and choose a practice investment.";
  get("access-intro").textContent = (create ? "Create an account to " : "Sign in to ") + purpose;
  get("password").autocomplete = create ? "new-password" : "current-password";
  get("password").minLength = create ? 12 : 1;
  get("password").value = "";
  get("username-hint").hidden = get("password-hint").hidden = !create;
  if (create) {
    get("username").pattern = "[A-Za-z0-9][A-Za-z0-9_\\-]{2,31}";
    get("username").setAttribute("aria-describedby", "username-hint");
    get("password").setAttribute("aria-describedby", "password-hint");
  } else {
    get("username").removeAttribute("pattern");
    get("username").removeAttribute("aria-describedby");
    get("password").removeAttribute("aria-describedby");
  }
}

function showInvestments(items) {
  const list = get("practice-list");
  list.replaceChildren();
  get("practice-list-status").textContent = items.length ? "" : "Your practice list is empty.";
  for (const item of items) {
    const row = document.createElement("li");
    const info = document.createElement("div");
    const link = document.createElement("a");
    link.href = "/projects/" + encodeURIComponent(item.project_id) + "/offer?version=" + encodeURIComponent(item.version);
    link.textContent = item.project_name;
    const summary = document.createElement("small");
    summary.textContent = formatShares(item.units) + " at " + formatEuros(item.unit_price_minor) +
      " each · " + formatEuros(item.amount_minor) + " total · Version " + item.version;
    info.append(link, summary);
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "text-action";
    remove.textContent = "Remove";
    remove.setAttribute("aria-label", "Remove practice investment in " + item.project_name);
    remove.addEventListener("click", () => run(remove, async () => {
      const result = await accountRequest("/practice-investments/" + encodeURIComponent(item.project_id), "DELETE");
      showInvestments(result.investments);
      notify("Practice investment removed.");
      get("practice-list-title").focus();
    }));
    row.append(info, remove);
    list.append(row);
  }
}

async function loadInvestments(request) {
  get("practice-list-status").textContent = "Loading…";
  try {
    const result = await accountRequest("/practice-investments");
    if (request === accountGeneration) showInvestments(result.investments);
  } catch {
    if (request === accountGeneration) {
      get("practice-list-status").textContent = "Your practice investments could not be loaded. Reload to try again.";
    }
  }
}

const receiptDate = new Intl.DateTimeFormat("en-IE", {
  year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit", timeZoneName: "short",
});

function receiptTime(value) {
  const time = document.createElement("time");
  time.dateTime = value;
  time.textContent = receiptDate.format(new Date(value));
  return time;
}

function receiptFacts(fields) {
  const details = document.createElement("dl");
  for (const [label, value] of fields) {
    const pair = document.createElement("div");
    const term = document.createElement("dt");
    term.textContent = label;
    const definition = document.createElement("dd");
    definition.append(value);
    pair.append(term, definition);
    details.append(pair);
  }
  return details;
}

const paymentLabels = {
  missing: "No payment matched", short: "Underpaid · in review", reversed: "Reversed · in review",
  overpaid: "Overpaid · in review", matched: "Matched to subscription",
};
const closingLabels = { open: "Open", successful: "Closed successfully", failed: "Closed unsuccessfully" };
const handoffLabels = { pending: "Awaiting closing", excluded: "Excluded from allotment", exported: "Sent to registrar" };

async function loadSettlement(rows) {
  const slots = rows.map(row => row.querySelector("[data-settlement]"));
  const unavailable = "Payment and closing details are unavailable. Reload to check again.";
  try {
    const { subscriptions } = await accountRequest("/practice-settlement");
    const records = new Map(subscriptions.map(record => [record.reference, record]));
    for (const slot of slots) {
      if (!slot.isConnected) continue;
      const record = records.get(slot.dataset.settlement);
      if (!record) {
        slot.textContent = unavailable;
        continue;
      }
      let returned = "None recorded";
      if (record.return_status === "due") returned = formatEuros(record.return_minor) + " due";
      if (record.return_status === "confirmed") returned = formatEuros(record.return_minor) + " confirmed by the provider";
      slot.replaceChildren(receiptFacts([
        ["Payment", paymentLabels[record.payment_status]], ["Cleared funds", formatEuros(record.cleared_minor)],
        ["Offer closing", closingLabels[record.closing_status]],
        ["Allotment instruction", handoffLabels[record.handoff_status] || "Unavailable"],
        ["Return of funds", returned],
        ["Registered allotment", record.allotted_units === null ? "No issuance recorded" : formatShares(record.allotted_units)],
      ]));
    }
  } catch {
    for (const slot of slots) if (slot.isConnected) slot.textContent = unavailable;
  }
}

function endWithdrawalPeriod(button) {
  const row = button.closest("li");
  const focused = document.activeElement === button;
  button.replaceWith("The simulated withdrawal period has ended.");
  if (focused) row.focus();
}

function checkWithdrawalDeadlines() {
  clearTimeout(withdrawalTimer);
  // Without a server clock, let the withdrawal endpoint decide eligibility.
  if (!Number.isFinite(receiptClockOrigin)) return;
  let nextDeadline = Infinity;
  const now = receiptClockOrigin + performance.now();
  for (const button of get("receipt-list").querySelectorAll("button[data-deadline]")) {
    const deadline = Date.parse(button.dataset.deadline);
    if (deadline > now) nextDeadline = Math.min(nextDeadline, deadline);
    else if (!button.disabled) endWithdrawalPeriod(button);
  }
  if (Number.isFinite(nextDeadline)) withdrawalTimer = setTimeout(checkWithdrawalDeadlines, nextDeadline - now);
}

async function withdrawReceipt(row, button, receipt) {
  button.disabled = true;
  // Detach the previous view so an older settlement response cannot overwrite the withdrawal.
  const previous = row.querySelector("[data-settlement]");
  const pending = previous.cloneNode(false);
  previous.replaceWith(pending);
  pending.textContent = "Checking your withdrawal…";
  const status = get("receipt-status");
  status.textContent = "Submitting your withdrawal…";
  try {
    const result = await accountRequest("/practice-receipts/" + encodeURIComponent(receipt.reference) + "/withdraw", "POST");
    if (!row.isConnected) return;
    const updated = receiptRow(result.receipt);
    row.replaceWith(updated);
    loadSettlement([updated]);
    updated.focus();
    status.textContent = "Withdrawal confirmed for " + receipt.project_name + " (" + receipt.reference + ").";
  } catch (error) {
    if (!row.isConnected) {
      if (error.status === 401 && !get("guest").hidden) {
        notify("Sign in again to check your receipt.", true);
        get("username").focus();
      }
      return;
    }
    if (error.status === 409) {
      loadSettlement([row]);
      endWithdrawalPeriod(button);
      status.textContent = "The simulated withdrawal deadline has passed for " + receipt.reference + ".";
      row.focus();
    } else {
      pending.textContent = "Reload your receipt for the latest payment and closing details.";
      status.textContent = "Withdrawal could not be verified. Reload your receipts to check the outcome or try again.";
    }
  } finally {
    button.disabled = false;
    checkWithdrawalDeadlines();
  }
}

function receiptRow(receipt) {
  const row = document.createElement("li");
  row.id = "receipt-" + receipt.reference;
  row.tabIndex = -1;
  const title = document.createElement("h3");
  title.textContent = receipt.project_name;
  const amount = document.createElement("strong");
  amount.textContent = "Original commitment " + formatEuros(receipt.amount_minor);
  const terms = document.createElement("a");
  terms.href = "/projects/" + encodeURIComponent(receipt.project_id) + "/offer?version=" + encodeURIComponent(receipt.version);
  terms.textContent = receipt.offer_id + " · Version " + receipt.version;
  const fields = [
    ["Receipt reference", receipt.reference], ["Status", receipt.withdrawn_at ? "Withdrawn" : "Confirmed"],
    ["Offer terms", terms],
    ["Quantity", formatShares(receipt.units) + " at " + formatEuros(receipt.unit_price_minor) + " each"],
    ["Confirmed", receiptTime(receipt.confirmed_at)],
    ["Simulated withdrawal deadline", receiptTime(receipt.withdrawal_deadline)],
  ];
  if (receipt.withdrawn_at) fields.push(["Withdrawal confirmed", receiptTime(receipt.withdrawn_at)]);
  row.append(title, amount, receiptFacts(fields));
  const settlement = document.createElement("section");
  settlement.className = "receipt-settlement";
  const heading = document.createElement("h4");
  heading.textContent = "Practice payment and closing";
  const slot = document.createElement("div");
  slot.dataset.settlement = receipt.reference;
  slot.textContent = "Loading payment and closing details…";
  settlement.append(heading, slot);
  row.append(settlement);
  if (!receipt.withdrawn_at) {
    const actions = document.createElement("div");
    actions.className = "receipt-actions";
    const withdraw = document.createElement("button");
    withdraw.type = "button";
    withdraw.className = "text-action";
    withdraw.dataset.deadline = receipt.withdrawal_deadline;
    withdraw.textContent = "Withdraw practice subscription";
    withdraw.setAttribute("aria-label", withdraw.textContent + " for " + receipt.project_name + " (" + receipt.reference + ")");
    withdraw.addEventListener("click", () => withdrawReceipt(row, withdraw, receipt));
    actions.append(withdraw);
    row.append(actions);
  }
  return row;
}

async function loadReceipts(generation) {
  const status = get("receipt-status");
  status.textContent = "Loading your receipts…";
  try {
    const response = await accountResponse("/practice-receipts");
    const clockOrigin = Date.parse(response.headers.get("Date")) - performance.now();
    const { receipts } = await response.json();
    if (generation !== accountGeneration) return;
    receiptClockOrigin = clockOrigin;
    const rows = receipts.map(receiptRow);
    get("receipt-list").replaceChildren(...rows);
    if (rows.length) loadSettlement(rows);
    checkWithdrawalDeadlines();
    status.textContent = rows.length ? "" : "Your first receipt will appear here when you confirm a practice investment.";
    const selected = rows.find(row => "#" + encodeURIComponent(row.id) === location.hash);
    if (selected) selected.focus();
  } catch {
    if (generation === accountGeneration) status.textContent = "Your receipts could not be loaded. Reload to try again.";
  }
}

function publishedProjectRow(project, paused) {
  const row = document.createElement("li");
  const details = document.createElement("div");
  const link = document.createElement("a");
  link.href = "/projects/" + encodeURIComponent(project.id);
  link.textContent = project.name;
  const state = document.createElement("small");
  state.setAttribute("role", "status");
  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "text-action";

  function showSetting(active, sitePaused) {
    project.donations_active = active;
    state.textContent = active ? "€5 practice donations on" : "Practice donations off";
    if (active && sitePaused) state.textContent += " · Checkout paused sitewide";
    toggle.textContent = active ? "Deactivate donations" : "Activate donations";
    toggle.setAttribute("aria-label", toggle.textContent + " for " + project.name);
  }
  showSetting(project.donations_active, paused);
  toggle.addEventListener("click", () => run(toggle, async () => {
    const result = await accountRequest("/projects/" + encodeURIComponent(project.id) + "/donations",
      "PUT", { active: !project.donations_active });
    if (row.isConnected) showSetting(result.active, result.paused);
  }));
  details.append(link, state);
  row.append(details, toggle);
  return row;
}

async function loadPublishedProjects(generation) {
  const status = get("published-status");
  status.textContent = "Loading your proposals…";
  try {
    const result = await accountRequest("/projects");
    if (generation !== accountGeneration) return;
    const links = result.projects.map(project => publishedProjectRow(project, result.donations_paused));
    get("published-list").replaceChildren(...links);
    status.textContent = links.length ? "" : "You haven’t published a project yet.";
  } catch {
    if (generation === accountGeneration) status.textContent = "Your proposals could not be loaded. Reload to try again.";
  }
}

async function loadInvestorSharing(generation, username) {
  const status = get("investor-sharing-status");
  status.textContent = "Loading your sharing settings…";
  try {
    const { projects } = await accountRequest("/investor-visibility");
    if (generation !== accountGeneration) return;
    const controls = projects.map(project => {
      const label = document.createElement("label");
      const toggle = document.createElement("input");
      toggle.type = "checkbox";
      toggle.checked = project.public;
      toggle.addEventListener("change", async () => {
        toggle.disabled = true;
        status.textContent = "Saving…";
        try {
          const path = "/investor-visibility/" + encodeURIComponent(project.project_id);
          const response = await accountResponse(path, "PUT", { public: toggle.checked }, username);
          const saved = await response.json();
          if (generation !== accountGeneration) return;
          project.public = saved.public;
          status.textContent = "Sharing " + (saved.public ? "enabled" : "turned off") + " for " + project.project_name + ".";
        } catch (error) {
          if (generation !== accountGeneration) return;
          status.textContent = error.status ? error.message : "The change could not be confirmed. Reload to check your settings.";
        } finally {
          toggle.checked = project.public;
          toggle.disabled = false;
        }
      });
      label.append(toggle, "Share my username on " + project.project_name);
      return label;
    });
    get("investor-sharing-projects").replaceChildren(...controls);
    status.textContent = controls.length ? "" : "Projects appear here after you confirm a practice subscription.";
  } catch {
    if (generation === accountGeneration) status.textContent = "Your sharing settings could not be loaded. Reload to try again.";
  }
}

function render(state) {
  const generation = ++accountGeneration;
  window.refreshPracticeHoldings(Boolean(state.user));
  clearTimeout(withdrawalTimer);
  get("published-list").replaceChildren();
  get("published-status").textContent = "";
  get("practice-list").replaceChildren();
  get("practice-list-status").textContent = "";
  get("receipt-list").replaceChildren();
  get("receipt-status").textContent = "";
  get("investor-sharing-projects").replaceChildren();
  get("investor-sharing-status").textContent = "";
  get("investor-sharing").open = Boolean(state.user) && location.hash === "#investor-sharing";
  get("guest").hidden = Boolean(state.user);
  get("resident").hidden = !state.user;
  get("saved-list").replaceChildren();
  get("identity").textContent = "";
  get("password-form").reset();
  get("password-settings").open = false;
  if (!state.user) {
    setFormMode(false);
    return;
  }
  get("access-form").reset();
  loadReceipts(generation);
  loadInvestments(generation);
  loadPublishedProjects(generation);
  loadInvestorSharing(generation, state.user.username);
  get("identity").textContent = "Signed in as " + state.user.username;
  get("empty-saves").hidden = state.saved_projects.length > 0;
  for (const id of state.saved_projects) {
    const li = document.createElement("li");
    const details = document.createElement("div");
    details.className = "saved-project";
    const project = projects.get(id);
    const link = document.createElement(project ? "a" : "span");
    link.textContent = project ? project.name : id + " (archived)";
    if (project) link.href = "/projects/" + encodeURIComponent(id);
    details.append(link);
    if (project?.offer_version) {
      const offer = document.createElement("a");
      offer.href = "/projects/" + encodeURIComponent(id) + "/offer";
      offer.className = "offer-link";
      offer.textContent = "Read share offer";
      offer.setAttribute("aria-label", "Read share offer for " + project.name);
      details.append(offer);
    }
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "text-action";
    remove.textContent = "Remove";
    remove.setAttribute("aria-label", "Remove " + link.textContent + " from saved projects");
    remove.addEventListener("click", () => run(remove, async () => {
      render(await accountRequest("/saved/" + encodeURIComponent(id), "DELETE"));
      notify(link.textContent + " removed from your saved projects.");
      (get("saved-list").querySelector("button") || document.querySelector(".browse")).focus();
    }));
    li.append(details, remove);
    get("saved-list").append(li);
  }
}

async function run(button, action) {
  button.disabled = true;
  notify("");
  try {
    await action();
  } catch (error) {
    notify(error.message || "Could not reach your account. Try again.", true);
  } finally {
    button.disabled = false;
  }
}

get("switch-access").addEventListener("click", () => {
  notify("");
  setFormMode(!registering);
  get("username").focus();
});

get("access-form").addEventListener("submit", event => {
  event.preventDefault();
  run(get("access-submit"), async () => {
    const state = await accountRequest(registering ? "/register" : "/login", "POST", {
      username: get("username").value, password: get("password").value,
    });
    render(state);
    if (returnProject) {
      const id = encodeURIComponent(returnProject.id);
      await accountRequest("/saved/" + id, "PUT");
      location.replace("/projects/" + id);
      return;
    }
    if (returnPage) {
      location.replace(returnPage);
      return;
    }
    notify("You’re signed in.");
    get("account-title").focus();
  });
});

get("logout").addEventListener("click", () => run(get("logout"), async () => {
  render(await accountRequest("/logout", "POST"));
  notify("You’re signed out.");
  get("username").focus();
}));

get("password-form").addEventListener("submit", event => {
  event.preventDefault();
  run(get("password-form").querySelector("button"), async () => {
    render(await accountRequest("/password", "POST", {
      current_password: get("current-password").value, new_password: get("new-password").value,
    }));
    notify("Your password has been updated.");
    get("password-settings").querySelector("summary").focus();
  });
});

async function load() {
  try {
    const response = await fetch("/projects.json");
    if (!response.ok) throw new Error("The project directory could not be loaded.");
    for (const project of await response.json()) projects.set(project.id, project);
    const params = new URLSearchParams(location.search);
    returnProject = projects.get(params.get("project"));
    const practice = projects.get(params.get("practice"));
    const version = params.get("version");
    returnPage = undefined;
    if (practice && /^[1-9]\d{0,15}$/.test(version || "")) {
      const offerPath = "/projects/" + encodeURIComponent(practice.id) + "/offer";
      const offer = params.get("offer_id");
      const units = params.get("units");
      if (params.get("next") === "receipt" && offer && /^[1-9]\d{0,15}$/.test(units || "")) {
        returnPage = offerPath + "/provider?" + new URLSearchParams({ offer_id: offer, version, units });
      } else {
        returnPage = offerPath + "?version=" + version;
      }
    } else if (params.get("next") === "mollie-share" && projects.has(params.get("project_id"))) {
      const offerPath = "/projects/" + encodeURIComponent(params.get("project_id")) + "/offer?";
      const ref = params.get("mollie_share");
      const query = new URLSearchParams();
      if (/^MS-[0-9a-f]{32}$/.test(ref || "")) {
        query.set("mollie_share", ref);
      } else {
        query.set("mollie_test", "1");
        if (/^[1-9]\d{0,15}$/.test(version || "")) query.set("version", version);
        if (/^[1-9]\d{0,15}$/.test(params.get("units") || "")) query.set("units", params.get("units"));
      }
      returnPage = offerPath + query;
    } else if (params.get("next") === "ideas") {
      returnPage = "/ideas#composer-title";
    } else if (params.get("next") === "cooperatives") {
      returnPage = "/cooperatives";
    } else if (params.get("next") === "community" && projects.has(params.get("project_id"))) {
      returnPage = "/projects/" + encodeURIComponent(params.get("project_id")) + "#community-support";
    } else if (params.get("next") === "contributions" && projects.has(params.get("project_id"))) {
      returnPage = "/projects/" + encodeURIComponent(params.get("project_id")) + "#trial-contributions";
    } else if (params.get("next") === "demand" && projects.has(params.get("project_id")) &&
               /^[1-9]\d{0,18}$/.test(params.get("idea") || "")) {
      returnPage = "/projects/" + encodeURIComponent(params.get("project_id")) + "#suggestion-" + params.get("idea");
    } else if (params.get("next") === "project-new") {
      returnPage = "/projects/new";
      const idea = params.get("idea");
      if (/^[1-9]\d*$/.test(idea || "")) returnPage += "?idea=" + idea;
    }
    const state = await accountRequest();
    if (state.user && returnPage && !returnProject) {
      location.replace(returnPage);
      return;
    }
    render(state);
    if (!state.user && params.get("mode") === "register") setFormMode(true);
    notify("");
  } catch {
    get("guest").hidden = get("resident").hidden = true;
    notify("Your account could not be loaded. Reload the page to try again.", true);
  }
}

window.addEventListener("pageshow", event => { if (event.persisted) load(); });
load();
