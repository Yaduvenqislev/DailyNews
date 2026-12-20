import sqlite3
from pathlib import Path

from app import config, db
from app.services import collector
from app.services import feeds as feed_service

FIXTURES = Path(__file__).parent / "fixtures"

CONF = """
refresh_minutes = 0
retention_days = 0  # les fixtures ont des dates fixes : pas de suppression ici

[[feeds]]
title = "Cyber"
url = "https://example.com/cyber.xml"
category = "CyberSécurité"

[[feeds]]
title = "JV"
url = "https://example.com/jv.xml"
category = "Jeux-Vidéos"
"""


def fake_fetch(url):
    if url.endswith("cyber.xml"):
        return collector.parse_feed((FIXTURES / "media_content.xml").read_bytes())
    if url.endswith("jv.xml"):
        return collector.parse_feed((FIXTURES / "enclosure.xml").read_bytes())
    raise collector.FetchError("404")


def test_config_feeds_are_synced(client):
    config.FEEDS_FILE.write_text(CONF, encoding="utf-8")
    feed_service.sync_feeds_from_config()
    feeds = client.get("/api/feeds").json()
    assert [(f["title"], f["category"], f["from_config"]) for f in feeds] == [
        ("Cyber", "CyberSécurité", True),
        ("JV", "Jeux-Vidéos", True),
    ]

    # Un flux ajouté à la main survit à la resynchro, un flux retiré du fichier disparaît.
    client.post("/api/feeds", json={"url": "https://example.com/manuel.xml"})
    config.FEEDS_FILE.write_text(CONF.split("[[feeds]]\ntitle = \"JV\"")[0], encoding="utf-8")
    feed_service.sync_feeds_from_config()
    urls = [f["url"] for f in client.get("/api/feeds").json()]
    assert urls == ["https://example.com/cyber.xml", "https://example.com/manuel.xml"]


def test_refresh_endpoint_collects_articles(client, monkeypatch):
    monkeypatch.setattr(collector, "fetch_feed", fake_fetch)
    config.FEEDS_FILE.write_text(CONF, encoding="utf-8")
    client.post("/api/feeds", json={"url": "https://example.com/casse.xml"})

    report = client.post("/api/refresh").json()
    by_title = {r["title"]: r for r in report}
    assert by_title["Cyber"]["new_articles"] == 1
    assert by_title["JV"]["new_articles"] == 1
    assert by_title["https://example.com/casse.xml"]["error"] == "404"

    articles = client.get("/api/articles").json()
    assert [a["feed_category"] for a in articles] == ["Jeux-Vidéos", "CyberSécurité"]
    assert all(a["image_url"] for a in articles)

    # Deuxième passage : pas de doublon.
    assert all(r["new_articles"] == 0 for r in client.post("/api/refresh").json())
    assert len(client.get("/api/articles?category=IA").json()) == 0
    assert len(client.get("/api/articles?category=CyberSécurité").json()) == 1

    broken = next(f for f in client.get("/api/feeds").json() if f["url"].endswith("casse.xml"))
    assert broken["last_error"] == "404" and broken["last_fetched_at"]


def test_invalid_config_keeps_previous_feeds(client, monkeypatch):
    monkeypatch.setattr(collector, "fetch_feed", fake_fetch)
    config.FEEDS_FILE.write_text(CONF, encoding="utf-8")
    feed_service.sync_feeds_from_config()
    config.FEEDS_FILE.write_text("[[feeds]\nurl = ", encoding="utf-8")
    feed_service.refresh_all()
    assert len(client.get("/api/feeds").json()) == 2


def test_migration_adds_new_columns():
    path = config.DB_PATH
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE feeds (id INTEGER PRIMARY KEY, url TEXT UNIQUE, title TEXT,"
        " enabled INTEGER DEFAULT 1, created_at TEXT DEFAULT (datetime('now')))"
    )
    conn.execute("INSERT INTO feeds (url) VALUES ('https://old.example.com/rss')")
    conn.commit()
    conn.close()

    db.init_db()
    [feed] = feed_service.list_feeds()
    assert feed["category"] is None and feed["from_config"] is False


def test_repo_feeds_file_is_valid():
    from app.feeds_config import load_feeds_config

    settings = load_feeds_config(Path(__file__).parent.parent / "feeds.toml")
    assert {f.category for f in settings.feeds} == {
        "CyberSécurité", "IA", "Tech", "Jeux-Vidéos", "Ferroviaire", "Musique", "Anime",
    }
