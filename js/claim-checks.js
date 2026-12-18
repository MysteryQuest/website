(() => {
  const byId = id => document.getElementById(id);
  function add(parent, tag, text, className = "") {
    const el = document.createElement(tag);
    el.className = className;
    el.textContent = text;
    parent.append(el);
    return el;
  }

  async function feed(name) {
    const response = await fetch("api/" + name + ".json");
    if (!response.ok) throw Error(name);
    return response.json();
  }

  function reviewed(cases) {
    const rows = [];
    for (const file of cases) {
      if (!["active", "published"].includes(file.status) || file.review?.human_reviewed !== true) continue;
      for (const claim of file.claims) {
        const linked = file.evidence.filter(e => claim.evidence_ids.includes(e.id) &&
          e.source_ids.some(id => file.sources.some(s => s.id === id)));
        const supports = linked.find(e => e.supports?.includes(claim.id));
        const counters = linked.find(e => e.challenges?.includes(claim.id));
        let label = "Still open";
        if (claim.state === "supported" && supports) label = "Supported";
        if (claim.state === "refuted" && counters && claim.reason?.trim()) label = "False";
        const evidence = supports || counters || linked[0];
        const reason = claim.reason || (label === "Supported" ? evidence.description :
          evidence?.limitations || "The available records do not settle this question.");
        rows.push({file, claim, label, reason});
      }
    }
    return rows;
  }

  function show(rows, filter) {
    const filters = byId("filters");
    filters.replaceChildren();
    for (const name of ["All", "Supported", "False", "Still open"]) {
      const selected = name === filter;
      const button = add(filters, "button", name, selected ? "action" : "action action-secondary");
      button.setAttribute("aria-pressed", String(selected));
      button.onclick = () => {
        show(rows, name);
        filters.querySelector('[aria-pressed="true"]').focus();
      };
    }
    const list = byId("claims");
    list.replaceChildren();
    const visible = rows.filter(row => filter === "All" || row.label === filter);
    byId("count").textContent = visible.length ? visible.length + (visible.length === 1 ? " claim" : " claims") :
      "No reviewed claims in this group yet.";
    if (!visible.length) add(list, "a", "See how we decide →", "card").href = "methodology.html";
    for (const {file, claim, label, reason} of visible) {
      const card = add(list, "article", "", "card");
      add(card, "p", file.topic, "eyebrow");
      add(card, "h3", claim.question || claim.text);
      const style = label === "Supported" ? "supported" : label === "False" ? "refuted" : "unsupported";
      add(card, "span", label, "badge badge-" + style);
      add(card, "p", reason);
      add(card, "a", "See the evidence →").href = "case.html?slug=" + encodeURIComponent(file.slug) + "#evidence";
      window.UnverifiedCommunity?.discussion(card, "case", "case-" + claim.id);
    }
  }

  function desk(articles) {
    const list = byId("desk");
    for (const a of articles.filter(a => a.review_status === "preliminary").slice(0, 5)) {
      const card = add(list, "article", "", "card");
      const review = a.investigation;
      const result = a.finding;
      add(card, "p", a.date + " · " + a.category, "meta");
      add(card, "h3", result?.claim || review?.question || a.title);
      if (review && ["supported", "refuted"].includes(result?.status) && result.claim && result.reason) {
        add(card, "p", review.why);
        add(card, "strong", result.status === "refuted" ? "Preliminary · False" : "Preliminary · Supported");
        add(card, "p", result.reason);
        add(card, "p", review.context);
      } else {
        add(card, "p", "Archive · No claim-level verdict assigned.");
      }
      add(card, "a", "Read the report →").href = "article.html?slug=" + encodeURIComponent(a.slug);
      window.UnverifiedCommunity?.discussion(card, "case", "article-" + a.slug);
    }
    if (!list.children.length) list.textContent = "No preliminary reports yet.";
  }

  feed("cases").then(files => show(reviewed(files), "All")).catch(() => {
    byId("count").textContent = "Claims unavailable. Open the case files below.";
  });
  feed("articles").then(desk).catch(() => {
    byId("desk").textContent = "Reports could not be loaded. Please try again later.";
  });
})();
