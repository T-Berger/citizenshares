import { formatDate, formatEuros, formatMinimum, formatShares, numberFormat } from "./offer-format.js";

const pagePath = location.pathname;
const projectId = pagePath.match(/^\/projects\/([a-zA-Z0-9_-]+)\/offer$/)?.[1];
const apiPath = "/api/v1" + pagePath;

function element(id) {
  return document.getElementById(id);
}

function providerUrl(offer, units) {
  return pagePath + "/provider?" + new URLSearchParams({
    offer_id: offer.offer_id, version: String(offer.version), units: String(units),
  });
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
    const provider = element("provider-handoff");
    if (message) {
      provider.removeAttribute("href");
      provider.setAttribute("aria-disabled", "true");
    } else {
      provider.href = providerUrl(offer, units);
      provider.removeAttribute("aria-disabled");
    }
    element("save-practice").disabled = Boolean(message) || input.disabled;
    return message ? null : units;
  }

  const draftKey = "citizenshares.practice." + offer.project_id + ".v" + offer.version;
  try {
    const draft = sessionStorage.getItem(draftKey);
    if (draft !== null) {
      sessionStorage.removeItem(draftKey);
      input.value = draft;
      if (updateEstimate() === null) input.value = String(minimum);
    }
  } catch {
    // The estimator still works when a browser blocks tab storage.
  }
  element("practice-sign-in").addEventListener("click", () => {
    const units = updateEstimate();
    if (units === null) return;
    try {
      sessionStorage.setItem(draftKey, String(units));
    } catch {
      // Sign-in can continue without carrying over the estimate.
    }
  });
  input.addEventListener("input", updateEstimate);
  updateEstimate();
  setupPractice(offer, updateEstimate);
}

async function setupPractice(offer, readUnits) {
  const accountPath = "/api/v1/account";
  const input = element("units");
  const save = element("save-practice");
  const status = element("practice-status");
  const signIn = element("practice-sign-in");
  const current = element("practice-current");
  const accountLink = element("practice-account");
  signIn.href = "/account?" + new URLSearchParams({ practice: offer.project_id, version: String(offer.version) });
  current.href = pagePath;

  try {
    const response = await fetch(accountPath, { cache: "no-store" });
    if (response.status === 401 || (response.ok && !(await response.json()).user)) {
      signIn.hidden = false;
      return;
    }
    if (!response.ok) throw new Error("Account unavailable");
  } catch {
    status.textContent = "Your account could not be loaded. Reload the page to try again.";
    return;
  }

  save.hidden = false;
  save.addEventListener("click", async () => {
    const units = readUnits();
    if (units === null || input.disabled) return;
    input.disabled = true;
    save.disabled = true;
    status.textContent = "Saving your practice investment…";
    accountLink.hidden = true;
    try {
      const response = await fetch(accountPath + "/practice-investments/" + encodeURIComponent(offer.project_id), {
        method: "PUT",
        headers: { "Content-Type": "application/json", "X-CSRF-Protection": "1" },
        body: JSON.stringify({ version: offer.version, units }),
      });
      if (response.status === 401) {
        save.hidden = true;
        signIn.hidden = false;
        status.textContent = "Sign in again to save your practice investment.";
        signIn.focus();
      } else if (response.status === 409) {
        save.hidden = true;
        current.hidden = false;
        status.textContent = "The terms have changed. Review the current version before saving a practice investment.";
        current.focus();
      } else if (response.status === 400 || response.status === 422) {
        status.textContent = "The number of shares could not be saved. Check the offer limits and try again.";
      } else if (response.ok) {
        status.textContent = "Saved " + formatShares(units) + " for practice at version " + offer.version + ".";
        accountLink.hidden = false;
      } else {
        throw new Error("Practice investment unavailable");
      }
    } catch {
      status.textContent = "Your save could not be confirmed. You can retry with the same amount.";
    } finally {
      input.disabled = false;
      readUnits();
    }
  });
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
  const published = formatDate(offer.published_on);
  element("edition").textContent = "Version " + offer.version + " · Published " + published;
  element("permalink").href = pagePath + "?version=" + offer.version;
  element("solar-chain-link").hidden = projectId !== "mill-roof" || offer.version < 2;
  element("canopy-contract").hidden = projectId !== "resident-9ea8dcf44f1842f6bf01105c0f628f4b" || offer.version !== 1;
  const archive = pagePath + "/versions/" + offer.version;
  element("specimen").href = archive + "/specimen";
  element("risks").href = archive + "/risks";
  element("permalink").setAttribute("aria-label", "Permanent link to version " + offer.version);
  element("current-offer").hidden = requestedVersion === null;
  if (requestedVersion === null) {
    const question = "What could go wrong with " + offer.project_name + "?";
    element("offer-guide").href = "/guide?" + new URLSearchParams({ question });
    element("guide-question").hidden = false;
  }
  element("closing-date").textContent = formatDate(offer.closes_on);
  if (offer.closes_on < new Date().toISOString().slice(0, 10)) {
    element("offer-kind").textContent = "Practice share offer · Past closing date";
  }
  element("price").textContent = formatEuros(price);
  element("minimum").textContent = formatMinimum(offer);
  element("threshold").textContent = formatEuros(offer.minimum_raise_minor);
  element("target").textContent = formatEuros(offer.target_minor);
  if (offer.minimum_units === 1) {
    const singleShare = element("single-share");
    singleShare.href = providerUrl(offer, 1);
    singleShare.textContent = "Buy one practice share · " + formatEuros(price);
    singleShare.hidden = false;
  }
  setupEstimator(offer, maximumUnits);
}

async function loadOffer() {
  const status = element("load-status");
  if (!projectId) {
    status.textContent = "Open a project from the village map to read its offer.";
    return;
  }
  element("project-profile").href = "/projects/" + encodeURIComponent(projectId);
  element("project-profile").hidden = false;
  element("compare-offers").href = "/offers/compare?project=" + encodeURIComponent(projectId);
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
