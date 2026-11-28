import { formatDate, formatEuros, formatMinimum } from "./offer-format.js";

const table = document.getElementById("comparison");
const status = document.getElementById("compare-status");
const selectors = Array.from(document.querySelectorAll("#pickers select"));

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
  const headings = document.getElementById("project-headings");
  headings.replaceChildren(heading("Offer terms", "col"));
  for (const offer of offers) {
    const cell = heading(offer.project_name, "col");
    cell.id = "offer-" + offer.project_id;
    const link = document.createElement("a");
    link.href = "/projects/" + encodeURIComponent(offer.project_id) + "/offer?version=" + offer.version;
    link.textContent = "Read version " + offer.version;
    link.setAttribute("aria-label", link.textContent + " of " + offer.project_name);
    cell.append(link);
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
    }
  }
  table.style.setProperty("--offer-count", offers.length);
  table.hidden = false;
}

function setUpPickers(offers) {
  const requested = new URLSearchParams(location.search).get("project");
  const firstProject = Math.max(0, offers.findIndex(offer => offer.project_id === requested));
  const secondProject = firstProject === 0 ? 1 : 0;
  const initial = [firstProject, secondProject];
  for (const [index, select] of selectors.entries()) {
    for (const offer of offers) {
      select.add(new Option(offer.project_name, offer.project_id));
    }
    select.selectedIndex = initial[index];
    select.addEventListener("change", update);
  }
  function update() {
    const [first, second] = selectors;
    for (const option of first.options) option.disabled = option.value === second.value;
    for (const option of second.options) option.disabled = option.value === first.value;
    renderComparison(selectors.map(select => offers[select.selectedIndex]));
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
    status.textContent = "";
    if (!offers.length) {
      status.textContent = "There are no published share offers to compare.";
    } else if (offers.length > 2) {
      setUpPickers(offers);
    } else {
      if (offers.length === 1) status.textContent = "One share offer is available.";
      renderComparison(offers);
    }
  } catch {
    table.hidden = true;
    document.getElementById("pickers").hidden = true;
    status.textContent = "The offers could not be loaded. Reload the page to try again.";
  }
}

loadOffers();
