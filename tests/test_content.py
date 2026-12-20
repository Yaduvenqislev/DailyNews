from pathlib import Path

from app.services import collector, feeds
from app.services.sanitize import sanitize_html

FIXTURES = Path(__file__).parent / "fixtures"


def test_sanitize_removes_dangerous_markup():
    html = sanitize_html(
        '<p onclick="x()" style="a">Salut <b>toi</b></p>'
        "<script>alert(1)</script><style>p{}</style><iframe src='https://e.com'></iframe>"
        '<a href="javascript:alert(1)">a</a><a href="/b">b</a>'
        '<img src="data:image/png;base64,xx"><img src="x.png" onerror="y()">'
        "<div><span>texte</span></div>",
        base_url="https://site.fr/article",
    )
    assert html == (
        "<p>Salut <b>toi</b></p>"
        "<a>a</a>"
        '<a href="https://site.fr/b" target="_blank" rel="noopener noreferrer">b</a>'
        '<img src="https://site.fr/x.png" loading="lazy">'
        "texte"
    )


def test_sanitize_escapes_text_and_closes_tags():
    assert sanitize_html("<p>1 &lt; 2 <em>ouvert") == "<p>1 &lt; 2 <em>ouvert</em></p>"
    assert sanitize_html('<a href="https://e.com/?a=1&amp;b=&quot;2">x</a>') == (
        '<a href="https://e.com/?a=1&amp;b=&quot;2" target="_blank" rel="noopener noreferrer">x</a>'
    )


def test_full_content_from_feed():
    full, short = collector.parse_feed(
        (FIXTURES / "full_content.xml").read_bytes(), base_url="https://example.com/feed"
    )
    assert full["image_url"] == "https://example.com/img/une.jpg"
    content = full["content"]
    assert "une.jpg" not in content  # déjà affichée en tête de la pop-up
    assert "<h2>Intro</h2>" in content
    assert "script" not in content and "iframe" not in content
    assert "onclick" not in content and "style" not in content and "javascript" not in content
    assert 'href="https://example.com/suite"' in content
    assert "Deuxième paragraphe." in content
    assert short["content"] is None


def test_long_description_counts_as_full_content():
    long_text = "<p>" + "mot " * 400 + "</p>"
    a = collector.parse_entry({"title": "t", "link": "https://e.com/a", "summary": long_text})
    assert a["content"].startswith("<p>mot")
    short = collector.parse_entry({"title": "t", "link": "https://e.com/a", "summary": "<p>court</p>"})
    assert short["content"] is None


def test_content_endpoint(client):
    feed = client.post("/api/feeds", json={"url": "https://example.com/rss.xml"}).json()
    articles = collector.parse_feed((FIXTURES / "full_content.xml").read_bytes())
    feeds.save_articles(feed["id"], articles)

    listed = {a["title"]: a for a in client.get("/api/articles").json()}
    assert "content" not in listed["Article complet"]  # la liste reste légère
    assert listed["Article complet"]["has_content"] is True
    assert listed["Résumé seulement"]["has_content"] is False

    full = client.get(f"/api/articles/{listed['Article complet']['id']}/content").json()
    assert "Deuxième paragraphe." in full["content"]
    short = client.get(f"/api/articles/{listed['Résumé seulement']['id']}/content").json()
    assert short["content"] is None
    assert client.get("/api/articles/9999/content").status_code == 404


def test_known_article_gets_content_on_next_refresh(client):
    feed = client.post("/api/feeds", json={"url": "https://example.com/rss.xml"}).json()
    articles = collector.parse_feed((FIXTURES / "full_content.xml").read_bytes())
    feeds.save_articles(feed["id"], [{**a, "content": None} for a in articles])
    assert not any(a["has_content"] for a in client.get("/api/articles").json())

    assert feeds.save_articles(feed["id"], articles) == 0  # pas compté comme nouveau
    assert any(a["has_content"] for a in client.get("/api/articles").json())
