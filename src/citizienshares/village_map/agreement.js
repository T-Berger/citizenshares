const project = location.pathname.split("/")[2];
const projectUrl = "/projects/" + encodeURIComponent(project);
document.getElementById("project-link").href = projectUrl;
const status = document.getElementById("agreement-status");
const labels = {submit:"Evidence submitted", accept:"Commissioning accepted", return:"Evidence returned", amend:"Terms amended", dispute:"Decision disputed", resolve:"Dispute resolved"};
try {
  const response = await fetch("/api/v1" + projectUrl + "/agreement", {cache:"no-store"});
  if (!response.ok) throw new Error();
  const {decisions} = await response.json();
  for (const entry of decisions) {
    const row = document.createElement("li");
    row.id = entry.reference;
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
    if (entry.subject) {
      const decision = document.createElement("a");
      decision.href = "#" + entry.subject;
      decision.textContent = entry.subject;
      row.append(" · Decision ", decision);
    }
    const detail = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = "Verify local block " + entry.block;
    detail.append(summary);
    for (const [label,value] of [["Transaction",entry.transaction],["Terms fingerprint",entry.terms_hash],["Evidence fingerprint",entry.evidence]]) {
      if (!value) continue;
      const para = document.createElement("p");
      para.textContent = label + " · " + value;
      para.style.overflowWrap = "anywhere";
      detail.append(para);
    }
    row.append(detail);
    document.getElementById("decisions").append(row);
  }
  status.textContent = decisions.length ? "" : "The issuer has yet to publish a decision for this project.";
  document.getElementById(location.hash.slice(1))?.scrollIntoView();
} catch { status.textContent = "The agreement could not be loaded. Reload to try again."; }
