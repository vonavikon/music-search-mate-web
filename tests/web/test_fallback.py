"""Fallback for broken share links ?v=<id>: the video is gone from YouTube.

Two parts:
1. Server: GET /api/meta/<videoId> returns the public parts of the metadata
   cache (the same cascade as the og tags of /t/<id>: meta_track ->
   resolve_cache -> the ytimg artwork fallback). A pure cache read: the
   route needs neither the engine nor the rate limits. Fixtures as in
   test_og.py: the caches are seeded BEFORE the lifespan starts through
   plain sqlite3, no network in the tests.
2. Front end (string checks over app.js, pattern of test_front_layout.py):
   in the error branch of the share-link resolve the page requests
   /api/meta/<id> and draws the block «Видео больше не доступно» (RU:
   "Video unavailable on YouTube") with the button «Искать заново» (RU:
   "Search again") (doSearch, like the similar-tracks button); the texts
   come only from the T dictionary, RU+EN.
"""
import json
import os
import re
import sqlite3
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.resolve_cache as web_resolve_cache
from web.meta_cache import _SCHEMA as _META_SCHEMA

VID = "dQw4w9WgXcQ"  # exactly 11 characters of [A-Za-z0-9_-]
VID2 = "abcdefghijk"  # an id with no entry in the caches

_APP_JS = Path(__file__).resolve().parents[2] / "web" / "static" / "app.js"


@pytest.fixture
def make_client(monkeypatch):
    """Like make_client in test_og.py: the engine keys are empty (/api/meta
    never calls the engine); the metadata cache is seeded BEFORE the
    lifespan starts."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")

    def _make():
        return TestClient(web_app.create_app())

    return _make


@pytest.fixture
def client(make_client):
    with make_client() as c:
        yield c


def _seed_meta_track(vid: str, artist: str = "", track: str = "",
                     artwork_url: str = "") -> None:
    """Writes meta_track BEFORE the app starts (like _seed_meta_track in
    test_og.py): plain sqlite3, and last_seen=now keeps the TTL cleanup
    away."""
    data_dir = Path(os.environ["WEB_DATA_DIR"])
    data_dir.mkdir(parents=True, exist_ok=True)
    base = {k: v for k, v in (("artist", artist), ("track", track),
                              ("artwork_url", artwork_url)) if v}
    now = time.time()
    db = sqlite3.connect(data_dir / "meta-cache.db")
    try:
        db.executescript(_META_SCHEMA)
        db.execute(
            "INSERT OR REPLACE INTO meta_track (video_id, base_json, "
            "tracks_json, plays, created_ts, last_seen, hits) "
            "VALUES (?,?,NULL,0,?,?,0)",
            (vid, json.dumps(base, ensure_ascii=False), now, now))
        db.commit()
    finally:
        db.close()


def _seed_resolve_card(vid: str, artist: str = "", title: str = "",
                       artwork_url: str = "") -> None:
    """A card in resolve-cache.db BEFORE the app starts (the key is
    sha256(vid|"ru"), computed the same way as in the live cache): emulates
    a link opened while the video was alive and then removed."""
    data_dir = Path(os.environ["WEB_DATA_DIR"])
    data_dir.mkdir(parents=True, exist_ok=True)
    card = {k: v for k, v in (("artist", artist), ("title", title),
                              ("artwork_url", artwork_url)) if v}
    key = web_resolve_cache.cache_key(vid, "ru")
    now = time.time()
    db = sqlite3.connect(data_dir / "resolve-cache.db")
    try:
        db.executescript(web_resolve_cache._SCHEMA)
        db.execute(
            "INSERT OR REPLACE INTO resolve_cache "
            "(key, lang, card_json, created_ts, hits) VALUES (?,?,?,?,0)",
            (key, "ru", json.dumps(card, ensure_ascii=False), now))
        db.commit()
    finally:
        db.close()


# ---------- server: GET /api/meta/<videoId> ----------

def test_meta_from_meta_cache(make_client):
    """meta_track remembers the track: 200 with artist/title and the album
    artwork (artwork_url from the cache, not ytimg)."""
    _seed_meta_track(VID, artist="Rick Astley",
                     track="Never Gonna Give You Up",
                     artwork_url="https://example.com/album.jpg")
    with make_client() as c:
        r = c.get(f"/api/meta/{VID}")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/json")
        assert r.json() == {
            "artist": "Rick Astley",
            "title": "Never Gonna Give You Up",
            "artwork_url": "https://example.com/album.jpg",
        }


def test_meta_artwork_fallback_ytimg(make_client):
    """The cache remembers artist/track but not the artwork: the ytimg
    hqdefault fallback by videoId, 200."""
    _seed_meta_track(VID, artist="Artist", track="Track")
    with make_client() as c:
        r = c.get(f"/api/meta/{VID}")
        assert r.status_code == 200
        body = r.json()
        assert body["artist"] == "Artist"
        assert body["title"] == "Track"
        assert body["artwork_url"] == \
            f"https://i.ytimg.com/vi/{VID}/hqdefault.jpg"


def test_meta_from_resolve_cache_only(make_client):
    """meta_track is empty and resolve_cache remembers the card: 200 from
    it (the same cascade as for the og tags of /t/<id>)."""
    _seed_resolve_card(VID, artist="Modjo", title="Chillin'",
                       artwork_url="https://example.com/cover.jpg")
    with make_client() as c:
        r = c.get(f"/api/meta/{VID}")
        assert r.status_code == 200
        assert r.json() == {
            "artist": "Modjo",
            "title": "Chillin'",
            "artwork_url": "https://example.com/cover.jpg",
        }


def test_meta_no_record_404(make_client):
    """No cache remembers the id: 404, and the front end shows the block without the "It was" line."""
    with make_client() as c:
        assert c.get(f"/api/meta/{VID2}").status_code == 404


def test_meta_record_without_names_404(make_client):
    """An entry exists but without artist/track (artwork only): there is no
    track to name, so an honest 404 instead of an empty "It was: " line."""
    _seed_meta_track(VID2, artwork_url="https://example.com/art.jpg")
    with make_client() as c:
        assert c.get(f"/api/meta/{VID2}").status_code == 404


def test_meta_invalid_id_404(make_client):
    """A garbage id (validated by _YT_ID_RE, like /api/resolve and /t/) is
    a 404 without touching the caches."""
    with make_client() as c:
        for bad in ("short", f"{VID}.", f"{VID}/", f"{VID}x", f"{VID}<",
                    "dQw4w9Wg cQ"):
            r = c.get(f"/api/meta/{bad}")
            assert r.status_code == 404, bad


# ---------- front end: string checks over app.js ----------

def _src() -> str:
    return _APP_JS.read_text(encoding="utf-8")


def _segment(src: str, start: str, end: str) -> str:
    s = src.index(start)
    return src[s:src.index(end, s)]


def test_deep_link_error_branch_fetches_meta():
    """The error branch of the share-link resolve (not 429) calls
    /api/meta/<id>: the request is built with encodeURIComponent, and the
    429 limit keeps going to deepLinkFail."""
    seg = _segment(_src(), "const deepLinkResolve", "const resultBar")
    assert "deepLinkGone(videoId, q, mySeq)" in seg
    assert "res.status === 429" in seg
    # fieldQ: for a video it is the same q; for a link to a music platform
    # the input field keeps the link itself
    assert "deepLinkFail(fieldQ, pickStr" in seg
    gone = _segment(_src(), "const deepLinkGone", "const deepLinkFail")
    assert "'/api/meta/' + encodeURIComponent(videoId)" in gone


def test_gone_block_has_search_again_button():
    """renderGoneBlock: the «Это был» line (RU: "It was") and the
    «Искать заново» button (RU: "Search again") exist only when the cache
    remembers artist/title; the button puts "artist track" into the search
    and runs it (doSearch, the pattern of the similar-tracks button); in
    the branch without data there are a hint and a focus on the search
    input."""
    seg = _segment(_src(), "const renderGoneBlock", "const deepLinkGone")
    assert "T.goneTitle" in seg
    assert "T.goneWas(was)" in seg
    assert "T.goneHint" in seg
    assert "T.goneSearchAgain" in seg
    assert "doSearch(retry, { input: 'manual', exclude: [videoId] })" in seg
    assert "els.input.value = retry" in seg
    assert "els.input.focus()" in seg


def test_gone_texts_in_both_l10n_dicts():
    """The fallback texts come only from the T dictionary, in both
    languages, without long dashes (a rule of the public static files)."""
    src = _src()
    for key in ("goneTitle:", "goneWas:", "goneSearchAgain:", "goneHint:"):
        assert len(re.findall(re.escape(key), src)) == 2, key
    ru = _segment(src, "ru: {", "en: {")
    en = _segment(src, "en: {", "const LANG_KEY")
    assert "Видео больше не доступно на YouTube" in ru
    assert "Это был: ' + t" in ru
    assert "Искать заново" in ru
    assert "This video is no longer available on YouTube" in en
    assert "It was: ' + t" in en
    assert "Search again" in en
    for seg in (ru, en):
        assert "—" not in seg


def test_old_alert_path_kept_for_timeouts():
    """The deep-link timeout path stays as is: deepLinkFail(fieldQ,
    T.pickTimeout), fieldQ being the same q for a video; renderAlert serves
    the other messages."""
    src = _src()
    assert "deepLinkFail(fieldQ, T.pickTimeout)" in src
    assert "const renderAlert = (msg)" in src
