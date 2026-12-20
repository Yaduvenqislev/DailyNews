"""Nettoyage du HTML des articles, avec la seule bibliothèque standard.

Le contenu vient de sites tiers : on ne garde qu'une liste blanche de balises
et d'attributs, on retire scripts, iframes, styles et gestionnaires on*, et on
n'accepte que des liens http(s).
"""

from html import escape
from html.parser import HTMLParser
from urllib.parse import urljoin

# Balises conservées, avec leurs attributs autorisés.
ALLOWED = {
    "p": (), "br": (), "hr": (),
    "h2": (), "h3": (), "h4": (), "h5": (), "h6": (),
    "strong": (), "b": (), "em": (), "i": (), "u": (), "s": (), "small": (),
    "sub": (), "sup": (), "mark": (), "code": (), "pre": (), "kbd": (),
    "blockquote": (), "q": (), "cite": (),
    "ul": (), "ol": (), "li": (), "dl": (), "dt": (), "dd": (),
    "a": ("href", "title"),
    "img": ("src", "alt", "title", "width", "height"),
    "figure": (), "figcaption": (),
    "table": (), "thead": (), "tbody": (), "tfoot": (), "tr": (),
    "th": ("colspan", "rowspan"), "td": ("colspan", "rowspan"),
}
# h1 devient h2 : le titre de la pop-up est déjà le seul h1/h2 principal.
RENAMED = {"h1": "h2"}
# Balises supprimées avec tout leur contenu.
DROPPED = {"script", "style", "iframe", "object", "embed", "noscript", "template",
           "svg", "math", "form", "button", "input", "select", "textarea", "head", "title"}
VOID = {"br", "hr", "img"}
URL_ATTRS = {"href", "src"}


class _Sanitizer(HTMLParser):
    def __init__(self, base_url: str, skip_image: str | None):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.skip_image = skip_image
        self.out: list[str] = []
        self.open: list[str] = []
        self.dropping = 0  # profondeur dans une balise supprimée

    def handle_starttag(self, tag, attrs):
        if tag in DROPPED:
            if tag not in VOID:
                self.dropping += 1
            return
        if self.dropping:
            return
        tag = RENAMED.get(tag, tag)
        if tag not in ALLOWED:
            return
        kept = []
        for name, value in attrs:
            if name not in ALLOWED[tag] or value is None:
                continue
            if name in URL_ATTRS:
                value = _safe_url(value, self.base_url)
                if not value:
                    continue
            kept.append((name, value))
        attrs = dict(kept)
        if tag == "img":
            # Sans source, ou déjà affichée en tête de la pop-up : on l'ignore.
            if "src" not in attrs:
                return
            if attrs["src"] == self.skip_image:
                self.skip_image = None
                return
            kept.append(("loading", "lazy"))
        if tag == "a" and "href" in attrs:
            kept += [("target", "_blank"), ("rel", "noopener noreferrer")]
        self.out.append(
            "<" + tag + "".join(f' {n}="{escape(v)}"' for n, v in kept) + ">"
        )
        if tag not in VOID:
            self.open.append(tag)

    def handle_endtag(self, tag):
        if tag in DROPPED:
            self.dropping = max(0, self.dropping - 1)
            return
        if self.dropping:
            return
        tag = RENAMED.get(tag, tag)
        if tag in VOID or tag not in self.open:
            return
        # Ferme aussi les balises restées ouvertes à l'intérieur.
        while self.open:
            last = self.open.pop()
            self.out.append(f"</{last}>")
            if last == tag:
                break

    def handle_data(self, data):
        if not self.dropping:
            self.out.append(escape(data, quote=False))

    def result(self) -> str:
        self.close()
        return "".join(self.out) + "".join(f"</{t}>" for t in reversed(self.open))


def _safe_url(value: str, base_url: str) -> str | None:
    url = urljoin(base_url, value.strip())
    return url if url.startswith(("http://", "https://")) else None


def sanitize_html(raw: str, base_url: str = "", skip_image: str | None = None) -> str:
    """Renvoie un HTML sûr à afficher. skip_image : image à ne pas répéter."""
    parser = _Sanitizer(base_url, skip_image)
    parser.feed(raw or "")
    return parser.result().strip()
