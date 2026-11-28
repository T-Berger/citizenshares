import { formatDate, formatEuros, formatMinimum } from "./offer-format.js";

const table = document.getElementById("comparison");
const status = document.getElementById("compare-status");
const selectors = Array.from(document.querySelectorAll("#pickers select"));
const mollieTest = new URLSearchParams(location.search).get("mollie_test") === "1";

const terms = [
  ["Issuer", offer => offer.issuer],
  ["Share class", offer => offer.share_class],
  ["Price per share", offer => formatEuros(offer.unit_price_minor)],
  ["Minimum per investor", formatMinimum],
  ["Minimum raise to close", offer => formatEuros(offer.minimum_raise_minor)],
  ["Capital target", offer => formatEuros(offer.target_minor)],
  ["Closing date", offer => formatDate(offer.closes_on)],
  ["How the project earns money", offer => offer.revenue_model],
  ["What could go wrong?", offer => offer.risk],
  ["What the money buys", offer => offer.use_of_proceeds],
  ["What to track", offer => offer.milestones],
  ["If the minimum raise is missed", offer => offer.missed_minimum],
  ["Fees", offer => offer.fees],
];

function heading(text, scope) {
  const cell = document.createElement("th");
  cell.scope = scope;
  cell.setAttribute("role", scope === "row" ? "rowheader" : "columnheader");
  cell.textContent = text;
  return cell;
}

function renderComparison(offers) {
  const guide = document.getElementById("comparison-guide");
  if (offers.length) {
    const projects = offers.map(offer => offer.project_name).join(" and ");
    const question = offers.length > 1 ? "Compare " + projects : "What are the risks of " + projects + "?";
    guide.href = "/guide?" + new URLSearchParams({ question });
  }
  const headings = document.getElementById("project-headings");
  headings.replaceChildren(heading("Offer terms", "col"));
  for (const offer of offers) {
    const cell = heading("", "col");
    cell.id = "offer-" + offer.project_id;
    const projectPath = "/projects/" + encodeURIComponent(offer.project_id);
    const profile = document.createElement("a");
    profile.href = projectPath;
    profile.className = "comparison-project";
    profile.textContent = offer.project_name;
    const link = document.createElement("a");
    link.href = projectPath + "/offer?version=" + offer.version;
    link.className = "comparison-version";
    link.textContent = "Read version " + offer.version;
    link.setAttribute("aria-label", link.textContent + " of " + offer.project_name);
    cell.append(profile, link);
    if (mollieTest) {
      const checkout = document.createElement("a");
      checkout.className = "comparison-version";
      checkout.href = projectPath + "/offer?" + new URLSearchParams({
        mollie_test: "1", version: String(offer.version),
      });
      checkout.textContent = "Test share checkout";
      checkout.setAttribute("aria-label", checkout.textContent + " for " + offer.project_name);
      cell.append(checkout);
    }
    headings.append(cell);
  }

  const body = document.getElementById("comparison-terms");
  body.replaceChildren();
  for (const [index, [label, read]] of terms.entries()) {
    const row = body.insertRow();
    row.setAttribute("role", "row");
    const term = heading(label, "row");
    term.id = "term-" + index;
    row.append(term);
    for (const offer of offers) {
      const cell = row.insertCell();
      cell.setAttribute("role", "cell");
      cell.headers = term.id + " offer-" + offer.project_id;
      const value = read(offer);
      if (Array.isArray(value)) {
        const list = document.createElement("ul");
        for (const entry of value) {
          const item = document.createElement("li");
          item.textContent = entry;
          list.append(item);
        }
        cell.append(list);
      } else {
        cell.textContent = value;
      }
      if (offers.length === 3) {
        const projectLabel = document.createElement("span");
        projectLabel.className = "mobile-project-name";
        projectLabel.setAttribute("aria-hidden", "true");
        projectLabel.textContent = offer.project_name;
        cell.prepend(projectLabel);
      }
    }
  }
  table.style.setProperty("--offer-count", offers.length);
  table.classList.toggle("three-offers", offers.length === 3);
  table.hidden = false;
}

function setUpPickers(offers) {
  const byId = new Map(offers.map(offer => [offer.project_id, offer]));
  for (const [index, select] of selectors.entries()) {
    if (select.id === "third-project") select.add(new Option("No third project", ""));
    for (const offer of offers) {
      select.add(new Option(offer.project_name, offer.project_id));
    }
    select.value = offers[index].project_id;
    select.addEventListener("change", update);
  }
  function update() {
    const selected = selectors.map(select => select.value).filter(Boolean);
    for (const select of selectors) {
      for (const option of select.options) {
        option.disabled = option.value !== select.value && selected.includes(option.value);
      }
    }
    renderComparison(selected.map(id => byId.get(id)));
  }
  document.getElementById("pickers").hidden = false;
  update();
}

async function loadOffers() {
  status.textContent = "Loading offer terms…";
  try {
    const response = await fetch("/api/v1/offers");
    if (!response.ok) throw new Error("Offer collection unavailable");
    const offers = await response.json();
    if (!Array.isArray(offers) || offers.some(offer => offer.currency !== "EUR")) {
      throw new Error("Unexpected offer collection");
    }
    const requestedId = new URLSearchParams(location.search).get("project");
    const requested = offers.find(offer => offer.project_id === requestedId);
    const ordered = requested ? [requested, ...offers.filter(offer => offer !== requested)] : offers;
    status.textContent = "";
    if (!offers.length) {
      status.textContent = "There are no published share offers to compare.";
    } else if (offers.length > selectors.length) {
      setUpPickers(ordered);
    } else {
      if (offers.length === 1) status.textContent = "One share offer is available.";
      renderComparison(ordered);
    }
  } catch {
    table.hidden = true;
    document.getElementById("pickers").hidden = true;
    status.textContent = "The offers could not be loaded. Reload the page to try again.";
  }
}

loadOffers();
