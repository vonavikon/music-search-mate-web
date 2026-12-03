"""Track metadata for a share link reads the shared site+bot cache.

/api/meta, the title of /t/<id> and the /og/<id>.jpg card take the shared
layer when it is enabled."""
import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.ogimage as web_ogimage

_VID = "ZTSgt4bt6Fg"
_ART = "https://example.invalid/art.jpg"


class _Shared:
    """Shared layer: remembers only the track the bot has resolved."""

    def __init__(self):
        self.calls = []

    async def get_track(self, vid):
        self.calls.append(vid)
        if vid == _VID:
            return {"base": {"artist": "cysteke", "title": "House of Cards",
                             "artwork_url": _ART}}
        return None


@pytest.fixture
def shared():
    app = web_app.create_app()
    with TestClient(app) as c:
        layer = _Shared()
        app.state.pipeline._shared = layer   # shared_meta is read only through the property
        yield c, layer


def test_api_meta_reads_the_shared_layer(shared):
    c, layer = shared
    r = c.get(f"/api/meta/{_VID}")
    assert r.status_code == 200
    body = r.json()
    assert body["artist"] == "cysteke" and body["title"] == "House of Cards"
    assert body["artwork_url"].endswith("/art.jpg")
    assert layer.calls == [_VID]


def test_share_page_title_comes_from_the_shared_layer(shared):
    c, layer = shared
    r = c.get(f"/t/{_VID}")
    assert r.status_code == 200
    assert "cysteke - House of Cards" in r.text
    assert _VID in layer.calls


def test_og_card_uses_the_shared_artwork(shared, monkeypatch):
    """The card takes the artwork from the shared layer. The download is
    replaced (web.ogimage._fetch_artwork is the replacement point; there is
    no network in tests/web)."""
    fetched = []

    async def fake_fetch(url):
        fetched.append(url)
        return None        # the network is silent: the card is drawn with a placeholder

    monkeypatch.setattr(web_ogimage, "_fetch_artwork", fake_fetch)
    c, layer = shared
    r = c.get(f"/og/{_VID}.jpg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/")
    assert _VID in layer.calls
    assert fetched == [_ART]     # the artwork URL comes from the shared layer


def test_all_three_sites_use_the_shared_helper():
    src = web_app.__file__
    text = open(src, encoding="utf-8").read()
    assert text.count("app.state.meta, app.state.resolve_cache") == 0
    assert text.count("_meta_shared(), app.state.resolve_cache") == 3
