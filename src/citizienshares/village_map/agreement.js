const project = location.pathname.split("/")[2];
const projectUrl = "/projects/" + encodeURIComponent(project);
document.getElementById("project-link").href = projectUrl;
const status = document.getElementById("agreement-status");
const labels = {
  submit: "Evidence submitted", accept: "Commissioning accepted", return: "Evidence returned",
  amend: "Terms amended", dispute: "Decision disputed", resolve: "Dispute resolved",
};

function decisionRow(entry) {
  const row = document.createElement("li");
  row.id = "decision-" + entry.reference;
  const title = document.createElement("h2");
  title.textContent = labels[entry.kind];
  const date = document.createElement("time");
  date.dateTime = entry.recorded_at;
  date.textContent = new Date(date.dateTime).toLocaleString();
  const note = document.createElement("p");
  note.textContent = entry.role + " · " + entry.reason;
  const terms = document.createElement("a");
  terms.href = projectUrl + "/offer?version=" + entry.version;
  terms.textContent = "Terms version " + entry.version;
  row.append(title, date, note, terms);
  for (const [label, reference] of [["Decision", entry.subject], ["Submission", entry.submission]]) {
    if (!reference) continue;
    const link = document.createElement("a");
    link.href = "#decision-" + reference;
    link.textContent = reference;
    row.append(" · " + label + " ", link);
  }
  if (entry.predecessor) {
    const prior = document.createElement("a");
    prior.href = projectUrl + "/offer?version=" + entry.predecessor;
    prior.textContent = "Previous terms v" + entry.predecessor;
    row.append(" · ", prior);
  }

  const detail = document.createElement("details");
  const summary = document.createElement("summary");
  summary.textContent = "Verify local block " + entry.block;
  detail.append(summary);
  const fingerprints = [
    ["Transaction", entry.transaction],
    ["Terms fingerprint", entry.terms_hash],
    ["Evidence fingerprint", entry.evidence || entry.reviewed_fingerprint],
  ];
  for (const [label, value] of fingerprints) {
    if (!value) continue;
    const para = document.createElement("p");
    para.textContent = label + " · " + value;
    detail.append(para);
  }
  row.append(detail);
  return row;
}

try {
  const response = await fetch("/api/v1" + projectUrl + "/agreement", { cache: "no-store" });
  if (!response.ok) throw new Error();
  const { decisions } = await response.json();
  document.getElementById("decisions").replaceChildren(...decisions.map(decisionRow));
  status.textContent = decisions.length ? "" : "This project has no published agreement decisions yet.";
  document.getElementById(location.hash.slice(1))?.scrollIntoView();
} catch {
  status.textContent = "The agreement could not be loaded. Reload to try again.";
}
