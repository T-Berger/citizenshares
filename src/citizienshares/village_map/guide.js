const form = document.querySelector("#guide-form");
const question = document.querySelector("#question");
const status = document.querySelector("#guide-status");
const result = document.querySelector("#guide-result");
const sourceList = document.querySelector("#source-list");
const buttons = document.querySelectorAll("#ask, .guide-examples button, #voice-input");
const voiceButton = document.querySelector("#voice-input");
const voiceStatus = document.querySelector("#voice-status");
const speakButton = document.querySelector("#speak-answer");
let recognition;
let listening = false;

const initialQuestion = new URLSearchParams(location.search).get("question");
if (initialQuestion) question.value = initialQuestion.slice(0, question.maxLength);

document.querySelectorAll(".guide-examples button").forEach(button => {
  button.addEventListener("click", () => {
    question.value = button.textContent.trim();
    form.requestSubmit();
  });
});

function renderAnswer(data, asked) {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  speakButton.textContent = "Read answer aloud";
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

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
if (SpeechRecognition) {
  recognition = new SpeechRecognition();
  recognition.lang = "en-US";
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;
  voiceButton.hidden = false;
  recognition.addEventListener("start", () => {
    listening = true;
    voiceButton.textContent = "Stop listening";
    voiceStatus.textContent = "Listening in English…";
  });
  recognition.addEventListener("result", event => {
    const transcript = event.results?.[0]?.[0]?.transcript?.trim();
    if (!transcript) return;
    question.value = transcript.slice(0, question.maxLength);
    voiceStatus.textContent = "Question captured. Select Ask the guide when you’re ready.";
    question.focus();
  });
  recognition.addEventListener("error", event => {
    voiceStatus.textContent = event.error === "not-allowed"
      ? "Microphone access was denied. You can type your question instead."
      : "Voice input is unavailable right now. You can type your question instead.";
  });
  recognition.addEventListener("end", () => {
    listening = false;
    voiceButton.textContent = "Speak your question in English";
  });
  voiceButton.addEventListener("click", () => {
    if (listening) {
      recognition.stop();
      voiceStatus.textContent = "Voice input stopped.";
    }
    else {
      voiceStatus.textContent = "";
      try {
        recognition.start();
      } catch {
        voiceStatus.textContent = "Voice input is already starting. Try again in a moment.";
      }
    }
  });
} else {
  voiceStatus.textContent = "Voice input is not supported in this browser. You can type your question instead.";
}

if ("speechSynthesis" in window && "SpeechSynthesisUtterance" in window) {
  speakButton.hidden = false;
  speakButton.addEventListener("click", () => {
    if (window.speechSynthesis.speaking) {
      window.speechSynthesis.cancel();
      speakButton.textContent = "Read answer aloud";
      return;
    }
    const utterance = new SpeechSynthesisUtterance(document.querySelector("#guide-answer").textContent);
    utterance.lang = "en-US";
    const englishVoice = window.speechSynthesis.getVoices().find(voice => voice.lang.startsWith("en"));
    if (englishVoice) utterance.voice = englishVoice;
    utterance.addEventListener("end", () => { speakButton.textContent = "Read answer aloud"; });
    utterance.addEventListener("error", () => { speakButton.textContent = "Read answer aloud"; });
    speakButton.textContent = "Stop speaking";
    window.speechSynthesis.speak(utterance);
  });
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (listening) recognition.stop();
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  speakButton.textContent = "Read answer aloud";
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
