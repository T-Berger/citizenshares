import { formatEuros } from "./offer-format.js";

const printButton = document.getElementById("print-document");
if (printButton) {
  printButton.hidden = false;
  printButton.addEventListener("click", () => window.print());
}

const review = document.getElementById("provider-review");
if (review) {
  const units = document.getElementById("provider-units");
  const total = document.getElementById("provider-cost");
  const error = document.getElementById("provider-error");
  const confirm = document.getElementById("provider-confirm");
  const preview = document.getElementById("provider-preview");
  const signIn = document.getElementById("provider-sign-in");
  const status = document.getElementById("confirmation-status");
  const owner = document.getElementById("confirmation-owner");
  const project = review.dataset.project;
  const offer = review.elements.offer_id.value;
  const version = review.elements.version.value;
  const price = BigInt(review.dataset.priceMinor);
  let username;
  let sending = false;

  function updateTotal() {
    let message = "";
    if (!/^[1-9][0-9]{0,15}$/.test(units.value)) {
      message = "Enter a positive whole number of shares.";
    } else if (units.valueAsNumber < Number(units.min) || units.valueAsNumber > Number(units.max)) {
      message = "Choose between " + units.min + " and " + units.max + " shares for this version.";
    }
    units.setCustomValidity(message);
    units.setAttribute("aria-invalid", String(Boolean(message)));
    preview.disabled = confirm.disabled = Boolean(message) || sending;
    if (message) {
      signIn.removeAttribute("href");
    } else {
      signIn.href = "/account?" + new URLSearchParams({
        next: "receipt", practice: project, offer_id: offer, version, units: units.value,
      });
    }
    error.textContent = message;
    total.value = message ? "—" : formatEuros(BigInt(units.value) * price);
  }

  function displayAccount(user) {
    username = user?.username;
    owner.hidden = !username;
    owner.textContent = username ? "Confirming as " + username + "." : "";
    confirm.hidden = !username;
    confirm.type = username ? "submit" : "button";
    signIn.hidden = Boolean(username);
  }

  async function checkAccount() {
    try {
      const response = await fetch("/api/v1/account", { cache: "no-store" });
      if (!response.ok) throw new Error();
      displayAccount((await response.json()).user);
    } catch {
      displayAccount(null);
      status.textContent = "Your account could not be checked. Sign in to continue or preview the calculation.";
    }
  }

  review.addEventListener("submit", async event => {
    if (event.submitter !== confirm) return;
    event.preventDefault();
    if (sending || !username || !review.reportValidity()) return;
    sending = true;
    units.readOnly = true;
    updateTotal();
    status.textContent = "Confirming your practice investment…";
    const scope = JSON.stringify([username, project, offer, version, units.value]);
    const pending = "citizenshares.receipt." + scope;
    try {
      // A lost response or sign-in retry must resend the same confirmation.
      const previous = history.state?.practiceReceipt;
      let key = previous?.scope === scope ? previous.key : null;
      try { key ||= sessionStorage.getItem(pending); } catch { /* Tab storage is optional. */ }
      key ||= crypto.randomUUID();
      const query = new URLSearchParams({ offer_id: offer, version, units: units.value });
      history.replaceState({ ...history.state, practiceReceipt: { scope, key } }, "", "?" + query);
      try { sessionStorage.setItem(pending, key); } catch { /* History retains this attempt. */ }
      const response = await fetch("/api/v1/account/practice-receipts", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Protection": "1", "X-Draft-Owner": username },
        body: JSON.stringify({ project_id: project, offer_id: offer, version: Number(version),
          units: units.valueAsNumber, confirmation_key: key }),
      });
      if (response.status === 401) {
        displayAccount(null);
        status.textContent = "Sign in again to confirm this quantity.";
        signIn.focus();
        return;
      }
      if (!response.ok) {
        if (response.status >= 500) throw new Error();
        const result = await response.json();
        status.textContent = result.error || "This investment could not be confirmed. Review the terms and quantity.";
        if (response.status === 409) {
          confirm.hidden = true;
          confirm.type = "button";
          owner.hidden = true;
          status.append(" Reload this review to check the signed-in account and your selection.");
        }
        return;
      }
      const { receipt } = await response.json();
      if (!receipt?.reference) throw new Error();
      try { sessionStorage.removeItem(pending); } catch { /* No stored entry to clear. */ }
      location.replace("/account#receipt-" + encodeURIComponent(receipt.reference));
    } catch {
      status.textContent = "Confirmation could not be verified. Retry with the same quantity to retrieve your receipt.";
    } finally {
      sending = false;
      units.readOnly = false;
      updateTotal();
    }
  });

  units.readOnly = false;
  document.getElementById("manual-quantity").hidden = true;
  units.addEventListener("input", updateTotal);
  window.addEventListener("pageshow", () => { updateTotal(); checkAccount(); });
  updateTotal();
}
