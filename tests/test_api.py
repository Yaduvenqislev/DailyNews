def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_feed_crud(client):
    assert client.get("/api/feeds").json() == []

    r = client.post("/api/feeds", json={"url": "https://example.com/rss.xml"})
    assert r.status_code == 201
    feed = r.json()
    assert feed["url"] == "https://example.com/rss.xml"
    assert feed["enabled"] is True

    dup = client.post("/api/feeds", json={"url": "https://example.com/rss.xml"})
    assert dup.status_code == 409

    assert len(client.get("/api/feeds").json()) == 1
    assert client.delete(f"/api/feeds/{feed['id']}").status_code == 204
    assert client.delete(f"/api/feeds/{feed['id']}").status_code == 404


def test_invalid_feed_url(client):
    assert client.post("/api/feeds", json={"url": "pas-une-url"}).status_code == 422


def test_articles_empty(client):
    assert client.get("/api/articles").json() == []


def test_frontend_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Daily News" in r.text


def test_frontend_files_revalidated(client):
    """Le navigateur doit toujours redemander le front, pour voir les mises à jour."""
    for path in ("/", "/js/app.js", "/css/style.css"):
        assert client.get(path).headers["cache-control"] == "no-cache"
