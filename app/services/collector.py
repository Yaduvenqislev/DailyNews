"""Téléchargement et lecture des flux RSS / Atom.

Ce module ne touche pas à la base : il transforme un flux en liste d'articles
prêts à être enregistrés (voir app/services/feeds.py).
"""

import calendar
import hashlib
import html
import re
from datetime import datetime, timezone
from urllib.parse import urljoin

import feedparser
import httpx

from app import __version__, config
from app.services.sanitize import sanitize_html

USER_AGENT = f"DailyNews/{__version__} (lecteur RSS local)"
SUMMARY_MAX_CHARS = 400
# Sans <content:encoded>, une description plus longue que ça est l'article complet.
FULL_DESCRIPTION_MIN_CHARS = 1000

_IMG_SRC = re.compile(r"<img\b[^>]*?\bsrc\s*=\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"\s+")
_IMAGE_EXT = re.compile(r"\.(jpe?g|png|gif|webp|avif)(\?|$)", re.IGNORECASE)


class FetchError(Exception):
    """Le flux n'a pas pu être téléchargé ou lu."""


def fetch_feed(url: str) -> list[dict]:
    """Télécharge un flux et renvoie ses articles normalisés."""
    try:
        resp = httpx.get(
            url,
            timeout=config.FETCH_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        )
        resp.raise_for_status()
    except httpx.HTTPError as e:
        raise FetchError(f"Téléchargement impossible : {e}") from e
    return parse_feed(resp.content, base_url=str(resp.url))


def parse_feed(content: bytes | str, base_url: str = "") -> list[dict]:
    parsed = feedparser.parse(content)
    if parsed.bozo and not parsed.entries:
        raise FetchError(f"Flux illisible : {parsed.get('bozo_exception')}")
    articles = []
    for entry in parsed.entries:
        article = parse_entry(entry, base_url)
        if article:
            articles.append(article)
    return articles


def parse_entry(entry, base_url: str = "") -> dict | None:
    title = _clean_text(entry.get("title", ""))
    link = entry.get("link")
    if not title and not link:
        return None
    link = urljoin(base_url, link) if link else None
    guid = entry.get("id") or link or hashlib.sha1(title.encode()).hexdigest()
    image_url = extract_image(entry, link or base_url)
    return {
        "guid": guid,
        "title": title or link,
        "link": link,
        "summary": _summary(entry),
        "image_url": image_url,
        "content": extract_content(entry, link or base_url, image_url),
        "published_at": _published(entry),
    }


def extract_content(entry, base_url: str = "", image_url: str | None = None) -> str | None:
    """Texte complet de l'article (HTML nettoyé), quand le flux le fournit.

    On prend <content:encoded> / <content> en priorité, sinon la description
    si elle est assez longue pour être l'article entier. Renvoie None quand le
    flux ne donne qu'un résumé : la pop-up affiche alors le résumé.
    """
    raw = max((b.get("value", "") for b in entry.get("content", [])), key=len, default="")
    summary_len = len(_clean_text(entry.get("summary", "")))
    if not raw:
        if summary_len < FULL_DESCRIPTION_MIN_CHARS:
            return None
        raw, summary_len = entry["summary"], 0
    content = sanitize_html(raw, base_url, skip_image=image_url)
    # Un contenu qui ne dit rien de plus que la description n'apporte rien.
    if len(_clean_text(content)) <= summary_len:
        return None
    return content


def extract_image(entry, base_url: str = "") -> str | None:
    """Cherche l'image illustrative d'un article, du plus fiable au moins fiable."""
    candidates: list[str | None] = []

    # <media:content> (Media RSS)
    for m in entry.get("media_content", []):
        if _looks_like_image(m.get("url"), m.get("type"), m.get("medium")):
            candidates.append(m.get("url"))
    # <media:thumbnail>
    candidates += [t.get("url") for t in entry.get("media_thumbnail", [])]
    # <enclosure type="image/..."> (feedparser les range dans links et enclosures)
    for e in entry.get("enclosures", []) + entry.get("links", []):
        if e.get("rel", "enclosure") == "enclosure" and _looks_like_image(
            e.get("href"), e.get("type")
        ):
            candidates.append(e.get("href"))
    # Première <img> du contenu HTML
    for block in entry.get("content", []):
        candidates += _IMG_SRC.findall(block.get("value", ""))
    candidates += _IMG_SRC.findall(entry.get("summary", ""))

    for url in candidates:
        if url:
            url = urljoin(base_url, html.unescape(url.strip()))
            if url.startswith(("http://", "https://")):
                return url
    return None


def _looks_like_image(url, mime=None, medium=None) -> bool:
    if medium:
        return medium == "image"
    if mime:
        return mime.startswith("image/")
    return bool(url and _IMAGE_EXT.search(url))


def _clean_text(value: str) -> str:
    return _SPACES.sub(" ", html.unescape(_TAG.sub(" ", value or ""))).strip()


def _summary(entry) -> str | None:
    text = _clean_text(entry.get("summary", ""))
    if not text:
        return None
    if len(text) > SUMMARY_MAX_CHARS:
        text = text[:SUMMARY_MAX_CHARS].rsplit(" ", 1)[0] + "…"
    return text


def _published(entry) -> str | None:
    """Date UTC au même format que SQLite (AAAA-MM-JJ HH:MM:SS) pour trier."""
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    dt = datetime.fromtimestamp(calendar.timegm(parsed), tz=timezone.utc)
    return dt.strftime("%Y-%m-%d %H:%M:%S")
