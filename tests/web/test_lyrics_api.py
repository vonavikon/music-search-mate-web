"""/api/lyrics (LRCLIB and the negative cache), web/meta_cache.py in the
card, bio and fact cascade, and the popular audio pool (web/media.py).
No network: LRCLIB, the search engine, the Last.fm/iTunes cascade, sonar
and the audio download are mocked. The meta-cache DB lives in the
WEB_DATA_DIR of each test (conftest.py); raw rows are read through a
separate aiosqlite connection (WAL allows a reader while a writer is
open)."""
import asyncio
import json
import os
import time
from types import SimpleNamespace

import aiosqlite
import pytest
from fastapi.testclient import TestClient

import services.media as svc_media
import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut
from services.metadata import MetaOut, MetadataService
from web import facts as web_facts
from web.meta_cache import MetaCache

VID = "abc12345678"   # video_id of the candidate in the engine mock (11 chars)
POOL_VID = "poolvid00001"  # id for the stream test (matches [A-Za-z0-9_-])

EN_BIO = ("American thrash metal band from Los Angeles. The band was formed "
          "in 1981 by vocalist/guitarist James Hetfield and drummer Lars Ulrich.")
RU_REPLY = "Американская трэш-метал-группа из Лос-Анджелеса, основана в 1981 году."


# ---------- helpers ----------

def _out(**kw):
    base = dict(intent="this_track", signals={}, queries=["q"], assoc=[],
                candidates=[Candidate(VID, "Metallica - One",
                                      "Metallica - Topic", 515, 1000, 0.9,
                                      source="youtube")], best_index=0,
                confidence="high")
    base.update(kw)
    return SearchOut(**base)


@pytest.fixture
def engine(monkeypatch):
    """Replaces search_candidates: one winning candidate gives status ok."""
    state = {"out": _out()}

    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          on_progress=None, metadata_svc=None, trace=None):
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


@pytest.fixture
def card_meta(monkeypatch):
    """Last.fm/iTunes cascade without the network. MetaOut is built anew on
    every call (translation replaces bio in place); calls are counted."""
    state = {"calls": 0, "bio": "Американская трэш-метал-группа."}

    async def fake_resolve(self, info, video_id):
        state["calls"] += 1
        return MetaOut(artist="Metallica", track="One",
                       album="...And Justice for All", year="1988",
                       bio=state["bio"], artwork_url="https://itunes/x600.jpg")

    monkeypatch.setattr("services.metadata.MetadataService.resolve", fake_resolve)
    return state


@pytest.fixture
def album(monkeypatch):
    """Replaces album_tracks (Last.fm album.getInfo) and counts the calls."""
    calls = []

    async def fake_album_tracks(self, artist, album_name):
        calls.append((artist, album_name))
        return [{"rank": 1, "name": "Blackened", "duration": 296},
                {"rank": 2, "name": "...And Justice for All", "duration": 515}]

    monkeypatch.setattr(MetadataService, "album_tracks", fake_album_tracks)
    return calls


@pytest.fixture
def llm(monkeypatch):
    """Replaces BothubClient.chat_text (bio translation); counts the calls."""
    state = {"reply": RU_REPLY, "calls": []}

    async def fake_chat_text(self, system, user, max_tokens=600, model=None):
        state["calls"].append(user)
        return state["reply"]

    monkeypatch.setattr(web_pipeline.BothubClient, "chat_text", fake_chat_text)
    return state


@pytest.fixture
def lrclib(monkeypatch):
    """Replaces web.app._lrclib_get (LRCLIB network) and counts the calls.
    reply is {'status': 200, 'synced', 'plain'} | {'status': 404} | None
    (a failure)."""
    state = {"reply": {"status": 200, "synced": "[00:12.50] строка",
                       "plain": "строка"}, "calls": []}

    async def fake_get(http, artist, track, duration):
        state["calls"].append({"artist": artist, "track": track,
                               "duration": duration})
        return state["reply"]

    monkeypatch.setattr(web_app, "_lrclib_get", fake_get)
    return state


@pytest.fixture
def fact_mocks(monkeypatch):
    """Replaces the fact layer (as in test_facts.py). The bot cache always
    misses, so meta_fact is the only caching layer in play."""
    state = {
        "ctx": {"artist": "Metallica", "track": "One",
                "album": "...And Justice for All", "year": "1988"},
        "sonar_calls": [],
        "sonar_reply": "Альбом записан в Копенгагене, продюсер Флемминг Расмулсен.",
    }

    async def fake_resolve(cfg, metadata, video_id):
        return state["ctx"]

    async def fake_get_cached(artist, track, lang):
        return None  # bot cache is empty: a real miss

    async def fake_save_cached(artist, track, lang, fact):
        pass

    async def fake_sonar(bothub, artist, track, album="", year="", lang="ru", trace=None):
        state["sonar_calls"].append({"artist": artist, "track": track})
        return state["sonar_reply"]

    monkeypatch.setattr(web_facts, "resolve_track_context", fake_resolve)
    monkeypatch.setattr(web_facts, "get_cached_fact", fake_get_cached)
    monkeypatch.setattr(web_facts, "save_cached_fact", fake_save_cached)
    monkeypatch.setattr(web_facts, "sonar_track_fact", fake_sonar)
    return state


@pytest.fixture
def media_engine(monkeypatch, tmp_path):
    """Replaces MediaService.download_audio (as in test_web_media.py)."""
    state = {"calls": 0}

    async def fake_download(self, url, on_progress=None):
        state["calls"] += 1
        dl_dir = tmp_path / "dl_x"
        dl_dir.mkdir(exist_ok=True)
        f = dl_dir / "track.m4a"
        f.write_bytes(bytes(range(256)) * 20)
        vid = url.rsplit("=", 1)[-1]
        return (str(f), None, {"id": vid, "channel": "Metallica - Topic",
                               "title": "Metallica - One"})

    monkeypatch.setattr("services.media.MediaService.download_audio", fake_download)
    return state


@pytest.fixture(autouse=True)
def _clear_bio_l1():
    """The in-memory L1 of bio translations is process-wide: cleared before
    and after each test."""
    web_pipeline._bio_tr_cache.clear()
    yield
    web_pipeline._bio_tr_cache.clear()


def _client(monkeypatch, tmp_path, **env):
    """App with the ladder off, the media cache in tmp, and no cleanup."""
    base = {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
            "LASTFM_API_KEY": "", "WEB_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_MEDIA_CACHE_DIR": str(tmp_path / "web-media"),
            "WEB_CLEANUP_INTERVAL_SEC": "0"}
    base.update(env)
    for k, v in base.items():
        monkeypatch.setenv(k, v)
    return TestClient(web_app.create_app())


def _meta_db_path(tmp_path):
    return tmp_path / "web-data" / "meta-cache.db"


def _meta_fetchone(tmp_path, sql: str, params=()):
    """Raw read of meta-cache.db over a separate connection (WAL reader)."""
    async def q():
        async with aiosqlite.connect(_meta_db_path(tmp_path)) as db:
            async with db.execute(sql, params) as cur:
                return await cur.fetchone()
    return asyncio.run(q())


# ---------- /api/lyrics: frontend contract ----------

def test_lyrics_found_true_and_cached(monkeypatch, tmp_path, lrclib):
    """200 from LRCLIB gives found:true with synced/plain/provider and a
    meta record: the repeat returns the same response without the network
    (a cache hit is free)."""
    with _client(monkeypatch, tmp_path) as c:
        r1 = c.get("/api/lyrics", params={"artist": "Metallica",
                                          "track": "One", "duration": 267})
        r2 = c.get("/api/lyrics", params={"artist": "Metallica",
                                          "track": "One"})
    assert r1.status_code == r2.status_code == 200
    assert r1.headers["cache-control"] == "public, max-age=86400"
    body = r1.json()
    assert body == {"found": True, "synced": "[00:12.50] строка",
                    "plain": "строка", "provider": "lrclib"}
    assert r2.json() == body
    assert len(lrclib["calls"]) == 1          # the repeat comes from the cache
    assert lrclib["calls"][0]["duration"] == 267  # the duration is passed to LRCLIB
    row = _meta_fetchone(tmp_path, "SELECT synced_lrc, plain, provider, "
                                   "duration_sec FROM meta_lyrics")
    assert row == ("[00:12.50] строка", "строка", "lrclib", 267)


def test_lyrics_404_negative_cache(monkeypatch, tmp_path, lrclib):
    """404 gives found:false and a negative record: the repeat stays off
    the network."""
    lrclib["reply"] = {"status": 404}
    with _client(monkeypatch, tmp_path) as c:
        r1 = c.get("/api/lyrics", params={"artist": "Nirvana", "track": "Polly"})
        r2 = c.get("/api/lyrics", params={"artist": "Nirvana", "track": "Polly"})
    assert r1.status_code == r2.status_code == 200
    assert r1.json() == {"found": False}
    assert r1.headers["cache-control"] == "public, max-age=86400"
    assert r2.json() == {"found": False}
    assert len(lrclib["calls"]) == 1          # negative cache: no network
    row = _meta_fetchone(tmp_path, "SELECT provider FROM meta_lyrics")
    assert row[0] == "none"


def test_lyrics_network_fail_no_negative_record(monkeypatch, tmp_path, lrclib):
    """Network failure: found:false with no record and no browser cache;
    the next request goes to the network again (a failure is not the same
    as missing lyrics)."""
    lrclib["reply"] = None
    with _client(monkeypatch, tmp_path) as c:
        r1 = c.get("/api/lyrics", params={"artist": "A", "track": "B"})
        r2 = c.get("/api/lyrics", params={"artist": "A", "track": "B"})
    assert r1.status_code == r2.status_code == 200
    assert r1.json() == {"found": False}
    assert "cache-control" not in r1.headers   # the client may retry at once
    assert len(lrclib["calls"]) == 2           # no record: every request goes to the network
    row = _meta_fetchone(tmp_path, "SELECT COUNT(*) FROM meta_lyrics")
    assert row[0] == 0


# ---------- /api/lyrics: trailing bracket group in the title ----------

def _lyrics_getter(reply_by_track):
    """Replaces _lrclib_get: reply depends on the title; calls go to a list."""
    calls = []

    async def fake_get(http, artist, track, duration):
        calls.append(track)
        return reply_by_track(track)

    return calls, fake_get


@pytest.mark.parametrize("track, alt", [
    ("All I Want [13 Reasons Why]", "All I Want"),
    ("Song (Official Video)", "Song"),
    ("Song [Official Audio] (HD)", "Song"),
    ("  Song (Live)  ", "Song"),
    ("Song", ""),
    ("The [Cube] Song", ""),      # brackets not at the end: title is kept
    ("[Untitled]", ""),           # nothing is left after stripping
    ("(a)", ""),                  # one character left is not taken for a title
    ("Song (a (b) c)", ""),       # nested brackets are not stripped
    ("", ""),
])
def test_lyrics_alt_title_strips_trailing_brackets(track, alt):
    assert web_app._lyrics_alt_title(track) == alt


def test_lyrics_404_then_found_without_bracket_suffix(monkeypatch, tmp_path):
    """404 for a title with a trailing bracket group leads to a second
    attempt without it and found:true. The record is stored under the
    ORIGINAL title: the repeat stays off the network."""
    calls, fake_get = _lyrics_getter(
        lambda t: {"status": 404} if "[" in t
        else {"status": 200, "synced": "[00:01.00] строка", "plain": "строка"})
    monkeypatch.setattr(web_app, "_lrclib_get", fake_get)
    q = {"artist": "Kodaline", "track": "All I Want [13 Reasons Why]", "duration": 357}
    with _client(monkeypatch, tmp_path) as c:
        r1 = c.get("/api/lyrics", params=q)
        r2 = c.get("/api/lyrics", params=q)
    assert r1.status_code == r2.status_code == 200
    assert r1.json() == {"found": True, "synced": "[00:01.00] строка",
                         "plain": "строка", "provider": "lrclib"}
    assert r1.headers["cache-control"] == "public, max-age=86400"
    assert r2.json() == r1.json()
    assert calls == ["All I Want [13 Reasons Why]", "All I Want"]
    rows = _meta_fetchone(tmp_path, "SELECT COUNT(*), MIN(provider), "
                                    "MIN(synced_lrc) FROM meta_lyrics")
    assert rows == (1, "lrclib", "[00:01.00] строка")


def test_lyrics_404_on_both_spellings_negative_under_original(
        monkeypatch, tmp_path):
    """Both spellings return 404: one negative record under the original
    title, and the second request stays off the network."""
    calls, fake_get = _lyrics_getter(lambda t: {"status": 404})
    monkeypatch.setattr(web_app, "_lrclib_get", fake_get)
    q = {"artist": "Nirvana", "track": "Polly (Official Video)"}
    with _client(monkeypatch, tmp_path) as c:
        r1 = c.get("/api/lyrics", params=q)
        r2 = c.get("/api/lyrics", params=q)
    assert r1.json() == r2.json() == {"found": False}
    assert r1.headers["cache-control"] == "public, max-age=86400"
    assert calls == ["Polly (Official Video)", "Polly"]
    assert _meta_fetchone(tmp_path, "SELECT COUNT(*), MIN(provider) "
                                    "FROM meta_lyrics") == (1, "none")


def test_lyrics_alt_title_network_fail_leaves_no_negative_record(
        monkeypatch, tmp_path):
    """404 for the original title and a network failure on the second one:
    this is a failure, not missing lyrics, so there is no record and the
    response has no Cache-Control."""
    calls, fake_get = _lyrics_getter(
        lambda t: {"status": 404} if "(" in t else None)
    monkeypatch.setattr(web_app, "_lrclib_get", fake_get)
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/lyrics", params={"artist": "A", "track": "Bird (Live)"})
    assert r.status_code == 200 and r.json() == {"found": False}
    assert "cache-control" not in r.headers
    assert calls == ["Bird (Live)", "Bird"]
    assert _meta_fetchone(tmp_path, "SELECT COUNT(*) FROM meta_lyrics") == (0,)


def test_lyrics_without_brackets_single_lrclib_call(monkeypatch, tmp_path, lrclib):
    """No trailing brackets: there is no second attempt."""
    lrclib["reply"] = {"status": 404}
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/lyrics", params={"artist": "Nirvana", "track": "Polly"})
    assert r.json() == {"found": False}
    assert [c["track"] for c in lrclib["calls"]] == ["Polly"]


def test_lyrics_validation_422(monkeypatch, tmp_path, lrclib):
    """Invalid parameters get 422 before the cache, the limit and the
    network: empty artist, longer than 150, Cf characters (ZWSP/RLM),
    duration outside 0..3600."""
    with _client(monkeypatch, tmp_path) as c:
        cases = [
            {"artist": "", "track": "One"},                      # empty
            {"artist": "   ", "track": "One"},                   # whitespace only
            {"artist": "a" * 151, "track": "One"},               # >150
            {"artist": "AB\u200bC", "track": "One"},             # ZWSP (Cf)
            {"artist": "Metallica", "track": "One\u200f"},       # RLM (Cf)
            {"artist": "Metallica", "track": "One", "duration": 9999},
            {"artist": "Metallica", "track": "One", "duration": -5},
        ]
        codes = [c.get("/api/lyrics", params=p).status_code for p in cases]
    assert codes == [422] * len(cases)
    assert lrclib["calls"] == []
    # the duration bounds are valid: 0 and 3600 reach LRCLIB (the mock)
    with _client(monkeypatch, tmp_path) as c2:
        ok0 = c2.get("/api/lyrics", params={"artist": "X", "track": "Y",
                                            "duration": 0})
        ok3600 = c2.get("/api/lyrics", params={"artist": "X", "track": "Y2",
                                               "duration": 3600})
    assert ok0.status_code == 200 and ok3600.status_code == 200


def test_lyrics_rate_limit_61st_per_ip(monkeypatch, tmp_path, lrclib):
    """Limit of 60 per hour per IP: 60 live misses pass, the 61st gets 429."""
    lrclib["reply"] = None  # no records: every request is live
    with _client(monkeypatch, tmp_path,
                 WEB_LYRICS_RATE_LIMIT_PER_HOUR="60") as c:
        codes = [c.get("/api/lyrics", params={"artist": "A", "track": "T"})
                 .status_code for _ in range(61)]
    assert codes[:60] == [200] * 60
    assert codes[60] == 429
    assert len(lrclib["calls"]) == 60          # the 61st did not reach the network


# ---------- card cascade: meta.get_track/put_track ----------

def test_cascade_puts_track_second_search_skips_lastfm(
        monkeypatch, tmp_path, engine, card_meta, album):
    """The live cascade writes meta_track; a second search for the same
    track builds the card from the cache: Last.fm/iTunes (resolve) and
    album.getInfo are not called."""
    with _client(monkeypatch, tmp_path) as c:
        b1 = c.get("/api/search", params={"q": "metallica one"}).json()
        b2 = c.get("/api/search", params={"q": "metallica two"}).json()
    assert b1["status"] == b2["status"] == "ok"
    assert b2["card"] == b1["card"]              # the same card without the cascade
    assert b1["card"]["tracks"][0] == {"n": 1, "t": "Blackened", "d": 296}
    assert card_meta["calls"] == 1               # the cascade runs exactly once
    assert album == [("Metallica", "...And Justice for All")]  # track list
    row = _meta_fetchone(tmp_path,
                         "SELECT base_json, tracks_json FROM meta_track "
                         "WHERE video_id=?", (VID,))
    base = json.loads(row[0])
    assert base["artist"] == "Metallica"
    assert base["artwork_url"] == "https://itunes/x600.jpg"
    assert json.loads(row[1])[0]["t"] == "Blackened"  # the track list is stored


def test_translate_bio_ru_persistent_layer(tmp_path):
    """Unit: the translation is stored in meta_artist('ru') and survives an
    L1 reset, so the second translation pays no LLM call (a new stub, the
    network forbidden)."""
    meta = MetaCache(tmp_path)

    class _Stub:
        def __init__(self):
            self.calls = []

        async def chat_text(self, system, user, max_tokens=600, model=None):
            self.calls.append(user)
            return RU_REPLY

    stub = _Stub()
    out = asyncio.run(web_pipeline.translate_bio_ru(
        stub, EN_BIO, artist="Metallica", meta=meta))
    assert out == RU_REPLY and stub.calls == [EN_BIO]
    stored = asyncio.run(meta.get_bio("Metallica"))
    assert stored == {"en": None, "ru": RU_REPLY}

    class _Forbidden:  # the LLM is forbidden: the answer must come from meta
        async def chat_text(self, *a, **kw):
            raise AssertionError("L2 miss: LLM не должен зваться")

    web_pipeline._bio_tr_cache.clear()          # stands in for a process restart
    again = asyncio.run(web_pipeline.translate_bio_ru(
        _Forbidden(), EN_BIO, artist="metallica ", meta=meta))  # the key is normalized
    assert again == RU_REPLY
    asyncio.run(meta.close())


def test_search_bio_ru_bought_once_via_meta(monkeypatch, tmp_path, engine,
                                             card_meta, llm):
    """HTTP path: the translation is paid for once; after an L1 reset (a
    restart) the bio comes from meta_artist, the LLM stays silent and the
    card carries the Russian bio."""
    card_meta["bio"] = EN_BIO
    with _client(monkeypatch, tmp_path, BOTHUB_API_KEY="test-key") as c:
        b1 = c.get("/api/search", params={"q": "metallica bio one"}).json()
        web_pipeline._bio_tr_cache.clear()      # L1 cleared: like a restart
        b2 = c.get("/api/search", params={"q": "metallica bio two"}).json()
    assert b1["card"]["bio"] == b2["card"]["bio"] == RU_REPLY
    assert len(llm["calls"]) == 1               # paid for once
    row = _meta_fetchone(tmp_path, "SELECT bio_en, bio_ru FROM meta_artist")
    assert row[0] == EN_BIO                     # the original is stored by the cascade
    assert row[1] == RU_REPLY                   # the translation is bought and stored


# ---------- facts: meta_fact ----------

def test_fact_written_to_meta_second_call_free(monkeypatch, tmp_path,
                                                fact_mocks):
    """The first fact comes from sonar and is stored in meta_fact (the bot
    cache is empty); the repeat is a free hit from meta: sonar is not
    called and the limit is not spent."""
    with _client(monkeypatch, tmp_path, WEB_FACT_DAILY_LIMIT="2") as c:
        r1 = c.get("/api/fact", params={"q": "metallica one", "video_id": "v1"})
        r2 = c.get("/api/fact", params={"q": "metallica one", "video_id": "v1"})
    assert r1.status_code == r2.status_code == 200
    assert r1.json()["cached"] is False
    assert r2.json()["cached"] is True
    assert r2.json()["fact"] == r1.json()["fact"]
    assert len(fact_mocks["sonar_calls"]) == 1
    row = _meta_fetchone(tmp_path, "SELECT artist_key, track_key, lang, fact "
                                   "FROM meta_fact")
    assert row == ("metallica", "one", "ru", fact_mocks["sonar_reply"])


# ---------- popular audio pool ----------

def test_stream_bumps_plays_once_per_listener(monkeypatch, tmp_path, engine,
                                              card_meta, media_engine):
    """/api/stream counts a listen: the card (meta_track from the cascade)
    plus two streams from one address within ten minutes give plays=1 (one
    listen); a stream from another address gives plays=2. Raw GET requests
    cannot be counted: a browser issues several requests per listen, and
    short requests could inflate the popular pool."""
    engine["out"] = _out(candidates=[Candidate(
        POOL_VID, "Metallica - One", "Metallica - Topic", 515, 1000, 0.9,
        source="youtube")], best_index=0)
    with _client(monkeypatch, tmp_path) as c:
        body = c.get("/api/search", params={"q": "pool track"}).json()
        vid = body["card"]["video_id"]
        s1 = c.get(f"/api/stream/{vid}")
        s2 = c.get(f"/api/stream/{vid}")
        assert s1.status_code == s2.status_code == 200
    row = _meta_fetchone(tmp_path, "SELECT plays FROM meta_track "
                                   "WHERE video_id=?", (vid,))
    assert row[0] == 1
    other = TestClient(web_app.create_app(), client=("198.51.100.7", 50000))
    with other as c2:
        assert c2.get(f"/api/stream/{vid}").status_code == 200
    row = _meta_fetchone(tmp_path, "SELECT plays FROM meta_track "
                                   "WHERE video_id=?", (vid,))
    assert row[0] == 2


def _pool_media(tmp_path, meta=None):
    """WebMedia with the cache in tmp (stub cfg: only the download limit is
    used)."""
    from web.media import WebMedia
    return WebMedia(SimpleNamespace(max_concurrent_downloads=1), None,
                    cache_dir=tmp_path / "web-media", meta=meta)


def _pool_meta(tmp_path):
    meta = MetaCache(tmp_path / "meta")

    async def init():
        await meta.init()
        await meta.put_track("top11111111", {"title": "Top"})
        await meta.bump_plays("top11111111")   # plays=1: in the top
        await meta.put_track("low22222222", {"title": "Low"})  # plays=0

    asyncio.run(init())
    return meta


def test_pool_cleanup_rescues_top_and_deletes_rest(monkeypatch, tmp_path):
    """Cleanup: a top-played {vid}.m4a moves to pool/ and survives; tagged,
    service and non-top files are removed by TTL (stream copies only)."""
    meta = _pool_meta(tmp_path)
    media = _pool_media(tmp_path, meta=meta)
    cache = media.cache_dir
    old = time.time() - 7200
    for name in ("top11111111.m4a", "top11111111.tagged.m4a",
                 "top11111111.info.json", "low22222222.m4a"):
        f = cache / name
        f.write_bytes(b"x" * 100)
        os.utime(f, (old, old))
    # the engine TEMP_DIR is pointed to tmp: cleanup_temp must not touch the repo
    monkeypatch.setattr(svc_media, "TEMP_DIR", tmp_path)

    removed = asyncio.run(media.cleanup_with_pool(30))  # TTL 30 min, files are 2 h old

    assert (media.pool_dir / "top11111111.m4a").is_file()   # rescued into the pool
    assert not (cache / "top11111111.m4a").exists()         # moved out of the cache root
    assert not (cache / "top11111111.tagged.m4a").exists()  # tagged is not protected
    assert not (cache / "low22222222.m4a").exists()         # not in the top: TTL
    assert not (cache / "top11111111.info.json").exists()   # service file: TTL
    assert removed >= 3
    asyncio.run(meta.close())


def test_pool_evicts_lowest_plays_first(monkeypatch, tmp_path):
    """Pool overflow: the file with the lowest plays (the oldest on a tie)
    is removed until pool/ fits in WEB_AUDIO_POOL_MB."""
    meta = MetaCache(tmp_path / "meta")

    async def init():
        await meta.init()
        await meta.put_track("vlow0000000", {"title": "L"})
        await meta.put_track("vhigh000000", {"title": "H"})
        await meta.bump_plays("vlow0000000")
        await meta.bump_plays("vhigh000000")
        for _ in range(4):
            await meta.bump_plays("vhigh000000")   # vhigh=5, vlow=1

    asyncio.run(init())
    media = _pool_media(tmp_path, meta=meta)
    for vid in ("vlow0000000", "vhigh000000"):
        f = media.pool_dir / f"{vid}.m4a"
        f.write_bytes(b"y" * 100)
    # cap of 150 bytes: both (200) do not fit, vlow (plays=1) is evicted
    monkeypatch.setenv("WEB_AUDIO_POOL_MB", str(150 / 1048576))
    asyncio.run(media.pool_sweep(30))
    assert not (media.pool_dir / "vlow0000000.m4a").exists()
    assert (media.pool_dir / "vhigh000000.m4a").is_file()
    asyncio.run(meta.close())


def test_pool_full_pool_rotates_to_more_played(monkeypatch, tmp_path):
    """A full pool does not freeze: a more played candidate takes the place
    of the file with the lowest plays (the oldest on a tie). Pooled files
    with plays equal to the newcomer stay; the weakest candidate gets no
    place and waits for its TTL."""
    meta = MetaCache(tmp_path / "meta")
    plays = {"pooledAAA1": 5, "pooledBBB2": 3, "pooledCCC3": 3,
             "newDDD1111": 4, "weakEEE111": 1}

    async def init():
        await meta.init()
        for vid, n in plays.items():
            await meta.put_track(vid, {"title": vid})
            for _ in range(n):
                await meta.bump_plays(vid)

    asyncio.run(init())
    media = _pool_media(tmp_path, meta=meta)
    older, newer = time.time() - 7200, time.time() - 3600
    for vid, mtime in (("pooledAAA1", newer), ("pooledBBB2", newer),
                       ("pooledCCC3", older)):
        f = media.pool_dir / f"{vid}.m4a"
        f.write_bytes(b"y" * 100)
        os.utime(f, (mtime, mtime))
    for vid in ("newDDD1111", "weakEEE111"):
        f = media.cache_dir / f"{vid}.m4a"
        f.write_bytes(b"y" * 100)
        os.utime(f, (older, older))
    monkeypatch.setenv("WEB_AUDIO_POOL_MB", str(300 / 1048576))  # the pool is full
    moved = asyncio.run(media.pool_sweep(30))
    assert moved == 1
    assert (media.pool_dir / "newDDD1111.m4a").is_file()
    assert (media.pool_dir / "pooledAAA1.m4a").is_file()      # plays=5 beats the newcomer
    assert (media.pool_dir / "pooledBBB2.m4a").is_file()
    assert not (media.pool_dir / "pooledCCC3.m4a").exists()   # tie: the oldest goes
    assert not (media.pool_dir / "weakEEE111.m4a").exists()   # weaker than everything in the pool
    assert (media.cache_dir / "weakEEE111.m4a").exists()      # left for the TTL cleanup
    asyncio.run(meta.close())


def test_pool_over_budget_not_rescued(monkeypatch, tmp_path):
    """A file over the pool cap is not moved (it stays for the regular TTL
    cleanup); a smaller file can take its place."""
    meta = _pool_meta(tmp_path)
    media = _pool_media(tmp_path, meta=meta)
    cache = media.cache_dir
    old = time.time() - 7200
    big = cache / "top11111111.m4a"
    big.write_bytes(b"z" * 400)
    os.utime(big, (old, old))
    monkeypatch.setenv("WEB_AUDIO_POOL_MB", str(150 / 1048576))  # < 400 bytes
    moved = asyncio.run(media.pool_sweep(30))
    assert moved == 0
    assert not (media.pool_dir / "top11111111.m4a").exists()
    assert big.exists()   # still in place: the temp cleanup removes it by TTL
    asyncio.run(meta.close())


def test_stream_serves_from_pool_without_download(tmp_path, media_engine):
    """pool/ is the second stream source: a file found there is served as
    usual and does not count as stale (no yt-dlp or engine)."""
    media = _pool_media(tmp_path)  # meta=None: the pool is off, but pool/ is still read
    pooled = media.pool_dir / f"{POOL_VID}.m4a"
    pooled.write_bytes(b"p" * 4096)
    path = asyncio.run(media.prepare(POOL_VID))
    assert path == pooled
    assert media_engine["calls"] == 0    # no download happened
