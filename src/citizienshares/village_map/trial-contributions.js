function showTrialContributions(projectId) {
  const get = id => document.getElementById(id);
  const section = get("trial-contributions");
  const create = get("trial-create");
  const createForm = get("trial-create-form");
  const list = get("trial-requests");
  const status = get("trial-status");
  const refresh = get("trial-retry");
  const login = get("trial-login");
  const endpoint = "/api/v1/account/projects/" + encodeURIComponent(projectId) + "/contributions";
  const cards = new Map();
  const kindNames = {time: "Skilled time", equipment: "Equipment loan", materials: "Materials"};
  let viewer;
  let draftId;
  let operation = 0;

  function element(tag, text) {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  }

  function receivedForm(request, pledge) {
    const group = document.createElement("div");
    group.className = "trial-person";
    const time = request.kind === "time";
    const measure = time ? "completed" : "received";
    group.append(element("h4", pledge.username), element("p", pledge.pledged + " " + request.unit +
      " pledged · " + pledge.received + " " + measure));
    if (Number(pledge.received) === Number(pledge.pledged)) return group;

    const form = document.createElement("form");
    form.className = "trial-form";
    const label = element("label", (time ? "Total completed by " : "Total received from ") +
      pledge.username + " (" + request.unit + ")");
    const quantity = document.createElement("input");
    quantity.type = "number";
    quantity.name = "quantity";
    quantity.inputMode = "decimal";
    quantity.min = pledge.received;
    quantity.max = pledge.pledged;
    quantity.step = "0.01";
    quantity.required = true;
    quantity.value = pledge.received;
    label.append(quantity);
    const button = element("button", time ? "Record completed" : "Record received");
    button.type = "submit";
    form.append(label, button);
    form.addEventListener("submit", event => {
      event.preventDefault();
      save("/" + request.id + "/received/" + encodeURIComponent(pledge.username), "PUT",
        {quantity: quantity.value, revision: pledge.revision}, request.id,
        "Recorded " + quantity.value + " " + request.unit + " " + measure + " in total.");
    });
    group.append(form);
    return group;
  }

  function requestCard(request, previous) {
    const card = get("trial-request").content.firstElementChild.cloneNode(true);
    const find = name => card.querySelector(".trial-" + name);
    card.id = "trial-request-" + request.id;
    const heading = card.querySelector("h3");
    heading.id = card.id + "-title";
    heading.textContent = request.title;
    card.setAttribute("aria-labelledby", heading.id);
    find("type").textContent = kindNames[request.kind];
    const time = request.kind === "time";
    const totals = find("totals");
    for (const [label, amount] of [
      ["Requested", request.target], ["Pledged", request.pledged],
      [time ? "Time completed" : "Received", request.received],
      [time ? "Awaiting completion" : "Awaiting delivery", request.pending],
      ["Still to source", request.uncovered],
    ]) {
      const entry = document.createElement("div");
      entry.append(element("dt", label), element("dd", amount + " " + request.unit));
      totals.append(entry);
    }
    const mine = request.my_pledge;
    if (mine) {
      const hasPledge = Number(mine.pledged) > 0;
      const hasOutstanding = Number(mine.pledged) > Number(mine.received);
      const own = find("mine");
      own.hidden = !hasPledge;
      own.textContent = "Your pledge · " + mine.pledged + " " + request.unit + " pledged · " +
        mine.received + " " + (time ? "completed" : "received");
      const form = find("pledge");
      form.hidden = !hasOutstanding && Number(request.uncovered) === 0;
      const quantity = form.elements.quantity;
      form.querySelector("label span").textContent = "Your total pledge (" + request.unit + ")";
      quantity.min = hasPledge ? mine.received : "0.01";
      quantity.max = (Number(mine.pledged) + Number(request.uncovered)).toFixed(2);
      quantity.value = hasPledge ? mine.pledged : "";
      const path = "/" + request.id + "/pledge";
      form.addEventListener("submit", event => {
        event.preventDefault();
        save(path, "PUT", {quantity: quantity.value, revision: mine.revision}, request.id, "Your pledge was saved.");
      });
      const withdraw = find("withdraw");
      withdraw.hidden = !hasOutstanding;
      withdraw.addEventListener("click", () => {
        save(path, "PUT", {quantity: mine.received, revision: mine.revision}, request.id, "Your remaining pledge was withdrawn.");
      });
    }
    if (request.pledges?.length) {
      const manage = find("manage");
      manage.hidden = false;
      manage.open = Boolean(previous?.querySelector(".trial-manage").open);
      for (const pledge of request.pledges) find("pledges").append(receivedForm(request, pledge));
    }
    return card;
  }

  function display(data) {
    if (viewer !== data.viewer) {
      list.replaceChildren();
      cards.clear();
      createForm.reset();
      create.open = false;
      draftId = undefined;
    }
    viewer = data.viewer;
    create.hidden = !data.can_manage;
    login.hidden = Boolean(viewer) || !data.requests.length;
    get("trial-empty").hidden = Boolean(data.requests.length);
    for (const request of data.requests) {
      const previous = cards.get(request.id);
      const snapshot = JSON.stringify(request);
      if (previous?.snapshot === snapshot) continue;
      const card = requestCard(request, previous?.card);
      if (previous) previous.card.replaceWith(card);
      else list.append(card);
      cards.set(request.id, {card, snapshot});
    }
    refresh.hidden = false;
    const published = draftId && data.requests.find(request => request.id === draftId);
    if (published) {
      draftId = undefined;
      const fields = createForm.elements;
      if (fields.kind.value === published.kind && fields.title.value.trim() === published.title &&
          fields.unit.value.trim() === published.unit && Number(fields.target.value) === Number(published.target)) {
        createForm.reset();
        create.open = false;
        return "Contribution request published.";
      }
      return "The earlier request was published. Your edits are ready for a new request.";
    }
  }

  function lock(locked) {
    section.setAttribute("aria-busy", String(locked));
    for (const button of section.querySelectorAll("button")) button.disabled = locked;
  }

  async function read() {
    const response = await fetch(endpoint, {cache: "no-store"});
    if (!response.ok) throw new Error();
    return response.json();
  }

  async function load(event) {
    const number = ++operation;
    lock(true);
    status.textContent = "Loading contributions…";
    try {
      const data = await read();
      if (number !== operation) return;
      const publication = display(data);
      status.textContent = publication || (event ? "Contributions are up to date." : "");
    } catch {
      if (number !== operation) return;
      status.textContent = "Contributions could not be loaded. Try refreshing.";
      refresh.hidden = false;
    } finally {
      if (number === operation) lock(false);
    }
  }

  async function save(path, method, body, id, message) {
    if (section.getAttribute("aria-busy") === "true") return;
    const number = ++operation;
    lock(true);
    status.textContent = "";
    const original = cards.get(id)?.card.querySelector(".trial-feedback") || status;
    original.textContent = "Saving…";
    try {
      const response = await fetch(endpoint + path, {
        method, headers: {"Content-Type": "application/json", "X-CSRF-Protection": "1", "X-Draft-Owner": viewer},
        body: JSON.stringify(body),
      });
      const data = await response.json();
      if (number !== operation) return;
      if (response.ok) {
        message = display(data) || message;
      } else {
        message = data.error || "The change could not be saved.";
        if ([401, 403, 409].includes(response.status)) {
          const latest = await read();
          if (number !== operation) return;
          message = display(latest) || message;
        }
      }
    } catch {
      message = "Could not confirm the change. Refresh contributions or try again.";
    } finally {
      if (number === operation) {
        lock(false);
        original.textContent = "";
        const card = cards.get(id)?.card;
        const feedback = card?.querySelector(".trial-feedback") || status;
        feedback.textContent = message;
        if (card && (!original.isConnected || method === "POST" && !create.open)) card.querySelector("h3").focus();
      }
    }
  }

  createForm.addEventListener("submit", event => {
    event.preventDefault();
    draftId ??= crypto.randomUUID();
    const body = Object.fromEntries(new FormData(createForm));
    save("", "POST", {...body, request_id: draftId}, draftId, "Contribution request published.");
  });
  createForm.elements.kind.addEventListener("change", () => {
    const examples = {time: "hours", equipment: "chairs", materials: "kilograms"};
    createForm.elements.unit.placeholder = examples[createForm.elements.kind.value] || "chairs";
  });
  login.href = "/account?" + new URLSearchParams({next: "contributions", project_id: projectId});
  refresh.addEventListener("click", load);
  window.addEventListener("pageshow", event => {
    if (!event.persisted) return;
    list.replaceChildren();
    cards.clear();
    create.hidden = login.hidden = true;
    load();
  });
  section.hidden = false;
  if (location.hash === "#trial-contributions") section.scrollIntoView();
  load();
}
