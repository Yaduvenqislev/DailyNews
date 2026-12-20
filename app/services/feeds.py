"""Gestion des flux et des articles en base, et collecte des flux RSS."""

import logging
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from app.db import get_connection
from app.feeds_config import (
    DEFAULT_RETENTION_DAYS,
    FeedsConfigError,
    FeedsSettings,
    load_feeds_config,
)
from app.services import collector

log = logging.getLogger("daily_news.feeds")

# Une seule actualisation à la fois (tâche périodique + bouton « Actualiser »).
_refresh_lock = threading.Lock()

# Durée de conservation des articles, relue dans feeds.toml à chaque synchro.
_retention_days = DEFAULT_RETENTION_DAYS
# Les « pierres tombales » des articles sans date sont oubliées après ce délai.
PURGED_MEMORY_DAYS = 30


# --- Flux ---------------------------------------------------------------------


def list_feeds() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM feeds ORDER BY id").fetchall()
    return [_feed_row(r) for r in rows]


def add_feed(url: str, title: str | None = None, category: str | None = None) -> dict | None:
    """Ajoute un flux à la main. Renvoie None si l'URL existe déjà."""
    try:
        with get_connection() as conn:
            cur = conn.execute(
                "INSERT INTO feeds (url, title, category) VALUES (?, ?, ?)",
                (url, title, category),
            )
            row = conn.execute(
                "SELECT * FROM feeds WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
    except sqlite3.IntegrityError:
        return None
    return _feed_row(row)


def delete_feed(feed_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM feeds WHERE id = ?", (feed_id,))
    return cur.rowcount > 0


def sync_feeds_from_config(settings: FeedsSettings | None = None) -> FeedsSettings:
    """Aligne la table feeds sur feeds.toml.

    - les flux du fichier sont créés ou mis à jour (titre, thème, actif) ;
    - les flux venus du fichier qui n'y sont plus sont supprimés ;
    - les flux ajoutés à la main via l'API ne sont pas touchés.
    """
    global _retention_days
    settings = settings or load_feeds_config()
    _retention_days = settings.retention_days
    urls = [f.url for f in settings.feeds]
    with get_connection() as conn:
        for f in settings.feeds:
            conn.execute(
                """
                INSERT INTO feeds (url, title, category, enabled, from_config)
                VALUES (?, ?, ?, ?, 1)
                ON CONFLICT(url) DO UPDATE SET
                    title = excluded.title,
                    category = excluded.category,
                    enabled = excluded.enabled,
                    from_config = 1
                """,
                (f.url, f.title, f.category, int(f.enabled)),
            )
        placeholders = ",".join("?" * len(urls)) or "NULL"
        conn.execute(
            f"DELETE FROM feeds WHERE from_config = 1 AND url NOT IN ({placeholders})",
            urls,
        )
    return settings


# --- Collecte -----------------------------------------------------------------


def refresh_all(max_workers: int = 4) -> list[dict]:
    """Relit feeds.toml puis télécharge tous les flux actifs.

    Renvoie un bilan par flux : {feed_id, title, new_articles, error}.
    """
    with _refresh_lock:
        try:
            sync_feeds_from_config()
        except FeedsConfigError as e:
            # On garde la dernière configuration valide connue.
            log.error("Configuration des flux ignorée : %s", e)

        feeds = [f for f in list_feeds() if f["enabled"]]
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            results = list(pool.map(_fetch_safe, feeds))

        cutoff = retention_cutoff()
        report = []
        for feed, (articles, error) in zip(feeds, results):
            new = 0 if error else save_articles(feed["id"], articles, cutoff)
            _set_fetch_status(feed["id"], error)
            report.append(
                {
                    "feed_id": feed["id"],
                    "title": feed["title"] or feed["url"],
                    "new_articles": new,
                    "error": error,
                }
            )
            if error:
                log.warning("Flux %s : %s", feed["url"], error)
            else:
                log.info("Flux %s : %d nouvel(s) article(s)", feed["url"], new)
        purged = purge_old_articles(cutoff)
        if purged:
            log.info("%d article(s) de plus de %d jours supprimé(s)", purged, _retention_days)
        return report


def save_articles(feed_id: int, articles: list[dict], cutoff: str | None = None) -> int:
    """Enregistre les articles d'un flux et renvoie le nombre de nouveaux.

    Les articles publiés avant `cutoff` (trop vieux pour être gardés) et ceux
    déjà supprimés par la rétention sont ignorés.
    """
    new = 0
    with get_connection() as conn:
        purged = {
            r["guid"]
            for r in conn.execute("SELECT guid FROM purged WHERE feed_id = ?", (feed_id,))
        }
        for a in articles:
            if a["guid"] in purged:
                continue
            if cutoff and a["published_at"] and a["published_at"] < cutoff:
                # Déjà en base (ex. archivé) : on le laisse tel quel.
                continue
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO articles
                    (feed_id, guid, title, link, summary, content, image_url, published_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    feed_id,
                    a["guid"],
                    a["title"],
                    a["link"],
                    a["summary"],
                    a.get("content"),
                    a["image_url"],
                    a["published_at"],
                ),
            )
            new += cur.rowcount
            if not cur.rowcount and a.get("content"):
                # Article déjà connu (ex. enregistré avant cette fonctionnalité).
                conn.execute(
                    "UPDATE articles SET content = ? WHERE feed_id = ? AND guid = ?",
                    (a["content"], feed_id, a["guid"]),
                )
    return new


def retention_cutoff(days: int | None = None, now: datetime | None = None) -> str | None:
    """Date limite (UTC, format SQLite) avant laquelle un article est trop vieux.

    None quand la rétention est désactivée (retention_days = 0).
    """
    days = _retention_days if days is None else days
    if days <= 0:
        return None
    now = now or datetime.now(timezone.utc)
    return (now - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


def purge_old_articles(cutoff: str | None = None) -> int:
    """Supprime les articles plus vieux que `cutoff`, sauf les archivés.

    Renvoie le nombre d'articles supprimés.
    """
    if cutoff is None:
        cutoff = retention_cutoff()
    if cutoff is None:
        return 0
    old = "archived_at IS NULL AND COALESCE(published_at, fetched_at) < ?"
    with get_connection() as conn:
        # Les articles sans date seraient réimportés comme neufs : on s'en souvient.
        conn.execute(
            f"""
            INSERT OR IGNORE INTO purged (feed_id, guid)
            SELECT feed_id, guid FROM articles WHERE published_at IS NULL AND {old}
            """,
            (cutoff,),
        )
        cur = conn.execute(f"DELETE FROM articles WHERE {old}", (cutoff,))
        conn.execute(
            "DELETE FROM purged WHERE purged_at < datetime('now', ?)",
            (f"-{PURGED_MEMORY_DAYS} days",),
        )
    return cur.rowcount


def _fetch_safe(feed: dict) -> tuple[list[dict], str | None]:
    try:
        return collector.fetch_feed(feed["url"]), None
    except collector.FetchError as e:
        return [], str(e)
    except Exception as e:  # un flux cassé ne doit pas bloquer les autres
        log.exception("Erreur inattendue sur %s", feed["url"])
        return [], f"Erreur inattendue : {e}"


def _set_fetch_status(feed_id: int, error: str | None) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE feeds SET last_fetched_at = datetime('now'), last_error = ? WHERE id = ?",
            (error, feed_id),
        )


# --- Articles -----------------------------------------------------------------


def list_articles(
    limit: int = 50, category: str | None = None, archived: bool = False
) -> list[dict]:
    """Articles récents (dans la durée de conservation), ou seulement les archivés."""
    query = """
        SELECT a.id, a.feed_id, a.title, a.link, a.summary, a.image_url, a.published_at,
               a.content IS NOT NULL AS has_content,
               a.archived_at IS NOT NULL AS archived,
               f.title AS feed_title, f.category AS feed_category
        FROM articles a JOIN feeds f ON f.id = a.feed_id
    """
    params: list = []
    if archived:
        # Les archives restent visibles même si leur flux est en pause.
        query += " WHERE a.archived_at IS NOT NULL"
    else:
        query += " WHERE f.enabled = 1"
        cutoff = retention_cutoff()
        if cutoff:
            # Un article archivé ancien n'apparaît plus que dans les archives.
            query += " AND COALESCE(a.published_at, a.fetched_at) >= ?"
            params.append(cutoff)
    if category:
        query += " AND f.category = ?"
        params.append(category)
    query += " ORDER BY COALESCE(a.published_at, a.fetched_at) DESC LIMIT ?"
    params.append(limit)
    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [
        {**dict(r), "has_content": bool(r["has_content"]), "archived": bool(r["archived"])}
        for r in rows
    ]


def set_archived(article_id: int, archived: bool) -> bool:
    """Archive (garde indéfiniment) ou désarchive un article. False s'il n'existe pas."""
    with get_connection() as conn:
        cur = conn.execute(
            "UPDATE articles SET archived_at = "
            + ("COALESCE(archived_at, datetime('now'))" if archived else "NULL")
            + " WHERE id = ?",
            (article_id,),
        )
    return cur.rowcount > 0


def get_article_content(article_id: int) -> str | None:
    """Texte complet d'un article ; chaîne vide si le flux n'en donne pas."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT content FROM articles WHERE id = ?", (article_id,)
        ).fetchone()
    if row is None:
        return None
    return row["content"] or ""


def _feed_row(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["enabled"] = bool(d["enabled"])
    d["from_config"] = bool(d["from_config"])
    return d
