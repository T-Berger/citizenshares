const get = id => document.getElementById(id);
const projects = new Map();
let returnProject;
let registering = false;

function notify(message, error = false) {
  get("notice").textContent = message;
  get("notice").dataset.error = String(error);
}

async function accountRequest(path = "", method = "GET", values = {}) {
  const options = { method, cache: "no-store" };
  if (method !== "GET") {
    options.headers = { "Content-Type": "application/json", "X-CSRF-Protection": "1" };
    options.body = JSON.stringify(values);
  }
  const response = await fetch("/api/v1/account" + path, options);
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401 && !get("resident").hidden) {
      render({ user: null, saved_projects: [] });
    }
    throw new Error(data.error || "The account request failed. Please try again.");
  }
  return data;
}

function setFormMode(create) {
  registering = create;
  const label = create ? "Create account" : "Sign in";
  get("access-title").textContent = label;
  get("access-submit").textContent = label;
  get("switch-access").textContent = create ? "Sign in to an existing account" : "Create an account";
  get("access-intro").textContent = returnProject
    ? (create ? "Create an account" : "Sign in") + " to save " + returnProject.name + "."
    : (create ? "Choose a username to start your private project list." : "Sign in to keep a private list of village projects.");
  get("password").autocomplete = create ? "new-password" : "current-password";
  get("password").minLength = create ? 12 : 1;
  get("password").value = "";
  get("username-hint").hidden = get("password-hint").hidden = !create;
  if (create) {
    get("username").pattern = "[A-Za-z0-9][A-Za-z0-9_\\-]{2,31}";
    get("username").setAttribute("aria-describedby", "username-hint");
    get("password").setAttribute("aria-describedby", "password-hint");
  } else {
    get("username").removeAttribute("pattern");
    get("username").removeAttribute("aria-describedby");
    get("password").removeAttribute("aria-describedby");
  }
}

function render(state) {
  get("guest").hidden = Boolean(state.user);
  get("resident").hidden = !state.user;
  get("saved-list").replaceChildren();
  get("identity").textContent = "";
  get("password-form").reset();
  get("password-settings").open = false;
  if (!state.user) {
    setFormMode(false);
    return;
  }
  get("access-form").reset();
  get("identity").textContent = "Signed in as " + state.user.username;
  get("empty-saves").hidden = state.saved_projects.length > 0;
  for (const id of state.saved_projects) {
    const li = document.createElement("li");
    const project = projects.get(id);
    const link = document.createElement(project ? "a" : "span");
    link.textContent = project ? project.name : id + " (archived)";
    if (project) link.href = "/projects/" + encodeURIComponent(id);
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "text-action";
    remove.textContent = "Remove";
    remove.setAttribute("aria-label", "Remove " + link.textContent + " from saved projects");
    remove.addEventListener("click", () => run(remove, async () => {
      render(await accountRequest("/saved/" + encodeURIComponent(id), "DELETE"));
      notify(link.textContent + " removed from your saved projects.");
      (get("saved-list").querySelector("button") || document.querySelector(".browse")).focus();
    }));
    li.append(link, remove);
    get("saved-list").append(li);
  }
}

async function run(button, action) {
  button.disabled = true;
  notify("");
  try {
    await action();
  } catch (error) {
    notify(error.message || "Could not reach your account. Try again.", true);
  } finally {
    button.disabled = false;
  }
}

get("switch-access").addEventListener("click", () => {
  notify("");
  setFormMode(!registering);
  get("username").focus();
});

get("access-form").addEventListener("submit", event => {
  event.preventDefault();
  run(get("access-submit"), async () => {
    const state = await accountRequest(registering ? "/register" : "/login", "POST", {
      username: get("username").value, password: get("password").value,
    });
    render(state);
    if (returnProject) {
      const id = encodeURIComponent(returnProject.id);
      await accountRequest("/saved/" + id, "PUT");
      location.replace("/projects/" + id);
      return;
    }
    notify("You’re signed in.");
    get("account-title").focus();
  });
});

get("logout").addEventListener("click", () => run(get("logout"), async () => {
  render(await accountRequest("/logout", "POST"));
  notify("You’re signed out.");
  get("username").focus();
}));

get("password-form").addEventListener("submit", event => {
  event.preventDefault();
  run(get("password-form").querySelector("button"), async () => {
    render(await accountRequest("/password", "POST", {
      current_password: get("current-password").value, new_password: get("new-password").value,
    }));
    notify("Your password has been updated.");
    get("password-settings").querySelector("summary").focus();
  });
});

async function load() {
  try {
    const response = await fetch("/projects.json");
    if (!response.ok) throw new Error("The project directory could not be loaded.");
    for (const project of await response.json()) projects.set(project.id, project);
    returnProject = projects.get(new URLSearchParams(location.search).get("project"));
    render(await accountRequest());
    notify("");
  } catch {
    get("guest").hidden = get("resident").hidden = true;
    notify("Your account could not be loaded. Reload the page to try again.", true);
  }
}

window.addEventListener("pageshow", event => { if (event.persisted) load(); });
load();
