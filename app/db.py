"""Accès à la base SQLite locale."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS feeds (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    url         TEXT NOT NULL UNIQUE,
    title       TEXT,
    category    TEXT,
    enabled     INTEGER NOT NULL DEFAULT 1,
    from_config INTEGER NOT NULL DEFAULT 0,
    last_fetched_at TEXT,
    last_error  TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS articles (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    feed_id       INTEGER NOT NULL REFERENCES feeds(id) ON DELETE CASCADE,
    guid          TEXT NOT NULL,
    title         TEXT NOT NULL,
    link          TEXT,
    summary       TEXT,
    content       TEXT,
    image_url     TEXT,
    published_at  TEXT,
    fetched_at    TEXT NOT NULL DEFAULT (datetime('now')),
    archived_at   TEXT,
    UNIQUE (feed_id, guid)
);

-- Articles sans date déjà supprimés par la rétention : on ne les réimporte pas
-- tant qu'ils restent dans le flux (les articles datés sont filtrés par leur date).
CREATE TABLE IF NOT EXISTS purged (
    feed_id    INTEGER NOT NULL REFERENCES feeds(id) ON DELETE CASCADE,
    guid       TEXT NOT NULL,
    purged_at  TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (feed_id, guid)
);

CREATE INDEX IF NOT EXISTS idx_articles_published ON articles(published_at DESC);
"""


def _db_path() -> Path:
    return config.DB_PATH


@contextmanager
def get_connection():
    """Ouvre une connexion, valide en fin de bloc, annule en cas d'erreur."""
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# Colonnes ajoutées après la première version : ajoutées aux bases existantes.
_MIGRATIONS = {
    "feeds": {
        "category": "TEXT",
        "from_config": "INTEGER NOT NULL DEFAULT 0",
        "last_fetched_at": "TEXT",
        "last_error": "TEXT",
    },
    "articles": {
        "content": "TEXT",
        "archived_at": "TEXT",
    },
}


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(SCHEMA)
        for table, columns in _MIGRATIONS.items():
            existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
            for name, ddl in columns.items():
                if name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
