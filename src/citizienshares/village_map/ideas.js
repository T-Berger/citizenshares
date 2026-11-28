const ideasApi = "/api/v1/account/ideas";
const get = id => document.getElementById(id);
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });
const rendered = new Map();
const selectedIdea = new URLSearchParams(location.search).get("idea");
let user = null;
let nextBefore = null;
let firstPageLoaded = false;

async function request(url, method = "GET", body = {}) {
  const options = { method, cache: "no-store" };
  if (method !== "GET") {
    options.headers = { "Content-Type": "application/json", "X-CSRF-Protection": "1" };
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.error || "The request could not be completed.");
    error.status = response.status;
    throw error;
  }
  return data;
}

function node(tag, className, text) {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}

function updateSession(nextUser, expired = false) {
  user = nextUser;
  const retainDraft = expired && (get("idea-title").value || get("idea-body").value);
  get("guest").hidden = Boolean(user);
  get("idea-form").hidden = !user && !retainDraft;
  get("publish").disabled = !user;
  get("disclosure").textContent = user
    ? "Anyone can read your username (" + user.username + "), title and suggestion after you publish."
    : "";
  for (const controls of get("ideas-list").querySelectorAll(".owner-actions")) {
    controls.hidden = !user || controls.dataset.owner !== user.username;
  }
  if (expired) {
    get("post-status").textContent = retainDraft
      ? "Your session expired. Copy your draft before signing in again."
      : "Your session expired. Sign in again to manage your ideas.";
  }
}

async function loadAccount() {
  const retry = get("retry-account");
  retry.disabled = true;
  try {
    const account = await request("/api/v1/account");
    updateSession(account.user);
    retry.hidden = true;
    get("post-status").textContent = "";
  } catch (error) {
    if (error.status === 401) {
      updateSession(null);
      retry.hidden = true;
    } else {
      get("post-status").textContent = "Your account could not be checked. You can still read the board.";
      retry.hidden = false;
    }
  } finally {
    retry.disabled = false;
  }
}

function conversationLink(projectId, title) {
  const link = node("a", "conversation-link", "View project conversation");
  link.href = "/projects/" + encodeURIComponent(projectId) + "#conversation";
  link.setAttribute("aria-label", "View project conversation for “" + title + "”");
  return link;
}

function projectPicker(idea, article) {
  const details = document.createElement("details");
  const summary = node("summary", "", "Add to a project profile");
  const form = document.createElement("form");
  const label = node("label", "", "Project");
  const select = document.createElement("select");
  select.id = "project-for-idea-" + idea.id;
  select.required = true;
  select.add(new Option("Choose a resident project", ""));
  label.htmlFor = select.id;
  const submit = node("button", "secondary-action", "Add suggestion");
  submit.type = "submit";
  const status = node("p", "notice", "");
  status.setAttribute("role", "status");
  form.append(label, select, submit);
  details.className = "project-picker";
  details.append(summary, form, status);
  details.addEventListener("toggle", async () => {
    if (!details.open || select.options.length > 1 || select.disabled) return;
    select.disabled = submit.disabled = true;
    try {
      const projects = (await request("/projects.json")).filter(project => project.submitted_by);
      for (const project of projects) select.add(new Option(project.name + " · " + project.village, project.id));
      status.textContent = projects.length ? "" : "There are no resident projects yet.";
    } catch {
      status.textContent = "Projects could not be loaded. Close and reopen to retry.";
    } finally {
      select.disabled = false;
      submit.disabled = select.options.length < 2;
    }
  });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const projectId = select.value;
    if (!projectId || submit.disabled) return;
    select.disabled = submit.disabled = true;
    try {
      await request("/api/v1/account/projects/" + encodeURIComponent(projectId) + "/suggestions/" + idea.id, "PUT");
      const link = conversationLink(projectId, idea.title);
      article.querySelector(".owner-actions").before(link);
      details.remove();
      link.focus();
    } catch (error) {
      status.textContent = error.status ? error.message : "Could not confirm the link. Try again.";
      select.disabled = submit.disabled = false;
    }
  });
  return details;
}

function ownerActions(idea, item, article) {
  const controls = node("div", "owner-actions", "");
  controls.dataset.owner = idea.username;
  controls.hidden = !user || user.username !== idea.username;
  const develop = node("a", "develop-project", "Develop into a project");
  develop.href = "/projects/new?idea=" + encodeURIComponent(idea.id);
  const remove = node("button", "text-action", "Delete");
  remove.type = "button";
  remove.setAttribute("aria-label", "Delete “" + idea.title + "”");

  const confirm = node("div", "confirmation", "");
  confirm.hidden = true;
  const question = node("p", "", "Delete this idea from the public board?");
  question.id = "delete-idea-" + idea.id;
  confirm.setAttribute("role", "group");
  confirm.setAttribute("aria-labelledby", question.id);
  const cancel = node("button", "secondary-action", "Cancel");
  const commit = node("button", "text-action delete-action", "Delete idea");
  cancel.type = commit.type = "button";
  remove.addEventListener("click", () => {
    remove.hidden = true;
    confirm.hidden = false;
    cancel.focus();
  });
  cancel.addEventListener("click", () => {
    confirm.hidden = true;
    remove.hidden = false;
    remove.focus();
  });
  commit.addEventListener("click", async () => {
    cancel.disabled = commit.disabled = true;
    try {
      await request(ideasApi + "/" + encodeURIComponent(idea.id), "DELETE");
      const nextItem = item.nextElementSibling || item.previousElementSibling;
      item.remove();
      rendered.delete(idea.id);
      get("feed-status").textContent = selectedIdea !== null || rendered.size || nextBefore !== null
        ? "Your idea was deleted." : "Your idea was deleted. No suggestions have been posted yet.";
      (nextItem?.querySelector("h3") || get("feed-title")).focus();
    } catch (error) {
      if (error.status === 401) {
        updateSession(null, true);
        get("guest").querySelector("a").focus();
      }
      get("feed-status").textContent = error.status ? error.message : "Deletion could not be confirmed. Check your connection and try again.";
    } finally {
      cancel.disabled = commit.disabled = false;
    }
  });
  confirm.append(question, cancel, commit);
  controls.append(develop, remove, confirm);
  if (!idea.project_id) controls.append(projectPicker(idea, article));
  return controls;
}

function showIdea(idea, prepend = false) {
  if (rendered.has(idea.id)) return null;
  const item = document.createElement("li");
  item.id = "idea-" + idea.id;
  const article = document.createElement("article");
  const title = node("h3", "", idea.title);
  title.tabIndex = -1;
  const byline = node("p", "byline", idea.username + " · ");
  const date = node("time", "", dateFormat.format(new Date(idea.created_at)));
  date.dateTime = idea.created_at;
  byline.append(date);
  article.append(title, byline, node("p", "idea-body", idea.body));
  if (idea.project_id) article.append(conversationLink(idea.project_id, idea.title));
  if (idea.mine) article.append(ownerActions(idea, item, article));
  item.append(article);
  if (prepend) get("ideas-list").prepend(item);
  else get("ideas-list").append(item);
  rendered.set(idea.id, item);
  return title;
}

async function loadSelectedIdea() {
  const more = get("more-ideas");
  const status = get("feed-status");
  more.hidden = true;
  status.textContent = "Loading suggestion…";
  try {
    if (!/^[1-9][0-9]{0,18}$/.test(selectedIdea)) {
      status.textContent = "This suggestion could not be found.";
      return;
    }
    const { idea } = await request(ideasApi + "/" + selectedIdea);
    showIdea(idea);
    document.title = idea.title + " · Village ideas · CitizenShares";
    status.textContent = "";
    if (location.hash === "#idea-" + idea.id) get("idea-" + idea.id).scrollIntoView();
  } catch (error) {
    status.textContent = error.status === 404 ? "This suggestion is no longer available." : "The suggestion could not be loaded.";
    more.textContent = "Retry loading suggestion";
    more.hidden = error.status === 404;
  }
}

async function loadIdeas() {
  const more = get("more-ideas");
  const status = get("feed-status");
  const appending = firstPageLoaded;
  const requested = document.activeElement === more;
  more.disabled = true;
  status.textContent = appending ? "Loading more ideas…" : "Loading ideas…";
  try {
    const page = await request(ideasApi + (appending ? "?before=" + encodeURIComponent(nextBefore) : ""));
    let firstHeading;
    for (const idea of page.ideas) {
      const heading = showIdea(idea);
      if (!firstHeading) firstHeading = heading;
    }
    firstPageLoaded = true;
    nextBefore = page.next_before;
    more.hidden = nextBefore === null;
    more.textContent = "Show more";
    if (!rendered.size) status.textContent = "No suggestions have been posted yet.";
    else status.textContent = appending ? "More suggestions loaded." : "";
    if (requested) (firstHeading || get("feed-title")).focus();
  } catch {
    status.textContent = "Suggestions could not be loaded. Check your connection and try again.";
    more.hidden = false;
    more.textContent = appending ? "Retry loading more" : "Retry loading ideas";
  } finally {
    more.disabled = false;
  }
}

function validate(field, min, max, message) {
  const length = Array.from(field.value.trim()).length;
  const valid = length >= min && length <= max;
  field.setAttribute("aria-invalid", String(!valid));
  if (!valid) {
    get("post-status").textContent = message;
    field.focus();
  }
  return valid;
}

get("idea-form").addEventListener("submit", async event => {
  event.preventDefault();
  const publish = get("publish");
  if (!user || publish.disabled) return;
  const title = get("idea-title");
  const body = get("idea-body");
  if (!validate(title, 3, 100, "Enter a title between 3 and 100 characters.")) return;
  if (!validate(body, 10, 1500, "Enter a suggestion between 10 and 1,500 characters.")) return;
  publish.disabled = true;
  title.readOnly = body.readOnly = true;
  get("post-status").textContent = "Publishing…";
  try {
    const { idea } = await request(ideasApi, "POST", { title: title.value.trim(), body: body.value.trim() });
    const heading = showIdea(idea, true);
    get("idea-form").reset();
    get("post-status").textContent = "Your idea is public.";
    get("feed-status").textContent = "";
    heading?.focus();
  } catch (error) {
    if (error.status === 401) {
      updateSession(null, true);
      get("guest").querySelector("a").focus();
    } else {
      get("post-status").textContent = error.status ? error.message : "Publication could not be confirmed. Check the board before trying again.";
    }
  } finally {
    publish.disabled = !user;
    title.readOnly = body.readOnly = false;
  }
});

get("retry-account").addEventListener("click", loadAccount);
if (selectedIdea === null) {
  get("more-ideas").addEventListener("click", loadIdeas);
  loadIdeas();
} else {
  get("feed-title").textContent = "Selected suggestion";
  get("all-ideas").hidden = false;
  document.querySelector(".composer").hidden = true;
  document.querySelector(".composer-jump").hidden = true;
  get("more-ideas").addEventListener("click", loadSelectedIdea);
  loadSelectedIdea();
}
loadAccount();
