const form = document.getElementById("test-donation-form");
const button = document.getElementById("test-donation-submit");
const status = document.getElementById("test-donation-status");

form.addEventListener("submit", async event => {
  event.preventDefault();
  button.disabled = true;
  status.dataset.error = "false";
  status.textContent = "Opening Mollie test checkout…";
  try {
    const response = await fetch("/api/v1/donations/checkout", {
      method: "POST",
      headers: { "X-CSRF-Protection": "1" },
      cache: "no-store",
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not start test checkout.");
    const checkout = new URL(result.checkout_url);
    const hosted = checkout.origin === "https://payment-links.mollie.com" ||
      (checkout.origin === "https://www.mollie.com" && checkout.pathname.startsWith("/checkout/"));
    if (result.mode !== "test" || !hosted || checkout.username || checkout.password) {
      throw new Error("Mollie did not return a valid test checkout link.");
    }
    window.location.assign(checkout.href);
  } catch (error) {
    status.dataset.error = "true";
    status.textContent = error instanceof Error ? error.message : "Could not start test checkout.";
    button.disabled = false;
  }
});
