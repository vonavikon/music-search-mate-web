"""Tests for /api/resolve: opening a track from a pick_list without a new
LLM search.

A click on a pick must not restart a full search by "title + channel" text
(that path often returned a new pick_list, an endless loop of lists). It
builds the card by video_id instead: yt-dlp extract without downloading
(mocked through web.facts._get_media_svc, the same singleton that
WebPipeline.resolve calls) plus the metadata cascade. No network and no
shared DB (conftest.py sends analytics to tmp).
"""
import json

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut
from services.metadata import MetaOut
from web import analytics as web_analytics
from web import facts as web_facts
from web import search_cache as web_search_cache

# card shape, same as the card from /api/search (web/pipeline.py::_card_json)
_CARD_KEYS = {"video_id", "title", "channel", "artist", "duration", "views",
              "year", "album", "artwork_url", "bio", "score", "source"}

VALID_VID = "E0ozmU9cJDg"  # exactly 11 chars of [A-Za-z0-9_-]
# other valid ids: a repeat of the same video_id is a free cache hit taken
# before the limit (see the resolve cache tests below), so the limit tests
# need DIFFERENT tracks for each request to reach the engine and use a slot
VID2 = "dQw4w9WgXcQ"
VID3 = "kJQP7kiw5Fk"


@pytest.fixture
def resolve_mocks(monkeypatch):
    """Stubs for the yt-dlp extract and the metadata cascade: /api/resolve has
    no other network layers (the LLM takes no part at all)."""
    state = {
        "info": {"video_id": VALID_VID,
                 "title": "Metallica - Master of Puppets",
                 "channel": "Metallica - Topic",
                 "duration": 515, "extractor": "youtube"},
        "meta": None,   # MetaOut of the cascade; None -> channel/ytimg fallbacks
        "extract_raises": None,
        "extract_calls": [],
    }

    class _StubMedia:
        async def extract_url_meta(self, url):
            state["extract_calls"].append(url)
            if state["extract_raises"] is not None:
                raise state["extract_raises"]
            return state["info"]

    async def fake_meta_resolve(self, info, video_id):
        return state["meta"]

    monkeypatch.setattr(web_facts, "_get_media_svc", lambda cfg: _StubMedia())
    monkeypatch.setattr("services.metadata.MetadataService.resolve", fake_meta_resolve)
    return state


@pytest.fixture
def engine(monkeypatch):
    """Stub for search_candidates, to compare the card shape with /api/search."""
    state = {"out": _out()}

    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          on_progress=None, metadata_svc=None, trace=None):
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


def _out(**kw):
    base = dict(intent="this_track", signals={}, queries=["q"], assoc=[],
                candidates=[], best_index=-1, confidence="high")
    base.update(kw)
    return SearchOut(**base)


def _client(monkeypatch, **env):
    """App with the limit env knobs; the ladder is off by default."""
    base = {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
            "LASTFM_API_KEY": "", "WEB_CLEANUP_INTERVAL_SEC": "0",
            "WEB_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000"}
    base.update(env)
    for k, v in base.items():
        monkeypatch.setenv(k, v)
    return TestClient(web_app.create_app())


# ---------- happy path: card by video_id ----------

def test_resolve_happy_path(monkeypatch, resolve_mocks):
    resolve_mocks["meta"] = MetaOut(
        artist="Metallica", track="Master of Puppets",
        album="Master of Puppets", year="1986",
        bio="Американская трэш-метал-группа из Лос-Анджелеса.",
        artwork_url="https://itunes/x600.jpg")
    with _client(monkeypatch) as c:
        r = c.post("/api/resolve", json={"video_id": VALID_VID,
                                         "q": "metallica master of puppets"})
    assert r.status_code == 200
    assert r.headers["x-ratelimit-remaining"].isdigit()
    body = r.json()
    assert set(body) == {"card", "remaining"}
    card = body["card"]
    assert set(card) == _CARD_KEYS
    assert card["video_id"] == VALID_VID
    assert card["title"] == "Metallica - Master of Puppets"
    assert card["channel"] == "Metallica - Topic"
    assert card["artist"] == "Metallica"           # canonical from the cascade
    assert card["album"] == "Master of Puppets" and card["year"] == "1986"
    assert card["artwork_url"] == "https://itunes/x600.jpg"
    assert card["bio"].startswith("Американская")
    assert card["duration"] == 515
    assert card["views"] == 0                       # extract gives no view count
    assert card["score"] == 0.0                     # nothing was ranked for this choice
    assert card["source"] == "youtube"
    # yt-dlp was called for this track's address only (no download)
    assert resolve_mocks["extract_calls"] == \
        [f"https://www.youtube.com/watch?v={VALID_VID}"]


def test_resolve_meta_none_uses_fallbacks(monkeypatch, resolve_mocks):
    """Empty cascade -> artist from the channel (without "- Topic"), ytimg cover."""
    with _client(monkeypatch) as c:
        r = c.post("/api/resolve", json={"video_id": VALID_VID})
    card = r.json()["card"]
    assert card["artist"] == "Metallica"            # "Metallica - Topic" without the suffix
    assert card["artwork_url"] == f"https://i.ytimg.com/vi/{VALID_VID}/hqdefault.jpg"
    assert card["album"] == "" and card["year"] == "" and card["bio"] == ""


def test_resolve_card_shape_same_as_search(monkeypatch, resolve_mocks, engine):
    """The resolve card has exactly the shape of the /api/search card: the
    key sets are equal (the same _card_json in web/pipeline.py)."""
    resolve_mocks["meta"] = MetaOut(artist="Metallica", track="One",
                                    bio="Группа из Лос-Анджелеса.")
    engine["out"] = _out(candidates=[Candidate(
        VALID_VID, "Metallica - Master of Puppets", "Metallica - Topic",
        515, 1000, 0.9, source="youtube")], best_index=0)
    with _client(monkeypatch) as c:
        search_card = c.get("/api/search", params={"q": "metallica"}).json()["card"]
        resolve_card = c.post("/api/resolve", json={"video_id": VALID_VID}).json()["card"]
    assert search_card is not None and resolve_card is not None
    assert set(search_card) == set(resolve_card) == _CARD_KEYS


def test_resolve_title_cleaned(monkeypatch, resolve_mocks):
    """yt-dlp returns the raw video title ("... (Official Video)"): the
    resolve card cleans it with the same clean_title as the search card."""
    resolve_mocks["info"] = dict(resolve_mocks["info"],
                                 title="Modjo - Chillin' (Official Video)")
    with _client(monkeypatch) as c:
        card = c.post("/api/resolve", json={"video_id": VALID_VID}).json()["card"]
    assert card["title"] == "Modjo - Chillin'"


# ---------- video_id validation ----------

def test_resolve_bad_video_id_400(monkeypatch, resolve_mocks):
    """A malformed id (path traversal included) gives 400 with no network call."""
    bads = ["", "short", "longer-than-eleven",
            "../../etc/passwd", "..\\..\\windows", "abc/def/gh1",
            "abc?def=gh1", "abc#def=gh", "abc def gh1",
            "E0ozmU9cJD!", "тректректрек", "%2e%2e%2fetc",
            "abc:def:ghi", "AAAAAAAAAAA=", "AAAAAAAAAAAAAAAAAAAA"]
    with _client(monkeypatch) as c:
        for bad in bads:
            r = c.post("/api/resolve", json={"video_id": bad})
            assert r.status_code == 400, bad
            assert "detail" in r.json()
        # a non-string and a missing field give the same 400
        assert c.post("/api/resolve", json={"video_id": 123}).status_code == 400
        assert c.post("/api/resolve", json={"q": "нет id"}).status_code == 400
        # error localization (as in the facts layer)
        assert c.post("/api/resolve",
                      json={"video_id": "../x", "lang": "en"}).json()["detail"] \
            == "Invalid track id."
        assert c.post("/api/resolve", json={"video_id": "../x"}).json()["detail"] \
            == "Некорректный идентификатор трека."
    assert resolve_mocks["extract_calls"] == []  # no request reached the network


def test_resolve_bad_body_400(monkeypatch, resolve_mocks):
    with _client(monkeypatch) as c:
        r = c.post("/api/resolve", content=b"not json",
                   headers={"content-type": "application/json"})
        assert r.status_code == 400
        assert c.post("/api/resolve", json=[1, 2]).status_code == 400
        assert c.post("/api/resolve", json="string").status_code == 400


# ---------- own resolve limit (does NOT use the search ladder) ----------

def test_resolve_own_limit_429(monkeypatch, resolve_mocks):
    """resolve has its own counter (WEB_RESOLVE_RATE_LIMIT_PER_HOUR): after N
    live slots it answers 429 with retry_after and a localized detail, the
    same format as /api/search."""
    with _client(monkeypatch, WEB_RESOLVE_RATE_LIMIT_PER_HOUR="2") as c:
        # each resolve is a DIFFERENT track: a repeat of the same video_id is
        # a free cache hit taken before the limit and would use no slot
        assert c.post("/api/resolve",
                      json={"video_id": VALID_VID, "q": "a"}).status_code == 200
        assert c.post("/api/resolve",
                      json={"video_id": VID2, "q": "b"}).status_code == 200
        r = c.post("/api/resolve", json={"video_id": VID3, "q": "c"})
        assert r.status_code == 429
        body = r.json()
        assert body["detail"] == "Слишком много запросов, подождите немного и попробуйте снова."
        assert isinstance(body["retry_after"], int) and body["retry_after"] >= 1
        assert body["remaining"] == 0
        assert int(r.headers["retry-after"]) == body["retry_after"]
        assert r.headers["x-ratelimit-remaining"] == "0"


def test_resolve_does_not_touch_search_ladder(monkeypatch, resolve_mocks, engine):
    """A ladder exhausted by the SEARCH hour does not stop opening cards from
    Recent: a live resolve runs on its own limit (a click on history after
    a search)."""
    with _client(monkeypatch, WEB_RATE_LIMIT_PER_HOUR="1",
                 WEB_SESSION_RATE_LIMIT_PER_HOUR="1",
                 WEB_RESOLVE_RATE_LIMIT_PER_HOUR="5") as c:
        assert c.get("/api/search", params={"q": "a"}).status_code == 200
        assert c.get("/api/search", params={"q": "b"}).status_code == 429
        # search is exhausted, resolve is live (no cache) and passes on its own limit
        r = c.post("/api/resolve", json={"video_id": VALID_VID, "q": "a"})
        assert r.status_code == 200
        assert r.json()["remaining"] == 4  # the first slot of the FIVE resolve slots
        assert r.headers["x-ratelimit-remaining"] == "4"
    assert len(resolve_mocks["extract_calls"]) == 1


# ---------- yt-dlp failure: 502 with localization ----------

def test_resolve_extract_failure_502(monkeypatch, resolve_mocks):
    resolve_mocks["extract_raises"] = RuntimeError("yt-dlp boom")
    with _client(monkeypatch) as c:
        ru = c.post("/api/resolve", json={"video_id": VALID_VID})
        resolve_mocks["extract_raises"] = None
        resolve_mocks["info"] = None  # extract returned None: no such track
        en = c.post("/api/resolve", json={"video_id": VALID_VID, "lang": "en"})
    assert ru.status_code == 502
    assert "boom" not in ru.json()["detail"]  # only the localized string goes outside
    assert ru.json()["detail"] == "Не удалось открыть этот трек."
    assert en.status_code == 502
    assert en.json()["detail"] == "Couldn't open this track."


# ---------- search cache and analytics ----------

def test_resolve_does_not_write_search_cache(monkeypatch, resolve_mocks):
    """resolve is not a search result: nothing is written to the exact-repeat
    cache (even on a repeated click on the same pick, the data is taken
    fresh)."""
    puts = []

    async def fake_put(self, key, lang, resp):
        puts.append(key)

    monkeypatch.setattr(web_search_cache.SearchCache, "put", fake_put)
    with _client(monkeypatch) as c:
        assert c.post("/api/resolve", json={"video_id": VALID_VID}).status_code == 200
        assert c.post("/api/resolve", json={"video_id": VALID_VID}).status_code == 200
    assert puts == []


def test_resolve_analytics_event(monkeypatch, resolve_mocks):
    """Server event resolve_open (v2): props hold q/entry/cache only, video_id
    never reaches analytics; uid=sid, src=server."""
    rows = []

    async def fake_insert(self, new_rows, visit=None):
        rows.extend(new_rows)
        return len(new_rows)

    monkeypatch.setattr(web_analytics.WebEventsDB, "insert_events", fake_insert)
    with _client(monkeypatch) as c:
        assert c.post("/api/resolve", json={"video_id": VALID_VID,
                                            "q": "metallica master"}).status_code == 200
    assert len(rows) == 1
    (ts, sid, ip_hash, name, props_json, uid, _sk, _sst, _search_id,
     _euid, src, _bot, _bot_reason, _ts_recv) = rows[0]
    assert name == "resolve_open"
    props = json.loads(props_json)
    assert props["q_norm"] == "metallica master"
    assert "video_id" not in props and VALID_VID not in props_json
    assert sid and uid == sid and src == "server"
    assert len(ip_hash) == 64   # session + IP hash (the IP itself is not stored)


def test_resolve_no_analytics_event_on_429(monkeypatch, resolve_mocks):
    """A refusal by the limit means no work done, so no event either."""
    rows = []

    async def fake_insert(self, new_rows, visit=None):
        rows.extend(new_rows)
        return len(new_rows)

    monkeypatch.setattr(web_analytics.WebEventsDB, "insert_events", fake_insert)
    with _client(monkeypatch, WEB_RESOLVE_RATE_LIMIT_PER_HOUR="1") as c:
        assert c.post("/api/resolve", json={"video_id": VALID_VID}).status_code == 200
        # another track: a repeat of the same id would be a cache hit before the limit
        assert c.post("/api/resolve", json={"video_id": VID2}).status_code == 429
    assert len(rows) == 1


# ---------- resolve cache (web/resolve_cache.py, shared links) ----------

def test_resolve_cache_hit_free(monkeypatch, resolve_mocks):
    """Shared card from the cache: a repeat of the same video_id+lang gives
    200 with the same card, the engine is not called, the resolve limit slot
    is NOT used (remaining did not go down), and the response carries the
    X-Cache: hit header."""
    with _client(monkeypatch, WEB_RESOLVE_RATE_LIMIT_PER_HOUR="3") as c:
        first = c.post("/api/resolve",
                       json={"video_id": VALID_VID, "q": "metallica"})
        assert first.status_code == 200
        assert "x-cache" not in first.headers      # the live path, no marker
        second = c.post("/api/resolve",
                        json={"video_id": VALID_VID, "q": "metallica"})
        assert second.status_code == 200
        assert second.headers["x-cache"] == "hit"
        assert second.json()["card"] == first.json()["card"]
        # the hit is free: after the first slot remaining=2, the hit did not use it
        assert first.json()["remaining"] == 2
        assert second.json()["remaining"] == 2
        # the next LIVE resolve sees remaining=1: only one slot was used
        live = c.post("/api/resolve", json={"video_id": VID2})
        assert live.status_code == 200 and live.json()["remaining"] == 1
    # the engine ran exactly twice, for the first and the third request; the hit skipped it
    assert len(resolve_mocks["extract_calls"]) == 2


def test_resolve_cache_lang_separate_keys(monkeypatch, resolve_mocks):
    """lang is part of the key: a language change is a miss and the engine is
    called again; after that each language has its own hit (the cascade bio
    can be localized)."""
    with _client(monkeypatch) as c:
        ru1 = c.post("/api/resolve", json={"video_id": VALID_VID, "lang": "ru"})
        en1 = c.post("/api/resolve", json={"video_id": VALID_VID, "lang": "en"})
        assert ru1.status_code == en1.status_code == 200
        assert "x-cache" not in ru1.headers and "x-cache" not in en1.headers
        ru2 = c.post("/api/resolve", json={"video_id": VALID_VID, "lang": "ru"})
        assert ru2.headers["x-cache"] == "hit"
    assert len(resolve_mocks["extract_calls"]) == 2  # ru and en were computed separately


def test_resolve_failure_not_cached(monkeypatch, resolve_mocks):
    """Only successful resolves are cached: a failure writes nothing, and a
    repeat after the failure calls the engine again; only the response after
    a success becomes a hit."""
    resolve_mocks["extract_raises"] = RuntimeError("yt-dlp boom")
    with _client(monkeypatch) as c:
        assert c.post("/api/resolve",
                      json={"video_id": VALID_VID}).status_code == 502
        resolve_mocks["extract_raises"] = None
        ok = c.post("/api/resolve", json={"video_id": VALID_VID})
        assert ok.status_code == 200 and "x-cache" not in ok.headers
        assert c.post("/api/resolve",
                      json={"video_id": VALID_VID}).headers["x-cache"] == "hit"
    # the engine ran twice (failure + success), the cache hit skipped it
    assert len(resolve_mocks["extract_calls"]) == 2
