import {dateTime, disclosure, el, facts, field, input, report, sectionHeader, select, submit} from "./scic-controls.js";

const majorities = {
  simple: "More than half of votes for or against",
  two_thirds: "At least two-thirds of votes for or against",
};
const outcomes = {adopted: "Adopted", rejected: "Rejected", no_quorum: "Quorum not reached"};

export function mountBallots(section, context) {
  const {status, refresh} = sectionHeader(section, "SCIC member ballots",
    "Each active member on the opening roll has one vote. Organizations vote through the account authorized to represent them.");
  const records = el("div", undefined, "scic-records");
  let version = 0;

  function saveBallot(ballot, message) {
    if (!context.current()) return;
    version++;
    refresh.disabled = false;
    records.inert = false;
    const previous = document.getElementById("scic-ballot-" + ballot.id);
    const article = renderBallot(ballot);
    if (previous) {
      previous.replaceWith(article);
    } else {
      records.querySelector(".scic-empty")?.remove();
      records.prepend(article);
    }
    article.querySelector("h3").focus();
    report(status, message);
  }

  function addOpeningForm() {
    const panel = disclosure(section, "Open a ballot");
    const form = el("form");
    panel.append(form);
    const title = field(form, "Ballot title", input(160), "title");
    const proposal = el("textarea");
    proposal.required = true;
    proposal.rows = 4;
    proposal.maxLength = 3000;
    field(form, "Resolution to vote on", proposal, "proposal");
    const quorum = el("input");
    quorum.type = "number";
    quorum.min = 0;
    quorum.max = 100;
    quorum.required = true;
    field(form, "Minimum participation (%)", quorum, "quorum_percent");
    const majority = field(form, "Votes needed to adopt the resolution",
      select([["", "Choose the rule in the statutes"], ...Object.entries(majorities)]), "majority");
    majority.required = true;
    const statute = el("input");
    statute.type = "number";
    statute.min = 1;
    field(form, "Statutes version (optional)", statute, "statutes_version");
    const proxies = el("input");
    proxies.type = "checkbox";
    field(form, "Allow ballot-specific proxies", proxies, "allow_proxies");
    form.append(el("p", "Enter 0 for no minimum participation. Abstentions count toward quorum. Voting starts when you open the ballot and ends when the manager closes it.", "coop-muted"));
    let lastPayload;
    let key;

    submit(form, "Open ballot", context, async () => {
      const values = {
        title: title.value.trim(), proposal: proposal.value.trim(), quorum_percent: quorum.valueAsNumber,
        majority: majority.value, statutes_version: statute.value ? statute.valueAsNumber : null, allow_proxies: proxies.checked,
      };
      const payload = JSON.stringify(values);
      if (payload !== lastPayload) {
        lastPayload = payload;
        key = crypto.randomUUID().replaceAll("-", "");
      }
      const result = await context.request("/ballots", "POST", {...values, request_id: key});
      if (!context.current()) return;
      lastPayload = undefined;
      form.reset();
      panel.open = false;
      saveBallot(result.ballot, "Ballot opened.");
    });
  }

  function ownVote(parent, ballot, member) {
    const group = el("div", undefined, "scic-vote");
    group.append(el("h4", member.name));
    parent.append(group);
    if (member.has_voted) {
      group.append(el("p", "Vote recorded.", "coop-muted"));
      return;
    }
    if (member.proxy_username) group.append(el("p", "Ballot proxy: " + member.proxy_username + ".", "coop-muted"));
    const path = "/ballots/" + ballot.id;
    if (member.can_vote) {
      const editor = el("form");
      group.append(editor);
      const choice = field(editor, "Vote for " + member.name, select([
        ["", "Choose a vote"], ["for", "For"], ["against", "Against"], ["abstain", "Abstain"],
      ]), "choice");
      choice.required = true;
      submit(editor, "Cast final vote", context, async () => {
        const result = await context.request(path + "/vote", "POST", {
          member_id: member.id, revision: member.revision, choice: choice.value,
        });
        saveBallot(result.ballot, "Vote recorded for " + member.name + ".");
      });
    }
    if (member.can_delegate) {
      const panel = disclosure(group, member.proxy_username ? "Change or revoke proxy" : "Assign a proxy");
      const editor = el("form");
      panel.append(editor);
      const account = field(editor, "Proxy’s project username", input(32, false), "username");
      account.value = member.proxy_username || "";
      editor.append(el("p", "The proxy may cast this member’s vote on this ballot. Clear the username to revoke the proxy before a vote is cast.", "coop-muted"));
      submit(editor, "Save ballot proxy", context, async () => {
        const result = await context.request(path + "/proxy", "POST", {
          member_id: member.id, revision: member.revision, username: account.value.trim(),
        });
        saveBallot(result.ballot, "Proxy updated for " + member.name + ".");
      });
    }
  }

  function renderBallot(ballot) {
    const article = el("article", undefined, "scic-record");
    article.id = "scic-ballot-" + ballot.id;
    const title = el("h3", ballot.title);
    title.tabIndex = -1;
    const closed = ballot.status === "closed";
    const header = el("div", undefined, "scic-header");
    header.append(title, el("span", closed ? "Closed" : "Open", "coop-step-status"));
    article.append(header, el("p", ballot.proposal, "coop-prose"));
    const rows = [
      ["Votes cast", ballot.cast_count + " of " + ballot.eligible_count],
      ["Quorum", ballot.required_for_quorum + " members (" + ballot.quorum_percent + "%)"],
      ["Adoption rule", majorities[ballot.majority]],
      ["Ballot proxies", ballot.allow_proxies ? "Allowed" : "Disabled"],
      ["Opened", dateTime(ballot.opened_at) + " · " + ballot.opened_by],
    ];
    if (ballot.statutes_version) rows.push(["Statutes version", ballot.statutes_version]);
    if (closed) rows.push(["Closed", dateTime(ballot.closed_at) + " · " + ballot.closed_by]);
    article.append(facts(rows));

    if (closed) {
      const result = ballot.result;
      article.append(el("h4", outcomes[result.outcome]));
      article.append(facts([["For", result.for], ["Against", result.against], ["Abstentions", result.abstain]]));
      const minutes = el("a", "Download resolution record (JSON)", "coop-button coop-secondary");
      minutes.href = context.baseUrl + "/ballots/" + ballot.id + "/minutes";
      minutes.download = "resolution-" + ballot.id + ".json";
      article.append(minutes);
      if (ballot.signature) {
        article.append(facts([
          ["Signed minutes reference", ballot.signature.evidence],
          ["Signature recorded", dateTime(ballot.signature.recorded_at) + " · " + ballot.signature.recorded_by],
        ]));
      } else if (context.manager) {
        const panel = disclosure(article, "Record signed minutes");
        const form = el("form");
        panel.append(form);
        const ref = field(form, "Signed copy reference", input(240), "evidence");
        form.append(el("p", "Enter the reference to the signed minutes held by the cooperative. Participants can read this permanent entry.", "coop-muted"));
        submit(form, "Record signed copy", context, async () => {
          const response = await context.request("/ballots/" + ballot.id + "/signature", "POST", {evidence: ref.value.trim()});
          saveBallot(response.ballot, "Signed minutes reference recorded.");
        });
      }
    } else {
      for (const member of ballot.my_members) ownVote(article, ballot, member);
      if (!ballot.my_members.length) article.append(el("p", "Your account has no voting mandate on this ballot.", "coop-muted"));
      if (context.manager) {
        const panel = disclosure(article, "Close voting");
        const form = el("form");
        panel.append(form);
        form.append(el("p", "Closing ends voting immediately and records the outcome using the opening rules.", "coop-muted"));
        submit(form, "Close ballot and record result", context, async () => {
          const result = await context.request("/ballots/" + ballot.id + "/close", "POST", {});
          saveBallot(result.ballot, "Ballot closed. The resolution record is ready.");
        });
      }
    }
    return article;
  }

  async function load() {
    const seq = ++version;
    refresh.disabled = true;
    records.inert = true;
    report(status, "Loading ballots…");
    try {
      const result = await context.request("/ballots");
      if (!context.current() || seq !== version) return;
      records.replaceChildren(...result.ballots.map(renderBallot));
      if (!result.ballots.length) records.append(el("p", "No ballots have been opened.", "scic-empty coop-muted"));
      report(status, "");
    } catch (error) {
      if (!context.current() || seq !== version) return;
      if (error.status === 401) { context.onError(error); return; }
      if ([403, 404].includes(error.status)) records.replaceChildren();
      report(status, error.message, true);
    } finally {
      if (context.current() && seq === version) {
        refresh.disabled = false;
        records.inert = false;
      }
    }
  }

  if (context.manager) addOpeningForm();
  section.append(records);
  refresh.addEventListener("click", load);
  context.refreshBallots = load;
  load();
}
