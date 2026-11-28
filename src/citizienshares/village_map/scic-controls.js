// Shared controls for the private cooperative register and ballots.
let fieldId = 0;

export function el(tag, text, className) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (className) item.className = className;
  return item;
}

export function field(form, title, control, name) {
  control.name = name;
  control.id = "scic-field-" + (++fieldId);
  const label = el("label", title);
  label.htmlFor = control.id;
  const group = el("div", undefined, "scic-field");
  group.append(label, control);
  form.append(group);
  return control;
}

export function input(maxLength, required = true) {
  const control = el("input");
  control.required = required;
  control.maxLength = maxLength;
  return control;
}

export function select(options) {
  const control = el("select");
  for (const [value, label] of options) control.add(new Option(label, value));
  return control;
}

export function action(text, secondary = false) {
  const button = el("button", text, "coop-button" + (secondary ? " coop-secondary" : ""));
  button.type = "button";
  return button;
}

export function disclosure(parent, label) {
  const box = el("details", undefined, "coop-disclosure");
  box.append(el("summary", label));
  parent.append(box);
  return box;
}

export function facts(items) {
  const list = el("dl", undefined, "scic-facts");
  for (const [label, value] of items) {
    const pair = el("div");
    pair.append(el("dt", label), el("dd", String(value)));
    list.append(pair);
  }
  return list;
}

const localTime = new Intl.DateTimeFormat(undefined, {dateStyle: "medium", timeStyle: "short"});
export function dateTime(value) {
  return localTime.format(new Date(value));
}

export function sectionHeader(section, title, intro) {
  section.hidden = false;
  const header = el("div", undefined, "scic-header");
  const heading = el("h2", title);
  heading.tabIndex = -1;
  const refresh = action("Refresh", true);
  refresh.setAttribute("aria-label", "Refresh " + title.toLowerCase());
  header.append(heading, refresh);
  const status = el("p", undefined, "scic-status");
  status.setAttribute("role", "status");
  section.append(header, el("p", intro, "coop-muted"), status);
  return { status, refresh };
}

export function report(status, message, isError = false) {
  status.textContent = message;
  status.dataset.error = String(isError);
}

// Only a successful server response replaces an editor. Conflicts keep its draft visible.
export function submit(form, label, context, operation) {
  const message = el("p", undefined, "scic-status");
  message.setAttribute("role", "alert");
  const button = action(label);
  button.type = "submit";
  form.append(message, button);
  form.addEventListener("submit", event => {
    event.preventDefault();
    context.mutate(async () => {
      if (!context.current()) return;
      try {
        report(message, "");
        await operation();
      } catch (error) {
        if (!context.current()) return;
        if ([401, 403, 404].includes(error.status) || error.message.includes("signed-in account changed")) throw error;
        report(message, error.message, true);
      }
    });
  });
}
