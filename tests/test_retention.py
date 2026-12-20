"""Suppression des articles trop vieux et archivage."""

from datetime import datetime, timedelta, timezone

import pytest

from app import config, db
from app.feeds_config import FeedsConfigError, load_feeds_config
from app.services import collector
from app.services import feeds as feed_service


def ago(days: float) -> str:
    dt = datetime.now(timezone.utc) - timedelta(days=days)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def article(guid: str, days_old: float | None) -> dict:
    return {
        "guid": guid,
        "title": f"Article {guid}",
        "link": f"https://example.com/{guid}",
        "summary": "Résumé",
        "content": "<p>Texte complet</p>" if guid.startswith("full") else None,
        "image_url": None,
        "published_at": None if days_old is None else ago(days_old),
    }


FEED = [article("full-recent", 1), article("old", 10), article("week", 6.5)]


@pytest.fixture
def feed(client, monkeypatch):
    config.FEEDS_FILE.write_text(
        'refresh_minutes = 0\n[[feeds]]\ntitle = "Test"\nurl = "https://example.com/rss"\n',
        encoding="utf-8",
    )
    feed_service.sync_feeds_from_config()
    entries = list(FEED)
    monkeypatch.setattr(collector, "fetch_feed", lambda url: list(entries))
    return entries


def titles(client, **params):
    return [a["title"] for a in client.get("/api/articles", params=params).json()]


def test_old_articles_are_not_imported(client, feed):
    [r] = client.post("/api/refresh").json()
    assert r["new_articles"] == 2
    assert titles(client) == ["Article full-recent", "Article week"]


def test_old_articles_are_purged_except_archived(client, feed):
    # Enregistrés quand ils étaient récents (ex. avant cette fonctionnalité).
    [f] = feed_service.list_feeds()
    feed_service.save_articles(f["id"], [article("a", 9), article("b", 8), article("c", 2)])
    by_title = {a["title"]: a["id"] for a in client.get("/api/articles?limit=500").json()}
    # Avant la purge, les articles trop vieux sont déjà masqués de la liste.
    assert set(by_title) == {"Article c"}

    with db.get_connection() as conn:
        a_id = conn.execute("SELECT id FROM articles WHERE guid = 'a'").fetchone()["id"]
    assert client.put(f"/api/articles/{a_id}/archive").json() == {"id": a_id, "archived": True}

    client.post("/api/refresh")
    with db.get_connection() as conn:
        guids = {r["guid"] for r in conn.execute("SELECT guid FROM articles")}
    assert guids == {"a", "c", "full-recent", "week"}  # « b » supprimé, « a » archivé gardé

    # L'archivé ancien n'est plus dans le fil, seulement dans les archives.
    assert "Article a" not in titles(client)
    archives = client.get("/api/articles?archived=true").json()
    assert [(a["title"], a["archived"]) for a in archives] == [("Article a", True)]

    # Désarchivé, il est supprimé à la prochaine actualisation et pas réimporté.
    assert client.delete(f"/api/articles/{a_id}/archive").json()["archived"] is False
    client.post("/api/refresh")
    assert client.get("/api/articles?archived=true").json() == []
    with db.get_connection() as conn:
        assert conn.execute("SELECT 1 FROM articles WHERE guid = 'a'").fetchone() is None


def test_undated_purged_article_is_not_reimported(client, feed):
    feed.append(article("sans-date", None))
    client.post("/api/refresh")
    assert "Article sans-date" in titles(client)

    # Vu pour la première fois il y a 8 jours et toujours dans le flux.
    with db.get_connection() as conn:
        conn.execute("UPDATE articles SET fetched_at = ? WHERE guid = 'sans-date'", (ago(8),))
    [r] = client.post("/api/refresh").json()
    assert r["new_articles"] == 0
    assert "Article sans-date" not in titles(client)


def test_recent_archived_article_stays_in_feed(client, feed):
    client.post("/api/refresh")
    [first, *_] = client.get("/api/articles").json()
    assert first["archived"] is False and first["has_content"] is True
    client.put(f"/api/articles/{first['id']}/archive")
    [first, *_] = client.get("/api/articles").json()
    assert first["archived"] is True


def test_archive_unknown_article(client):
    assert client.put("/api/articles/999/archive").status_code == 404
    assert client.delete("/api/articles/999/archive").status_code == 404


def test_retention_is_configurable(client, feed):
    config.FEEDS_FILE.write_text(
        config.FEEDS_FILE.read_text(encoding="utf-8").replace(
            "refresh_minutes = 0", "refresh_minutes = 0\nretention_days = 3"
        ),
        encoding="utf-8",
    )
    client.post("/api/refresh")
    assert titles(client) == ["Article full-recent"]

    # 0 = on garde tout.
    config.FEEDS_FILE.write_text(
        config.FEEDS_FILE.read_text(encoding="utf-8").replace("retention_days = 3", "retention_days = 0"),
        encoding="utf-8",
    )
    client.post("/api/refresh")
    assert titles(client) == ["Article full-recent", "Article week", "Article old"]


def test_invalid_retention(tmp_path):
    path = tmp_path / "f.toml"
    for bad in ("-1", '"7"', "true"):
        path.write_text(f"retention_days = {bad}\n", encoding="utf-8")
        with pytest.raises(FeedsConfigError):
            load_feeds_config(path)
    path.write_text("", encoding="utf-8")
    assert load_feeds_config(path).retention_days == 7
