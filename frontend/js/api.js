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
  addFeed: (url) => Api.request("/feeds", { method: "POST", body: JSON.stringify({ url }) }),
  deleteFeed: (id) => Api.request(`/feeds/${id}`, { method: "DELETE" }),
  listArticles: () => Api.request("/articles"),
  refresh: () => Api.request("/refresh", { method: "POST" }),
};
