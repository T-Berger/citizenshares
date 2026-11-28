const officialOrigins = new Set([
  "https://europa.eu",
  "https://eur-lex.europa.eu",
  "https://www.edpb.europa.eu",
  "https://www.esma.europa.eu",
  "https://www.economie.gouv.fr",
  "https://www.legifrance.gouv.fr",
  "https://entreprendre.service-public.gouv.fr",
  "https://www.amf-france.org",
  "https://verwaltung.bund.de",
  "https://www.bundesfinanzministerium.de",
  "https://cro.ie",
  "https://www.localgov.ie",
  "https://www.centralbank.ie",
  "https://www.revenue.ie",
  "https://www.gov.uk",
  "https://www.fca.org.uk",
  "https://ico.org.uk",
  "https://guides.loc.gov",
]);

export function textElement(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

export function preparationDetails(topic) {
  const details = document.createElement("dl");
  details.append(
    textElement("dt", "Prepare"),
    textElement("dd", topic.action),
    textElement("dt", "Ask your lawyer"),
    textElement("dd", topic.question),
  );
  return details;
}

export function sourceLink({ label, url }) {
  if (url !== "/projects/new") {
    if (!URL.canParse(url)) return null;
    const source = new URL(url);
    if (source.protocol !== "https:" || !officialOrigins.has(source.origin) || source.username || source.password) return null;
  }
  const link = textElement("a", label);
  link.href = url;
  return link;
}

export function showJurisdiction(section, guidance, headingTag = "h3") {
  section.replaceChildren();
  section.hidden = !guidance;
  if (!guidance) return;
  const heading = textElement(headingTag, guidance.title);
  heading.id = section.getAttribute("aria-labelledby");
  section.append(heading, preparationDetails(guidance));
  const list = document.createElement("ul");
  for (const source of guidance.sources) {
    const link = sourceLink(source);
    if (link) {
      const row = document.createElement("li");
      row.append(link);
      list.append(row);
    }
  }
  if (list.children.length) section.append(list);
}
