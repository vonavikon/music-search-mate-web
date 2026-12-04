"""Ceilings for the whole process: a botnet from different addresses fits into
the limit of each address, so search, audio preparation and facts are counted
per process separately. The hour windows are sliding, 0 switches a ceiling
off. The network is mocked as in test_abuse.py.
"""
import datetime
import logging
import time

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut
from web import facts as web_facts

_SIZE = 5000  # a "track" in the media cache: 5000 bytes


def _pin_utc_clock(monkeypatch, hour, minute=0, second=0):
    """Freeze the app's wall clock at a time of the UTC day. The retry delay
    of a daily limit is the time left until the UTC midnight, so a test with
    a fixed bound on it would fail in the last hour of the day."""
    real = datetime.datetime

    class Pinned(real):
        @classmethod
        def now(cls, tz=None):
            return real.now(tz).replace(hour=hour, minute=minute, second=second,
                                        microsecond=0)

    monkeypatch.setattr(web_app, "datetime", Pinned)


def _cand(vid="abc12345678"):
    return Candidate(vid, "Artist - Track", "Artist - Topic", 240, 1000, 0.9,
                     source="youtube")


def _found(vid="abc12345678"):
    return SearchOut(intent="this_track", signals={}, queries=["q"], assoc=[],
                     candidates=[_cand(vid)], best_index=0, confidence="high")


@pytest.fixture
def engine(monkeypatch):
    state = {"out": SearchOut(intent="this_track", signals={}, queries=["q"],
                              assoc=[], candidates=[], best_index=-1,
                              confidence="high"), "calls": 0}

    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          on_progress=None, metadata_svc=None, trace=None):
        state["calls"] += 1
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


@pytest.fixture
def media_engine(monkeypatch, tmp_path):
    """yt-dlp is replaced with a fixture file; real downloads are counted."""
    state = {"calls": 0}

    async def fake_download(self, url, on_progress=None):
        state["calls"] += 1
        dl_dir = tmp_path / "dl_x"
        dl_dir.mkdir(exist_ok=True)
        f = dl_dir / "track.m4a"
        f.write_bytes(b"ab" * (_SIZE // 2))
        vid = url.rsplit("=", 1)[-1]
        return (str(f), None,
                {"id": vid, "channel": "Artist - Topic",
                 "title": "Artist - Track"})

    monkeypatch.setattr("services.media.MediaService.download_audio", fake_download)
    return state


@pytest.fixture
def quiet_meta(monkeypatch):
    async def fake_resolve(self, info, video_id):
        return None

    def fake_enrich(path, *, track, artist, album="", year="",
                    artwork=None, fallback_thumb=None):
        return path

    monkeypatch.setattr("services.metadata.MetadataService.resolve", fake_resolve)
    monkeypatch.setattr("services.tag_enrichment.enrich", fake_enrich)


@pytest.fixture
def fact_mocks(monkeypatch):
    """The context by video_id, the fact cache and sonar without network."""
    state = {"cache": {}, "sonar_calls": 0, "resolved": [], "sonar_args": []}

    async def fake_resolve(cfg, metadata, video_id):
        state["resolved"].append(video_id)
        return {"artist": f"Artist {video_id}", "track": f"Track {video_id}",
                "album": "Album", "year": "2000"}

    async def fake_get_cached(artist, track, lang):
        return state["cache"].get((artist, track, lang))

    async def fake_save_cached(artist, track, lang, fact):
        state["cache"][(artist, track, lang)] = fact

    async def fake_sonar(bothub, artist, track, album="", year="", lang="ru", trace=None):
        state["sonar_calls"] += 1
        state["sonar_args"].append((artist, track))
        return "Альбом записан в Копенгагене."

    monkeypatch.setattr(web_facts, "resolve_track_context", fake_resolve)
    monkeypatch.setattr(web_facts, "get_cached_fact", fake_get_cached)
    monkeypatch.setattr(web_facts, "save_cached_fact", fake_save_cached)
    monkeypatch.setattr(web_facts, "sonar_track_fact", fake_sonar)
    return state


def _env(monkeypatch, tmp_path, **env):
    base = {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
            "LASTFM_API_KEY": "", "WEB_CLEANUP_INTERVAL_SEC": "0",
            "WEB_MEDIA_CACHE_DIR": str(tmp_path / "web-media"),
            "LANGFUSE_PUBLIC_KEY": "", "LANGFUSE_SECRET_KEY": "",
            "LANGFUSE_HOST": "", "WEB_LANGFUSE_PUBLIC_KEY": "",
            "WEB_LANGFUSE_SECRET_KEY": "",
            "WEB_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000"}
    base.update(env)
    for k, v in base.items():
        monkeypatch.setenv(k, v)
    return web_app.create_app()


def _is_429(r, detail: str) -> bool:
    return (r.status_code == 429 and r.json()["detail"] == detail
            and r.headers["retry-after"].isdigit())


# ---------- search ----------

def test_search_ceiling_stops_new_searches_but_not_cache_hits(monkeypatch, tmp_path,
                                                              engine, quiet_meta):
    monkeypatch.setenv("WEB_SEARCH_GLOBAL_PER_HOUR", "1")
    engine["out"] = _found()
    with TestClient(_env(monkeypatch, tmp_path)) as c:
        busy = web_app._MSG["search_busy"]
        first = c.get("/api/search", params={"q": "первый запрос"})
        assert first.status_code == 200
        second = c.get("/api/search", params={"q": "второй запрос"})
        assert _is_429(second, busy["ru"])
        assert 1 <= int(second.headers["retry-after"]) <= 3600
        sse = c.get("/api/search/stream", params={"q": "третий запрос", "lang": "en"})
        assert _is_429(sse, busy["en"])
        # a repeat of one's own search is served from the cache even with the ceiling closed
        again = c.get("/api/search", params={"q": "первый запрос"})
        assert again.status_code == 200 and again.json()["cache"] is True
    assert engine["calls"] == 1  # the second and the third search did not reach the engine


def test_search_ceiling_off_when_zero(monkeypatch, tmp_path, engine, quiet_meta):
    monkeypatch.setenv("WEB_SEARCH_GLOBAL_PER_HOUR", "0")
    with TestClient(_env(monkeypatch, tmp_path)) as c:
        for i in range(3):
            assert c.get("/api/search", params={"q": f"запрос {i}"}).status_code == 200
    assert engine["calls"] == 3


def test_resolve_ceiling_stops_new_opens_but_not_cache_hits(monkeypatch, tmp_path):
    """Opening a card by link starts yt-dlp from the server address: it has
    its own ceiling per process, a cache hit is free."""
    monkeypatch.setenv("WEB_RESOLVE_GLOBAL_PER_HOUR", "1")
    calls = []

    async def fake_resolve(self, video_id, q="", session_id="", lang="ru"):
        calls.append(video_id)
        return {"video_id": video_id, "title": "Artist - Track",
                "channel": "Artist - Topic", "artist": "Artist",
                "duration": 240, "views": 1000, "year": None, "album": None,
                "artwork_url": None, "bio": None, "score": 0.9,
                "source": "youtube"}

    monkeypatch.setattr(web_pipeline.WebPipeline, "resolve", fake_resolve)
    with TestClient(_env(monkeypatch, tmp_path)) as c:
        body = {"video_id": "aaaaaaaaaa1"}
        first = c.post("/api/resolve", json=body)
        assert first.status_code == 200
        second = c.post("/api/resolve", json={"video_id": "bbbbbbbbbb2"})
        assert _is_429(second, web_app._MSG["rate_limited"]["ru"])
        assert 1 <= int(second.headers["retry-after"]) <= 3600
        again = c.post("/api/resolve", json=body)
        assert again.status_code == 200 and again.headers["x-cache"] == "hit"
    assert calls == ["aaaaaaaaaa1"]


def test_lyrics_ceiling(monkeypatch, tmp_path):
    """A cache miss goes to LRCLIB and writes an entry into the shared cache:
    from their side the process has one address, so there is a ceiling per
    process here too."""
    monkeypatch.setenv("WEB_LYRICS_GLOBAL_PER_HOUR", "1")
    calls = []

    async def fake_get(http, artist, track, duration):
        calls.append(track)
        return None  # a network failure: no entry in the cache, every request is live

    monkeypatch.setattr(web_app, "_lrclib_get", fake_get)
    with TestClient(_env(monkeypatch, tmp_path)) as c:
        assert c.get("/api/lyrics",
                     params={"artist": "A", "track": "T"}).status_code == 200
        second = c.get("/api/lyrics", params={"artist": "A", "track": "U"})
        assert _is_429(second, web_app._MSG["rate_limited"]["ru"])
    assert calls == ["T"]


# ---------- audio preparation ----------

def test_prep_ceiling_limits_stream_misses_and_keeps_ready_files(monkeypatch, tmp_path,
                                                                 media_engine, quiet_meta):
    monkeypatch.setenv("WEB_STREAM_PREP_GLOBAL_PER_HOUR", "1")
    limited = web_app._MSG["stream_limited"]["ru"]
    with TestClient(_env(monkeypatch, tmp_path)) as c:
        assert c.get("/api/stream/aaaaaaaaaa1").status_code == 200
        second = c.get("/api/stream/bbbbbbbbbb2")
        assert _is_429(second, limited)
        assert 1 <= int(second.headers["retry-after"]) <= 3600
        # a ready file does not depend on the ceiling: both in full and by range
        assert c.get("/api/stream/aaaaaaaaaa1").status_code == 200
        part = c.get("/api/stream/aaaaaaaaaa1", headers={"Range": "bytes=0-99"})
        assert part.status_code == 206 and len(part.content) == 100
    assert media_engine["calls"] == 1


def test_prep_ceiling_off_when_zero(monkeypatch, tmp_path, media_engine, quiet_meta):
    monkeypatch.setenv("WEB_STREAM_PREP_GLOBAL_PER_HOUR", "0")
    with TestClient(_env(monkeypatch, tmp_path)) as c:
        for vid in ("aaaaaaaaaa1", "bbbbbbbbbb2", "cccccccccc3"):
            assert c.get(f"/api/stream/{vid}").status_code == 200
    assert media_engine["calls"] == 3


def test_prewarm_after_search_counts_against_the_prep_ceiling(monkeypatch, tmp_path,
                                                              engine, quiet_meta):
    """The prewarm after a search and GET /api/stream share one preparation
    ceiling: otherwise a flow of searches bypasses it with background
    downloads."""
    monkeypatch.setenv("WEB_AUDIO_PREWARM", "1")
    monkeypatch.setenv("WEB_STREAM_PREP_GLOBAL_PER_HOUR", "1")
    calls = []
    app = _env(monkeypatch, tmp_path)

    async def fake_prepare(vid):
        calls.append(vid)

    with TestClient(app) as c:
        app.state.media.prepare = fake_prepare
        for i, vid in enumerate(("pw123456789", "pw987654321")):
            engine["out"] = _found(vid)
            assert c.get("/api/search/stream",
                         params={"q": f"запрос {i}"}).status_code == 200
        deadline = time.time() + 2.0
        while time.time() < deadline and "pw123456789" not in calls:
            time.sleep(0.02)
        # a window for the second prewarm: there was none, and the search finished meanwhile
        time.sleep(0.2)
        assert calls == ["pw123456789"]
        # the slot is taken by the prewarm: a new track is not prepared by a direct GET
        blocked = c.get("/api/stream/zz123456789")
        assert _is_429(blocked, web_app._MSG["stream_limited"]["ru"])
    assert engine["calls"] == 2


# ---------- facts ----------

def test_fact_context_ceiling_skips_the_cascade_not_the_fact(monkeypatch, tmp_path,
                                                             fact_mocks):
    """The context cascade goes to YouTube from the server address: it has its
    own ceiling per process. Closed: the context is not collected, the fact
    is searched by the request itself. There is no denial of service here on
    purpose: otherwise one address sending requests would close the fact
    button for everybody."""
    monkeypatch.setenv("WEB_FACT_CONTEXT_GLOBAL_PER_HOUR", "1")
    with TestClient(_env(monkeypatch, tmp_path, WEB_FACT_DAILY_LIMIT="100",
                         WEB_FACT_GLOBAL_DAILY_LIMIT="0")) as c:
        first = c.get("/api/fact", params={"q": "metallica", "video_id": "v111111111"})
        assert first.status_code == 200
        second = c.get("/api/fact", params={"q": "nirvana", "video_id": "v222222222"})
        assert second.status_code == 200 and second.json()["cached"] is False
    assert fact_mocks["resolved"] == ["v111111111"]
    # the first fact from the track context, the second by the request
    assert fact_mocks["sonar_args"] == [("Artist v111111111", "Track v111111111"),
                                        ("", "nirvana")]


def test_fact_context_ceiling_off_when_zero(monkeypatch, tmp_path, fact_mocks):
    monkeypatch.setenv("WEB_FACT_CONTEXT_GLOBAL_PER_HOUR", "0")
    with TestClient(_env(monkeypatch, tmp_path, WEB_FACT_DAILY_LIMIT="100",
                         WEB_FACT_GLOBAL_DAILY_LIMIT="0")) as c:
        for i, vid in enumerate(("v111111111", "v222222222")):
            r = c.get("/api/fact", params={"q": f"запрос {i}", "video_id": vid})
            assert r.status_code == 200
    assert fact_mocks["resolved"] == ["v111111111", "v222222222"]
    assert fact_mocks["sonar_calls"] == 2


def test_fact_daily_ceiling_leaves_cache_hits_free(monkeypatch, tmp_path, fact_mocks):
    monkeypatch.setenv("WEB_FACT_GLOBAL_DAILY_LIMIT", "1")
    busy = web_app._MSG["fact_busy"]["ru"]
    _pin_utc_clock(monkeypatch, hour=12)
    with TestClient(_env(monkeypatch, tmp_path, WEB_FACT_DAILY_LIMIT="100")) as c:
        first = c.get("/api/fact", params={"q": "metallica", "video_id": "v111111111"})
        assert first.status_code == 200 and first.json()["cached"] is False
        second = c.get("/api/fact", params={"q": "nirvana", "video_id": "v222222222"})
        assert _is_429(second, busy)
        # the daily ceiling resets at the UTC midnight: half a day from noon
        assert int(second.headers["retry-after"]) == 12 * 3600 + 1
        # a cache hit is free even with the ceiling closed (as with the address limit)
        again = c.get("/api/fact", params={"q": "metallica", "video_id": "v111111111"})
        assert again.status_code == 200 and again.json()["cached"] is True
    assert fact_mocks["sonar_calls"] == 1


def test_fact_daily_ceiling_is_checked_after_the_address_limit(monkeypatch, tmp_path,
                                                               fact_mocks):
    """The address limit fires first: such a request does not burn a slot of
    the process ceiling, and the visitor sees their own reason, not the
    common one."""
    with TestClient(_env(monkeypatch, tmp_path, WEB_FACT_DAILY_LIMIT="1",
                         WEB_FACT_GLOBAL_DAILY_LIMIT="1")) as c:
        assert c.get("/api/fact", params={"q": "metallica"}).status_code == 200
        mine = c.get("/api/fact", params={"q": "nirvana"})
        assert _is_429(mine, web_app._MSG["fact_limited"]["ru"])
    assert fact_mocks["sonar_calls"] == 1


# ---------- the ceilings are visible in the startup log ----------

def test_startup_log_names_the_ceilings(monkeypatch, tmp_path, caplog,
                                        engine, quiet_meta):
    monkeypatch.setenv("WEB_SEARCH_GLOBAL_PER_HOUR", "1")
    monkeypatch.setenv("WEB_STREAM_PREP_GLOBAL_PER_HOUR", "0")
    monkeypatch.setenv("WEB_FACT_CONTEXT_GLOBAL_PER_HOUR", "2")
    monkeypatch.setenv("WEB_FACT_GLOBAL_DAILY_LIMIT", "3")
    monkeypatch.setenv("WEB_LYRICS_GLOBAL_PER_HOUR", "4")
    with caplog.at_level(logging.INFO, logger="web.app"):
        with TestClient(_env(monkeypatch, tmp_path)):
            pass
    assert ("process ceilings: search=1/h, resolve=600/h, lyrics=4/h, prep=0/h, "
            "fact_ctx=2/h, fact=3/day") in caplog.text
