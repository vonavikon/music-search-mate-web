"""The dedicated limit of /api/resolve.

Resolve lives on its own generous limit WEB_RESOLVE_RATE_LIMIT_PER_HOUR
(default 30/h, the msm_sid session + IP) and does not spend the search
ladder; a resolve_cache hit is free for this limit too (the engine is
stubbed, no network: as is usual in tests/web, isolation through
WEB_DATA_DIR in conftest.py).
"""
import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
import web.facts as web_facts
from services.llm_search import Candidate, SearchOut

VALID_VID = "E0ozmU9cJDg"  # exactly 11 characters [A-Za-z0-9_-]
VID2 = "dQw4w9WgXcQ"
VID3 = "kJQP7kiw5Fk"
# 31 valid ids for the default 30/h: f"{i:011d}" gives 11 digits [0-9]


@pytest.fixture
def resolve_mocks(monkeypatch):
    """Stub for the yt-dlp extract + the metadata cascade (as in
    test_resolve.py): /api/resolve has no levels with network,
    extract_calls counts the live calls."""
    state = {
        "info": {"video_id": VALID_VID,
                 "title": "Metallica - Master of Puppets",
                 "channel": "Metallica - Topic",
                 "duration": 515, "extractor": "youtube"},
        "meta": None,
        "extract_calls": [],
    }

    class _StubMedia:
        async def extract_url_meta(self, url):
            state["extract_calls"].append(url)
            return state["info"]

    async def fake_meta_resolve(self, info, video_id):
        return state["meta"]

    monkeypatch.setattr(web_facts, "_get_media_svc", lambda cfg: _StubMedia())
    monkeypatch.setattr("services.metadata.MetadataService.resolve", fake_meta_resolve)
    return state


@pytest.fixture
def engine(monkeypatch):
    """Stub for search_candidates: /api/search is live, but without network."""
    state = {"out": _out()}

    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          on_progress=None, metadata_svc=None, trace=None):
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


def _out(**kw):
    base = dict(intent="this_track", signals={}, queries=["q"], assoc=[],
                candidates=[Candidate("abc12345678", "Artist - Track",
                                      "Artist - Topic", 240, 1000, 0.9,
                                      source="youtube")],
                best_index=0, confidence="high")
    base.update(kw)
    return SearchOut(**base)


def _client(monkeypatch, client_addr=None, **env):
    """App with the env knobs of the limits; the search ladder is off by
    default, the resolve limit too (each test enables its own)."""
    base = {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
            "LASTFM_API_KEY": "", "WEB_CLEANUP_INTERVAL_SEC": "0",
            "WEB_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_RESOLVE_RATE_LIMIT_PER_HOUR": "100000"}
    base.update(env)
    for k, v in base.items():
        monkeypatch.setenv(k, v)
    if client_addr is not None:
        return TestClient(web_app.create_app(), client=client_addr)
    return TestClient(web_app.create_app())


def _vid(i: int) -> str:
    return f"{i:011d}"


# ---------- (a) a resolve miss does NOT spend the slots of the SEARCH ladder ----------
# (the opposite direction, "the search has used up its hour, but a card
# from "Recent" still opens", lives in test_resolve.py)


def test_resolve_does_not_burn_search_ladder(monkeypatch, resolve_mocks, engine):
    """However many cards are opened by a live resolve, the search slots are
    intact: after three resolves the search passes twice, the third one gets
    ITS OWN 429."""
    with _client(monkeypatch, WEB_RATE_LIMIT_PER_HOUR="2",
                 WEB_SESSION_RATE_LIMIT_PER_HOUR="2") as c:
        for vid in (VALID_VID, VID2, VID3):
            assert c.post("/api/resolve", json={"video_id": vid}).status_code == 200
        assert c.get("/api/search", params={"q": "a"}).status_code == 200
        assert c.get("/api/search", params={"q": "b"}).status_code == 200
        assert c.get("/api/search", params={"q": "c"}).status_code == 429
    assert len(resolve_mocks["extract_calls"]) == 3


# ---------- (b) the dedicated resolve limit: the session and IP levels ----------

def test_resolve_limit_session_level(monkeypatch, resolve_mocks):
    """WEB_RESOLVE_RATE_LIMIT_PER_HOUR=2: the third live resolve of the same
    session: 429 with retry_after in the body and the header, an EN
    localization of detail."""
    with _client(monkeypatch, WEB_RESOLVE_RATE_LIMIT_PER_HOUR="2") as c:
        assert c.post("/api/resolve", json={"video_id": VALID_VID}).status_code == 200
        assert c.post("/api/resolve", json={"video_id": VID2}).status_code == 200
        r = c.post("/api/resolve", json={"video_id": VID3, "lang": "en"})
        assert r.status_code == 429
        body = r.json()
        assert body["detail"] == "Too many searches, please wait and try again."
        assert isinstance(body["retry_after"], int) and body["retry_after"] >= 1
        assert body["remaining"] == 0
        assert int(r.headers["retry-after"]) == body["retry_after"]
        assert r.headers["x-ratelimit-remaining"] == "0"
    assert len(resolve_mocks["extract_calls"]) == 2


def test_resolve_limit_ip_level_shared_across_sessions(
        monkeypatch, resolve_mocks, engine):
    """The IP level of the resolve limit is shared between sessions (as in
    the search ladder): two cookie sessions from one address run into one
    counter; the SEARCH stays free: the resolve limit does not spend it.
    The search goes through the stubbed engine (engine, as the neighbors):
    the real one without an LLM key would go to a raw YouTube search, and
    the card to iTunes."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_CLEANUP_INTERVAL_SEC", "0")
    monkeypatch.setenv("WEB_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SESSION_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SUBNET_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_RESOLVE_RATE_LIMIT_PER_HOUR", "2")
    app = web_app.create_app()
    with TestClient(app) as c1:  # the first session: both slots are its own
        assert c1.post("/api/resolve", json={"video_id": VALID_VID}).status_code == 200
        assert c1.post("/api/resolve", json={"video_id": VID2}).status_code == 200
    with TestClient(app) as c2:  # a new cookie, the same testclient address
        assert c2.post("/api/resolve", json={"video_id": VID3}).status_code == 429
        # and the search lives on its own ladder and is free
        assert c2.get("/api/search", params={"q": "x"}).status_code == 200


# ---------- (c) a resolve cache hit is free everywhere ----------

def test_resolve_cache_hit_free_and_counts_nowhere(monkeypatch, resolve_mocks, engine):
    """A resolve_cache hit spends neither the resolve limit nor (all the
    more) the search ladder: remaining does not go down, the hit passes
    even with the resolve limit exhausted; the search slots are intact
    after the resolve activity."""
    with _client(monkeypatch, WEB_RATE_LIMIT_PER_HOUR="1",
                 WEB_SESSION_RATE_LIMIT_PER_HOUR="1",
                 WEB_RESOLVE_RATE_LIMIT_PER_HOUR="2") as c:
        first = c.post("/api/resolve", json={"video_id": VALID_VID})
        assert first.status_code == 200 and first.json()["remaining"] == 1
        # a hit of the same id: remaining did not go down (the slot is NOT spent)
        hit = c.post("/api/resolve", json={"video_id": VALID_VID})
        assert hit.status_code == 200 and hit.headers["x-cache"] == "hit"
        assert hit.json()["remaining"] == 1
        # the second live slot: for another track; the resolve limit is exhausted
        second = c.post("/api/resolve", json={"video_id": VID2})
        assert second.status_code == 200 and second.json()["remaining"] == 0
        # the third live one: 429, but the HIT passes by the limit (the probe BEFORE)
        assert c.post("/api/resolve", json={"video_id": VID3}).status_code == 429
        assert c.post("/api/resolve", json={"video_id": VALID_VID}).headers["x-cache"] == "hit"
        # the search ladder is untouched by the resolve activity: its own slot is intact
        assert c.get("/api/search", params={"q": "a"}).status_code == 200
    assert len(resolve_mocks["extract_calls"]) == 2  # hits: past the engine


# ---------- (d) the default 30/h ----------

def test_resolve_default_limit_thirty(monkeypatch, resolve_mocks, engine):
    """Without an env override the resolve limit is 30/hour: the 30th live
    resolve passes, the 31st: 429 (more generous than the 3/h search, but
    not unlimited)."""
    # env is NOT set (and is removed if it got into the process from outside):
    # the default is checked
    monkeypatch.delenv("WEB_RESOLVE_RATE_LIMIT_PER_HOUR", raising=False)
    for k, v in {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
                 "LASTFM_API_KEY": "", "WEB_CLEANUP_INTERVAL_SEC": "0",
                 "WEB_RATE_LIMIT_PER_HOUR": "100000",
                 "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
                 "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000"}.items():
        monkeypatch.setenv(k, v)
    with TestClient(web_app.create_app()) as c:
        for i in range(30):
            r = c.post("/api/resolve", json={"video_id": _vid(i)})
            assert r.status_code == 200, i
        assert c.post("/api/resolve", json={"video_id": _vid(30)}).status_code == 429
        # the search is still on its own ladder: not hit by the 30 resolves
        assert c.get("/api/search", params={"q": "a"}).status_code == 200
    assert len(resolve_mocks["extract_calls"]) == 30
