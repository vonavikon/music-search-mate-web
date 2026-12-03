"""Attacker scenarios against the web layer.

An unauthenticated attacker is simulated: injections in video_id, giant
and garbage requests, cookie rotation, hammering the limits, fact
scraping, cache key poisoning, IP leak checks. The network is mocked in
the same way as in test_api.py, test_limits_analytics.py, test_web_media.py
and test_facts.py.

Only the desired behavior is asserted; the file has no xfail marks.
"""
import asyncio
import re
import urllib.parse
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut
from web import facts as web_facts
from web.search_cache import cache_key

_SIZE = 5000  # "track" in the media cache: 5000 bytes


# ---------- helpers ----------

def _cand(vid="abc12345678"):
    return Candidate(vid, "Artist - Track", "Artist - Topic", 240, 1000, 0.9,
                     source="youtube")


def _out(**kw):
    base = dict(intent="this_track", signals={}, queries=["q"], assoc=[],
                candidates=[], best_index=-1, confidence="high")
    base.update(kw)
    return SearchOut(**base)


@pytest.fixture
def engine(monkeypatch):
    """Instant-response engine: counts calls (the share of live searches)."""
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
def media_engine(monkeypatch, tmp_path):
    """yt-dlp is replaced by a stub file; real downloads are counted."""
    state = {"calls": 0, "raise": None}

    async def fake_download(self, url, on_progress=None):
        state["calls"] += 1
        if state["raise"] is not None:
            raise state["raise"]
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
    """Last.fm/iTunes cascade and ffmpeg tags without the network."""
    async def fake_resolve(self, info, video_id):
        return None

    def fake_enrich(path, *, track, artist, album="", year="",
                    artwork=None, fallback_thumb=None):
        return path

    monkeypatch.setattr("services.metadata.MetadataService.resolve", fake_resolve)
    monkeypatch.setattr("services.tag_enrichment.enrich", fake_enrich)
    return None


@pytest.fixture
def fact_mocks(monkeypatch):
    """Fact layer without the network: context, cache and the sonar reply are controlled."""
    state = {
        "ctx": {"artist": "Metallica", "track": "Master of Puppets",
                "album": "Master of Puppets", "year": "1986"},
        "cache": {},
        "sonar_calls": [],
        "sonar_reply": "Альбом записан в Копенгагене, продюсер Флемминг Расмулсен.",
        "saved": [],
    }

    async def fake_resolve(cfg, metadata, video_id):
        return state["ctx"]

    async def fake_get_cached(artist, track, lang):
        return state["cache"].get((artist, track, lang))

    async def fake_save_cached(artist, track, lang, fact):
        state["saved"].append((artist, track, lang))
        state["cache"][(artist, track, lang)] = fact

    async def fake_sonar(bothub, artist, track, album="", year="", lang="ru", trace=None):
        state["sonar_calls"].append({"artist": artist, "track": track})
        return state["sonar_reply"]

    monkeypatch.setattr(web_facts, "resolve_track_context", fake_resolve)
    monkeypatch.setattr(web_facts, "get_cached_fact", fake_get_cached)
    monkeypatch.setattr(web_facts, "save_cached_fact", fake_save_cached)
    monkeypatch.setattr(web_facts, "sonar_track_fact", fake_sonar)
    return state


def _client(monkeypatch, tmp_path, **env):
    """App with env knobs for the limits; data and the media cache in tmp_path.

    Langfuse keys are blanked: the .env of the machine must not turn tracing
    (and its network timeouts) on in attacker runs."""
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
    # The test scheme equals the base_url scheme: https is needed to check the Secure flag.
    base_url = base.pop("__base_url", "http://test")
    for k, v in base.items():
        monkeypatch.setenv(k, v)
    return TestClient(web_app.create_app(), base_url=base_url)


def _bare_app(monkeypatch):
    """App without TestClient (for direct ASGI calls), tracing off."""
    for k, v in (("BOT_TOKEN", "test-token"), ("BOTHUB_API_KEY", ""),
                 ("LASTFM_API_KEY", ""), ("LANGFUSE_PUBLIC_KEY", ""),
                 ("LANGFUSE_SECRET_KEY", ""), ("LANGFUSE_HOST", ""),
                 ("WEB_LANGFUSE_PUBLIC_KEY", ""), ("WEB_LANGFUSE_SECRET_KEY", ""),
                 ("WEB_CLEANUP_INTERVAL_SEC", "0")):
        monkeypatch.setenv(k, v)
    return web_app.create_app()


async def _raw_call_with_lifespan(app, path: str, query: bytes) -> int:
    """Direct ASGI call inside a started lifespan (the endpoint reaches the
    fact layer instead of failing on the missing pipeline)."""
    async with app.router.lifespan_context(app):
        return await _raw_asgi_call(app, path, query)


async def _raw_asgi_call(app, path: str, query: bytes,
                         cookie: str = "") -> int:
    """Direct ASGI call without an HTTP client: httpx cuts URLs over ~64 KB,
    and an attacker has no such limit."""
    scope = {"type": "http", "asgi": {"version": "3.0"},
             "http_version": "1.1", "method": "GET", "scheme": "http",
             "server": ("testserver", 80), "client": ("testclient", 50000),
             "root_path": "", "path": path, "query_string": query,
             "headers": [(b"host", b"testserver")]}
    if cookie:
        scope["headers"].append((b"cookie", cookie.encode("latin-1")))
    status = None

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        nonlocal status
        if message["type"] == "http.response.start":
            status = message["status"]

    await app(scope, receive, send)
    return status


# ---------- 1. injections in video_id ----------

_STREAM_PATH_INJECTIONS = [
    "/api/stream/../../etc/passwd",
    "/api/stream/..%2F..%2Fetc%2Fpasswd",
    "/api/stream/%2e%2e%2f%2e%2e%2fetc%2fpasswd",
    "/api/stream/etc%2Fpasswd",
    "/api/stream/%2E%2E%5Cwindows%5Csystem32",
    "/api/stream/abc%00def",
    "/api/stream/.", "/api/stream/..",
    "/api/stream/{c}".format(c="a" * 65),   # longer than the regex [A-Za-z0-9_-]{1,64}
]

_DOWNLOAD_PATH_INJECTIONS = [
    "/api/download/../../etc/passwd",
    "/api/download/%2e%2e%2f",
    "/api/download/%2e%2e%2fetc%2fpasswd%00m4a",
    "/api/download/..%5C..%5Csecret",
]


def test_stream_path_injection_no_fs_access(monkeypatch, tmp_path, media_engine):
    """Garbage paths instead of video_id: rejected, zero engine or disk access."""
    with _client(monkeypatch, tmp_path) as c:
        for url in _STREAM_PATH_INJECTIONS:
            r = c.get(url)
            assert r.status_code in (400, 404), url
    assert media_engine["calls"] == 0


def test_download_path_injection_no_fs_access(monkeypatch, tmp_path, media_engine):
    with _client(monkeypatch, tmp_path) as c:
        for url in _DOWNLOAD_PATH_INJECTIONS:
            r = c.get(url)
            assert r.status_code in (400, 404), url
    assert media_engine["calls"] == 0


def test_stream_valid_shape_but_traversal_chars(monkeypatch, tmp_path, media_engine):
    """Id shapes with path tricks inside: the validator rejects them before the disk."""
    with _client(monkeypatch, tmp_path) as c:
        for vid in ("../etc/passwd", "..\\/etc", "a..%2F..b", ".htaccess.",
                    "abc/def/ghi"):
            r = c.get("/api/stream/{v}".format(v=vid))
            assert r.status_code in (400, 404), vid
    assert media_engine["calls"] == 0


def test_fact_garbage_video_id_falls_back_to_q(monkeypatch, tmp_path, fact_mocks):
    """A garbage video_id in a fact request does not break the endpoint: the fact is looked up by q."""
    with _client(monkeypatch, tmp_path, WEB_FACT_DAILY_LIMIT="10") as c:
        for vid in ("../../etc/passwd", "%00", "x" * 100):
            r = c.get("/api/fact", params={"q": "metallica", "video_id": vid})
            assert r.status_code == 200, vid
            assert "fact" in r.json()
        # An id that looks real goes through the context path (artist from the context).
        r = c.get("/api/fact", params={"q": "metallica", "video_id": "abc-def-ghi"})
        assert r.status_code == 200
    artists = [call["artist"] for call in fact_mocks["sonar_calls"]]
    assert artists.count("") == 3  # garbage ids went by q, without an artist
    assert "Metallica" in artists  # the valid id collected the context


# ---------- 2. q overflow ----------

def test_giant_q_search_400_via_raw_asgi(monkeypatch, tmp_path, engine):
    """A 100 KB query: 400 from the validator, the engine is not called."""
    app = _bare_app(monkeypatch)
    status = asyncio.run(
        _raw_asgi_call(app, "/api/search", b"q=" + b"a" * 100_000))
    assert status == 400
    assert engine["calls"] == []


def test_giant_q_20kb_400_full_stack(monkeypatch, tmp_path, engine):
    """20 KB through the full HTTP stack (httpx allows this size): also 400."""
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/search", params={"q": "a" * 20_000})
        assert r.status_code == 400
        r = c.get("/api/search/stream", params={"q": "a" * 20_000})
        assert r.status_code == 400
    assert engine["calls"] == []


def test_giant_q_sse_400_via_raw_asgi(monkeypatch, tmp_path, engine):
    app = _bare_app(monkeypatch)
    status = asyncio.run(
        _raw_asgi_call(app, "/api/search/stream", b"q=" + b"\xd0\xb0" * 50_000))
    assert status == 400


def test_control_chars_q_rejected(monkeypatch, tmp_path, engine):
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/search", params={"q": "\x00\x01\x02\x03\x04"})
        assert r.status_code == 400
    assert engine["calls"] == []


def test_giant_q_fact_400(monkeypatch, tmp_path, fact_mocks):
    app = _bare_app(monkeypatch)
    status = asyncio.run(
        _raw_call_with_lifespan(app, "/api/fact", b"q=" + b"a" * 100_000))
    assert status == 400
    assert fact_mocks["sonar_calls"] == []  # a giant q must not reach sonar


def test_fact_q_own_limit_300(monkeypatch, tmp_path, fact_mocks):
    """The fact endpoint has its own limit of 300: the page passes the card's
    "artist + track", legitimately longer than the search limit of 150. 301
    is rejected; exactly 300 reaches the fact layer (sonar), not a 400."""
    app = _bare_app(monkeypatch)
    status = asyncio.run(
        _raw_call_with_lifespan(app, "/api/fact", b"q=" + b"a" * 301))
    assert status == 400
    assert fact_mocks["sonar_calls"] == []
    status = asyncio.run(
        _raw_call_with_lifespan(app, "/api/fact",
                                b"q=" + b"b" * web_app.MAX_Q_FACT_LEN +
                                b"&video_id=v1"))
    assert status == 200
    assert len(fact_mocks["sonar_calls"]) == 1


# ---------- 3. msm_sid cookie rotation ----------

_GARBAGE_SIDS = ["", "not-a-uuid", "a" * 100, "../../etc/passwd",
                 "%00%01", "0123456789abcdef0123456789abcdefG"]


def test_cookie_rotation_server_just_reissues(monkeypatch, tmp_path, engine):
    """Spoofed, empty or broken msm_sid: the server quietly issues a new cookie."""
    engine["out"] = _out()
    with _client(monkeypatch, tmp_path) as c:
        for sid in _GARBAGE_SIDS:
            r = c.get("/api/search", params={"q": "q"},
                      headers={"Cookie": "msm_sid={v}".format(v=sid)})
            assert r.status_code == 200
            set_cookie = r.headers.get("set-cookie", "")
            assert "msm_sid=" in set_cookie, sid
            assert "httponly" in set_cookie.lower()
            assert "samesite=lax" in set_cookie.lower()


def test_cookie_rotation_ip_limit_holds(monkeypatch, tmp_path, engine):
    """Cookie rotation resets the session level but not the IP level: 3 live
    searches, then a steady 429 with Retry-After however often the cookie
    changes."""
    engine["out"] = _out()
    sids = _GARBAGE_SIDS + [uuid.uuid4().hex for _ in range(25)]
    with _client(monkeypatch, tmp_path, WEB_RATE_LIMIT_PER_HOUR="3") as c:
        codes = []
        for i, sid in enumerate(sids):
            r = c.get("/api/search", params={"q": "трек {n}".format(n=i)},
                      headers={"Cookie": "msm_sid={v}".format(v=sid)})
            codes.append(r.status_code)
            if r.status_code == 429:
                assert int(r.headers["retry-after"]) >= 1
                assert r.json()["retry_after"] >= 1
    assert codes[:3] == [200, 200, 200]
    assert set(codes[3:]) == {429}
    assert len(engine["calls"]) == 3  # exactly three live searches


# ---------- 4. limit ladder: search storm ----------

def test_ladder_25_fast_searches_stable_429(monkeypatch, tmp_path, engine):
    """25 fast searches from one IP (session and IP limits of 5 per hour):
    after the limit every response is 429 with Retry-After, no 500 or 503,
    the engine is called exactly 5 times."""
    engine["out"] = _out()
    with _client(monkeypatch, tmp_path,
                 WEB_RATE_LIMIT_PER_HOUR="5",
                 WEB_SESSION_RATE_LIMIT_PER_HOUR="5") as c:
        codes = []
        for i in range(25):
            r = c.get("/api/search", params={"q": "запрос номер {n}".format(n=i)})
            codes.append(r.status_code)
            if r.status_code == 429:
                assert int(r.headers["retry-after"]) >= 1
                assert "detail" in r.json()
    assert codes[:5] == [200] * 5
    assert set(codes[5:]) == {429}
    assert len(engine["calls"]) == 5


def test_sse_storm_same_ladder(monkeypatch, tmp_path, engine):
    """An SSE storm is counted by the same ladder: 2 plain and 1 stream
    request fit (limit 3); the next request of any kind gets a plain JSON 429
    before the stream starts."""
    engine["out"] = _out()
    with _client(monkeypatch, tmp_path,
                 WEB_RATE_LIMIT_PER_HOUR="3",
                 WEB_SESSION_RATE_LIMIT_PER_HOUR="3") as c:
        assert c.get("/api/search", params={"q": "a"}).status_code == 200
        assert c.get("/api/search", params={"q": "b"}).status_code == 200
        r = c.get("/api/search/stream", params={"q": "c"})
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        assert r.headers["x-accel-buffering"] == "no"
        r = c.get("/api/search/stream", params={"q": "d"})
        assert r.status_code == 429
        assert r.headers["content-type"].startswith("application/json")
        assert int(r.headers["retry-after"]) >= 1
        assert c.get("/api/search", params={"q": "e"}).status_code == 429
    assert len(engine["calls"]) == 3


# ---------- 5. download: daily limit and free Range requests ----------

def test_download_limit_range_free_and_unique_ids_burn(monkeypatch, tmp_path,
                                                       media_engine, quiet_meta):
    """Daily limit of 30 (2 here): Range seeks of one track through
    /api/stream do not burn it (media cache), each new video_id on
    /api/download burns a slot; after a 429 the player keeps playing."""
    with _client(monkeypatch, tmp_path, WEB_DOWNLOAD_DAILY_LIMIT="2") as c:
        # Seeks within one track: 5 Range requests plus one full request.
        assert c.get("/api/stream/aaaaaaaaaa1").status_code == 200
        for start in (0, 100, 500, 1000, 4000):
            r = c.get("/api/stream/aaaaaaaaaa1",
                      headers={"Range": "bytes={s}-{e}".format(s=start, e=start + 99)})
            assert r.status_code == 206
        assert media_engine["calls"] == 1  # downloaded once, then served from the cache
        # Two different tracks to download: two slots.
        assert c.get("/api/download/bbbbbbbbbb2").status_code == 200
        assert c.get("/api/download/cccccccccc3").status_code == 200
        # Third track: the daily limit is used up.
        r = c.get("/api/download/dddddddddd4")
        assert r.status_code == 429
        assert "detail" in r.json()
        # The engine downloaded exactly three tracks (two downloaded; the limit refused the third BEFORE any download).
        assert media_engine["calls"] == 3
        # Streaming the refused track still works: the player survives a download 429.
        assert c.get("/api/stream/dddddddddd4").status_code == 200
        assert media_engine["calls"] == 4


def test_download_same_track_burns_slot_each_request(monkeypatch, tmp_path,
                                                      media_engine, quiet_meta):
    """Records the behavior: downloading the same video_id again spends
    another slot of the daily limit (the limit counts requests, not unique
    tracks). The cache file is ready, but the counter still runs."""
    with _client(monkeypatch, tmp_path, WEB_DOWNLOAD_DAILY_LIMIT="2") as c:
        assert c.get("/api/download/eeeeeeeeee5").status_code == 200
        assert c.get("/api/download/eeeeeeeeee5").status_code == 200
        assert c.get("/api/download/eeeeeeeeee5").status_code == 429
    assert media_engine["calls"] == 1  # the file itself was downloaded once


# ---------- 6. fact: limit, cache, empty reply ----------

def test_fact_limit_2_per_ip_and_cache_free_after_429(monkeypatch, tmp_path,
                                                      fact_mocks):
    """Fact scraping: 2 live sonar calls per IP per day, the third track gets
    429; a cached track stays free after the limit is used up."""
    tracks = [
        {"artist": "Metallica", "track": "Master of Puppets",
         "album": "", "year": ""},
        {"artist": "Daft Punk", "track": "One More Time",
         "album": "", "year": ""},
        {"artist": "Nirvana", "track": "Smells Like Teen Spirit",
         "album": "", "year": ""},
    ]
    with _client(monkeypatch, tmp_path) as c:  # default fact limit = 2
        for i, ctx in enumerate(tracks[:2]):
            fact_mocks["ctx"] = ctx
            r = c.get("/api/fact", params={"q": "x", "video_id": "v{i}".format(i=i)})
            assert r.status_code == 200
            assert r.json()["cached"] is False
        fact_mocks["ctx"] = tracks[2]
        r = c.get("/api/fact", params={"q": "x", "video_id": "v2"})
        assert r.status_code == 429
        assert r.json()["remaining"] == 0
        # A cache hit is free even after the limit is used up.
        fact_mocks["ctx"] = tracks[0]
        r = c.get("/api/fact", params={"q": "x", "video_id": "v0"})
        assert r.status_code == 200
        assert r.json()["cached"] is True
    assert len(fact_mocks["sonar_calls"]) == 2  # exactly two paid calls


def test_fact_empty_sonar_not_cached_and_slot_burned(monkeypatch, tmp_path,
                                                     fact_mocks):
    """Empty sonar reply: 502, nothing is cached, but the daily slot is spent
    (a negative result is paid for too); with limit 1 the next track gets 429."""
    fact_mocks["sonar_reply"] = ""
    with _client(monkeypatch, tmp_path, WEB_FACT_DAILY_LIMIT="1") as c:
        r = c.get("/api/fact", params={"q": "x", "video_id": "v1"})
        assert r.status_code == 502
        assert fact_mocks["saved"] == []  # the empty reply was not cached
        r = c.get("/api/fact", params={"q": "y", "video_id": "v2"})
        assert r.status_code == 429
    assert len(fact_mocks["sonar_calls"]) == 1


# ---------- 7. search cache: normalization against poisoning ----------

def test_cache_key_normalization_unit():
    """Case, the e/yo letter pair, punctuation and spaces collapse into one key; lang does not."""
    assert cache_key("Depeche Mode  ENJOY…", "ru") == cache_key("depeche mode enjoy", "ru")
    assert cache_key("Ёлка и ёлка", "ru") == cache_key("елка и елка", "ru")
    assert cache_key("Трек!", "ru") == cache_key("Трек", "ru")
    assert cache_key("трек …", "ru") == cache_key("  ТРЕК  ", "ru")
    assert cache_key("трек", "ru") != cache_key("трек", "en")
    assert cache_key("трек", "ru") != cache_key("другой трек", "ru")


def test_search_cache_hit_same_key_free(monkeypatch, tmp_path, engine):
    """The same request in a different surface form: a cache hit, the engine
    is not called, no ladder slot is spent (remaining did not go down)."""
    engine["out"] = _out(candidates=[_cand(vid="p1111111111") for _ in range(10)],
                         best_index=-1)  # pick_list is cached
    with _client(monkeypatch, tmp_path) as c:
        r1 = c.get("/api/search", params={"q": "Depeche Mode ENJOY"})
        assert r1.status_code == 200 and r1.json()["status"] == "pick_list"
        rem1 = int(r1.headers["x-ratelimit-remaining"])
        r2 = c.get("/api/search", params={"q": "depeche mode enjoy…"})
        body = r2.json()
        assert body["cache"] is True
        assert int(r2.headers["x-ratelimit-remaining"]) == rem1  # the hit is free
    assert len(engine["calls"]) == 1


def test_search_cache_lang_split(monkeypatch, tmp_path, engine):
    """The same text with another lang: a separate key, a live search."""
    engine["out"] = _out(candidates=[_cand(vid="p1111111111") for _ in range(10)],
                         best_index=-1)
    with _client(monkeypatch, tmp_path) as c:
        r1 = c.get("/api/search", params={"q": "touch", "lang": "ru"})
        r2 = c.get("/api/search", params={"q": "touch", "lang": "en"})
        assert "cache" not in r1.json()
        assert "cache" not in r2.json()
    assert len(engine["calls"]) == 2


def test_search_cache_context_exclude_bypass(monkeypatch, tmp_path, engine):
    """Refinements and miss chains (context/exclude) bypass the cache: no
    read and no write. A refinement cannot poison the cache."""
    engine["out"] = _out(candidates=[_cand(vid="p1111111111") for _ in range(10)],
                         best_index=-1)
    with _client(monkeypatch, tmp_path) as c:
        for _ in range(2):  # two identical refinements: both are live
            r = c.get("/api/search", params={"q": "трек", "context": "прошлый"})
            assert "cache" not in r.json()
        r = c.get("/api/search", params={"q": "трек",
                                         "exclude": "aaaaaaaaaa1,bbbbbbbbbb2"})
        assert "cache" not in r.json()
        # A clean repeat after refinements: the cache is NOT poisoned by the context.
        r = c.get("/api/search", params={"q": "трек"})
        assert "cache" not in r.json()
    assert len(engine["calls"]) == 4


def test_search_cache_not_poisoned_by_uncacheable(monkeypatch, tmp_path, engine,
                                                  quiet_meta):
    """degraded, empty and budget_exhausted answers are not cached: the next
    clean request goes the live way, the cache is not frozen by a garbage
    answer."""
    engine["out"] = _out(degraded=True)
    with _client(monkeypatch, tmp_path) as c:
        r1 = c.get("/api/search", params={"q": "трек"})
        assert r1.json()["status"] == "degraded"
        engine["out"] = _out(candidates=[_cand()], best_index=0)
        r2 = c.get("/api/search", params={"q": "трек"})
        assert "cache" not in r2.json()
        assert r2.json()["status"] == "ok"
    assert len(engine["calls"]) == 2


# ---------- 8. Set-Cookie ----------

def test_cookie_flags_httponly_samesite_lax(monkeypatch, tmp_path, engine):
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/")
        cookie = r.headers.get("set-cookie", "")
        assert "msm_sid=" in cookie
        assert "httponly" in cookie.lower()
        assert "samesite=lax" in cookie.lower()
        assert "path=/" in cookie.lower()
        # Second request with a valid cookie: no reissue.
        r2 = c.get("/")
        assert "set-cookie" not in r2.headers


def test_health_does_not_mint_cookie(monkeypatch, tmp_path, engine):
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/health")
        assert "set-cookie" not in r.headers


def test_cookie_secure_flag(monkeypatch, tmp_path, engine):
    """The Secure flag does not depend on the scheme (uvicorn without
    --proxy-headers always sees http behind a reverse proxy): the default is
    always Secure; the local http setup turns it off with WEB_COOKIE_SECURE=0
    (see conftest)."""
    monkeypatch.delenv("WEB_COOKIE_SECURE", raising=False)
    with _client(monkeypatch, tmp_path, __base_url="http://test") as c:
        r = c.get("/")
        assert "secure" in r.headers.get("set-cookie", "").lower()



def test_events_rotation_still_limited(monkeypatch, tmp_path):
    """70 batches with cookie rotation: the IP ceiling must stop the flow."""
    with _client(monkeypatch, tmp_path) as c:
        codes = set()
        for i in range(70):
            r = c.post("/api/events", json=[{"event": "seek"}],
                       headers={"Cookie": "msm_sid=garbage{i}".format(i=i)})
            codes.add(r.status_code)
    assert codes == {200, 429}


# ---------- 9. /api/insights and /api/events: no IP outside ----------

def _walk_no_ip(node, path="root"):
    """Recursive check: the response has no ip_hash, no raw IP and no hex hashes."""
    import ipaddress
    if isinstance(node, dict):
        for k, v in node.items():
            assert "ip_hash" not in k, path
            assert "ip" not in k.lower() or k in ("description",), path
            _walk_no_ip(v, path + "." + k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _walk_no_ip(v, path + "[{i}]".format(i=i))
    elif isinstance(node, str):
        try:
            ipaddress.ip_address(node)
            raise AssertionError("сырой IP в ответе: {p} = {v}".format(p=path, v=node))
        except ValueError:
            pass
        assert not re.fullmatch(r"[0-9a-f]{64}", node), \
            "похоже на хеш IP: {p}".format(p=path)


def test_insights_response_has_no_ip(monkeypatch, tmp_path, engine):
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_CLEANUP_INTERVAL_SEC", "0")
    app = web_app.create_app()
    with TestClient(app, client=("127.0.0.1", 50000)) as c:
        # Events with provocative props: IP-like strings.
        batch = [
            {"event": "page_load", "props": {"ts": 100.0, "ref": "http://127.0.0.1/"}},
            {"event": "ghost_seen", "props": {"phrase": "127.0.0.1 трек"}},
            {"event": "search_done", "props": {"status": "ok"}},
        ]
        r = c.post("/api/events", json=batch)
        assert r.status_code == 200
        assert set(r.json()) == {"accepted"}  # events response: only the counter
        s = c.get("/api/insights")
        assert s.status_code == 200
        _walk_no_ip(s.json())


def test_insights_xff_does_not_open_access(monkeypatch, tmp_path):
    """/api/insights grants access by the direct connection address: an XFF
    header from the internet does not open the dashboard (a deliberate gate
    rule)."""
    with _client(monkeypatch, tmp_path) as c:
        for xff in ("127.0.0.1", "127.0.0.1, 10.0.0.1", "::1"):
            r = c.get("/api/insights", headers={"X-Forwarded-For": xff})
            assert r.status_code == 403, xff
            assert "users" not in r.json()


# ---------- 10. front end: static analysis against XSS ----------

def test_front_no_dynamic_innerhtml():
    """title and channel come from YouTube (untrusted): the app.js source is
    checked so that every innerHTML is a static SVG constant and the stream
    and download URLs are built with encodeURIComponent."""
    src = Path(__file__).resolve().parents[2] / "web" / "static" / "app.js"
    text = src.read_text(encoding="utf-8")
    # Every innerHTML assignment: the right side starts with '<svg', an SVG_ constant or an empty string.
    for m in re.finditer(r"\.innerHTML\s*=\s*(.{0,40})", text, re.S):
        rhs = m.group(1).strip()
        assert rhs.startswith(("'<svg", "SVG_", "''")), \
            "innerHTML с динамикой: " + rhs[:60]
    # The el() helper sets text only through textContent.
    assert re.search(r"node\.textContent = text;", text)
    # Audio and download URLs encode the id.
    assert re.search(r"audio\.src = '/api/stream/' \+ encodeURIComponent\(", text)
    assert re.search(r"dl\.href = '/api/download/' \+ encodeURIComponent\(", text)
    # Card JSON data never goes through eval or Function.
    assert not re.search(r"\beval\s*\(", text)
    assert not re.search(r"new Function\s*\(", text)


# ---------- 11. protective HTTP headers ----------

# Header constants (CSP is checked directive by directive: its domain list
# changes less often, but every directive carries weight).
_STATIC_SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "strict-origin-when-cross-origin",
    "permissions-policy": "camera=(), microphone=(), geolocation=()",
}


def _assert_security_headers(r):
    """Shared checks of the protective headers for any route: the middleware
    web/app.py::SecurityHeadersMiddleware adds them to http.response.start in
    one place, the same for API, static files, SSE and Range responses."""
    for name, value in _STATIC_SECURITY_HEADERS.items():
        got = r.headers.get(name)
        assert got == value, "{n}: {g!r}".format(n=name, g=got)
    csp = r.headers.get("content-security-policy", "")
    assert csp, "CSP отсутствует"
    assert "frame-ancestors 'none'" in csp
    assert "default-src 'self'" in csp


def test_security_headers_on_index_and_health(monkeypatch, tmp_path, engine):
    """The index page (static) and /api/health: the headers on any response type."""
    with _client(monkeypatch, tmp_path) as c:
        for path in ("/", "/api/health"):
            r = c.get(path)
            assert r.status_code == 200, path
            _assert_security_headers(r)


def test_html_and_sse_no_cache_but_assets_free(monkeypatch, tmp_path, engine):
    """Cache policy: the HTML document and SSE are always no-cache. Without
    Cache-Control a browser keeps the page by heuristics and may show an old
    version after a plain tab reload. Assets (?v=N) get no policy: ETag is
    enough for them."""
    with _client(monkeypatch, tmp_path) as c:
        page = c.get("/")
        assert page.status_code == 200
        # HTML is raised to no-store: no-cache did not get through the in-app browser cache.
        assert page.headers.get("cache-control") == "no-store"

        css = c.get("/styles/components.css")
        assert css.status_code == 200
        assert "cache-control" not in css.headers


def test_security_headers_on_api_search(monkeypatch, tmp_path, engine):
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/search", params={"q": "трек"})
        assert r.status_code == 200
        _assert_security_headers(r)


def test_security_headers_on_sse_stream(monkeypatch, tmp_path, engine, quiet_meta):
    """The SSE stream (/api/search/stream) goes through StreamingResponse:
    the headers are added in response.start, the body is not wrapped."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/search/stream", params={"q": "трек"})
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        _assert_security_headers(r)


def test_security_headers_on_range_audio(monkeypatch, tmp_path, media_engine,
                                         quiet_meta):
    """Range responses (206 Partial Content) carry the headers on seeks too."""
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/stream/aaaaaaaaaa1",
                  headers={"Range": "bytes=0-99"})
        assert r.status_code == 206
        assert r.headers["content-range"].startswith("bytes 0-99/")
        _assert_security_headers(r)


def test_csp_directives_lockdown(monkeypatch, tmp_path, engine):
    """Key CSP directives: scripts and requests from self only, covers from
    the trusted CDN hosts of the cascade only (ytimg + mzstatic; checked
    against web/pipeline.py and services/metadata.py), inline is allowed for
    styles ONLY."""
    with _client(monkeypatch, tmp_path) as c:
        csp = c.get("/api/health").headers["content-security-policy"]

    def directive(name):
        m = re.search(r"\b{n}\s+([^;]+)".format(n=name), csp)
        return m.group(1).strip() if m else ""

    assert directive("script-src") == "'self'"  # no inline scripts
    assert directive("connect-src") == "'self'"  # fetch/XHR/SSE to self only
    assert directive("style-src") == "'self' 'unsafe-inline'"  # inline styles
    assert directive("frame-ancestors") == "'none'"
    assert directive("base-uri") == "'self'"
    assert directive("form-action") == "'self'"
    img = directive("img-src")
    for host in ("https://i.ytimg.com", "https://cf.ytimg.com",
                 "https://is1-ssl.mzstatic.com", "https://*.mzstatic.com"):
        assert host in img, host
    # No relaxations: external sources are https only, no bare *
    # (the only wildcards are subdomains of the cover CDNs).
    assert "http:" not in csp
    assert "*" not in csp.replace("https://*.mzstatic.com", "") \
                       .replace("https://*.last.fm", "")


def test_no_cors_headers_anywhere(monkeypatch, tmp_path, engine):
    """CORS is not enabled (same origin): no response, including an OPTIONS
    preflight, carries Access-Control-Allow-*, so an external site cannot
    read API responses from the victim's browser."""
    with _client(monkeypatch, tmp_path) as c:
        for method, path in (("options", "/api/search"),
                             ("options", "/"),
                             ("get", "/api/health"),
                             ("post", "/api/resolve")):
            r = getattr(c, method)(path)
            cors = [k for k in r.headers.keys()
                    if k.lower().startswith("access-control-")]
            assert cors == [], "{m} {p}: {c}".format(m=method.upper(),
                                                     p=path, c=cors)


def test_hsts_not_set_on_http(monkeypatch, tmp_path, engine):
    """HSTS is deliberately not sent while the deployments run on http: a
    premature max-age would cut off http access to a deployment by IP."""
    with _client(monkeypatch, tmp_path) as c:
        assert "strict-transport-security" not in c.get("/api/health").headers


# ---------- 12. context/exclude and Unicode format characters ----------

def test_context_giant_400_both_endpoints(monkeypatch, tmp_path, engine):
    """context (a refinement of the previous query) has the same limits as
    q: 3000 characters give 400 on /api/search and /api/search/stream, the
    engine is not called."""
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/search", params={"q": "трек", "context": "с" * 3000})
        assert r.status_code == 400
        r = c.get("/api/search/stream", params={"q": "трек", "context": "с" * 3000})
        assert r.status_code == 400
    assert engine["calls"] == []


def test_context_control_and_format_chars_400(monkeypatch, tmp_path, engine):
    """Control characters and Unicode Cf (RLO/ZWSP/ZWJ/BOM) in context give
    400: a refinement cannot carry bidi spoofing past the limits of q."""
    with _client(monkeypatch, tmp_path) as c:
        for bad in ("прошлый\x00запрос", "прошлый\u202bзапрос",
                    "прошлый\u200bзапрос", "прошлый\u200dзапрос",
                    "прошлый\ufeffзапрос"):
            r = c.get("/api/search", params={"q": "трек", "context": bad})
            assert r.status_code == 400, repr(bad)
    assert engine["calls"] == []


def test_q_format_chars_400_emoji_diacritics_pass(monkeypatch, tmp_path, engine):
    """Cf in q itself (ZWSP/ZWJ/RLO/LRO/LRE/BOM/LRI) gives 400 on both
    endpoints; emoji (So) and diacritics (Mn) are not Cf and pass freely."""
    with _client(monkeypatch, tmp_path) as c:
        for bad in ("трек\u202bпесня", "трек\u202epесня", "трек\u202dпесня",
                    "трек\u200bпесня", "трек\u200dпесня", "трек\ufeffпесня",
                    "трек\u2066песня"):
            r = c.get("/api/search", params={"q": bad})
            assert r.status_code == 400, repr(bad)
            r = c.get("/api/search/stream", params={"q": bad})
            assert r.status_code == 400, repr(bad)
        for good in ("Beyoncé 🎸", "Жанна Агузарова 🤘", "Mötley Crüe"):
            r = c.get("/api/search", params={"q": good})
            assert r.status_code == 200, good
    assert len(engine["calls"]) == 3  # the legitimate queries went through, the garbage did not


def test_exclude_garbage_400_both_endpoints(monkeypatch, tmp_path, engine):
    """exclude is a list of video_id only (11 characters [A-Za-z0-9_-], up
    to 20): short ids, path tricks, unicode, a null byte, a missing comma and
    a list overflow give 400 before the engine on both endpoints."""
    bad_lists = [
        "vid1",                                        # not 11 characters
        "aaaaaaaaaa1,../../../etc/passwd",             # path traversal
        "aaaaaaaaaa1,трек",                            # unicode instead of an id
        "aaaaaaaaaa1,%00bbbbbbbbbb2",                  # null byte
        "aaaaaaaaaa1 bbbbbbbbbb2",                     # space instead of a comma
        "aaaaaaaaaa1," + "x" * 12,                     # 12-character id
        ",".join("{i:011d}".format(i=i) for i in range(21)),  # 21 items
    ]
    with _client(monkeypatch, tmp_path) as c:
        for bad in bad_lists:
            r = c.get("/api/search", params={"q": "трек", "exclude": bad})
            assert r.status_code == 400, bad
            r = c.get("/api/search/stream", params={"q": "трек", "exclude": bad})
            assert r.status_code == 400, bad
    assert engine["calls"] == []


def test_legit_context_exclude_200(monkeypatch, tmp_path, engine):
    """The contract of the legitimate page is not affected (app.js buildApiUrl):
    context is the previous query exactly at the limit of 150, exclude is a
    chain of 11-character ids (20 of them, empty items from doubled commas
    allowed): both endpoints give 200, the engine receives a parsed set."""
    engine["out"] = _out(candidates=[], best_index=-1)
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/search", params={
            "q": "ещё такой же",
            "context": "п" * web_app.MAX_CONTEXT_LEN,
            "exclude": "aaaaaaaaaa1, bbbbbbbbbb2,,cccccccccc3"})
        assert r.status_code == 200
        ids = ",".join("{i:011d}".format(i=i) for i in range(
            web_app.MAX_EXCLUDE_IDS))
        r = c.get("/api/search/stream", params={"q": "трек", "exclude": ids})
        assert r.status_code == 200
    assert len(engine["calls"]) == 2


def test_fact_q_format_chars_400(monkeypatch, tmp_path, fact_mocks):
    """The Cf filter applies to the fact endpoint too (q goes to sonar and
    is drawn on the page): U+202B in q gives 400 before the limit and before
    the paid call. The raw ASGI call sends the query percent-encoded, like a
    real client (bare UTF-8 bytes are decoded by Starlette as latin-1, and
    the Cf character does not survive to the endpoint)."""
    app = _bare_app(monkeypatch)
    status = asyncio.run(
        _raw_call_with_lifespan(
            app, "/api/fact",
            ("q=" + urllib.parse.quote("трек\u202bфакт")).encode("ascii")))
    assert status == 400
    assert fact_mocks["sonar_calls"] == []
