"""Tests for the exact-repeat search cache (web/search_cache.py).

No network: the engine is mocked (as in test_api.py) and the cache SQLite
file lives in the per-test WEB_DATA_DIR (conftest). Storage unit tests write
to tmp_path directly. Raw table rows are read through a separate aiosqlite
connection (WAL allows a reader while the writer is open).
"""
import asyncio
import hashlib
import json
import os
import time
from pathlib import Path

import aiosqlite
import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut
from web.search_cache import (SearchCache, cache_key, is_cacheable_response,
                              normalize_query)


def _cand(vid="abc12345678", title="Artist - Track", channel="Artist - Topic",
          duration=240, views=1000, score=0.9, source="youtube"):
    return Candidate(vid, title, channel, duration, views, score, source=source)


def _out(**kw):
    base = dict(intent="this_track", signals={}, queries=["q"], assoc=[],
                candidates=[], best_index=-1, confidence="high")
    base.update(kw)
    return SearchOut(**base)


@pytest.fixture
def engine(monkeypatch):
    """Stub for search_candidates: counts calls, returns a prepared result."""
    state = {"out": _out(), "raise": None, "calls": []}

    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          on_progress=None, metadata_svc=None, trace=None):
        state["calls"].append({"description": description})
        if state["raise"] is not None:
            raise state["raise"]
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


@pytest.fixture
def card_meta(monkeypatch):
    """Card cascade without network access."""
    async def fake_resolve(self, info, video_id):
        return None

    monkeypatch.setattr("services.metadata.MetadataService.resolve", fake_resolve)
    return None


@pytest.fixture
def client(monkeypatch):
    """App without API keys and without hourly limits (cache isolation via WEB_DATA_DIR)."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_RATE_LIMIT_PER_HOUR", "100000")
    # the whole rate-limit ladder is off: the 3/h defaults would break
    # tests that run several different searches
    monkeypatch.setenv("WEB_SESSION_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SUBNET_RATE_LIMIT_PER_HOUR", "100000")
    app = web_app.create_app()
    with TestClient(app) as c:
        yield c


def _db_file() -> Path:
    return Path(os.environ["WEB_DATA_DIR"]) / "search-cache.db"


async def _raw_rows() -> list:
    async with aiosqlite.connect(_db_file()) as db:
        async with db.execute(
                "SELECT key, lang, hits, response_json FROM search_cache") as cur:
            return await cur.fetchall()


def _sse_events(text: str) -> list:
    """Typed events of the base SSE contract. Named frames of the candidate
    queue (event: cand, live cover queue) are a separate channel: their data
    has no "type" and is skipped here."""
    events = []
    for block in text.strip().split("\n\n"):
        lines = block.splitlines()
        if lines and lines[0].startswith("event: "):
            continue  # named frame (cand) is not a typed event
        events.extend(json.loads(line[len("data: "):])
                      for line in lines if line.startswith("data: "))
    return events


# ---------- unit: storage ----------

def test_put_get_roundtrip(tmp_path):
    """put/get: the response comes back whole; per-request fields are not stored."""
    cache = SearchCache(tmp_path / "c.db")
    resp = {"status": "ok", "card": {"video_id": "x"}, "finalists": [],
            "took_ms": 1234, "remaining": 7}

    async def flow():
        await cache.put("k1", "ru", resp)
        got1 = await cache.get("k1")
        got2 = await cache.get("k1")
        await cache.aclose()
        return got1, got2

    got1, got2 = asyncio.run(flow())
    # took_ms/remaining are per-request and absent from the cache; the rest is verbatim
    assert got1 == {"status": "ok", "card": {"video_id": "x"}, "finalists": []}
    assert got2 == got1
    # miss on an unknown key
    assert asyncio.run(SearchCache(tmp_path / "c.db").get("nope")) is None


def test_ttl_expired_is_miss(tmp_path):
    """An entry older than the TTL (30 days) is a miss; the row is deleted lazily."""
    cache = SearchCache(tmp_path / "c.db", ttl_days=30)

    async def flow():
        await cache.put("k1", "ru", {"status": "ok"})
        # move created_ts 31 days back directly in the table
        async with aiosqlite.connect(tmp_path / "c.db") as db:
            await db.execute(
                "UPDATE search_cache SET created_ts = ?", (time.time() - 31 * 86400,))
            await db.commit()
        got = await cache.get("k1")
        async with aiosqlite.connect(tmp_path / "c.db") as db:
            async with db.execute("SELECT COUNT(*) FROM search_cache") as cur:
                n = (await cur.fetchone())[0]
        await cache.aclose()
        return got, n

    got, n = asyncio.run(flow())
    assert got is None
    assert n == 0  # the expired row is deleted, not returned


def test_hits_increment(tmp_path):
    """Every hit increments hits (the cache usefulness counter)."""
    cache = SearchCache(tmp_path / "c.db")

    async def flow():
        await cache.put("k1", "ru", {"status": "ok"})
        for _ in range(3):
            await cache.get("k1")
        async with aiosqlite.connect(tmp_path / "c.db") as db:
            async with db.execute("SELECT hits FROM search_cache") as cur:
                hits = (await cur.fetchone())[0]
        await cache.aclose()
        return hits

    assert asyncio.run(flow()) == 3


def test_normalize_key_variants():
    """Key normalization: case, double spaces, the Cyrillic letter yo folded to e, trailing punctuation."""
    assert normalize_query("Depeche Mode  ENJOY…") == "depeche mode enjoy"
    assert cache_key("Depeche Mode  ENJOY…", "ru") == cache_key("depeche mode enjoy", "ru")
    assert cache_key("Ёлка зелёная", "ru") == cache_key("елка зеленая", "ru")
    assert cache_key("наслаждайся тишиной!.", "ru") == cache_key("наслаждайся тишиной", "ru")
    # lang is part of the key: ru and en are separate entries
    assert cache_key("metallica", "ru") != cache_key("metallica", "en")


def test_cache_key_schema_version():
    """Schema version in the key material: the current key DIFFERS from the
    legacy format (sha256 without a version) and stays bare sha256 hex, so
    rows of different generations are indistinguishable in the table and
    no cleanup of legacy rows exists."""
    old = hashlib.sha256(
        f"{normalize_query('metallica one')}|ru".encode("utf-8")).hexdigest()
    new = cache_key("metallica one", "ru")
    assert new != old  # the schema version changes the key: legacy entries are unreachable
    assert len(new) == len(old) == 64
    assert all(c in "0123456789abcdef" for c in new + old)
    # the same normalization applies on top: versioned keys still collapse variants
    assert cache_key("  Metallica  ONE… ", "ru") == new


def test_old_generation_row_isolated(tmp_path):
    """Generation isolation: a row under the LEGACY key (sha256 without the
    schema version, written directly to sqlite) is NOT read through the
    current cache_key; there is no cleanup or migration for it (the TTL
    removes it), and a fresh response is written next to it under another
    key."""
    cache = SearchCache(tmp_path / "c.db")
    q, lang = "daft punk", "en"
    old_key = hashlib.sha256(
        f"{normalize_query(q)}|{lang}".encode("utf-8")).hexdigest()

    async def flow():
        # put creates the file/schema; a direct UPDATE switches the row key
        # to the legacy format, as a row from a pre-versioning generation
        await cache.put(cache_key(q, lang), lang, {"status": "ok"})
        async with aiosqlite.connect(tmp_path / "c.db") as db:
            await db.execute("UPDATE search_cache SET key=?", (old_key,))
            await db.commit()
        got = await cache.get(cache_key(q, lang))  # current-generation key
        await cache.put(cache_key(q, lang), lang, {"status": "ok"})
        async with aiosqlite.connect(tmp_path / "c.db") as db:
            async with db.execute(
                    "SELECT key FROM search_cache") as cur:
                keys = {r[0] for r in await cur.fetchall()}
        await cache.aclose()
        return got, keys

    got, keys = asyncio.run(flow())
    assert got is None  # legacy row is unreachable: the repeat goes the live path
    # the orphan is neither deleted nor overwritten; the new key sits beside it
    assert keys == {old_key, cache_key(q, lang)}


def test_is_cacheable_statuses():
    """ok/clarify/pick_list are cacheable; degraded/blocked/empty and
    responses with budget_exhausted are not (a spent budget is not a search
    result)."""
    for status in ("ok", "clarify", "pick_list"):
        assert is_cacheable_response({"status": status}) is True
    for status in ("degraded", "blocked", "empty"):
        assert is_cacheable_response({"status": status}) is False
    assert is_cacheable_response({"status": "ok", "budget_exhausted": True}) is False
    assert is_cacheable_response(None) is False


# ---------- integration: /api/search ----------

def test_search_repeat_cache_true(client, engine, card_meta):
    """A repeat of the same query in a different surface form returns
    cache:true; the engine is called once, the card is the same, took_ms is real."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    first = client.get("/api/search", params={"q": "metallica one"}).json()
    # the same query spelled differently: NFKC + lowercase + punctuation stripping give one key
    second = client.get("/api/search", params={"q": "  Metallica  ONE… "}).json()
    assert first["status"] == "ok" and "cache" not in first
    assert second["cache"] is True
    assert second["card"] == first["card"]
    assert isinstance(second["took_ms"], int) and second["took_ms"] >= 0
    assert len(engine["calls"]) == 1  # the heavy path runs exactly once


def test_context_and_exclude_bypass_cache(client, engine, card_meta):
    """context/exclude always bypass the cache (refinements and the «Не то»
    button (RU: "Not it") stay live), even when the plain search is already
    cached."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    client.get("/api/search", params={"q": "daft punk"})           # cached now
    with_ctx = client.get("/api/search", params={"q": "daft punk", "context": "вчера"})
    with_excl = client.get("/api/search", params={"q": "daft punk",
                                                  "exclude": "aaaaaaaaaa1"})
    assert with_ctx.status_code == 200 and with_excl.status_code == 200
    assert "cache" not in with_ctx.json() and "cache" not in with_excl.json()
    assert len(engine["calls"]) == 3  # all three reach the engine


def test_degraded_blocked_not_cached(client, engine, card_meta):
    """degraded/blocked are not stored: every repeat goes to the engine again."""
    engine["out"] = _out(candidates=[_cand(vid="d1")], best_index=0, degraded=True)
    d1 = client.get("/api/search", params={"q": "beatles"}).json()
    d2 = client.get("/api/search", params={"q": "beatles"}).json()
    assert d1["status"] == "degraded" and "cache" not in d2
    engine["out"] = _out(block="drugs")
    b1 = client.get("/api/search", params={"q": "запрещённое"}).json()
    b2 = client.get("/api/search", params={"q": "запрещённое"}).json()
    assert b1["status"] == "blocked" and "cache" not in b2
    assert len(engine["calls"]) == 4  # no response comes from the cache


def test_lang_separate_entries(client, engine, card_meta):
    """ru and en are different keys: two live searches, then one hit each."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    ru1 = client.get("/api/search", params={"q": "metallica", "lang": "ru"}).json()
    en1 = client.get("/api/search", params={"q": "metallica", "lang": "en"}).json()
    ru2 = client.get("/api/search", params={"q": "metallica", "lang": "ru"}).json()
    en2 = client.get("/api/search", params={"q": "metallica", "lang": "en"}).json()
    assert "cache" not in ru1 and "cache" not in en1
    assert ru2["cache"] is True and en2["cache"] is True
    assert len(engine["calls"]) == 2
    rows = asyncio.run(_raw_rows())
    assert len(rows) == 2
    assert {r[1] for r in rows} == {"ru", "en"}  # lang is stored separately
    assert rows[0][0] != rows[1][0]              # the keys differ


def test_old_generation_row_not_masking_engine(client, engine, card_meta):
    """A legacy ok response (key WITHOUT the schema version) does not mask
    the engine: the repeat of the same query goes to the engine, the fresh
    entry is written under the versioned key, and the legacy orphan stays
    until the TTL."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    q, lang = "generation gap", "ru"
    old_key = hashlib.sha256(
        f"{normalize_query(q)}|{lang}".encode("utf-8")).hexdigest()
    first = client.get("/api/search", params={"q": q, "lang": lang}).json()

    async def to_old_generation():
        # switch the only row key to the legacy format: the entry pretends
        # to predate the schema version
        async with aiosqlite.connect(_db_file()) as db:
            await db.execute("UPDATE search_cache SET key=?", (old_key,))
            await db.commit()

    asyncio.run(to_old_generation())
    second = client.get("/api/search", params={"q": q, "lang": lang}).json()
    third = client.get("/api/search", params={"q": q, "lang": lang}).json()

    assert first["status"] == "ok" and "cache" not in first
    assert "cache" not in second      # live path: the legacy orphan is not read
    assert third["cache"] is True     # the fresh entry of the new generation is read
    assert len(engine["calls"]) == 2  # the legacy ok row does not mask the engine
    rows = asyncio.run(_raw_rows())
    assert len(rows) == 2             # the orphan is not deleted: no cleanup or migration
    assert {r[0] for r in rows} == {old_key, cache_key(q, lang)}


def test_cache_hit_free_no_limit_slot(monkeypatch, engine, card_meta):
    """A hit does NOT spend a ladder slot: remaining does not drop after the repeat."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("WEB_RATE_LIMIT_PER_HOUR", "2")
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    with TestClient(web_app.create_app()) as c:
        first = c.get("/api/search", params={"q": "a"})
        repeat = c.get("/api/search", params={"q": "a"})   # hit: free
        other = c.get("/api/search", params={"q": "b"})    # 2nd slot still available
        third = c.get("/api/search", params={"q": "c"})    # no slots left
    assert [r.status_code for r in (first, repeat, other, third)] == [200, 200, 200, 429]
    assert repeat.json()["cache"] is True
    # remaining does not drop after the repeat: the hit spends no slot
    assert first.json()["remaining"] == 1
    assert repeat.json()["remaining"] == 1
    assert other.json()["remaining"] == 0


# ---------- integration: SSE ----------

def test_sse_repeat_stage_and_cache(client, engine, card_meta):
    """SSE repeat: the «Из кеша» stage (RU: "From cache") is NOT shown to
    the user; a hit is a single result event with cache:true; the engine is
    called once."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    first = _sse_events(
        client.get("/api/search/stream", params={"q": "nin", "lang": "ru"}).text)
    second = _sse_events(
        client.get("/api/search/stream", params={"q": "nin", "lang": "ru"}).text)
    types = [e["type"] for e in first]
    # live path: stages/track + terminal result
    assert "result" in types and types[-1] == "result"
    assert "cache" not in first[-1]
    # hit: exactly ONE event, the finished result; no stages and no track
    assert len(second) == 1
    assert second[0]["type"] == "result" and second[0]["cache"] is True
    assert isinstance(second[0]["took_ms"], int)
    assert len(engine["calls"]) == 1
    # EN repeat of another query: also without a stage
    client.get("/api/search/stream", params={"q": "tool", "lang": "en"})
    en = _sse_events(
        client.get("/api/search/stream", params={"q": "tool", "lang": "en"}).text)
    assert len(en) == 1 and en[0]["type"] == "result"


def test_sse_track_event_before_result(client, engine, card_meta):
    """A live search sends a track event with the video_id of the best
    candidate BEFORE result (the front end warms the /api/stream buffer with
    it). Fields: video_id + title of the winner; nothing follows result.
    A cache hit sends no track (no data before result)."""
    engine["out"] = _out(candidates=[_cand(vid="trk12345678", title="Artist - Song")],
                         best_index=0)
    events = _sse_events(
        client.get("/api/search/stream", params={"q": "unique track q"}).text)
    types = [e["type"] for e in events]
    assert "track" in types, f"track-событие пропало: {types}"
    i_track = types.index("track")
    i_result = types.index("result")
    assert i_track < i_result, "track обязан приходить ДО result"
    tr = events[i_track]
    assert tr["video_id"] == "trk12345678"
    assert tr["title"] == "Artist - Song"
    # the card in result is the same track
    assert events[i_result]["card"]["video_id"] == "trk12345678"
    # repeat from cache: one result, no track
    repeat = _sse_events(
        client.get("/api/search/stream", params={"q": "unique track q"}).text)
    assert [e["type"] for e in repeat] == ["result"] and repeat[0]["cache"] is True


def test_sse_track_prewarms_audio(monkeypatch, engine, card_meta):
    """Together with the track event the server warms the audio file in the
    background (media.prepare(video_id)), so a cold yt-dlp run stays off the
    path of the first sound. Tests keep WEB_AUDIO_PREWARM=0 by default
    (conftest); here it is switched on and prepare is replaced by a counter
    (no network)."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SESSION_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SUBNET_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_AUDIO_PREWARM", "1")
    calls = []

    app = web_app.create_app()

    async def fake_prepare(vid):
        calls.append(vid)

    with TestClient(app) as c:
        app.state.media.prepare = fake_prepare
        engine["out"] = _out(candidates=[_cand(vid="pw123456789")], best_index=0)
        events = _sse_events(
            c.get("/api/search/stream", params={"q": "prewarm q"}).text)
        assert any(e["type"] == "track" and e["video_id"] == "pw123456789"
                   for e in events)
        # the background task is asynchronous: let the portal event loop catch up
        deadline = time.time() + 2.0
        while time.time() < deadline and "pw123456789" not in calls:
            time.sleep(0.02)
    assert calls == ["pw123456789"]
