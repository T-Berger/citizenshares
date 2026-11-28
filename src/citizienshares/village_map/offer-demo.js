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
  const complete = review.querySelector('button[type="submit"]');
  const price = BigInt(review.dataset.priceMinor);

  function updateTotal() {
    let message = "";
    if (!/^[1-9][0-9]{0,15}$/.test(units.value)) {
      message = "Enter a positive whole number of shares.";
    } else if (units.valueAsNumber < Number(units.min) || units.valueAsNumber > Number(units.max)) {
      message = "Choose between " + units.min + " and " + units.max + " shares for this version.";
    }
    units.setCustomValidity(message);
    units.setAttribute("aria-invalid", String(Boolean(message)));
    complete.disabled = Boolean(message);
    error.textContent = message;
    total.value = message ? "—" : formatEuros(BigInt(units.value) * price);
  }

  units.readOnly = false;
  document.getElementById("manual-quantity").hidden = true;
  units.addEventListener("input", updateTotal);
  window.addEventListener("pageshow", updateTotal);
  updateTotal();
}
