const dateFormat = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" });

function money(minor, currency) {
  return new Intl.NumberFormat("en-IE", {
    style: "currency", currency, minimumFractionDigits: minor % 100 ? 2 : 0, maximumFractionDigits: 2,
  }).format(minor / 100);
}

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function reportedInvestment(project) {
  const report = project.reported_investment;
  if (project.source !== "public_reference" || !report ||
      !Number.isSafeInteger(report.amount_minor) || report.amount_minor <= 0 ||
      !["EUR", "GBP"].includes(report.currency) || !report.label ||
      !URL.canParse(report.source_url) || new URL(report.source_url).protocol !== "https:") return null;
  return report;
}

function investmentFact(terms, label, value) {
  const item = document.createElement("div");
  item.className = "card-investment";
  const amount = document.createElement("dd");
  amount.append(value);
  item.append(element("dt", label), amount);
  terms.prepend(item);
  terms.hidden = false;
  return amount;
}

function placesFor(cards) {
  const places = new Map();
  for (const card of cards.values()) {
    const project = card.project;
    // Submissions can omit country or region. Keep ambiguous locations separate.
    const address = [project.country, project.region, project.village];
    const key = address.every(Boolean)
      ? JSON.stringify(address.map(part => part.trim().normalize("NFC").toLowerCase()))
      : project.id;
    if (!places.has(key)) places.set(key, { cards: [], amounts: new Map(), reports: 0 });
    const place = places.get(key);
    place.cards.push(card);
    const report = reportedInvestment(project);
    if (!report) continue;
    place.reports++;
    place.amounts.set(report.currency, (place.amounts.get(report.currency) || 0) + report.amount_minor);
    const link = element("a", money(report.amount_minor, report.currency));
    link.href = report.source_url;
    link.setAttribute("aria-label", link.textContent + " · " + report.label + " · source for " + project.name);
    const amount = investmentFact(card.offerTerms, report.label, link);
    if (report.as_of) {
      const date = new Date(report.as_of + "T00:00:00Z");
      if (!Number.isNaN(date.valueOf())) {
        const asOf = element("time", "As of " + dateFormat.format(date));
        asOf.dateTime = report.as_of;
        amount.append(asOf);
      }
    }
  }
  return places;
}

export async function showDirectoryInvestment(cards, readCatalogFile) {
  const practicePlaces = [];
  for (const place of placesFor(cards).values()) {
    const projects = place.cards.length;
    const figures = [...place.amounts].map(([currency, amount]) => money(amount, currency)).join(" and ");
    const reported = figures
      ? figures + " in reported investment across " + place.reports + " of " + projects +
        (projects === 1 ? " listed project." : " listed projects.")
      : "No investment figure on record for " +
        (projects === 1 ? "this project." : "these " + projects + " listed projects.");
    const practiceCards = place.cards.filter(({ project }) => project.offer_version && project.source !== "public_reference");
    const practiceNotes = [];
    for (const card of place.cards) {
      const multiple = projects > 1;
      const local = document.createElement(multiple ? "details" : "section");
      local.className = "card-local-investment";
      let label = "Investment in " + card.project.village;
      if (multiple && figures) label += " · " + figures;
      local.append(element(multiple ? "summary" : "h4", label), element("p", reported));
      if (multiple && place.reports) {
        const sources = document.createElement("ul");
        for (const { project } of place.cards) {
          const report = reportedInvestment(project);
          if (!report) continue;
          const source = element("a", project.name + " · " + money(report.amount_minor, report.currency));
          source.href = report.source_url;
          const item = document.createElement("li");
          item.append(source);
          sources.append(item);
        }
        local.append(sources);
      }
      if (practiceCards.length) {
        const note = element("p", "Loading practice closing figures…");
        practiceNotes.push(note);
        local.append(note);
      }
      if (multiple) card.item.querySelector(".card-body").append(local);
      else card.detail.append(local);
    }
    if (practiceCards.length) practicePlaces.push({ practiceCards, practiceNotes });
  }
  if (!practicePlaces.length) return;

  let totals;
  try {
    const batch = await readCatalogFile("/api/v1/practice/project-proceeds");
    if (batch.currency !== "EUR" || !batch.projects || typeof batch.projects !== "object" ||
        Array.isArray(batch.projects) || !Object.values(batch.projects).every(row =>
          row && Number.isSafeInteger(row.proceeds_minor) && row.proceeds_minor >= 0 &&
          Number.isSafeInteger(row.closing_count) && row.closing_count > 0)) {
      throw new Error("Invalid practice closing figures");
    }
    totals = batch.projects;
  } catch {
    // Published historical amounts remain available if the practice ledger is offline.
  }
  for (const { practiceCards, practiceNotes } of practicePlaces) {
    let practiceAmount = 0;
    let closings = 0;
    for (const card of practiceCards) {
      const result = totals && Object.hasOwn(totals, card.project.id) ? totals[card.project.id] : null;
      const value = result ? money(result.proceeds_minor, "EUR") : totals ? "No close yet" : "Unavailable";
      const amount = investmentFact(card.offerTerms, "Raised at practice closing", value);
      if (!result) amount.classList.add("card-pending-figure");
      if (result) {
        practiceAmount += result.proceeds_minor;
        closings += result.closing_count;
      }
    }
    let localPractice = "Practice closing figures are unavailable.";
    if (totals) localPractice = closings
      ? money(practiceAmount, "EUR") + " in simulated proceeds from " + closings +
        (closings === 1 ? " practice closing." : " practice closings.")
      : "No practice offers have closed here.";
    for (const note of practiceNotes) note.textContent = localPractice;
  }
}
