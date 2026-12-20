const $ = (sel) => document.querySelector(sel);

function el(tag, attrs = {}, text) {
  const node = document.createElement(tag);
  Object.assign(node, attrs);
  if (text !== undefined) node.textContent = text;
  return node;
}

async function checkHealth() {
  const status = $("#status");
  try {
    const { version } = await Api.health();
    status.textContent = `Serveur OK · v${version}`;
    status.className = "status ok";
  } catch {
    status.textContent = "Serveur injoignable";
    status.className = "status ko";
  }
}

async function renderFeeds() {
  const list = $("#feed-list");
  const feeds = await Api.listFeeds();
  list.replaceChildren();
  if (!feeds.length) {
    list.append(el("li", { className: "empty" }, "Aucun flux pour l'instant."));
    return;
  }
  for (const feed of feeds) {
    const li = el("li");
    const label = el("span", {}, feed.title || feed.url);
    if (feed.category) label.append(el("span", { className: "tag" }, feed.category));
    if (feed.last_error) label.append(el("span", { className: "error tag", title: feed.last_error }, "⚠ erreur"));
    li.append(label);
    if (feed.from_config) {
      li.append(el("span", { className: "muted" }, "feeds.toml"));
    } else {
      const btn = el("button", {}, "Supprimer");
      btn.addEventListener("click", async () => {
        await Api.deleteFeed(feed.id);
        renderFeeds();
      });
      li.append(btn);
    }
    list.append(li);
  }
}

async function renderArticles() {
  const container = $("#articles");
  const articles = await Api.listArticles();
  container.replaceChildren();
  if (!articles.length) {
    container.append(el("p", { className: "empty" }, "Aucun article pour l'instant. Cliquez sur « Actualiser les flux »."));
    return;
  }
  for (const a of articles) {
    const card = el("article", { className: "card" });
    if (a.image_url) {
      const img = el("img", { src: a.image_url, alt: "", loading: "lazy" });
      img.addEventListener("error", () => img.remove());
      card.append(img);
    }
    const body = el("div", { className: "body" });
    const h3 = el("h3");
    h3.append(el("a", { href: a.link || "#", target: "_blank", rel: "noopener" }, a.title));
    body.append(h3);
    if (a.summary) body.append(el("p", {}, a.summary));
    body.append(el("div", { className: "meta" }, [a.feed_category, a.feed_title, a.published_at].filter(Boolean).join(" · ")));
    card.append(body);
    container.append(card);
  }
}

$("#feed-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("#feed-url");
  const error = $("#feed-error");
  error.hidden = true;
  try {
    await Api.addFeed(input.value.trim());
    input.value = "";
    renderFeeds();
  } catch (err) {
    error.textContent = err.message;
    error.hidden = false;
  }
});

$("#refresh-btn").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  const status = $("#refresh-status");
  btn.disabled = true;
  status.textContent = "Actualisation…";
  try {
    const report = await Api.refresh();
    const added = report.reduce((n, r) => n + r.new_articles, 0);
    const errors = report.filter((r) => r.error).length;
    status.textContent = `${added} nouvel(s) article(s)` + (errors ? ` · ${errors} flux en erreur` : "");
    await Promise.all([renderFeeds(), renderArticles()]);
  } catch (err) {
    status.textContent = err.message;
  } finally {
    btn.disabled = false;
  }
});

checkHealth();
renderFeeds();
renderArticles();
