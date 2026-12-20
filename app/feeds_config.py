"""Lecture du fichier de configuration des flux (feeds.toml)."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

from app import config


DEFAULT_RETENTION_DAYS = 7


class FeedsConfigError(Exception):
    """Fichier de configuration des flux absent ou invalide."""


@dataclass(frozen=True)
class FeedConfig:
    url: str
    title: str | None = None
    category: str | None = None
    enabled: bool = True


@dataclass(frozen=True)
class FeedsSettings:
    feeds: list[FeedConfig]
    refresh_minutes: int = 30
    # Les articles plus vieux que ça sont supprimés (sauf archivés). 0 = jamais.
    retention_days: int = DEFAULT_RETENTION_DAYS


def load_feeds_config(path: Path | None = None) -> FeedsSettings:
    path = path or config.FEEDS_FILE
    if not path.exists():
        return FeedsSettings(feeds=[], refresh_minutes=0)
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise FeedsConfigError(f"{path.name} invalide : {e}") from e

    refresh = data.get("refresh_minutes", 30)
    if not isinstance(refresh, int) or refresh < 0:
        raise FeedsConfigError("refresh_minutes doit être un entier >= 0.")

    retention = data.get("retention_days", DEFAULT_RETENTION_DAYS)
    if not isinstance(retention, int) or isinstance(retention, bool) or retention < 0:
        raise FeedsConfigError("retention_days doit être un entier >= 0.")

    feeds: list[FeedConfig] = []
    seen: set[str] = set()
    for i, raw in enumerate(data.get("feeds", []), start=1):
        url = raw.get("url") if isinstance(raw, dict) else None
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            raise FeedsConfigError(f"Flux n°{i} : 'url' manquante ou invalide.")
        if url in seen:
            raise FeedsConfigError(f"Flux n°{i} : l'URL {url} est en double.")
        seen.add(url)
        feeds.append(
            FeedConfig(
                url=url,
                title=raw.get("title"),
                category=raw.get("category"),
                enabled=bool(raw.get("enabled", True)),
            )
        )
    return FeedsSettings(feeds=feeds, refresh_minutes=refresh, retention_days=retention)
