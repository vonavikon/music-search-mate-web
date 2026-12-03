"""Guards against resource exhaustion: limiter memory, the byte budget of
events, reactions counted as events, cache-hit twins, cache evictions per
address, the play counter, negative lyrics records, the card sweep, the
lower bound of client time, bio translation when the budget is spent. The
network is mocked after test_global_ceilings.py.
"""
import os
import sqlite3
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut
from services.metadata import MetaOut
from web import facts as web_facts
from web import feedback as web_feedback
from web.analytics import EVENT_NAMES


def _found(vid="abc12345678"):
    return SearchOut(intent="this_track", signals={}, queries=["q"], assoc=[],
                     candidates=[Candidate(vid, "Artist - Track", "Artist - Topic",
                                           240, 1000, 0.9, source="youtube")],
                     best_index=0, confidence="high")


@pytest.fixture
def engine(monkeypatch):
    state = {"out": _found(), "calls": 0}

    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          on_progress=None, metadata_svc=None, trace=None):
        state["calls"] += 1
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


@pytest.fixture
def quiet_meta(monkeypatch):
    async def fake_resolve(self, info, video_id):
        return None

    monkeypatch.setattr("services.metadata.MetadataService.resolve", fake_resolve)


def _env(monkeypatch, tmp_path, **env):
    base = {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
            "LASTFM_API_KEY": "", "WEB_CLEANUP_INTERVAL_SEC": "0",
            "WEB_MEDIA_CACHE_DIR": str(tmp_path / "web-media"),
            "LANGFUSE_PUBLIC_KEY": "", "LANGFUSE_SECRET_KEY": "",
            "LANGFUSE_HOST": "", "WEB_LANGFUSE_PUBLIC_KEY": "",
            "WEB_LANGFUSE_SECRET_KEY": "",
            "WEB_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_EVENTS_BATCHES_PER_HOUR": "100000",
            "WEB_EVENTS_IP_HOURLY": "100000",
            "WEB_EVENTS_SUBNET_HOURLY": "100000"}
    base.update(env)
    for k, v in base.items():
        monkeypatch.setenv(k, v)
    return web_app.create_app()


def _client(monkeypatch, tmp_path, **env):
    return TestClient(_env(monkeypatch, tmp_path, **env), base_url="https://musicsearchmate.pro")


def _server_events(name: str) -> int:
    db = sqlite3.connect(Path(os.environ["WEB_DATA_DIR"]) / "web-events.db")
    try:
        return db.execute("SELECT COUNT(*) FROM web_events WHERE src='server' AND event=?",
                          (name,)).fetchone()[0]
    finally:
        db.close()


# ---------- limiter memory ----------

def test_limiter_keys_are_capped(monkeypatch):
    """Anyone can change addresses and sessions: the number of keys in the
    limiters is capped, and the oldest go even before the window ends."""
    monkeypatch.setattr(web_app, "_MAX_LIMITER_KEYS", 10)
    daily = web_app.DailyLimiter(5)
    window = web_app.SlidingWindowLimiter(5, 60.0)
    byte = web_app.ByteWindowLimiter(1000, 60.0)
    for i in range(60):
        daily.allow(f"ip{i}")
        window.register(f"ip{i}")
        byte.allow(f"ip{i}", 1)
        byte.allow(f"rejected{i}", 10_000)      # a rejection creates a key too
    assert len(daily._days) <= 10
    assert len(window._hits) <= 10
    assert len(byte._hits) <= 10


def test_byte_window_counts_bytes_not_requests():
    byte = web_app.ByteWindowLimiter(10, 60.0)
    assert byte.allow("a", 6) is True
    assert byte.allow("a", 6) is False            # a rejection takes nothing
    assert byte.allow("a", 4) is True
    assert byte.allow("a", 1) is False
    assert byte.allow("b", 10) is True            # another key is independent


# ---------- analytics events ----------

def _event_name() -> str:
    return sorted(EVENT_NAMES)[0]


def test_events_byte_budget_rejects_a_fat_stream(monkeypatch, tmp_path):
    """Batch counters do not see the body size: the budget counts bytes."""
    with _client(monkeypatch, tmp_path, WEB_EVENTS_BYTES_PER_HOUR_IP="3000") as c:
        batch = [{"event": _event_name(), "props": {"pad": "x" * 1800}}]
        first = c.post("/api/events", json={"events": batch})
        second = c.post("/api/events", json={"events": batch})
        assert first.status_code == 200, first.text
        assert second.status_code == 429


def test_verdict_events_are_capped_per_address(monkeypatch, tmp_path):
    """A verdict batch is allowed five times as often as the general batch
    for the same 50 events: verdicts count as events per address, and the
    extra ones are not stored."""
    with _client(monkeypatch, tmp_path, WEB_VERDICT_EVENTS_PER_HOUR_IP="2") as c:
        events = [{"event": "verdict_miss",
                   "props": {"search_id": f"{i:032x}", "video_id": "dQw4w9WgXcQ"}}
                  for i in range(3)]
        r = c.post("/api/events", json={"events": events})
    assert r.status_code == 200 and r.json()["accepted"] == 2, r.text


def test_cache_hit_twin_is_written_once_a_minute(monkeypatch, tmp_path, engine,
                                                 quiet_meta):
    """A cache hit is free and outside the ladder: the server twin of the
    search is written at most once a minute per session, otherwise any
    address could write rows to the database without limits."""
    with _client(monkeypatch, tmp_path) as c:
        assert c.get("/api/search", params={"q": "первый"}).status_code == 200
        for _ in range(4):
            again = c.get("/api/search", params={"q": "первый"})
            assert again.status_code == 200 and again.json()["cache"] is True
    assert engine["calls"] == 1
    assert _server_events("search_done") == 2       # the live search + the first hit


# ---------- cache eviction on «Не то» (RU: "Not it") ----------

class _TwinDb:
    def __init__(self, sid: str):
        self.sid = sid
        self.record_feedback = AsyncMock()

    async def search_twin(self, search_id: str):
        return self.sid, {"cache_key": "a" * 64}


@pytest.mark.asyncio
async def test_eviction_needs_three_addresses(monkeypatch):
    """A cache hit returns its own search_id: without a threshold one address
    could delete any cached search with two requests. An entry is evicted by
    the third «Не то» (RU: "Not it") from different addresses within half an
    hour; one address does not count, whatever the number of clicks."""
    web_feedback._reset_votes()
    cache = SimpleNamespace(delete=AsyncMock(return_value=True))
    fb = {"search_id": "0" * 32, "video_id": "dQw4w9WgXcQ", "verdict": "miss",
          "intent": None, "chain_pos": None}

    async def miss(ip_hash: str) -> bool:
        res = await web_feedback.record(_TwinDb("sid"), cache, "sid", fb, "ru",
                                        ip_hash=ip_hash)
        return res["invalidated"]

    assert [await miss("h1") for _ in range(5)] == [False] * 5
    assert await miss("h2") is False
    assert await miss("h3") is True
    assert cache.delete.await_count == 1
    assert await miss("h4") is False       # the entry is evicted, the votes start over


@pytest.mark.asyncio
async def test_eviction_threshold_is_a_knob(monkeypatch):
    """WEB_CACHE_MISS_EVICTS=1 gives the single-vote rule: the first «Не то»
    (RU: "Not it") deletes the entry."""
    monkeypatch.setattr(web_feedback, "MISS_EVICTS", 1)
    web_feedback._reset_votes()
    cache = SimpleNamespace(delete=AsyncMock(return_value=True))
    fb = {"search_id": "0" * 32, "video_id": "dQw4w9WgXcQ", "verdict": "miss",
          "intent": None, "chain_pos": None}
    for _ in range(2):
        res = await web_feedback.record(_TwinDb("sid"), cache, "sid", fb, "ru",
                                        ip_hash="h1")
        assert res["invalidated"] is True
    assert cache.delete.await_count == 2


@pytest.mark.asyncio
async def test_eviction_votes_per_address_are_capped(monkeypatch):
    """Plus a per-address counter: at most EVICTS_PER_HOUR_IP votes per hour."""
    monkeypatch.setattr(web_feedback, "EVICTS_PER_HOUR_IP", 2)
    web_feedback._reset_votes()
    assert [web_feedback._evict_allowed("h9") for _ in range(3)] == [True, True, False]
    assert web_feedback._evict_allowed("h8") is True       # another address is not affected


@pytest.mark.asyncio
async def test_record_without_address_keeps_the_old_rule():
    web_feedback._reset_votes()
    cache = SimpleNamespace(delete=AsyncMock(return_value=True))
    fb = {"search_id": "0" * 32, "video_id": "dQw4w9WgXcQ", "verdict": "miss",
          "intent": None, "chain_pos": None}
    for _ in range(30):
        res = await web_feedback.record(_TwinDb("sid"), cache, "sid", fb, "ru")
        assert res["invalidated"] is True


# ---------- envelope time and card sweep ----------

def test_client_ts_has_a_lower_bound():
    now = 1_796_000_000.0
    assert web_app._env_ts(1000, now) == now            # 1970 on a wrong clock
    assert web_app._env_ts(now - 3600, now) == now - 3600
    assert web_app._env_ts(now - 3 * 86400, now) == now
    assert web_app._env_ts(now + 3 * 86400, now) == now  # a future timestamp is cut off as well


def test_sweep_og_cards_removes_only_old_cards(tmp_path):
    d = tmp_path / "ogcache"
    d.mkdir()
    old = time.time() - 31 * 86400
    for name, mtime in (("aaaaaaaaaa1.jpg", old), ("zzzzzzzzz09-placeholder.jpg", old),
                        ("bbbbbbbbbb2.jpg", time.time())):
        f = d / name
        f.write_bytes(b"x")
        os.utime(f, (mtime, mtime))
    assert web_app._sweep_og_cards(d) == 2
    assert sorted(p.name for p in d.iterdir()) == ["bbbbbbbbbb2.jpg"]


# ---------- lyrics and bio ----------

def test_lyrics_negative_record_stays_local(monkeypatch, tmp_path):
    """A negative lyrics record goes only to the local cache, never to the
    shared bot cache (where it would live 360 days without eviction)."""
    async def fake_get(http, artist, track, duration):
        return {"status": 404}

    monkeypatch.setattr(web_app, "_lrclib_get", fake_get)
    app = _env(monkeypatch, tmp_path)
    shared = SimpleNamespace(get_lyrics=AsyncMock(return_value=None),
                             put_lyrics=AsyncMock())
    with TestClient(app, base_url="https://musicsearchmate.pro") as c:
        app.state.pipeline._shared = shared      # shared_meta reads this attribute
        app.state.meta.put_lyrics = AsyncMock()
        r = c.get("/api/lyrics", params={"artist": "Nobody", "track": "Nothing"})
        assert r.status_code == 200 and r.json() == {"found": False}
    shared.put_lyrics.assert_not_awaited()
    app.state.meta.put_lyrics.assert_awaited_once()
    assert app.state.meta.put_lyrics.await_args.kwargs["provider"] == "none"


def test_resolve_skips_bio_translation_once_the_day_budget_is_spent(monkeypatch,
                                                                    tmp_path):
    """Opening a card by link follows the same rule as search: no paid bio
    translation once the daily search budget is spent."""
    calls = []

    async def fake_enrich(self, cand, lang, llm_on=True):
        calls.append(llm_on)
        return MetaOut(artist="Artist", track="Track"), None, None

    class FakeSvc:
        async def extract_url_meta(self, url, net_args=None):
            return {"title": "Artist - Track", "uploader": "Artist",
                    "duration": 240, "thumbnail": ""}

    monkeypatch.setattr(web_pipeline.WebPipeline, "_enrich_winner", fake_enrich)
    monkeypatch.setattr(web_facts, "_get_media_svc", lambda cfg: FakeSvc())
    app = _env(monkeypatch, tmp_path, WEB_RESOLVE_RATE_LIMIT_PER_HOUR="1000")
    with TestClient(app, base_url="https://musicsearchmate.pro") as c:
        pipe = app.state.pipeline
        pipe._budget = 1000
        pipe._usage = SimpleNamespace(searches_today=AsyncMock(return_value=1000))
        body = {"video_id": "aaaaaaaaaa1"}
        assert c.post("/api/resolve", json=body).status_code == 200
        pipe._usage = SimpleNamespace(searches_today=AsyncMock(return_value=5))
        assert c.post("/api/resolve", json={"video_id": "bbbbbbbbbb2"}).status_code == 200
    assert calls == [False, True]
