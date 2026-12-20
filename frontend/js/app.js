const $ = (sel) => document.querySelector(sel);

function el(tag, attrs = {}, text) {
  const node = document.createElement(tag);
  Object.assign(node, attrs);
  if (text !== undefined) node.textContent = text;
  return node;
}

const state = {
  articles: [],
  feeds: [],
  filter: null, // null = tous les thèmes
  categoryColors: new Map(),
};

// --- Thème clair / sombre ------------------------------------------------------

const themeBtn = $("#theme-btn");

function applyTheme(theme, persist) {
  document.documentElement.dataset.theme = theme;
  themeBtn.setAttribute("aria-label", theme === "dark" ? "Passer en thème clair" : "Passer en thème sombre");
  themeBtn.title = themeBtn.getAttribute("aria-label");
  if (persist) localStorage.setItem("dn-theme", theme);
}

themeBtn.addEventListener("click", () => {
  applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark", true);
});

// Suit le réglage du système tant que l'utilisateur n'a rien choisi.
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (e) => {
  if (!localStorage.getItem("dn-theme")) applyTheme(e.matches ? "dark" : "light", false);
});

applyTheme(document.documentElement.dataset.theme, false);

// --- Dates -------------------------------------------------------------------------

$("#today").textContent = new Intl.DateTimeFormat("fr-FR", {
  weekday: "long", day: "numeric", month: "long",
}).format(new Date());

const rtf = new Intl.RelativeTimeFormat("fr", { numeric: "auto" });
const shortDate = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short" });
const fullDate = new Intl.DateTimeFormat("fr-FR", { dateStyle: "full", timeStyle: "short" });
const clock = new Intl.DateTimeFormat("fr-FR", { hour: "2-digit", minute: "2-digit" });

/** Les dates de l'API sont en UTC, sans fuseau : « 2026-12-19 18:13:40 ». */
function parseUtc(value) {
  if (!value) return null;
  const d = new Date(value.replace(" ", "T") + "Z");
  return Number.isNaN(d.getTime()) ? null : d;
}

function relativeTime(date) {
  const minutes = Math.round((date - Date.now()) / 60000);
  if (Math.abs(minutes) < 1) return "à l'instant";
  if (Math.abs(minutes) < 60) return rtf.format(minutes, "minute");
  const hours = Math.round(minutes / 60);
  if (Math.abs(hours) < 24) return rtf.format(hours, "hour");
  const days = Math.round(hours / 24);
  if (Math.abs(days) < 7) return rtf.format(days, "day");
  return shortDate.format(date);
}

// --- Couleurs des thèmes ------------------------------------------------------------

function updateCategoryColors() {
  const cats = [...new Set(state.feeds.map((f) => f.category).filter(Boolean))].sort((a, b) => a.localeCompare(b, "fr"));
  state.categoryColors = new Map(cats.map((c, i) => [c, `var(--cat-${i % 6})`]));
}

function colorOf(category) {
  return state.categoryColors.get(category) || "var(--muted)";
}

// --- Filtres -----------------------------------------------------------------------

function renderFilters() {
  const bar = $("#filters");
  const counts = new Map();
  for (const a of state.articles) {
    if (a.feed_category) counts.set(a.feed_category, (counts.get(a.feed_category) || 0) + 1);
  }
  if (state.filter && !counts.has(state.filter)) state.filter = null;

  const chip = (label, value, count, color) => {
    const btn = el("button", { type: "button", className: "chip" });
    btn.style.setProperty("--c", color);
    btn.setAttribute("aria-pressed", String(state.filter === value));
    if (value) btn.append(el("span", { className: "dot" }));
    btn.append(el("span", {}, label), el("span", { className: "count" }, String(count)));
    btn.addEventListener("click", () => {
      state.filter = value;
      renderFilters();
      renderArticles();
    });
    return btn;
  };

  bar.replaceChildren(chip("Tout", null, state.articles.length, "var(--ink)"));
  for (const cat of [...counts.keys()].sort((a, b) => a.localeCompare(b, "fr"))) {
    bar.append(chip(cat, cat, counts.get(cat), colorOf(cat)));
  }
}

// --- Maçonnerie --------------------------------------------------------------------

// Chaque carte occupe autant de rangées (de 1px) que sa hauteur réelle.
const masonryObserver = new ResizeObserver((entries) => {
  const gap = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--gap")) || 18;
  for (const { target } of entries) {
    const height = target.getBoundingClientRect().height;
    target.style.gridRowEnd = `span ${Math.ceil(height + gap)}`;
  }
});

function renderCard(a) {
  const card = el("article", { className: "card" });
  card.style.setProperty("--c", colorOf(a.feed_category));

  if (a.image_url) {
    const media = el("div", { className: "card-media" });
    const img = el("img", { src: a.image_url, alt: "", loading: "lazy", decoding: "async" });
    img.addEventListener("error", () => {
      media.remove();
      card.classList.add("no-media");
    });
    media.append(img);
    card.append(media);
  } else {
    card.classList.add("no-media");
  }

  const body = el("div", { className: "card-body" });
  if (a.feed_category) body.append(el("span", { className: "card-cat" }, a.feed_category));

  const h2 = el("h2");
  const link = el("a", { href: a.link || "#", target: "_blank", rel: "noopener" }, a.title);
  // Clic simple : aperçu en pop-up. Ctrl/Cmd/clic molette : ouvre toujours l'original.
  link.addEventListener("click", (e) => {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;
    e.preventDefault();
    openReader(a);
  });
  h2.append(link);
  body.append(h2);

  if (a.summary) body.append(el("p", { className: "card-summary" }, a.summary));

  const foot = el("div", { className: "card-foot" });
  foot.append(el("span", { className: "source" }, a.feed_title || ""));
  const date = parseUtc(a.published_at);
  if (date) {
    const time = el("time", { dateTime: date.toISOString(), title: fullDate.format(date) }, relativeTime(date));
    foot.append(time);
  }
  body.append(foot);

  card.append(body);
  return card;
}

function renderArticles() {
  const container = $("#articles");
  masonryObserver.disconnect();
  container.replaceChildren();

  if (!state.articles.length) {
    const empty = el("div", { className: "empty" });
    empty.append(
      el("h2", {}, "Aucun article pour l'instant"),
      el("p", {}, "Actualisez les flux pour récupérer les derniers articles de vos sources."),
    );
    const btn = el("button", { type: "button", className: "primary-btn" }, "Actualiser les flux");
    btn.addEventListener("click", refresh);
    empty.append(btn);
    container.append(empty);
    return;
  }

  const visible = state.filter ? state.articles.filter((a) => a.feed_category === state.filter) : state.articles;
  visible.forEach((a, i) => {
    const card = renderCard(a);
    card.style.setProperty("--i", i); // décalage de l'animation d'entrée
    container.append(card);
    masonryObserver.observe(card);
  });
}

// --- Pop-up de lecture -------------------------------------------------------------

const reader = $("#reader");
let readerArticleId = null;

function openReader(a) {
  readerArticleId = a.id;
  const img = reader.querySelector(".reader-img");
  img.hidden = !a.image_url;
  img.src = a.image_url || "";
  img.onerror = () => { img.hidden = true; };

  const cat = reader.querySelector(".reader-cat");
  cat.textContent = a.feed_category || "";
  cat.hidden = !a.feed_category;
  reader.style.setProperty("--c", colorOf(a.feed_category));

  reader.querySelector("h2").textContent = a.title;
  const date = parseUtc(a.published_at);
  reader.querySelector(".reader-meta").textContent = [a.feed_title, date && fullDate.format(date)].filter(Boolean).join(" · ");
  const summary = reader.querySelector(".reader-summary");
  summary.textContent = a.summary || "";
  summary.hidden = !a.summary;
  const content = reader.querySelector(".reader-content");
  content.replaceChildren();
  content.hidden = true;
  const link = reader.querySelector(".reader-link");
  link.href = a.link || "#";
  link.textContent = a.has_content ? "Voir sur le site" : "Lire l'article";
  link.classList.toggle("is-secondary", a.has_content);

  reader.showModal();
  reader.scrollTop = 0;
  if (a.has_content) loadReaderContent(a.id, summary, content);
}

// Le texte complet est chargé à l'ouverture (il ne pèse rien sur la liste des cartes).
// Le HTML est déjà nettoyé par le serveur (app/services/sanitize.py).
async function loadReaderContent(id, summary, content) {
  let html = null;
  try {
    html = (await Api.articleContent(id)).content;
  } catch {
    return; // on garde le résumé
  }
  if (!html || readerArticleId !== id) return;
  content.innerHTML = html;
  content.hidden = false;
  summary.hidden = true;
}

// --- Chargement --------------------------------------------------------------------

async function loadAll() {
  try {
    const [feeds, articles] = await Promise.all([Api.listFeeds(), Api.listArticles()]);
    $("#server-error").hidden = true;
    state.feeds = feeds;
    state.articles = articles;
    updateCategoryColors();
    renderFilters();
    renderArticles();
    renderFeeds();
  } catch {
    $("#server-error").hidden = false;
  }
}

let refreshing = false;

async function refresh() {
  if (refreshing) return;
  refreshing = true;
  const btn = $("#refresh-btn");
  const status = $("#refresh-status");
  btn.disabled = true;
  btn.classList.add("is-spinning");
  status.classList.remove("is-error");
  status.textContent = "Actualisation…";
  try {
    const report = await Api.refresh();
    const added = report.reduce((n, r) => n + r.new_articles, 0);
    const errors = report.filter((r) => r.error).length;
    await loadAll();
    let text = added === 0 ? "Rien de nouveau" : added === 1 ? "1 nouvel article" : `${added} nouveaux articles`;
    if (errors) {
      text += errors === 1 ? ", 1 source en erreur" : `, ${errors} sources en erreur`;
      status.classList.add("is-error");
    }
    status.textContent = `${text} (${clock.format(new Date())})`;
  } catch (err) {
    status.textContent = err.message;
    status.classList.add("is-error");
  } finally {
    btn.disabled = false;
    btn.classList.remove("is-spinning");
    refreshing = false;
  }
}

$("#refresh-btn").addEventListener("click", refresh);

// --- Panneau Sources -----------------------------------------------------------------

const drawer = $("#sources");

$("#sources-btn").addEventListener("click", () => drawer.showModal());

// Fermeture des fenêtres : bouton croix ou clic sur le fond assombri (Échap est natif).
for (const dialog of [drawer, reader]) {
  dialog.querySelector("[data-close]").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (e) => {
    if (e.target !== dialog) return;
    const r = dialog.getBoundingClientRect();
    const inside = e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
    if (!inside) dialog.close();
  });
}

function renderFeeds() {
  const list = $("#feed-list");
  list.replaceChildren();

  const datalist = $("#category-list");
  datalist.replaceChildren(...[...state.categoryColors.keys()].map((c) => el("option", { value: c })));

  if (!state.feeds.length) {
    list.append(el("li", { className: "feed-meta" }, "Aucune source. Ajoutez un flux RSS ci-dessus."));
    return;
  }

  for (const feed of state.feeds) {
    const li = el("li");
    li.style.setProperty("--c", colorOf(feed.category));

    const info = el("div", { className: "feed-info" });
    info.append(el("span", { className: "feed-name", title: feed.url }, feed.title || feed.url));
    const meta = el("span", { className: "feed-meta" });
    if (feed.category) meta.append(el("span", { className: "cat" }, feed.category));
    if (!feed.enabled) meta.append(el("span", {}, "En pause"));
    if (feed.last_error) meta.append(el("span", { className: "err", title: feed.last_error }, "Erreur au dernier téléchargement"));
    info.append(meta);
    li.append(info);

    if (feed.from_config) {
      li.append(el("span", { className: "feed-origin" }, "feeds.toml"));
    } else {
      const btn = el("button", { type: "button", className: "link-btn" }, "Supprimer");
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        try {
          await Api.deleteFeed(feed.id);
          await loadAll();
        } catch (err) {
          btn.disabled = false;
          showFeedError(err.message);
        }
      });
      li.append(btn);
    }
    list.append(li);
  }
}

function showFeedError(message) {
  const error = $("#feed-error");
  error.textContent = message;
  error.hidden = !message;
}

$("#feed-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const url = $("#feed-url");
  const category = $("#feed-category");
  showFeedError("");
  try {
    await Api.addFeed(url.value.trim(), category.value.trim());
    url.value = "";
    category.value = "";
    await loadAll();
    refresh(); // récupère tout de suite les articles du nouveau flux
  } catch (err) {
    showFeedError(err.message);
  }
});

// --- Démarrage -------------------------------------------------------------------------

loadAll();
// Le serveur actualise les flux de lui-même : on recharge la liste régulièrement.
setInterval(() => {
  if (!document.hidden && !refreshing) loadAll();
}, 5 * 60 * 1000);
