"""Markdown content negotiation and an agent-friendly 404.

A client with Accept: text/markdown gets the .md twin of a page from
web/static; the HTML response of the same path carries Vary: Accept. The
API (SSE included) serves JSON, and a 404 without a markdown request is
the JSON {"detail": "Not Found"}.

Test stand detail: starlette v1.10 (fastapi==0.162.0 from requirements)
does not map an extension-less path to .html in StaticFiles(html=True), so
the only page path with an HTML 200 is the "/" route. Hence:
- markdown negotiation is checked on the unique page __agent_md_test_7741
  (the .html/.md pair is put into web/static and removed by a fixture);
- the Vary header and the markdown of "/" are checked through a
  monkeypatch of the negotiation directory (_md_static_dir -> tmp with
  index.md), the sanctioned way to test this.
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app

_STATIC = Path(web_app.__file__).resolve().parent / "static"
_PAGE = "__agent_md_test_7741"  # a unique name
_HTML_TEXT = "<html><body>twin page</body></html>"
_MD_TEXT = "# Test page\n\nmarkdown twin " + "x" * 40 + "\n"
_ROOT_MD_TEXT = "# Music Search Mate\n\nroot markdown twin " + "y" * 40 + "\n"


@pytest.fixture
def client(monkeypatch, tmp_path):
    """The app (after test_api/test_abuse: no network, no limits) + a test
    page pair (.html + .md) in web/static; the files are always removed,
    even when the test fails."""
    html = _STATIC / (_PAGE + ".html")
    md = _STATIC / (_PAGE + ".md")
    html.write_text(_HTML_TEXT, encoding="utf-8")
    md.write_text(_MD_TEXT, encoding="utf-8")
    try:
        for k, v in (("BOT_TOKEN", "test-token"), ("BOTHUB_API_KEY", ""),
                     ("LASTFM_API_KEY", ""), ("WEB_CLEANUP_INTERVAL_SEC", "0"),
                     ("WEB_MEDIA_CACHE_DIR", str(tmp_path / "web-media")),
                     ("WEB_RATE_LIMIT_PER_HOUR", "100000"),
                     ("WEB_SESSION_RATE_LIMIT_PER_HOUR", "100000"),
                     ("WEB_SUBNET_RATE_LIMIT_PER_HOUR", "100000")):
            monkeypatch.setenv(k, v)
        with TestClient(web_app.create_app()) as c:
            yield c
    finally:
        html.unlink(missing_ok=True)
        md.unlink(missing_ok=True)


@pytest.fixture
def root_md(monkeypatch, tmp_path):
    """The negotiation directory of "/" is replaced with a tmp one holding
    index.md: deterministic, and no index.md in the real static files."""
    fake = tmp_path / "fake-static"
    fake.mkdir()
    (fake / "index.md").write_text(_ROOT_MD_TEXT, encoding="utf-8")
    monkeypatch.setattr(web_app, "_md_static_dir", lambda: fake)


@pytest.fixture
def root_no_md(monkeypatch, tmp_path):
    """Same, but the directory is empty: the "/" twin is guaranteed absent."""
    fake = tmp_path / "fake-static-empty"
    fake.mkdir()
    monkeypatch.setattr(web_app, "_md_static_dir", lambda: fake)


# ---------- 1. HTML by default + Vary ----------

def test_root_html_gets_vary(client, root_md):
    """The HTML response of a path with a .md twin carries Vary: Accept, so
    a cache must tell the representations apart by the header (the browser
    response does not change)."""
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "accept" in r.headers.get("vary", "").lower()


def test_root_without_twin_no_vary(client, root_no_md):
    """No .md twin: the HTML response of "/" is the plain one, without Vary."""
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "vary" not in r.headers


# ---------- 2. Markdown negotiation ----------

def test_page_markdown_negotiated(client):
    """Accept: text/markdown -> the .md twin: 200, text/markdown, the file
    body, Vary: Accept (a short circuit before the router)."""
    r = client.get("/" + _PAGE, headers={"Accept": "text/markdown"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/markdown")
    assert r.text == _MD_TEXT
    assert "accept" in r.headers.get("vary", "").lower()


def test_page_markdown_accept_case_insensitive(client):
    """The case of the Accept value does not matter."""
    r = client.get("/" + _PAGE,
                   headers={"Accept": "text/html, Text/Markdown;q=0.9"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/markdown")
    assert r.text == _MD_TEXT


def test_root_markdown_negotiated(client, root_md):
    """/ with Accept: text/markdown -> index.md."""
    r = client.get("/", headers={"Accept": "text/markdown"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/markdown")
    assert r.text == _ROOT_MD_TEXT
    assert "accept" in r.headers.get("vary", "").lower()


def test_page_twin_without_md_request_still_page(client):
    """Twin files break nothing by themselves: a path with an .html/.md
    pair does not turn into markdown on a plain visit (no markdown
    request)."""
    r = client.get("/" + _PAGE + ".html", headers={"Accept": "text/html"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert r.text == _HTML_TEXT


def test_asset_extension_not_negotiated(client):
    """An asset with a dot in the last segment takes no part in negotiation:
    /app.js stays JavaScript with Accept: text/markdown."""
    r = client.get("/app.js", headers={"Accept": "text/markdown"})
    assert r.status_code == 200
    assert "javascript" in r.headers["content-type"]


# ---------- 3. The API takes no part in negotiation ----------

def test_api_health_json_with_markdown_accept(client):
    """/api/* serves JSON with any Accept: the front-end contract holds."""
    r = client.get("/api/health", headers={"Accept": "text/markdown"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/json")
    assert r.json()["ok"] is True
    assert "vary" not in r.headers


# ---------- 4-6. 404: markdown for an agent, JSON for everyone else ----------

def test_404_markdown_for_agent(client):
    """A 404 of a non-API path with Accept: text/markdown is a markdown body
    with links to llms.txt/sitemap, at least 20 characters, with Vary:
    Accept."""
    r = client.get("/no-such-path-xyz", headers={"Accept": "text/markdown"})
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("text/markdown")
    assert len(r.text) >= 20
    assert r.text.startswith("# Page not found")
    assert "https://musicsearchmate.pro/llms.txt" in r.text
    assert "https://musicsearchmate.pro/sitemap.xml" in r.text
    assert "https://musicsearchmate.pro/" in r.text
    assert "accept" in r.headers.get("vary", "").lower()


def test_404_json_default(client):
    """Without a markdown request the 404 is the FastAPI default, bit for bit."""
    r = client.get("/no-such-path-xyz")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/json")
    assert r.json() == {"detail": "Not Found"}


def test_api_404_json_even_for_agent(client):
    """An API 404 stays JSON with any Accept (the contract of the front end and of agents)."""
    r = client.get("/api/no-such", headers={"Accept": "text/markdown"})
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/json")
    assert r.json() == {"detail": "Not Found"}


# ---------- 7. The SSE/search route is not affected ----------

def test_sse_route_untouched_by_negotiation(client):
    """/api/search/stream with Accept: text/markdown behaves as usual: the
    q validation (400 JSON) fires BEFORE the stream starts, and negotiation
    does not apply to /api/* (a cheap stable case, as in test_abuse)."""
    r = client.get("/api/search/stream", params={"q": "a" * 200},
                   headers={"Accept": "text/markdown"})
    assert r.status_code == 400
    assert r.headers["content-type"].startswith("application/json")
    assert "detail" in r.json()
