// Petit client pour l'API locale.
const Api = {
  async request(path, options = {}) {
    const res = await fetch(`/api${path}`, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(typeof body.detail === "string" ? body.detail : `Erreur ${res.status}`);
    }
    return res.status === 204 ? null : res.json();
  },
  health: () => Api.request("/health"),
  listFeeds: () => Api.request("/feeds"),
  addFeed: (url, category) =>
    Api.request("/feeds", { method: "POST", body: JSON.stringify({ url, category: category || null }) }),
  deleteFeed: (id) => Api.request(`/feeds/${id}`, { method: "DELETE" }),
  listArticles: (limit = 200) => Api.request(`/articles?limit=${limit}`),
  listArchives: () => Api.request("/articles?archived=true&limit=500"),
  setArchived: (id, archived) => Api.request(`/articles/${id}/archive`, { method: archived ? "PUT" : "DELETE" }),
  articleContent: (id) => Api.request(`/articles/${id}/content`),
  refresh: () => Api.request("/refresh", { method: "POST" }),
};
