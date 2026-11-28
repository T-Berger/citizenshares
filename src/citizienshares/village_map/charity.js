const endpoint = "/api/v1" + location.pathname;
const storageKey = "practice-charity:" + location.pathname;
const statusText = document.getElementById("gift-status");
const actions = document.getElementById("gift-actions");
const buttons = [...actions.querySelectorAll("button")];
const canStart = !buttons[0].disabled;
const money = cents => new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR" }).format(cents / 100);
let busy = false;
let key;
try { key = sessionStorage.getItem(storageKey); } catch { /* Use this page session. */ }

function update(gift, statement) {
  document.getElementById("gift-record").hidden = false;
  const paid = gift.status === "paid";
  const open = gift.status === "open";
  statusText.textContent = paid ? "Practice gift confirmed." :
    open ? "Review your gift and confirm when you are ready." :
    gift.status === "abandoned" ? "You left this checkout without making a gift." :
    "Waiting for provider confirmation.";
  document.getElementById("gift-details").textContent = [
    gift.recipient, money(gift.amount_minor), gift.reference, gift.confirmed_at,
  ].filter(Boolean).join(" · ");
  const adjustments = document.getElementById("gift-adjustments");
  adjustments.replaceChildren();
  for (const item of gift.adjustments) {
    const entry = document.createElement("li");
    entry.textContent = (item.confirmed_at ? "Confirmed " : "Pending ") + item.kind + " · " + money(item.amount_minor);
    adjustments.append(entry);
  }
  for (const button of buttons) {
    const action = button.dataset.action;
    button.hidden = open ? !["pay", "abandon"].includes(action) : action !== "new";
  }
  for (const entry of document.querySelectorAll("[data-field]")) {
    entry.textContent = money(statement[entry.dataset.field]);
  }
}

async function submit(action) {
  if (busy) return;
  busy = true;
  buttons.forEach(button => { button.disabled = true; });
  try {
    if (action === "new") {
      key = undefined;
      action = "checkout";
      buttons.forEach(button => { button.hidden = button.dataset.action !== "checkout"; });
      document.getElementById("gift-record").hidden = true;
    }
    if (!key) {
      key = crypto.randomUUID();
      try { sessionStorage.setItem(storageKey, key); } catch { /* The in-memory key still supports retries. */ }
    }
    const response = await fetch(endpoint + "/" + action, {
      method: "POST", cache: "no-store", headers: { "Content-Type": "application/json", "X-CSRF-Protection": "1" },
      body: JSON.stringify({ key }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not reach the charity desk.");
    update(result.gift, result.statement);
  } catch (error) {
    statusText.textContent = error.message || "Could not reach the charity desk. Please retry.";
  } finally {
    busy = false;
    for (const button of buttons) button.disabled = !canStart && ["checkout", "pay", "new"].includes(button.dataset.action);
  }
}

actions.addEventListener("click", event => {
  const button = event.target.closest("button[data-action]");
  if (button) submit(button.dataset.action);
});
if (key) submit("receipt");
