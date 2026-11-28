(() => {
  const money = cents => new Intl.NumberFormat("en", {style: "currency", currency: "EUR"}).format(cents / 100);

  function element(tag, text) {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  }

  function link(text, path) {
    const node = element("a", text);
    node.href = path;
    return node;
  }

  function notices(parent, records) {
    for (const notice of records) {
      const section = document.createElement("section");
      if (notice.kind === "operating") {
        section.append(
          element("h3", "Solar operating report · " + notice.published_on),
          element("p", notice.period_start + " to " + notice.period_end + " · Forecast " +
            notice.forecast_kwh + " kWh · Actual " + notice.actual_kwh + " kWh"),
          link("Read the commissioning decision", notice.evidence_url)
        );
      } else if (notice.kind === "distribution") {
        section.append(element("h3", "Declared distribution"), element("p",
          money(notice.per_share_minor) + " per share · Declared " + notice.declared_on));
      } else if (notice.kind === "meeting") {
        section.append(element("h3", "Formal shareholder meeting · " + notice.meeting_date),
          element("p", "Record date " + notice.record_date + " · Notice published " + notice.notice_date),
          element("p", notice.share_class + " · " + notice.voting), element("p", notice.instructions));
      }
      parent.append(section);
    }
  }

  let accountGeneration = 0;
  window.refreshPracticeHoldings = async function (signedIn) {
    const generation = ++accountGeneration;
    const container = document.getElementById("practice-holdings");
    if (!container) return;
    container.replaceChildren();
    if (!signedIn) return;
    try {
      const result = await fetch("/api/v1/account/holdings", {cache: "no-store"});
      if (!result.ok) throw Error();
      const data = await result.json();
      if (generation !== accountGeneration) return;
      if (!data.holdings.length) {
        container.textContent = "The registrar has not issued any practice shares to this account.";
      }
      for (const holding of data.holdings) {
        const panel = document.createElement("section");
        panel.append(element("h3", holding.project_name), element("p", holding.issuer + " · " + holding.share_class));
        if (holding.status === "confirmed") {
          panel.append(element("p", holding.units + " shares held · Issue date " + holding.issued_at.slice(0,10)));
          for (const item of holding.allotments) {
            panel.append(element("p", item.units + " shares originally allotted on " +
              item.issued_at.slice(0,10) + " · " + item.reference));
          }
          for (const movement of holding.movements) {
            const change = movement.change_units > 0 ? "+" + movement.change_units : String(movement.change_units);
            const label = movement.kind === "correction" ? "Correction of " + movement.corrects : "Approved transfer";
            panel.append(element("p", label + " · " + change + " shares · " + movement.entered_at.slice(0,10)));
          }
        } else {
          panel.append(element("p", "The registrar is reconciling your holding with the issuer’s register."));
        }
        panel.append(link("Accepted offer terms · version " + holding.version, holding.archived_terms_url),
          element("p", holding.voting));
        if (!holding.notices.some(item => item.kind === "distribution")) {
          panel.append(element("p", "No distribution has been declared."));
        }
        notices(panel, holding.notices);
        panel.append(element("p", "Practice complaints · " + holding.complaints.desk + " · " +
          holding.complaints.email + " · Quote " + holding.complaints.reference));
        container.append(panel);
      }
    } catch {
      if (generation === accountGeneration) container.textContent = "Your share statements could not be loaded.";
    }
  };

  function showOfferProgress(parent, offer) {
    const states = {
      upcoming: "Upcoming offer",
      open: "Open for practice subscriptions",
      awaiting_closing: "Awaiting closing decision",
      successful: "Closed successfully",
      unsuccessful: "Closed below the minimum"
    };
    const closed = offer.proceeds_minor !== null;
    const amount = closed ? offer.proceeds_minor : offer.committed_minor;
    const target = offer.target_minor;
    const ratio = amount / target;
    const format = new Intl.NumberFormat("en", {style: "percent", maximumFractionDigits: 2});
    let percent = format.format(ratio);
    if (amount > 0 && percent === "0%") percent = "less than 0.01%";
    if (percent === "100%" && amount !== target) {
      percent = amount < target ? "over 99.99%" : "over 100%";
    }
    const summary = element("p", money(amount) + (closed ? " raised at closing" : " committed") +
      " toward the " + money(target) + " goal (" + percent + ")");
    summary.id = "current-offer-progress";
    const progress = document.createElement("progress");
    progress.max = target;
    progress.value = Math.min(amount, target);
    progress.setAttribute("aria-labelledby", summary.id);
    progress.setAttribute("aria-valuetext", summary.textContent);
    parent.append(
      element("h3", "Current practice offer · Version " + offer.version),
      element("p", states[offer.status] + " · " + money(offer.unit_price_minor) + " per share"),
      summary, progress
    );
    if (closed) {
      parent.append(element("p", money(offer.committed_minor) +
        " was committed during this offer after withdrawals."));
    }
  }

  function showInvestorProfiles(parent, project, offer) {
    const section = document.createElement("section");
    section.id = "investor-profiles";
    const heading = element("h3", "Public practice investors");
    heading.id = "investor-profiles-title";
    section.setAttribute("aria-labelledby", heading.id);
    section.append(heading);
    if (offer.public_investors.length) {
      const list = document.createElement("ul");
      list.className = "investor-list";
      for (const investor of offer.public_investors) {
        const row = document.createElement("li");
        const details = document.createElement("details");
        const profile = document.createElement("div");
        profile.className = "investor-profile";
        const participation = offer.status === "successful"
          ? " received a practice share allocation at this offer’s closing."
          : " has an unwithdrawn practice subscription to this offer.";
        profile.append(element("p", investor.username + participation),
          link("View practice offer · Version " + offer.version,
            "/projects/" + encodeURIComponent(project) + "/offer?version=" + encodeURIComponent(offer.version)));
        details.append(element("summary", investor.username), profile);
        row.append(details);
        list.append(row);
      }
      section.append(element("p", "These residents chose to share their participation in the current offer. Select a username to view their profile."), list);
    } else {
      const empty = {
        upcoming: "Practice investor profiles can appear when this offer opens.",
        unsuccessful: "This offer closed below the minimum. No practice shares were allocated.",
        successful: "No residents with an allocation at this closing have shared their profile."
      };
      section.append(element("p", empty[offer.status] || "No residents have shared a practice investor profile for this offer yet."));
    }
    section.append(link("Manage my investor profile sharing", "/account#investor-sharing"));
    parent.append(section);
    const jump = document.getElementById("view-investors");
    if (jump) jump.hidden = false;
  }

  async function publicReport() {
    const area = document.getElementById("practice-funding");
    if (!area) return;
    try {
      const project = location.pathname.split("/")[2];
      const response = await fetch("/api/v1/projects/" + encodeURIComponent(project) + "/reporting", {cache: "no-store"});
      if (!response.ok) throw Error();
      const report = await response.json();
      if (!report.has_offer && !report.notices.length) return;
      area.hidden = false;
      const summary = document.getElementById("funding-summary");
      if (report.current_offer) showOfferProgress(summary, report.current_offer);
      if (Array.isArray(report.current_offer?.public_investors)) {
        showInvestorProfiles(summary, project, report.current_offer);
      }
      summary.append(
        element("h3", "Project totals across all offer versions"),
        element("p", "Originally committed " + money(report.committed_minor) +
          " · Withdrawn " + money(report.withdrawn_minor) + " · Raised at closing " + money(report.proceeds_minor) + " · Shares issued " + report.issued_units));
      notices(document.getElementById("issuer-notices"), report.notices);
      if (!area.parentElement.hidden && ["#practice-funding", "#investor-profiles"].includes(location.hash)) {
        document.getElementById(location.hash.slice(1))?.scrollIntoView();
      }
    } catch {
      area.hidden = false;
      document.getElementById("funding-summary").textContent = "The practice funding summary could not be loaded.";
    }
  }
  publicReport();
})();
