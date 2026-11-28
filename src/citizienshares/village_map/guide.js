const form = document.querySelector("#guide-form");
const question = document.querySelector("#question");
const status = document.querySelector("#guide-status");
const result = document.querySelector("#guide-result");
const sourceList = document.querySelector("#source-list");
const buttons = document.querySelectorAll("#ask, .guide-examples button");

const initialQuestion = new URLSearchParams(location.search).get("question");
if (initialQuestion) question.value = initialQuestion.slice(0, question.maxLength);

document.querySelectorAll(".guide-examples button").forEach(button => {
  button.addEventListener("click", () => {
    question.value = button.textContent.trim();
    form.requestSubmit();
  });
});

function renderAnswer(data, asked) {
  sourceList.replaceChildren();
  for (const source of data.sources) {
    const url = new URL(source.url, location.origin);
    const directory = url.pathname === "/" && url.hash === "#projects";
    if (url.origin !== location.origin || (!directory && !url.pathname.startsWith("/projects/"))) continue;
    const link = document.createElement("a");
    link.href = url.pathname + url.search + url.hash;
    link.textContent = source.label;
    const item = document.createElement("li");
    item.append(link);
    sourceList.append(item);
  }
  document.querySelector("#guide-sources").hidden = !sourceList.children.length;
  document.querySelector("#guide-mode").textContent = data.mode === "openai" ? "OpenAI + catalog" : "Local catalog";
  document.querySelector("#asked-question").textContent = asked;
  document.querySelector("#guide-answer").textContent = data.answer;
  result.hidden = false;
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  const asked = question.value.trim();
  if (!asked) {
    status.textContent = "Enter a question or choose one of the examples.";
    question.focus();
    return;
  }
  for (const button of buttons) button.disabled = true;
  form.setAttribute("aria-busy", "true");
  result.hidden = true;
  status.textContent = "Looking up public project records…";
  try {
    const response = await fetch("/api/v1/guide", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: asked }),
    });
    if (!response.ok) {
      status.textContent = "The guide could not complete the lookup. Try again or open the offers comparison.";
      return;
    }
    renderAnswer(await response.json(), asked);
    status.textContent = "";
    document.querySelector("#answer-title").focus();
  } catch {
    status.textContent = "Could not reach the project guide. Check the connection and try again.";
  } finally {
    form.removeAttribute("aria-busy");
    for (const button of buttons) button.disabled = false;
  }
});
