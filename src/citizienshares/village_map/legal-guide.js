const form = document.querySelector("#legal-guide-form");
const role = document.querySelector("#role");
const jurisdiction = document.querySelector("#jurisdiction");
const question = document.querySelector("#question");
const examples = document.querySelectorAll(".guide-examples button");
const result = document.querySelector("#guide-result");
const status = document.querySelector("#guide-status");
const submit = document.querySelector("#ask");
const officialOrigins = new Set([
  "https://europa.eu",
  "https://eur-lex.europa.eu",
  "https://www.edpb.europa.eu",
  "https://www.esma.europa.eu",
  "https://www.economie.gouv.fr",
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

const projectCountry = new URLSearchParams(location.search).get("jurisdiction");
if (Array.from(jurisdiction.options).some(option => option.value === projectCountry)) {
  jurisdiction.value = projectCountry;
}

function clearResult() {
  result.hidden = true;
  status.textContent = "";
}

function selectRole() {
  for (const button of examples) button.hidden = button.dataset.role !== role.value;
  clearResult();
}

role.addEventListener("change", selectRole);
jurisdiction.addEventListener("change", clearResult);
selectRole();
question.addEventListener("input", clearResult);
for (const button of examples) {
  button.addEventListener("click", () => {
    question.value = button.textContent.trim();
    clearResult();
    question.focus();
  });
}

function textElement(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

function preparationDetails(topic) {
  const details = document.createElement("dl");
  details.append(
    textElement("dt", "Prepare"),
    textElement("dd", topic.action),
    textElement("dt", "Ask your lawyer"),
    textElement("dd", topic.question),
  );
  return details;
}

function sourceLink({ label, url }) {
  if (url !== "/projects/new") {
    if (!URL.canParse(url)) return null;
    const source = new URL(url);
    if (source.protocol !== "https:" || !officialOrigins.has(source.origin) || source.username || source.password) return null;
  }
  const link = textElement("a", label);
  link.href = url;
  return link;
}

function renderTopic(topic) {
  const item = document.createElement("li");
  item.append(textElement("h3", topic.title), preparationDetails(topic));
  const link = sourceLink(topic.source);
  if (link) item.append(link);
  return item;
}

function showJurisdiction(guidance) {
  const section = document.querySelector("#jurisdiction-result");
  section.replaceChildren();
  section.hidden = !guidance;
  if (!guidance) return;
  const heading = textElement("h3", guidance.title);
  heading.id = "jurisdiction-title";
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

function showMeetingQuestion(data) {
  const usedAI = data.mode === "openai";
  const intake = usedAI && typeof data.intake_question === "string" ? data.intake_question.trim() : "";
  document.querySelector("#intake-question").textContent = intake;
  document.querySelector("#meeting-prep").hidden = !intake;

  let mode = usedAI ? "Topics selected with OpenAI" : "Topics selected locally";
  if (intake) mode = "OpenAI selected the topics and drafted the meeting question.";
  document.querySelector("#guide-mode").textContent = mode;
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (submit.disabled) return;
  const asked = question.value.trim();
  if (!asked) {
    status.textContent = "Enter a question or choose an example.";
    question.focus();
    return;
  }
  const selectedRole = role.value;
  const selectedCountry = jurisdiction.value;
  const controls = [role, jurisdiction, question, submit, ...examples];
  for (const control of controls) control.disabled = true;
  form.setAttribute("aria-busy", "true");
  result.hidden = true;
  status.textContent = "Preparing your checklist…";
  try {
    const response = await fetch("/api/v1/legal-guide", {
      method: "POST",
      credentials: "omit",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role: selectedRole, jurisdiction: selectedCountry, question: asked }),
    });
    if (!response.ok) {
      let message = "The guide could not prepare a checklist. Please try again.";
      if (response.status === 400) {
        const data = await response.json();
        if (typeof data.error === "string" && data.error) message = data.error;
      }
      status.textContent = message;
      return;
    }
    const data = await response.json();
    document.querySelector("#legal-topics").replaceChildren(...data.topics.map(renderTopic));
    document.querySelector("#asked-question").textContent = asked;
    showMeetingQuestion(data);
    showJurisdiction(data.jurisdiction);
    result.hidden = false;
    status.textContent = "";
    document.querySelector("#checklist-title").focus();
  } catch {
    status.textContent = "The checklist could not be loaded. Check your connection and try again.";
  } finally {
    for (const control of controls) control.disabled = false;
    form.removeAttribute("aria-busy");
  }
});
