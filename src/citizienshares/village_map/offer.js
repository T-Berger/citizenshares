const pagePath = location.pathname;
const projectId = pagePath.match(/^\/projects\/([a-zA-Z0-9_-]+)\/offer$/)?.[1];
const apiPath = "/api/v1" + pagePath;
const numberFormat = new Intl.NumberFormat("en-IE");
const dateFormat = new Intl.DateTimeFormat("en-IE", { dateStyle: "long", timeZone: "UTC" });

function element(id) {
  return document.getElementById(id);
}

function formatEuros(minorUnits) {
  const cents = BigInt(minorUnits);
  const whole = numberFormat.format(cents / 100n);
  const fraction = (cents % 100n).toString().padStart(2, "0");
  return "€" + whole + "." + fraction;
}

function formatShares(units) {
  return numberFormat.format(units) + (units === 1 ? " share" : " shares");
}

function setupEstimator(offer, maximumUnits) {
  const input = element("units");
  const error = element("estimate-error");
  const output = element("cost");
  const minimum = offer.minimum_units;
  const price = BigInt(offer.unit_price_minor);

  input.value = String(minimum);
  element("range-hint").textContent = "Enter " + numberFormat.format(minimum) + " to " +
    formatShares(maximumUnits) + ". The capital target sets the upper limit.";

  function updateEstimate() {
    const raw = input.value.trim();
    const units = Number(raw);
    let message = "";
    if (!/^\d+$/.test(raw)) {
      message = "Enter a whole number of shares.";
    } else if (units < minimum) {
      message = "The minimum is " + formatShares(minimum) + ".";
    } else if (!Number.isSafeInteger(units) || units > maximumUnits) {
      message = "The largest estimate is " + formatShares(maximumUnits) + ".";
    }
    error.textContent = message;
    input.setAttribute("aria-invalid", String(Boolean(message)));
    output.value = message ? "—" : formatEuros(BigInt(units) * price);
  }

  input.addEventListener("input", updateEstimate);
  updateEstimate();
}

function renderOffer(offer, requestedVersion) {
  if (offer.project_id !== projectId || offer.currency !== "EUR" ||
      !Number.isSafeInteger(offer.version) || offer.version < 1 ||
      (requestedVersion !== null && offer.version !== requestedVersion)) {
    throw new Error("Unexpected offer record");
  }
  for (const amount of [offer.unit_price_minor, offer.minimum_units, offer.minimum_raise_minor, offer.target_minor]) {
    if (!Number.isSafeInteger(amount) || amount <= 0) throw new Error("Invalid offer amount");
  }
  const price = BigInt(offer.unit_price_minor);
  const maximumUnits = Number(BigInt(offer.target_minor) / price);
  if (maximumUnits < offer.minimum_units || offer.minimum_raise_minor > offer.target_minor) {
    throw new Error("Inconsistent offer limits");
  }

  const copy = {
    "offer-title": offer.project_name,
    issuer: offer.issuer,
    signatory: offer.signatory,
    "offer-id": offer.offer_id,
    "share-class": offer.share_class,
    revenue: offer.revenue_model,
    proceeds: offer.use_of_proceeds,
    fees: offer.fees,
    "missed-minimum": offer.missed_minimum,
    risk: offer.risk,
    voting: offer.voting,
    dividends: offer.dividends,
    dilution: offer.dilution,
    transfer: offer.transfer,
  };
  for (const [id, text] of Object.entries(copy)) {
    if (typeof text !== "string" || !text.trim()) throw new Error("Incomplete offer terms");
    element(id).textContent = text;
  }

  if (!Array.isArray(offer.milestones) || !offer.milestones.length) throw new Error("Missing milestones");
  for (const milestone of offer.milestones) {
    if (typeof milestone !== "string" || !milestone.trim()) throw new Error("Invalid milestone");
    const item = document.createElement("li");
    item.textContent = milestone;
    element("milestones").append(item);
  }
  document.title = offer.project_name + " · Version " + offer.version + " · CitizenShares";
  const published = dateFormat.format(new Date(offer.published_on + "T00:00:00Z"));
  element("edition").textContent = "Version " + offer.version + " · Published " + published;
  element("permalink").href = pagePath + "?version=" + offer.version;
  element("permalink").setAttribute("aria-label", "Permanent link to version " + offer.version);
  element("current-offer").hidden = requestedVersion === null;
  element("closing-date").textContent = dateFormat.format(new Date(offer.closes_on + "T00:00:00Z"));
  element("price").textContent = formatEuros(price);
  element("minimum").textContent = formatShares(offer.minimum_units) +
    " (" + formatEuros(BigInt(offer.minimum_units) * price) + ")";
  element("threshold").textContent = formatEuros(offer.minimum_raise_minor);
  element("target").textContent = formatEuros(offer.target_minor);
  setupEstimator(offer, maximumUnits);
}

async function loadOffer() {
  const status = element("load-status");
  if (!projectId) {
    status.textContent = "Open a project from the village map to read its offer.";
    return;
  }
  element("current-offer").href = pagePath;
  const versions = new URLSearchParams(location.search).getAll("version");
  status.textContent = "Loading the offer terms…";
  if (versions.length > 1 || (versions.length && !/^[1-9]\d*$/.test(versions[0]))) {
    status.textContent = "This version reference is invalid.";
    element("current-offer").hidden = false;
    return;
  }

  const requestedVersion = versions.length ? Number(versions[0]) : null;
  const url = versions.length ? apiPath + "/versions/" + versions[0] : apiPath;
  try {
    const response = await fetch(url);
    if (!response.ok) throw new Error("Offer unavailable");
    renderOffer(await response.json(), requestedVersion);
    element("offer-content").hidden = false;
    status.textContent = "";
  } catch {
    status.textContent = versions.length
      ? "The requested version could not be loaded."
      : "The offer terms could not be loaded. Reload the page to try again.";
    element("current-offer").hidden = !versions.length;
  }
}

loadOffer();
