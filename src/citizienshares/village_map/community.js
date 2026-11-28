const project = location.pathname.match(/^\/projects\/([a-zA-Z0-9_-]+)$/)?.[1];
const endpoint = "/api/v1/account/community/" + encodeURIComponent(project);
const section = document.getElementById("community-support");
const listing = document.getElementById("community-activities");
const status = document.getElementById("community-status");
let viewer;
let latestLoad = 0;

function element(tag, text) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  return item;
}

function dated(value, zone) {
  const time = element("time");
  time.dateTime = value;
  time.textContent = new Intl.DateTimeFormat("en-GB", {
    timeZone: zone, day: "numeric", month: "short", year: "numeric",
    hour: "2-digit", minute: "2-digit", timeZoneName: "short",
  }).format(new Date(value));
  return time;
}

function line(...items) {
  const p = element("p");
  p.append(...items);
  return p;
}

function activity(id, title) {
  const card = element("article");
  card.id = id;
  card.tabIndex = -1;
  card.append(element("h3", title));
  return card;
}

function meetingCard(meeting) {
  const card = activity("meeting-" + meeting.id, meeting.title);
  card.append(line(meeting.cancelled ? "Cancelled · " : "Village meeting · ",
    dated(meeting.starts, meeting.zone), " · " + meeting.zone), line(meeting.venue),
    line("Accessibility: " + meeting.accessibility), line("Questions: " + meeting.contact));
  for (const notice of meeting.notices) card.append(line(dated(notice.posted, meeting.zone), " · " + notice.notice));
  return card;
}

function signIn() {
  const link = element("a", "Sign in to participate");
  link.href = "/account?" + new URLSearchParams({next: "community", project_id: project});
  return link;
}

async function submit(card, path, method, body, message, button) {
  button.disabled = true;
  status.textContent = "";
  let outcome = message;
  try {
    const response = await fetch(endpoint + path, {
      method, headers: { "Content-Type": "application/json", "X-CSRF-Protection": "1", "X-Draft-Owner": viewer },
      body: JSON.stringify(body),
    });
    if (!response.ok) outcome = (await response.json()).error;
  } catch {
    outcome = "The change could not be verified. Check the latest activity before retrying.";
  }
  try {
    await loadActivities();
    document.getElementById(card.id)?.focus();
    status.textContent = outcome;
  } catch {
    listing.replaceChildren();
    status.textContent = outcome + " Reload to see the latest activity.";
  } finally {
    button.disabled = false;
  }
}

function taskCard(task) {
  const card = activity("volunteer-" + task.id, task.task);
  card.append(line("Volunteer task · ", dated(task.starts, task.zone), " · " + task.zone),
    line("Coordinator: " + task.coordinator),
    line(task.open ? task.remaining + " of " + task.places + " places available" : "Bookings closed"));
  if (task.my_contact !== undefined) {
    card.append(line("Your place is reserved. Your contact: " + task.my_contact),
      line("Contact expires ", dated(task.delete_after, task.zone), "."));
    const release = element("button", "Release my place");
    release.type = "button";
    release.onclick = () => submit(card, "/volunteers/" + task.id, "DELETE", {}, "Your place was released.", release);
    card.append(release);
  } else if (task.open && task.remaining && viewer) {
    const form = element("form");
    const label = element("label", "Contact for the coordinator");
    const contact = element("input");
    contact.id = "task-contact-" + task.id;
    label.htmlFor = contact.id;
    contact.type = "text";
    contact.required = true;
    contact.maxLength = 240;
    const privacy = line("Only you and the coordinator can read this contact. It expires ",
      dated(task.delete_after, task.zone), ".");
    privacy.id = "task-privacy-" + task.id;
    contact.setAttribute("aria-describedby", privacy.id);
    const claim = element("button", "Claim one place");
    claim.type = "submit";
    form.append(label, contact, privacy, claim);
    form.onsubmit = event => {
      event.preventDefault();
      submit(card, "/volunteers/" + task.id, "PUT", { contact: contact.value }, "Your place is reserved.", claim);
    };
    card.append(form);
  } else if (!viewer && task.open && task.remaining) {
    card.append(signIn());
  }
  if (task.volunteers?.length) {
    const contacts = element("ul");
    for (const entry of task.volunteers) contacts.append(element("li", entry.username + " · " + entry.contact));
    card.append(element("h4", "Your volunteer contacts"), contacts);
  }
  return card;
}

function pollCard(poll) {
  const card = activity("poll-" + poll.id, poll.question);
  if (poll.closed) {
    card.append(line("Advisory poll closed ", dated(poll.closed), "."));
    const totals = element("ul");
    for (const [i, option] of poll.options.entries()) totals.append(element("li", option + " — " + poll.counts[i]));
    card.append(totals);
    if (poll.response) card.append(element("h4", "Organizer response"), line(dated(poll.responded), " · " + poll.response));
  } else if (viewer) {
    const form = element("form");
    const fieldset = element("fieldset");
    fieldset.append(element("legend", "Advisory poll · choose one option"));
    for (const [i, option] of poll.options.entries()) {
      const label = element("label");
      const radio = element("input");
      radio.type = "radio";
      radio.name = "choice";
      radio.value = i;
      radio.checked = i === poll.my_choice;
      radio.required = true;
      label.append(radio, " " + option);
      fieldset.append(label);
    }
    const save = element("button", poll.my_choice === undefined ? "Submit response" : "Update response");
    save.type = "submit";
    form.append(fieldset, save);
    form.onsubmit = event => {
      event.preventDefault();
      submit(card, "/polls/" + poll.id, "PUT", { choice: Number(new FormData(form).get("choice")) },
        "Your advisory response was saved.", save);
    };
    card.append(form);
  } else {
    const options = element("ul");
    for (const option of poll.options) options.append(element("li", option));
    card.append(line("Open advisory poll"), options, signIn());
  }
  return card;
}

async function loadActivities() {
  const request = ++latestLoad;
  const response = await fetch(endpoint, { cache: "no-store" });
  if (!response.ok) throw Error("Community activities unavailable");
  const data = await response.json();
  if (request !== latestLoad) return;
  viewer = data.viewer;
  const cards = [...data.meetings.map(meetingCard), ...data.volunteers.map(taskCard), ...data.polls.map(pollCard)];
  if (data.appeal) {
    const appeal = element("a", data.appeal.label);
    appeal.href = data.appeal.href;
    cards.push(appeal);
  }
  listing.replaceChildren(...cards);
  section.hidden = cards.length === 0;
}

function refresh() {
  listing.replaceChildren();
  section.hidden = true;
  status.textContent = "";
  loadActivities().catch(() => {
    section.hidden = false;
    status.textContent = "Community activities could not be loaded. Reload to try again.";
  });
}

if (project) {
  refresh();
  window.addEventListener("pageshow", event => { if (event.persisted) refresh(); });
}
