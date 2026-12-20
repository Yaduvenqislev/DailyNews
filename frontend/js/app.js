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
    li.append(el("span", {}, feed.title || feed.url));
    const btn = el("button", {}, "Supprimer");
    btn.addEventListener("click", async () => {
      await Api.deleteFeed(feed.id);
      renderFeeds();
    });
    li.append(btn);
    list.append(li);
  }
}

async function renderArticles() {
  const container = $("#articles");
  const articles = await Api.listArticles();
  container.replaceChildren();
  if (!articles.length) {
    container.append(el("p", { className: "empty" }, "Aucun article. La collecte arrive à l'étape 2."));
    return;
  }
  for (const a of articles) {
    const card = el("article", { className: "card" });
    if (a.image_url) card.append(el("img", { src: a.image_url, alt: "", loading: "lazy" }));
    const body = el("div", { className: "body" });
    const h3 = el("h3");
    h3.append(el("a", { href: a.link || "#", target: "_blank", rel: "noopener" }, a.title));
    body.append(h3);
    if (a.summary) body.append(el("p", {}, a.summary));
    body.append(el("div", { className: "meta" }, [a.feed_title, a.published_at].filter(Boolean).join(" · ")));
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

checkHealth();
renderFeeds();
renderArticles();
