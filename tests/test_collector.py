from pathlib import Path

import pytest

from app.services import collector

FIXTURES = Path(__file__).parent / "fixtures"


def parse(name):
    return collector.parse_feed((FIXTURES / name).read_bytes(), base_url="https://example.com/feed")


def test_media_content_image_and_cleaning():
    [a] = parse("media_content.xml")
    assert a["title"] == "Faille critique & correctif"
    assert a["summary"] == "Un correctif est disponible."
    assert a["image_url"] == "https://cdn.example.com/faille.png"
    assert a["published_at"] == "2026-12-18 15:54:00"
    assert a["guid"] == "https://example.com/faille"


def test_enclosure_image_and_timezone():
    [a] = parse("enclosure.xml")
    assert a["image_url"] == "https://cdn.example.com/jeu.jpg"
    assert a["published_at"] == "2026-12-19 15:09:22"  # converti en UTC
    assert a["guid"] == "https://example.com/jeu"  # pas de <guid> : on prend le lien


def test_img_in_content_relative_url_and_no_image():
    first, second = parse("img_in_content.xml")
    assert first["image_url"] == "https://example.com/images/outil.jpg"
    assert second["image_url"] is None


def test_long_summary_is_truncated():
    entry = {"title": "t", "link": "https://e.com/a", "summary": "mot " * 300}
    a = collector.parse_entry(entry)
    assert len(a["summary"]) <= collector.SUMMARY_MAX_CHARS + 1
    assert a["summary"].endswith("…")


def test_unreadable_feed_raises():
    with pytest.raises(collector.FetchError):
        collector.parse_feed(b"<html>pas un flux")
