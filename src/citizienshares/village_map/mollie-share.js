import { formatEuros, formatShares } from "./offer-format.js";

const el = name => document.getElementById("test-share-" + name);
const view = document.getElementById("test-share").dataset;
const base = "/api/v1/account/mollie-share-checkouts";
const units = el("units");
const statuses = {
  open: "Open", pending: "Pending", authorized: "Authorized", paid: "Paid",
  canceled: "Canceled", expired: "Expired", failed: "Failed",
};
let reference = view.reference;
let username = "";
let busy = false;
let paymentUrl;
let shownResult = false;

function notify(text) {
  el("notice").textContent = text;
}

function setLogin() {
  const query = new URLSearchParams({ next: "mollie-share", project_id: view.project });
  if (reference) query.set("mollie_share", reference);
  else {
    query.set("version", view.version);
    if (units.validity.valid) query.set("units", units.value);
  }
  el("login").href = "/account?" + query;
}

function updateTotal() {
  const quantity = units.valueAsNumber;
  const valid = units.validity.valid && Number.isSafeInteger(quantity);
  document.getElementById("provider-cost").value = valid
    ? formatEuros(BigInt(quantity) * BigInt(view.price)) : "—";
  el("submit").disabled = busy || !username || !valid;
  setLogin();
}

function showSignIn() {
  username = "";
  el("result").hidden = el("refresh").hidden = el("resume").hidden = true;
  el("login").hidden = false;
  updateTotal();
}

function safeUrl(value) {
  if (typeof value !== "string") return null;
  const url = new URL(value);
  const mollie = url.hostname === "checkout.mollie.com" ||
    (url.hostname === "www.mollie.com" && url.pathname.startsWith("/checkout/"));
  return url.protocol === "https:" && mollie && !url.username && !url.password && !url.port ? url : null;
}

async function jsonRequest(url, options = {}) {
  const response = await fetch(url, { cache: "no-store", credentials: "same-origin", ...options });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(result.error || "Test checkout is temporarily unavailable.");
    error.status = response.status;
    error.code = result.code;
    throw error;
  }
  return result;
}

function showFailure(error) {
  el("resume").hidden = true;
  if (error.status === 401) {
    showSignIn();
    notify("Sign in to check this test payment.");
  } else {
    // A refresh can fail after a previously verified response. Only display current verification.
    if (reference) el("result").hidden = true;
    notify(error.message || "Check your connection and try again.");
  }
}

function render(checkout, expectedUnits) {
  if (!checkout || checkout.project_id !== view.project || checkout.currency !== "EUR" ||
      checkout.mode !== "test" || !Object.hasOwn(statuses, checkout.status) ||
      !/^MS-[0-9a-f]{32}$/.test(checkout.reference) || reference && checkout.reference !== reference ||
      !Number.isSafeInteger(checkout.units) || checkout.units < 1 ||
      !Number.isSafeInteger(checkout.unit_price_minor) || checkout.unit_price_minor < 1 ||
      !Number.isSafeInteger(checkout.amount_minor) || checkout.amount_minor < 1 ||
      BigInt(checkout.amount_minor) !== BigInt(checkout.units) * BigInt(checkout.unit_price_minor) ||
      !Number.isSafeInteger(checkout.version) || checkout.version < 1) {
    throw new Error("The provider response could not be matched to this project’s test payment.");
  }
  if (expectedUnits !== undefined && (checkout.units !== expectedUnits || checkout.offer_id !== view.offer ||
      checkout.version !== Number(view.version) || checkout.unit_price_minor !== Number(view.price))) {
    throw new Error("The test payment does not match the offer terms you reviewed.");
  }
  paymentUrl = checkout.status === "open" ? safeUrl(checkout.checkout_url) : null;
  if (checkout.checkout_url && !paymentUrl) throw new Error("The returned checkout link could not be verified.");

  reference = checkout.reference;
  const url = new URL(location.href);
  url.search = new URLSearchParams({ mollie_share: reference });
  history.replaceState(null, "", url);
  el("form").hidden = el("terms").hidden = el("login").hidden = true;
  el("project-name").textContent = checkout.project_name;
  el("state").textContent = statuses[checkout.status];
  el("amount").textContent = formatEuros(checkout.amount_minor);
  el("quantity").textContent = formatShares(checkout.units) + " at " + formatEuros(checkout.unit_price_minor);
  el("ref").textContent = reference;
  el("version").href = location.pathname + "?version=" + checkout.version;
  el("version").textContent = "Offer version " + checkout.version;
  el("result").hidden = el("refresh").hidden = false;
  el("new").hidden = ["open", "pending", "authorized"].includes(checkout.status);
  el("resume").hidden = !paymentUrl;
  if (paymentUrl) el("resume").href = paymentUrl.href;
  else el("resume").removeAttribute("href");
  shownResult = true;
  notify("Status checked with Mollie.");
}

async function refresh() {
  if (busy) return;
  busy = true;
  el("refresh").disabled = true;
  el("refresh").hidden = false;
  notify("Checking this payment with Mollie…");
  try {
    const result = await jsonRequest(base + "/" + encodeURIComponent(reference));
    render(result.checkout);
  } catch (error) {
    showFailure(error);
  } finally {
    busy = false;
    el("refresh").disabled = false;
  }
}

function attemptFor(scope) {
  let stored = history.state?.mollieShare;
  if (stored?.scope !== scope) {
    let key;
    try { key = sessionStorage.getItem(scope); } catch { /* Browser history also holds the key. */ }
    stored = { scope, key: key || crypto.randomUUID().replaceAll("-", "") };
  }
  history.replaceState({ ...history.state, mollieShare: stored }, "");
  try { sessionStorage.setItem(scope, stored.key); } catch { /* History retains this attempt. */ }
  return stored.key;
}

function clearRejectedAttempt(scope, key) {
  const state = history.state;
  if (state?.mollieShare?.scope === scope && state.mollieShare.key === key) {
    const nextState = { ...state };
    delete nextState.mollieShare;
    history.replaceState(nextState, "");
  }
  try {
    if (sessionStorage.getItem(scope) === key) sessionStorage.removeItem(scope);
  } catch { /* The history entry has already been cleared. */ }
}

el("form").addEventListener("submit", async event => {
  event.preventDefault();
  if (busy || !username || !el("form").reportValidity()) return;
  const quantity = units.valueAsNumber;
  const scope = "citizenshares.mollie.share." + JSON.stringify([username, view.project, view.offer, view.version, quantity]);
  busy = true;
  units.readOnly = true;
  updateTotal();
  notify("Creating your test payment…");
  let key;
  try {
    key = attemptFor(scope);
    const result = await jsonRequest(base, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Protection": "1", "X-Draft-Owner": username },
      body: JSON.stringify({
        project_id: view.project, offer_id: view.offer, version: Number(view.version),
        units: quantity, confirmation_key: key,
      }),
    });
    render(result.checkout, quantity);
    try { sessionStorage.removeItem(scope); } catch { /* The payment has its own status URL now. */ }
    if (paymentUrl) location.assign(paymentUrl.href);
  } catch (error) {
    if (error.status === 503 && error.code === "no_payment_methods_enabled") {
      clearRejectedAttempt(scope, key);
    }
    showFailure(error);
  } finally {
    busy = false;
    units.readOnly = false;
    if (!shownResult) updateTotal();
  }
});

el("refresh").addEventListener("click", refresh);
units.addEventListener("input", updateTotal);
if (!el("terms").hidden) el("price").textContent = formatEuros(view.price);
if (reference) {
  refresh();
} else if (view.available === "true") {
  const initial = new URLSearchParams(location.search).get("units");
  if (/^[1-9]\d{0,15}$/.test(initial || "") && Number(initial) >= Number(units.min) &&
      Number(initial) <= Number(units.max)) units.value = initial;
  updateTotal();
  try {
    const { user } = await jsonRequest("/api/v1/account");
    if (user?.username) {
      username = user.username;
      notify("Starting checkout as " + username + ".");
      updateTotal();
    } else {
      showSignIn();
    }
  } catch (error) {
    showSignIn();
    showFailure(error);
  }
}
window.addEventListener("pageshow", event => {
  if (event.persisted) location.reload();
});
