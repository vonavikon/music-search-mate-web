"""HEAD on the trust pages.

The trust pages (/about, /author, /contact, /privacy) are static directories
with index.html. The route accepts HEAD itself: otherwise a HEAD request
reaches the static file serving and gets a 307 to the address with a slash,
and with the http:// scheme (the app behind a proxy sees http). Link
checkers and browsers get 200 at once, without a redirect."""

import pytest
from fastapi.testclient import TestClient

import web.app as web_app

PAGES = ("/about", "/author", "/contact", "/privacy")


@pytest.fixture
def client(monkeypatch, tmp_path):
    for k, v in {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
                 "LASTFM_API_KEY": "", "WEB_DATA_DIR": str(tmp_path / "web-data"),
                 "WEB_MEDIA_CACHE_DIR": str(tmp_path / "web-media"),
                 "WEB_CLEANUP_INTERVAL_SEC": "0"}.items():
        monkeypatch.setenv(k, v)
    return TestClient(web_app.create_app())


@pytest.mark.parametrize("page", PAGES)
def test_trust_pages_answer_head_themselves(client, page):
    with client:
        g = client.get(page)
        h = client.head(page)
    assert g.status_code == 200
    assert h.status_code == 200 and "location" not in h.headers
    assert h.headers["content-type"].startswith("text/html")
    assert h.headers["x-content-type-options"] == "nosniff"


def test_unknown_page_is_still_404(client):
    with client:
        assert client.head("/no-such-page").status_code == 404
