const byId = (id) => document.getElementById(id);
const format = new Intl.NumberFormat("en");
const milestones = ["Awaiting evidence", "Awaiting review", "Approved"];
const issueForm = byId("issue-form");
const units = byId("units");
const submit = byId("submit");
const approve = byId("approve");
const reset = byId("reset");
const feedback = byId("feedback");
let chain;
let snapshot;
let busy = false;

function tell(message, isError = false) {
  feedback.toggleAttribute("data-error", isError);
  feedback.textContent = message;
}

function updateControls() {
  const remaining = snapshot.cap - snapshot.totalIssued;
  byId("issue-fields").disabled = busy || remaining === 0;
  units.max = String(remaining);
  issueForm.querySelector("button").textContent = remaining === 0 ? "Issue cap reached" : "Issue shares";
  submit.disabled = busy || snapshot.status !== 0;
  approve.disabled = busy || snapshot.status !== 1;
  reset.disabled = busy;
}

function render(state) {
  snapshot = state;
  byId("issued").textContent = format.format(state.totalIssued);
  byId("cap").textContent = format.format(state.cap);
  ["alder", "willow"].forEach((id, index) => {
    const balance = state.balances[index];
    byId(id).textContent = format.format(balance) + (balance === 1 ? " share" : " shares");
  });
  byId("report").textContent = state.evidenceDescription;
  byId("milestone").textContent = milestones[state.status];
  byId("terms-hash").textContent = state.termsHash;
  byId("evidence-hash").textContent = state.status === 0 ? "Awaiting submission" : state.evidenceHash;
  const items = state.transactions.map(({ action, hash, block }) => {
    const item = document.createElement("li");
    const heading = document.createElement("div");
    heading.className = "receipt";
    const description = document.createElement("strong");
    description.textContent = action;
    const blockNumber = document.createElement("span");
    blockNumber.className = "block";
    blockNumber.textContent = "Block " + block;
    const transaction = document.createElement("code");
    transaction.className = "hash";
    transaction.textContent = hash;
    heading.append(description, blockNumber);
    item.append(heading, transaction);
    return item;
  });
  byId("transactions").replaceChildren(...items);
  updateControls();
}

async function transact(operation, pending, confirmed) {
  if (busy || !chain) return;
  busy = true;
  updateControls();
  tell(pending);
  try {
    render(await operation());
    tell(confirmed);
  } catch (error) {
    tell(error.message || "The action could not be completed.", true);
  } finally {
    busy = false;
    updateControls();
  }
}

issueForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const holder = byId("holder");
  const quantity = units.valueAsNumber;
  const name = holder.selectedOptions[0].textContent;
  const index = Number(holder.value);
  transact(
    () => chain.issue(index, quantity),
    "Submitting the registrar’s instruction…",
    "Issued " + format.format(quantity) + (quantity === 1 ? " share" : " shares") + " to " + name + ".",
  );
});
submit.addEventListener("click", () => transact(
  () => chain.submit(), "Submitting the issuer’s evidence…", "Evidence submitted. The independent reviewer can now approve the milestone.",
));
approve.addEventListener("click", () => transact(
  () => chain.approve(), "Submitting the reviewer’s approval…", "The independent reviewer approved the commissioning milestone.",
));
reset.addEventListener("click", () => {
  const hasData = !snapshot || snapshot.totalIssued > 0 || snapshot.status !== 0;
  if (hasData && !window.confirm(
    "Reset this rehearsal? This clears the fictional balances, milestone decisions and transaction history in this tab.",
  )) return;
  if (!chain) {
    start(true);
    return;
  }
  transact(() => chain.reset(), "Starting a fresh test chain…", "Rehearsal reset. Both contracts are ready.");
});

async function start(fresh = false) {
  reset.disabled = true;
  try {
    const { openChain } = await import("/solar-chain/chain.js");
    chain = await openChain(undefined, { fresh });
    render(await chain.state());
    tell(fresh ? "Rehearsal reset. Both contracts are ready." : "Both contracts are ready.");
  } catch (error) {
    if (error.code === "REHEARSAL_RESTORE_FAILED") {
      tell("This tab’s saved rehearsal could not be restored. Choose Reset rehearsal to start again.", true);
      reset.disabled = false;
    } else if (["SecurityError", "QuotaExceededError"].includes(error.name)) {
      tell("Allow site data for this page, then reload to save the rehearsal in this tab.", true);
    } else {
      tell("The local test chain could not start. " + (error.message || "Reload to try again."), true);
    }
  }
}

start();
