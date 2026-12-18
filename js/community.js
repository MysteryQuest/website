(function () {
  const API =
    "https://unverified-file-privacy-api.nullrecords.workers.dev/api/v1/community";
  const esc = (value) =>
    String(value ?? "").replace(
      /[&<>"']/g,
      (char) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[char],
    );
  const key = (type, id) => `${type}:${id}`;

  async function summaries(targets) {
    if (!targets.length) return new Map();
    if (targets.length > 12) {
      const combined = new Map();
      for (let i=0; i<targets.length; i+=12) {
        for (const [key,value] of await summaries(targets.slice(i,i+12))) combined.set(key,value);
      }
      return combined;
    }
    const response = await fetch(
      `${API}?targets=${encodeURIComponent(targets.map((target) => key(target.type, target.id)).join(","))}`,
    );
    if (!response.ok) throw new Error("Community totals are unavailable");
    const data = await response.json();
    return new Map(
      data.items.map((item) => [key(item.target_type, item.target_id), item]),
    );
  }

  function totalsMarkup(item = {}) {
    return `<span title="Community real votes">✓ ${Number(item.real_votes || 0).toLocaleString()} real</span><span title="Community hoax votes">? ${Number(item.hoax_votes || 0).toLocaleString()} hoax</span><span title="Published comments">◌ ${Number(item.comment_count || 0).toLocaleString()} comments</span>`;
  }

  async function fillTotals(root = document) {
    const nodes = [...root.querySelectorAll("[data-community-totals]")];
    const targets = nodes
      .map((node) => ({
        type: node.dataset.targetType,
        id: node.dataset.targetId,
      }))
      .filter((target) => target.type && target.id);
    if (!targets.length) return;
    try {
      const data = await summaries(targets);
      nodes.forEach((node) => {
        node.innerHTML = totalsMarkup(
          data.get(key(node.dataset.targetType, node.dataset.targetId)),
        );
      });
    } catch (_) {
      nodes.forEach((node) => {
        node.textContent = "Community totals unavailable";
      });
    }
  }

  function wireVoteButtons(root = document) {
    root.querySelectorAll("[data-community-vote-group]").forEach((group) => {
      if (group.dataset.communityVoteReady === "true") return;
      const type = group.dataset.targetType;
      const id = group.dataset.targetId;
      const buttons = [...group.querySelectorAll("[data-community-vote]")];
      const status = group.querySelector("[data-community-vote-status]");
      if (!type || !id || !buttons.length) return;
      group.dataset.communityVoteReady = "true";
      buttons.forEach((button) =>
        button.addEventListener("click", async () => {
          buttons.forEach((item) => (item.disabled = true));
          if (status) status.textContent = "Saving…";
          try {
            const response = await fetch(
              `${API}/${type}/${encodeURIComponent(id)}/vote`,
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ vote: button.dataset.communityVote }),
              },
            );
            if (!response.ok) throw new Error(response.status === 429 ? "Voting limit reached. Try again later." : "Vote was not saved");
            const data = await response.json();
            root
              .querySelectorAll(
                `[data-community-totals][data-target-type="${type}"][data-target-id="${id}"]`,
              )
              .forEach((node) => (node.innerHTML = totalsMarkup(data)));
            buttons.forEach((item) =>
              item.classList.toggle(
                "is-selected",
                item.dataset.communityVote === button.dataset.communityVote,
              ),
            );
            if (status) status.textContent = "Vote saved";
          } catch (error) {
            if (status) status.textContent = error.message;
          } finally {
            buttons.forEach((item) => (item.disabled = false));
          }
        }),
      );
    });
  }

  function mount(options) {
    const host =
      typeof options.host === "string"
        ? document.querySelector(options.host)
        : options.host;
    if (!host) return;
    const type = options.type;
    const id = options.id;
    host.classList.add("community-panel");
    host.innerHTML = `<div class="community-heading"><div><p class="community-kicker">Community review</p><h2>Vote and discuss</h2><p>Votes are signals, not factual findings.</p></div><div class="community-totals" data-summary></div></div><div class="community-votes"><button type="button" data-vote="real">✓ Vote real</button><button type="button" data-vote="hoax">? Vote hoax</button></div><div class="community-bar" aria-hidden="true"><span></span></div><section class="community-comments"><h3>Comments <span data-comment-count></span></h3><div data-comments><p class="community-muted">Loading comments…</p></div><form data-comment-form><label>Display name<input name="author_name" maxlength="80" required></label><label>Comment<textarea name="body" maxlength="2000" rows="4" required></textarea></label><input class="community-honeypot" name="website" tabindex="-1" autocomplete="off"><p class="community-muted">Share an observation or a source. Two links maximum. Leave out private information.</p><div data-spam-test></div><button type="submit" disabled>Send for review</button><p data-form-status class="community-muted" role="status"></p></form></section>`;
    const commentsNode = host.querySelector("[data-comments]");
    const statusNode = host.querySelector("[data-form-status]");
    let turnstileWidget = null;
    const submit = host.querySelector('[type="submit"]');
    let moderated = false;

    const render = (data) => {
      host.querySelector("[data-summary]").innerHTML = totalsMarkup(data);
      host.querySelector("[data-comment-count]").textContent =
        `(${data.comment_count || 0})`;
      const total = Number(data.total_votes || 0);
      host.querySelector(".community-bar span").style.width =
        `${total ? (Number(data.real_votes || 0) / total) * 100 : 50}%`;
      commentsNode.innerHTML = data.comments?.length
        ? data.comments
            .map(
              (comment) =>
                `<article><div><strong>${esc(comment.author_name)}</strong><span>${esc(comment.verification_method === "moderated" ? "editor approved" : comment.verification_method === "turnstile" ? "spam checked" : `verified on ${comment.verification_method}`)}${comment.verified_account ? ` · @${esc(comment.verified_account)}` : ""}</span></div><p>${esc(comment.body).replace(/\n/g, "<br>")}</p><time datetime="${esc(comment.created_at)}">${new Date(comment.created_at).toLocaleString()}</time></article>`,
            )
            .join("")
        : '<p class="community-muted">No comments yet. Start the evidence-minded discussion.</p>';
    };
    const load = async () => {
      const response = await fetch(`${API}/${type}/${encodeURIComponent(id)}`);
      if (!response.ok) throw new Error("Community discussion is unavailable");
      const data = await response.json();
      render(data);
      moderated = !data.turnstile_site_key && data.moderation_available === true;
      submit.disabled = !(moderated || data.turnstile_site_key);
      if (data.turnstile_site_key) {
        submit.textContent = "Post comment";
        setupTurnstile(data.turnstile_site_key);
      } else {
        host.querySelector("[data-spam-test]").textContent = moderated
          ? "An editor will check your comment before it appears."
          : "Commenting is currently unavailable. Voting is still open.";
      }
    };
    const setupTurnstile = (siteKey) => {
      const draw = () => {
        if (turnstileWidget === null && window.turnstile)
          turnstileWidget = window.turnstile.render(
            host.querySelector("[data-spam-test]"),
            { sitekey: siteKey, theme: "dark" },
          );
      };
      if (window.turnstile) return draw();
      if (!document.querySelector("script[data-community-turnstile]")) {
        const script = document.createElement("script");
        script.src =
          "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
        script.async = true;
        script.defer = true;
        script.dataset.communityTurnstile = "";
        script.onload = draw;
        document.head.appendChild(script);
      } else document.querySelector("script[data-community-turnstile]").addEventListener("load", draw, {once:true});
    };
    host.querySelectorAll("[data-vote]").forEach((button) =>
      button.addEventListener("click", async () => {
        button.disabled = true;
        try {
          const response = await fetch(
            `${API}/${type}/${encodeURIComponent(id)}/vote`,
            {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ vote: button.dataset.vote }),
            },
          );
          if (!response.ok) throw new Error(response.status === 429 ? "Voting limit reached. Try again later." : "Vote was not saved");
          statusNode.textContent = "Vote saved";
          await load();
        } catch (error) {
          statusNode.textContent = error.message;
        } finally {
          button.disabled = false;
        }
      }),
    );
    host
      .querySelector("[data-comment-form]")
      .addEventListener("submit", async (event) => {
        event.preventDefault();
        statusNode.textContent = "Checking and posting…";
        const form = event.currentTarget;
        const values = new FormData(form);
        submit.disabled = true;
        const payload = {
          author_name: values.get("author_name"),
          body: values.get("body"),
          website: values.get("website"),
        };
        if (moderated) payload.request_moderation = true;
        else
          payload.turnstile_token =
            window.turnstile && turnstileWidget !== null
              ? window.turnstile.getResponse(turnstileWidget)
              : "";
        try {
          const response = await fetch(
            `${API}/${type}/${encodeURIComponent(id)}/comments`,
            {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(payload),
            },
          );
          const data = await response.json().catch(() => ({}));
          if (!response.ok)
            throw new Error(
              {
                verification_required: "Please complete a verification method.",
                spam_test_failed: "The spam test did not pass.",
                social_verification_failed:
                  "That social account could not be verified.",
                duplicate_comment: "This comment has already been submitted.",
                too_many_links: "Use at most two links in your comment and none in the name.",
                rate_limited: "Too many comments; please try again later.",
              }[data.error] || "Comment was not posted",
            );
          form.reset();
          statusNode.textContent = data.pending ? "Sent for editorial review. Your comment is private until approved." : "Comment posted.";
          if (window.turnstile && turnstileWidget !== null)
            window.turnstile.reset(turnstileWidget);
          await load();
        } catch (error) {
          statusNode.textContent = error.message;
        } finally { submit.disabled = false; }
      });
    load().catch((error) => {
      commentsNode.innerHTML = `<p class="community-muted">${esc(error.message)}</p>`;
    });
  }

  function discussion(parent, type, id) {
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = "Vote and comment";
    const host = document.createElement("div");
    details.append(summary, host);
    parent.append(details);
    details.addEventListener("toggle", () => {
      if (details.open && !host.children.length) mount({host, type, id});
    });
  }

  window.UnverifiedCommunity = Object.freeze({
    discussion,
    mount,
    fillTotals,
    wireVoteButtons,
    summaries,
    totalsMarkup,
  });
})();
