"""Abuse follow-ups seen from the attacker's side (local TestClient): a
simultaneous burst against the ceilings, a download past the ceiling, a trap
set from a foreign page, prewarm slots, fact cascade slots, garbage in the
ceiling variables, outbound requests of cards. The network is mocked as in
test_global_ceilings.py, subprocesses are forbidden by the conftest fixture.
"""
import asyncio
import os
import threading
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.ogimage as ogimage
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut
from web import facts as web_facts
from web import honeypot
from web import pow

SITE = "https://musicsearchmate.pro"
PEER = ("203.0.113.9", 50000)
BURST = 32


def _cand(vid="abc12345678"):
    return Candidate(vid, "Artist - Track", "Artist - Topic", 240, 1000, 0.9,
                     source="youtube")


def _found(vid="abc12345678"):
    return SearchOut(intent="this_track", signals={}, queries=["q"], assoc=[],
                     candidates=[_cand(vid)], best_index=0, confidence="high")


@pytest.fixture(autouse=True)
def _fresh_singletons():
    """honeypot and pow are singletons: their state is reset before and after the test."""
    honeypot._reset()
    pow._reset()
    yield
    honeypot._reset()
    pow._reset()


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
    state = {"calls": 0, "delay": 0.0}

    async def fake_download(self, url, on_progress=None):
        state["calls"] += 1
        if state["delay"]:
            await asyncio.sleep(state["delay"])
        dl_dir = tmp_path / f"dl_{uuid.uuid4().hex}"
        dl_dir.mkdir(exist_ok=True)
        f = dl_dir / "track.m4a"
        f.write_bytes(b"ab" * 2500)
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

    def fake_enrich(path, **kwargs):
        return path

    monkeypatch.setattr("services.metadata.MetadataService.resolve", fake_resolve)
    monkeypatch.setattr("services.tag_enrichment.enrich", fake_enrich)


@pytest.fixture
def fact_mocks(monkeypatch):
    state = {"cache": {}, "sonar_calls": 0, "resolved": []}

    async def fake_resolve(cfg, metadata, video_id):
        state["resolved"].append(video_id)
        return {"artist": f"Artist {video_id}", "track": f"Track {video_id}",
                "album": "Album", "year": "2000"}

    async def fake_get_cached(artist, track, lang):
        return state["cache"].get((artist, track, lang))

    async def fake_save_cached(artist, track, lang, fact):
        state["cache"][(artist, track, lang)] = fact

    async def fake_sonar(bothub, artist, track, album="", year="", lang="ru",
                         trace=None):
        state["sonar_calls"] += 1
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


def _client(monkeypatch, tmp_path, **env):
    return TestClient(_env(monkeypatch, tmp_path, **env), base_url=SITE, client=PEER)


def _is_429(r, detail: str) -> bool:
    return (r.status_code == 429 and r.json()["detail"] == detail
            and r.headers["retry-after"].isdigit())


def _burst(c, request, n=BURST):
    """N concurrent requests from N threads; the statuses are returned."""
    out = [None] * n

    def one(i):
        out[i] = request(i)

    threads = [threading.Thread(target=one, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return out


# ---------- a simultaneous burst against the ceilings ----------

@pytest.mark.parametrize("path", ["/api/search", "/api/search/stream"])
def test_search_ceiling_holds_under_a_burst(monkeypatch, tmp_path, engine,
                                            quiet_meta, path):
    """An await stands between the ceiling probe and taking the slot (reading
    the address marks): a burst of concurrent requests passes the probe
    together, the slot goes to one, the rest get 429 instead of reaching the
    engine."""
    monkeypatch.setenv("WEB_SEARCH_GLOBAL_PER_HOUR", "1")
    with _client(monkeypatch, tmp_path) as c:
        codes = _burst(c, lambda i: c.get(path, params={"q": f"гонка {i}"}).status_code)
        assert codes.count(200) == 1, (path, codes)
        assert codes.count(429) == BURST - 1, (path, codes)
        later = c.get(path, params={"q": "после пакета"})
        assert _is_429(later, web_app._MSG["search_busy"]["ru"]), later.status_code
    assert engine["calls"] == 1


def test_prep_ceiling_holds_under_a_burst(monkeypatch, tmp_path, media_engine,
                                          quiet_meta):
    """The same for the audio preparation ceiling: one engine download per burst."""
    monkeypatch.setenv("WEB_STREAM_PREP_GLOBAL_PER_HOUR", "1")
    monkeypatch.setenv("WEB_STREAM_PER_HOUR", "100000")
    with _client(monkeypatch, tmp_path) as c:
        codes = _burst(c, lambda i: c.get(f"/api/stream/aaaaaaaaaa{i:02d}").status_code)
        assert codes.count(200) == 1, codes
        assert codes.count(429) == BURST - 1, codes
        assert _is_429(c.get("/api/stream/bbbbbbbbbb9"),
                       web_app._MSG["stream_limited"]["ru"])
    assert media_engine["calls"] == 1


def test_lyrics_and_resolve_ceilings_hold_under_a_burst(monkeypatch, tmp_path):
    """A control for the paths where the probe and the slot sit next to each other: one live call."""
    monkeypatch.setenv("WEB_LYRICS_GLOBAL_PER_HOUR", "1")
    monkeypatch.setenv("WEB_RESOLVE_GLOBAL_PER_HOUR", "1")
    monkeypatch.setenv("WEB_RESOLVE_RATE_LIMIT_PER_HOUR", "1000")
    monkeypatch.setenv("WEB_LYRICS_RATE_LIMIT_PER_HOUR", "1000")
    calls = {"lyrics": 0, "resolve": 0}

    async def fake_get(http, artist, track, duration):
        calls["lyrics"] += 1
        return None

    async def fake_resolve(self, video_id, q="", session_id="", lang="ru"):
        calls["resolve"] += 1
        return {"video_id": video_id, "title": "Artist - Track",
                "channel": "Artist - Topic", "artist": "Artist", "duration": 240,
                "views": 1000, "year": None, "album": None, "artwork_url": None,
                "bio": None, "score": 0.9, "source": "youtube"}

    monkeypatch.setattr(web_app, "_lrclib_get", fake_get)
    monkeypatch.setattr(web_pipeline.WebPipeline, "resolve", fake_resolve)
    with _client(monkeypatch, tmp_path) as c:
        def both(i):
            a = c.get("/api/lyrics", params={"artist": "A", "track": f"T{i}"}).status_code
            b = c.post("/api/resolve", json={"video_id": f"aaaaaaaaa{i:02d}"}).status_code
            return a, b
        out = _burst(c, both)
    assert [o[0] for o in out].count(200) == 1 and [o[1] for o in out].count(200) == 1, out
    assert calls == {"lyrics": 1, "resolve": 1}


def test_aux_search_branches_are_counted_by_the_search_ceiling(monkeypatch, tmp_path,
                                                               engine, quiet_meta):
    """refine, sim_ref_artist, dice, the Nope branch, a context and another
    lang bypass the repeat cache, and each takes a slot of the search ceiling."""
    monkeypatch.setenv("WEB_SEARCH_GLOBAL_PER_HOUR", "1")
    with _client(monkeypatch, tmp_path) as c:
        assert c.get("/api/search", params={"q": "ветки"}).status_code == 200
        for extra in ({"refine": "1"}, {"sim_ref_artist": "Metallica"},
                      {"dice": "3"}, {"exclude": "aaaaaaaaaaa"},
                      {"context": "прошлый запрос"}, {"lang": "en"}):
            r = c.get("/api/search", params={"q": "ветки", **extra})
            lang = extra.get("lang", "ru")
            assert _is_429(r, web_app._MSG["search_busy"][lang]), (extra, r.status_code)
    assert engine["calls"] == 1


# ---------- download under the same preparation ceiling ----------

def test_download_counts_against_the_prep_ceiling(monkeypatch, tmp_path, media_engine,
                                                  quiet_meta):
    """There is no file to download: this is an engine preparation, and the
    preparation ceiling is shared with audio. A file that is already ready is
    only tagged: no slot."""
    monkeypatch.setenv("WEB_STREAM_PREP_GLOBAL_PER_HOUR", "1")
    monkeypatch.setenv("WEB_DOWNLOAD_DAILY_LIMIT", "100")
    limited = web_app._MSG["stream_limited"]["ru"]
    with _client(monkeypatch, tmp_path) as c:
        assert c.get("/api/stream/aaaaaaaaaa1").status_code == 200
        for vid in ("cccccccccc1", "cccccccccc2", "cccccccccc3"):
            assert _is_429(c.get(f"/api/download/{vid}"), limited)
        assert media_engine["calls"] == 1
        # ready audio: the download makes a tagged copy, no slot needed
        first = c.get("/api/download/aaaaaaaaaa1")
        assert first.status_code == 200, first.text[:200]
        # the tagged copy with the file name is ready: the next download is served without work
        assert c.get("/api/download/aaaaaaaaaa1").status_code == 200
    assert media_engine["calls"] == 1


def test_download_follows_the_tight_limit_of_a_marked_address(monkeypatch, tmp_path,
                                                              media_engine, quiet_meta,
                                                              engine):
    """For an address marked by the trap, search and audio are cut to the tight
    limit; downloading a new file stays under this mark as well."""
    with _client(monkeypatch, tmp_path) as c:
        assert c.get("/.env").status_code == 404            # the address is marked
        assert c.get("/api/search", params={"q": "поиск"}).status_code == 200
        assert _is_429(c.get("/api/search", params={"q": "ещё"}),
                       web_app._MSG["rate_limited"]["ru"])
        r = c.get("/api/download/ddddddddd1")
        assert _is_429(r, web_app._MSG["dl_rate_limited"]["ru"]) and "pow" in r.json()
    assert media_engine["calls"] == 0


# ---------- the trap and a foreign page ----------

FOREIGN_SUBRESOURCE = {
    "script": {"Sec-Fetch-Dest": "script", "Accept": "*/*"},
    "stylesheet": {"Sec-Fetch-Dest": "style", "Accept": "text/css,*/*;q=0.1"},
    "iframe": {"Sec-Fetch-Dest": "iframe", "Sec-Fetch-Mode": "navigate",
               "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"},
    "no-cors-fetch": {"Sec-Fetch-Dest": "empty", "Sec-Fetch-Mode": "no-cors",
                      "Accept": "*/*"},
}


@pytest.mark.parametrize("vector", sorted(FOREIGN_SUBRESOURCE) + ["post-form", "link"])
def test_honeypot_does_not_mark_a_visitor_sent_from_a_foreign_page(monkeypatch, tmp_path,
                                                                   engine, quiet_meta,
                                                                   vector):
    """An attacker's page sends the visitor's browser to the trap (script,
    stylesheet, iframe, no-cors fetch, form, link): the visitor's address is
    not marked, search stays on the regular ladder."""
    with _client(monkeypatch, tmp_path, WEB_RATE_LIMIT_PER_HOUR="3",
                 WEB_SESSION_RATE_LIMIT_PER_HOUR="3",
                 WEB_SUBNET_RATE_LIMIT_PER_HOUR="15") as c:
        if vector == "post-form":
            trap = c.post("/wp-login.php", content="a=b",
                          headers={"Content-Type": "application/x-www-form-urlencoded",
                                   "Origin": "https://evil.example",
                                   "Sec-Fetch-Site": "cross-site",
                                   "Sec-Fetch-Mode": "navigate",
                                   "Sec-Fetch-Dest": "document"})
        elif vector == "link":
            trap = c.get("/.env", headers={"Sec-Fetch-Site": "cross-site",
                                           "Sec-Fetch-Mode": "navigate",
                                           "Sec-Fetch-Dest": "document",
                                           "Accept": "text/html,*/*;q=0.8"})
        else:
            trap = c.get("/.env", headers={"Sec-Fetch-Site": "cross-site",
                                           **FOREIGN_SUBRESOURCE[vector]})
        assert trap.status_code in (403, 404)
        first = c.get("/api/search", params={"q": "свой поиск"})
        assert first.status_code == 200, first.status_code
        assert first.headers["x-ratelimit-remaining"] == "2"      # the regular ladder
        assert c.get("/api/search", params={"q": "второй"}).status_code == 200


def test_honeypot_still_marks_a_scanner_without_browser_headers(monkeypatch, tmp_path,
                                                                engine, quiet_meta):
    """A scanner from the visitor's address sends neither Sec-Fetch-Site nor
    Origin: the mark works the same way (the tight limit and the PoW pardon)."""
    with _client(monkeypatch, tmp_path, WEB_RATE_LIMIT_PER_HOUR="3",
                 WEB_SESSION_RATE_LIMIT_PER_HOUR="3",
                 WEB_SUBNET_RATE_LIMIT_PER_HOUR="15") as c:
        assert c.get("/.env").status_code == 404
        first = c.get("/api/search", params={"q": "свой поиск"})
        assert first.status_code == 200 and first.headers["x-ratelimit-remaining"] == "0"
        second = c.get("/api/search", params={"q": "второй"})
        assert second.status_code == 429 and "pow" in second.json()


# ---------- prewarm slots ----------

def test_prewarm_does_not_spend_a_slot_on_a_ready_file(monkeypatch, tmp_path, engine,
                                                       media_engine, quiet_meta):
    monkeypatch.setenv("WEB_AUDIO_PREWARM", "1")
    monkeypatch.setenv("WEB_STREAM_PREP_GLOBAL_PER_HOUR", "1")
    app = _env(monkeypatch, tmp_path, WEB_STREAM_PER_HOUR="100000")
    with TestClient(app, base_url=SITE) as c:
        app.state.media.cache_dir.mkdir(parents=True, exist_ok=True)
        (app.state.media.cache_dir / "pw123456789.m4a").write_bytes(b"x" * 5000)
        engine["out"] = _found("pw123456789")
        assert c.get("/api/search/stream", params={"q": "прогрев"}).status_code == 200
        time.sleep(0.5)
        assert media_engine["calls"] == 0
        # the ceiling slot is not spent: another track is prepared
        assert c.get("/api/stream/zz123456789").status_code == 200
    assert media_engine["calls"] == 1


def test_first_listen_shares_the_prewarm_slot(monkeypatch, tmp_path, engine,
                                              media_engine, quiet_meta):
    """The prewarm after a search and the audio request for the same track take
    one slot for one download, not two."""
    monkeypatch.setenv("WEB_AUDIO_PREWARM", "1")
    monkeypatch.setenv("WEB_STREAM_PREP_GLOBAL_PER_HOUR", "2")
    monkeypatch.setenv("WEB_STREAM_PER_HOUR", "100000")
    media_engine["delay"] = 1.0
    with _client(monkeypatch, tmp_path) as c:
        engine["out"] = _found("pw123456789")
        assert c.get("/api/search/stream", params={"q": "первое прослушивание"}).status_code == 200
        assert c.get("/api/stream/pw123456789").status_code == 200
        assert c.get("/api/stream/zz123456789").status_code == 200     # the second slot
        assert _is_429(c.get("/api/stream/yy123456789"),
                       web_app._MSG["stream_limited"]["ru"])
    assert media_engine["calls"] == 2


# ---------- fact context cascade slots ----------

def test_fact_context_address_slots_survive_a_closed_process_ceiling(monkeypatch, tmp_path,
                                                                     fact_mocks):
    """With the process ceiling closed the cascade is skipped, the address slots are not burnt."""
    monkeypatch.setenv("WEB_FACT_CONTEXT_GLOBAL_PER_HOUR", "1")
    with _client(monkeypatch, tmp_path, WEB_FACT_CONTEXT_RATE_LIMIT_PER_HOUR="3",
                 WEB_FACT_DAILY_LIMIT="100", WEB_FACT_GLOBAL_DAILY_LIMIT="0") as c:
        app = c.app
        assert c.get("/api/fact", params={"q": "a", "video_id": "v111111111"}).status_code == 200
        assert c.get("/api/fact", params={"q": "b", "video_id": "v222222222"}).status_code == 200
        assert fact_mocks["resolved"] == ["v111111111"]
        assert app.state.fact_ctx_limiter.remaining(f"ip:{PEER[0]}") == 2


# ---------- ceiling variables ----------

def test_ceiling_env_garbage_falls_back_to_the_default(monkeypatch, tmp_path, caplog,
                                                       engine, quiet_meta):
    """Garbage in a ceiling variable does not break the application assembly:
    the default and a warning to the log. A negative value switches the
    ceiling off."""
    import logging
    monkeypatch.setenv("WEB_SEARCH_GLOBAL_PER_HOUR", "3OO")
    with caplog.at_level(logging.WARNING, logger="web.app"):
        app = _env(monkeypatch, tmp_path)
        with TestClient(app, base_url=SITE) as c:
            for i in range(4):
                assert c.get("/api/search", params={"q": f"запрос {i}"}).status_code == 200
    assert "WEB_SEARCH_GLOBAL_PER_HOUR" in caplog.text and "using default 300" in caplog.text
    assert engine["calls"] == 4
    monkeypatch.setenv("WEB_SEARCH_GLOBAL_PER_HOUR", "-1")
    monkeypatch.setenv("WEB_FACT_GLOBAL_DAILY_LIMIT", "-5")
    assert _env(monkeypatch, tmp_path) is not None


# ---------- cards for messengers ----------

def test_og_card_of_an_unknown_id_makes_no_outbound_request(monkeypatch, tmp_path):
    """An unknown id gets a placeholder without any request to the CDN: an id
    enumeration does not hit i.ytimg.com from the server address. For a known
    track without artwork the CDN is needed exactly once."""
    fetches = []

    async def fake_fetch(url):
        fetches.append(url)
        return None

    monkeypatch.setattr(ogimage, "_fetch_artwork", fake_fetch)
    card = {"video_id": "dQw4w9WgXcQ", "artist": "Artist", "title": "Track",
            "artwork_url": ""}
    with _client(monkeypatch, tmp_path, WEB_SHARE_RATE_LIMIT_PER_HOUR="100000",
                 WEB_SHARE_SUBNET_PER_HOUR="100000") as c:
        codes = [c.get(f"/og/zzzzzzzzz{i:02d}.jpg").status_code for i in range(12)]
        stubs = list((Path(os.environ["WEB_DATA_DIR"]) / "ogcache").glob("*placeholder*"))
        assert fetches == []
        c.portal.call(c.app.state.resolve_cache.put, "dQw4w9WgXcQ", "ru", card)
        assert c.get("/og/dQw4w9WgXcQ.jpg").status_code == 200
    assert codes == [200] * 12 and len(stubs) == 12
    assert fetches == ["https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg"]


# ---------- PoW difficulty ----------

@pytest.mark.parametrize("raw, want", [("0", None), ("-5", None), ("abc", None),
                                       ("", None), ("8", 8)])
def test_pow_bits_zero_negative_and_garbage_mean_the_default(monkeypatch, raw, want):
    from web.pow import DEFAULT_BITS
    monkeypatch.setenv("WEB_POW_BITS", raw)
    assert pow.bits() == (DEFAULT_BITS if want is None else want)
