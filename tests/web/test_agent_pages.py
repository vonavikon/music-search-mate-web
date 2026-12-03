"""Static info pages and the agent-readiness content.

What a crawler sees in the raw HTML is checked: /about, /contact, /privacy
are served as static files (StaticFiles(html=True)), the home page carries
a visible text without JS, the JSON-LD of the application and the
organization, the sitemap and llms.txt know the pages, the info pages have
no executable scripts except the site's own infopage.js, the markdown twins
exist and are not empty.
"""
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app

STATIC_DIR = Path(__file__).resolve().parents[2] / "web" / "static"

INFO_PAGES = ("/about", "/author", "/contact", "/privacy")

_SCRIPT_OPEN_RE = re.compile(r"<script\b[^>]*>", re.IGNORECASE)


class _TextExtractor(HTMLParser):
    """The visible text of the HTML: the content of script/style is dropped."""

    def __init__(self):
        super().__init__()
        self._skip = 0
        self.chunks = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.chunks.append(data)


def _visible_text(html):
    parser = _TextExtractor()
    parser.feed(html)
    return re.sub(r"\s+", " ", " ".join(parser.chunks)).strip()


def _executable_scripts(html):
    """The opening <script> tags without type="application/ld+json"."""
    return [tag for tag in _SCRIPT_OPEN_RE.findall(html)
            if "application/ld+json" not in tag]


@pytest.fixture
def client(monkeypatch):
    """App with empty keys and without rate limits (as test_api.client):
    only the static files are needed, the engine is not called."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SESSION_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SUBNET_RATE_LIMIT_PER_HOUR", "100000")
    app = web_app.create_app()
    with TestClient(app) as c:
        yield c


# ---------- info pages: 200, text >=500, h1 ----------

@pytest.mark.parametrize("path", INFO_PAGES)
def test_info_page_served(client, path):
    r = client.get(path)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "<h1" in r.text
    # /author is one card without an introductory text, 200 characters are
    # enough for it; the other pages are substantial
    floor = 200 if path == "/author" else 500
    assert len(_visible_text(r.text)) >= floor


# ---------- home page: JSON-LD and visible text ----------

def test_home_identity_jsonld(client):
    r = client.get("/")
    assert r.status_code == 200
    for needle in ("SoftwareApplication", "Organization", "contactPoint",
                   "workwithkonstantin@gmail.com"):
        assert needle in r.text


def test_home_visible_text(client):
    """The home page is a clean minimum (there is no text block); the full
    text for agents/crawlers lives on /about."""
    r = client.get("/")
    assert r.status_code == 200
    assert "<h1" in r.text
    assert len(_visible_text(r.text)) >= 120
    ra = client.get("/about")
    assert ra.status_code == 200
    assert len(_visible_text(ra.text)) >= 500


# ---------- sitemap / llms.txt ----------

def test_sitemap_has_all_pages(client):
    r = client.get("/sitemap.xml")
    assert r.status_code == 200
    for url in ("https://musicsearchmate.pro/",
                "https://musicsearchmate.pro/about",
                "https://musicsearchmate.pro/author",
                "https://musicsearchmate.pro/contact",
                "https://musicsearchmate.pro/privacy"):
        assert url in r.text


def test_llms_txt_when_to_use(client):
    r = client.get("/llms.txt")
    assert r.status_code == 200
    assert "When to use" in r.text
    assert "When not to use" in r.text
    assert "https://musicsearchmate.pro/author" in r.text


# ---------- info pages: one script of its own and none other ----------
# The layout is web/static/about/index.html (not about.html): StaticFiles(html=True)
# resolves only index.html in a directory, /about is served by a redirect to /about/
# The theme and the interface sound need their own scripts: infodock.js continues
# on the info page the track that plays on the home page; theme.js right after
# <body> sets the theme before the first paint. Everything else is still
# forbidden: no third-party and no inline scripts on the static pages.
_ALLOWED_INFO_SCRIPT_RE = re.compile(r'^<script src="/(?:info(?:page|dock)\.js(?:\?[^"]*)?" defer|sounds\.js(?:\?[^"]*)?" defer|theme\.js(?:\?[^"]*)?")>$')


def _unexpected_scripts(html):
    """Executable scripts beyond the allowed own ones."""
    return [tag for tag in _executable_scripts(html)
            if not _ALLOWED_INFO_SCRIPT_RE.match(tag)]


@pytest.mark.parametrize("path", INFO_PAGES)
def test_info_page_only_own_script(path):
    html = (STATIC_DIR / path.lstrip("/") / "index.html").read_text(
        encoding="utf-8")
    assert _unexpected_scripts(html) == []
    assert sorted(_executable_scripts(html)) == [
        '<script src="/infodock.js?v=6" defer>', '<script src="/infopage.js?v=4" defer>',
        '<script src="/sounds.js?v=91" defer>', '<script src="/theme.js?v=2">']


@pytest.mark.parametrize("path", ("/",) + INFO_PAGES)
def test_theme_script_is_the_first_child_of_body(path):
    """The theme script must run before the paint: it stands right after
    <body>, synchronous, without defer."""
    name = "index.html" if path == "/" else path.lstrip("/") + "/index.html"
    html = (STATIC_DIR / name).read_text(encoding="utf-8")
    src = "theme.js?v=2" if path == "/" else "/theme.js?v=2"
    body_line, following = html[html.index("<body"):].split("\n", 1)
    assert body_line.startswith("<body")
    assert following.split("\n", 1)[0].strip() == '<script src="' + src + '"></script>'


@pytest.mark.parametrize("path", INFO_PAGES)
def test_info_page_has_the_fallback_background(path):
    """The info pages have no bg.js, the field is not drawn. Without the
    fallback background class the light theme stands on a black backing.
    The theme is not written into the markup: until theme.js the page
    follows the system, not always the light one."""
    html = (STATIC_DIR / path.lstrip("/") / "index.html").read_text(encoding="utf-8")
    assert '<body class="msm-bg_off msm-infopage">' in html
    assert "<body data-theme=" not in html


# ---------- markdown twins ----------

@pytest.mark.parametrize("name", ("index", "about", "author", "contact", "privacy"))
def test_markdown_twin_exists(name):
    md = STATIC_DIR / f"{name}.md"
    assert md.is_file()
    assert md.stat().st_size > 0
