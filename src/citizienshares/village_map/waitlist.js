const form = document.getElementById("signup-form");
const email = document.getElementById("launch-email");
const consent = document.getElementById("consent");
const join = document.getElementById("join");
const remove = document.getElementById("remove");
const copy = document.getElementById("copy");
const link = document.getElementById("removal-link");
const status = document.getElementById("waitlist-status");
const storageKey = "citizenshares-waitlist-pending";
let pending = null;
let removalCode = "";

function show(section) {
  for (const id of ["signup", "manage", "removed"]) {
    document.getElementById(id).hidden = id !== section;
  }
  status.textContent = "";
}

function message(text, error = false) {
  status.dataset.error = String(error);
  status.textContent = text;
}

function showRemovalLink(code, received = false) {
  removalCode = code;
  const url = new URL("/waitlist", location.origin);
  // Keep the private code in the fragment so it is absent from HTTP requests and access logs.
  url.hash = "leave=" + code;
  link.value = url.href;
  history.replaceState(null, "", url.href);
  show("manage");
  document.getElementById("received").hidden = !received;
  document.getElementById("manage-title").focus();
}

async function post(path, body) {
  const response = await fetch("/api/v1/waitlist" + path, {
    method: "POST",
    headers: {"Content-Type": "application/json", "X-CSRF-Protection": "1"},
    body: JSON.stringify(body),
    cache: "no-store",
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error || "We couldn’t save the request. Please try again.");
  }
}

function hex(bytes) {
  return Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
}

async function signupCode(address) {
  // Reuse the code if a request succeeded but the response was lost, including after a reload.
  const bytes = new TextEncoder().encode(address.trim().toLowerCase());
  const key = hex(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)));
  try {
    pending = JSON.parse(sessionStorage.getItem(storageKey)) || pending;
  } catch { /* In private browsing, retries still work within this page. */ }
  if (pending?.key !== key || !/^[0-9a-f]{64}$/.test(pending.code)) {
    pending = {key, code: hex(crypto.getRandomValues(new Uint8Array(32)))};
    try { sessionStorage.setItem(storageKey, JSON.stringify(pending)); } catch { /* Optional. */ }
  }
  return pending.code;
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  join.disabled = true;
  message("Saving your request…");
  try {
    const address = email.value;
    const code = await signupCode(address);
    await post("", {email: address, consent: consent.checked, code});
    form.reset();
    showRemovalLink(code, true);
    pending = null;
    try { sessionStorage.removeItem(storageKey); } catch { /* Optional. */ }
  } catch (error) {
    message(error.message || "We couldn’t reach the waitlist. Please try again.", true);
  } finally {
    join.disabled = false;
  }
});

remove.addEventListener("click", async () => {
  remove.disabled = true;
  message("Removing your signup…");
  try {
    await post("/withdraw", {code: removalCode});
    history.replaceState(null, "", "/waitlist");
    link.value = "";
    removalCode = "";
    show("removed");
    document.getElementById("removed-title").focus();
  } catch (error) {
    message(error.message || "We couldn’t reach the waitlist. Please try again.", true);
  } finally {
    remove.disabled = false;
  }
});

copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(link.value);
    message("Private link copied.");
  } catch {
    link.focus();
    link.select();
    message("Copy the selected private link.");
  }
});

join.disabled = false;
const saved = /^#leave=([0-9a-f]{64})$/.exec(location.hash);
if (saved) showRemovalLink(saved[1]);
