"""Gestion des flux et des articles en base.

La collecte réelle des flux RSS (téléchargement + parsing avec feedparser)
sera ajoutée à l'étape 2 dans ce module.
"""

import sqlite3

from app.db import get_connection


def list_feeds() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM feeds ORDER BY id").fetchall()
    return [_feed_row(r) for r in rows]


def add_feed(url: str, title: str | None = None) -> dict | None:
    """Ajoute un flux. Renvoie None si l'URL existe déjà."""
    try:
        with get_connection() as conn:
            cur = conn.execute(
                "INSERT INTO feeds (url, title) VALUES (?, ?)", (url, title)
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


def list_articles(limit: int = 50) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT a.*, f.title AS feed_title
            FROM articles a JOIN feeds f ON f.id = a.feed_id
            ORDER BY COALESCE(a.published_at, a.fetched_at) DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def _feed_row(row: sqlite3.Row) -> dict:
    d = dict(row)
    d["enabled"] = bool(d["enabled"])
    return d
