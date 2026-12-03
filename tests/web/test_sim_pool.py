"""Instant "Similar" path from the session pool (mirror of bot/handler.py::
_try_sim_from_pool): an ok search returns reference (artist/track of the
similar-search reference) to the front end and stores it next to the
session pool; a repeated "Similar" request with the same reference
(sim_ref_artist) within WEB_REFINE_POOL_TTL_SEC (default 900 s = the bot
window _SIM_REUSE_WINDOW) takes the FIRST unshown pool candidate without
LLM#1/ytsearch/ranking (2-3 s of card enrichment instead of 25-38 s of a
full search).

Levels checked:
1. reference in the ok response and in the pool store: with a reference
   -> dict {artist, track} in the response and (pool, ts, intent, ref_key,
   reference) in the store; without one -> no field, ref_key "" (the path
   never fires);
2. pool hit: same artist + exclude of the shown id -> instant ok,
   search_candidates not called a second time, sim_pool=true, wave
   reference in the response, finalists/reasoning not invented, the
   msm_sim_pool_hits_total counter grows; matching through _ref_key
   (case/edges); the wave walks on through the pool (candidate 3 after
   2), the pool is not rewritten;
3. fallbacks to a real full search (not an error, no 400/429): another
   artist, TTL 900 s expired (the entry is dropped by lazy cleanup),
   pool exhausted (all ids in exclude), sim_ref_artist empty, legacy
   3-element store entry without a reference, garbage sim_ref_artist
   (sanitize);
4. ranking-tail demotion tags: the search reference sits at the end of
   the pool with a high score and is never served as next; a live
   version is served only when no unshown studio candidate is left;
   the tags travel both ways (_pool_dict/_pool_cand); store entries
   without tags read as plain ones.
"""
import asyncio
import time
import uuid

import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut
from services.metadata import MetadataService

VID = "aaaaaaaaaa1"  # 11 characters [A-Za-z0-9_-], like a valid exclude

REF = {"artist": "Moby", "track": "Natural Blues"}


def _sid() -> str:
    """Session valid for the middleware (uuid4.hex, as issued in the msm_sid cookie)."""
    return uuid.uuid4().hex


def _vid(n: int) -> str:
    return f"{VID[:10]}{n}"


def _cand(n: int, channel: str = "Artist - Topic") -> Candidate:
    return Candidate(_vid(n), f"Artist - Track {n}", channel,
                     200, 1000, 0.9 - n * 0.01, source="youtube")


def _ok_out(cands, intent: str = "similar",
            reference: dict | None = None) -> SearchOut:
    return SearchOut(intent=intent, signals={}, queries=["q"], assoc=[],
                     candidates=cands, best_index=0, confidence="high",
                     reference=reference or {})


@pytest.fixture(autouse=True)
def _clean_pool_store():
    """Module-level store that outlives tests: each test starts clean."""
    web_pipeline._refine_pools.clear()
    yield
    web_pipeline._refine_pools.clear()


@pytest.fixture
def engine(monkeypatch):
    """Stub for search_candidates (full engine signature); the counter
    calls = whether a full search was paid for."""
    state = {"out": SearchOut(intent="similar", signals={}, queries=["q"],
                              assoc=[], candidates=[], best_index=-1,
                              confidence="high"),
             "calls": []}

    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          excluded_artists=None, excluded_titles=None,
                          restart_streak=0, on_progress=None,
                          metadata_svc=None, trace=None):
        state["calls"].append({
            "description": description,
            "excluded_ids": excluded_ids,
        })
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


@pytest.fixture
def card_meta(monkeypatch):
    """Card cascade without network (as in test_api.py / test_refine_pool.py)."""
    state = {"meta": None}

    async def fake_resolve(self, info, video_id):
        return state["meta"]

    monkeypatch.setattr(MetadataService, "resolve", fake_resolve)
    return state


@pytest.fixture
def client(monkeypatch):
    """App without keys and with the rate-limit ladder off."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SESSION_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SUBNET_RATE_LIMIT_PER_HOUR", "100000")
    with TestClient(web_app.create_app()) as c:
        yield c


def _client_with_sid(client, sid: str) -> TestClient:
    client.cookies.set("msm_sid", sid)
    return client


def _seed_sim_pool(c, engine, n: int = 5, q: str = "похожее на moby") -> str:
    """Full ok search with the Moby reference: the session pool is written,
    the winner (candidate 1) is shown. Tests that seed twice vary q: a
    plain search without miss parameters is cached, so the same q would
    be a cache hit and would not write the pool at all."""
    sid = _sid()
    client = _client_with_sid(c, sid)
    engine["out"] = _ok_out([_cand(i) for i in range(1, n + 1)], reference=REF)
    assert client.get("/api/search", params={"q": q}).status_code == 200
    assert sid in web_pipeline._refine_pools
    return sid


# ---------- 1. reference in the response and in the store ----------

def test_ok_response_carries_reference(client, engine, card_meta):
    """ok search with a reference returns reference {artist, track} to the
    front end (the bot keeps out.reference in its store, the web returns
    it in JSON); without a reference the field is absent. The pool is
    stored as a 5-tuple: the ref_key of the reference and the dict for
    the response next to pool/ts/intent."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    engine["out"] = _ok_out([_cand(i) for i in range(1, 6)], reference=REF)
    r = c.get("/api/search", params={"q": "похожее на moby"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["reference"] == {"artist": "Moby", "track": "Natural Blues"}
    pool, ts, intent, ref_key, ref = web_pipeline._refine_pools[sid]
    assert len(pool) == 5
    assert intent == "similar"
    assert isinstance(ts, float)
    assert ref_key == web_pipeline._ref_key("Moby")
    assert ref == {"artist": "Moby", "track": "Natural Blues"}
    # search without a reference: no field in the response, pool key "" (path off)
    engine["out"] = _ok_out([_cand(i) for i in range(1, 6)],
                            intent="this_track")
    r2 = c.get("/api/search", params={"q": "procol harum"})
    assert r2.status_code == 200
    assert "reference" not in r2.json()
    entry = web_pipeline._refine_pools[sid]
    assert entry[3] == "" and entry[4] is None


def test_build_response_reference_only_on_ok():
    """Unit contract of build_response: reference only on ok (the winner
    is shown, the front end keeps the wave reference); pick_list/clarify
    carry no reference without a card, even if the engine returned one."""
    out = _ok_out([_cand(1)], reference=REF)
    assert web_pipeline.build_response(out)["reference"] == REF
    out = SearchOut(intent="similar", signals={}, queries=["q"], assoc=[],
                    candidates=[_cand(1)], best_index=-1, confidence="low",
                    reference=REF)
    assert "reference" not in web_pipeline.build_response(out)


# ---------- 2. pool-hit ----------

def test_sim_pool_hit_without_full_search(client, engine, card_meta):
    """Repeated "Similar" by the same artist + exclude of the shown id:
    instant ok from the pool, search_candidates is not called (the stub
    counter stays empty), sim_pool=true, wave reference in the response,
    intent/confidence from the pool, finalists/reasoning not invented,
    the repeat cache is bypassed, the msm_sim_pool_hits_total counter
    grows by 1."""
    sid = _seed_sim_pool(client, engine)
    c = _client_with_sid(client, sid)
    engine["calls"].clear()  # seeding is over: only the wave is watched below
    before = REGISTRY.get_sample_value("msm_sim_pool_hits_total") or 0.0
    r = c.get("/api/search", params={
        "q": "похожее на moby", "sim_ref_artist": "Moby",
        "exclude": _vid(1),  # the shown winner card
    })
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["sim_pool"] is True
    assert body["card"]["video_id"] == _vid(2)  # the FIRST unshown one
    assert body["card"]["title"] == "Artist - Track 2"
    assert body["reference"] == {"artist": "Moby", "track": "Natural Blues"}
    assert body["intent"] == "similar"   # pool intent
    assert body["confidence"] == "medium"  # not stored in the pool
    assert "finalists" not in body and "reasoning" not in body
    assert not body.get("cache")  # the repeat cache did not serve the request
    assert engine["calls"] == []   # engine silent: serving is free
    after = REGISTRY.get_sample_value("msm_sim_pool_hits_total") or 0.0
    assert after == before + 1


def test_sim_pool_hit_ref_key_normalized(client, engine, card_meta):
    """Reference matching goes through _ref_key, as in the bot: case,
    edges and the Cyrillic e-dot do not break the hit ("  MOBY  " matches
    the same pool)."""
    sid = _seed_sim_pool(client, engine)
    c = _client_with_sid(client, sid)
    engine["calls"].clear()
    r = c.get("/api/search", params={
        "q": "похожее на moby", "sim_ref_artist": "  MOBY ",
        "exclude": _vid(1),
    })
    assert r.status_code == 200
    assert r.json()["sim_pool"] is True
    assert engine["calls"] == []


def test_sim_pool_wave_walks_candidates(client, engine, card_meta):
    """The wave continues: the second and third "Similar" go through the
    same pool (candidates 2 and 3), the pool is NOT rewritten by serving
    (ts does not move): the shown ids pile up in the front-end exclude,
    the store keeps the seeded entry."""
    sid = _seed_sim_pool(client, engine)
    c = _client_with_sid(client, sid)
    engine["calls"].clear()
    ts_before = web_pipeline._refine_pools[sid][1]
    r2 = c.get("/api/search", params={
        "q": "похожее на moby", "sim_ref_artist": "Moby",
        "exclude": f"{_vid(1)},{_vid(2)}",
    })
    assert r2.json()["card"]["video_id"] == _vid(3)
    r3 = c.get("/api/search", params={
        "q": "похожее на moby", "sim_ref_artist": "Moby",
        "exclude": ",".join(_vid(i) for i in (1, 2, 3)),
    })
    assert r3.json()["card"]["video_id"] == _vid(4)
    assert engine["calls"] == []
    assert web_pipeline._refine_pools[sid][1] == ts_before


# ---------- 3. fallbacks to a full search ----------

def test_sim_pool_other_artist_full_search(client, engine, card_meta):
    """Another reference: a real neighbour search is needed, the Moby
    pool does not fit; the engine is called, sim_pool is absent from the
    response."""
    sid = _seed_sim_pool(client, engine)
    c = _client_with_sid(client, sid)
    engine["calls"].clear()
    engine["out"] = _ok_out([_cand(i, channel="Daft Punk - Topic")
                             for i in range(6, 9)])
    r = c.get("/api/search", params={
        "q": "похожее на daft punk", "sim_ref_artist": "Daft Punk",
        "exclude": _vid(1),
    })
    assert r.status_code == 200
    assert "sim_pool" not in r.json()
    assert len(engine["calls"]) == 1


def test_sim_pool_ttl_expired_full_search(client, engine, card_meta):
    """The 900 s window expired: full search; the expired entry is
    dropped by lazy cleanup on read (direct call of the seam, as in the
    refine tests)."""
    sid = _seed_sim_pool(client, engine)
    c = _client_with_sid(client, sid)
    pool, ts, intent, ref_key, ref = web_pipeline._refine_pools[sid]
    web_pipeline._refine_pools[sid] = (pool, time.time() - 901.0,
                                       intent, ref_key, ref)
    engine["calls"].clear()
    engine["out"] = _ok_out([_cand(i) for i in range(6, 9)])
    r = c.get("/api/search", params={
        "q": "похожее на moby", "sim_ref_artist": "Moby",
        "exclude": _vid(1),
    })
    assert r.status_code == 200
    assert "sim_pool" not in r.json()
    assert len(engine["calls"]) == 1
    # the fallback ran; the pool is fresh again (rewritten by the full search)
    assert web_pipeline._refine_pools[sid][0][0]["video_id"] == _vid(6)
    # cleanup on read: direct call of the seam with an expired entry
    sid2 = _seed_sim_pool(client, engine, q="похожее на moby снова")
    entry = web_pipeline._refine_pools[sid2]
    web_pipeline._refine_pools[sid2] = (entry[0], time.time() - 901.0,
                                        entry[2], entry[3], entry[4])
    pipe = client.app.state.pipeline
    out = asyncio.run(pipe._sim_from_pool(sid2, "Moby", {_vid(1)}, "ru"))
    assert out is None
    assert sid2 not in web_pipeline._refine_pools


def test_sim_pool_exhausted_full_search(client, engine, card_meta):
    """Pool exhausted: all video_ids are in exclude, nothing to show ->
    full search (the new neighbour gets its own wave)."""
    sid = _seed_sim_pool(client, engine, n=3)
    c = _client_with_sid(client, sid)
    engine["calls"].clear()
    engine["out"] = _ok_out([_cand(i) for i in range(6, 9)])
    r = c.get("/api/search", params={
        "q": "похожее на moby", "sim_ref_artist": "Moby",
        "exclude": ",".join(_vid(i) for i in (1, 2, 3)),
    })
    assert r.status_code == 200
    assert "sim_pool" not in r.json()
    assert len(engine["calls"]) == 1


def test_sim_pool_empty_param_path_off(client, engine, card_meta):
    """sim_ref_artist is empty: the path is off, a plain full search
    (the pool stays alive; it is only never asked)."""
    sid = _seed_sim_pool(client, engine)
    c = _client_with_sid(client, sid)
    engine["calls"].clear()
    engine["out"] = _ok_out([_cand(i) for i in range(6, 9)])
    r = c.get("/api/search", params={
        "q": "похожее на moby", "exclude": _vid(1),
    })
    assert r.status_code == 200
    assert "sim_pool" not in r.json()
    assert len(engine["calls"]) == 1


def test_sim_pool_garbage_param_full_search(client, engine, card_meta):
    """Garbage sim_ref_artist (C0 controls + Unicode-Cf) does not crash
    the request: sanitize cleans it to empty, the path is off, a full
    search, no 400/422; a reference with garbage around the name is
    cleaned to the name."""
    sid = _seed_sim_pool(client, engine)
    c = _client_with_sid(client, sid)
    engine["calls"].clear()
    r = c.get("/api/search", params={
        "q": "похожее на moby", "sim_ref_artist": "\x00\x1f\u200b",
        "exclude": _vid(1),
    })
    assert r.status_code == 200
    assert "sim_pool" not in r.json()
    assert len(engine["calls"]) == 1
    # name with garbage around it: cleanup keeps the name, the hit works
    r2 = c.get("/api/search", params={
        "q": "похожее на moby", "sim_ref_artist": "\x00Mo\u200bby\x1f",
        "exclude": _vid(1),
    })
    assert r2.status_code == 200
    assert r2.json()["sim_pool"] is True


def test_sim_pool_old_tuple_record_full_search(client, engine, card_meta):
    """Store compatibility: a legacy 3-element entry (without ref_key and
    reference) neither breaks the path nor hits it: a real full search,
    no tuple-length exception."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    web_pipeline._refine_pools[sid] = (
        [{"video_id": _vid(i), "title": f"Artist - Track {i}",
          "channel": "Artist - Topic", "duration": 200, "views": 1,
          "score": 0.9, "source": "youtube", "canonical_year": "",
          "canonical_album": "", "rationale": ""} for i in (1, 2, 3)],
        time.time(), "similar")
    engine["out"] = _ok_out([_cand(i) for i in range(6, 9)])
    r = c.get("/api/search", params={
        "q": "похожее на moby", "sim_ref_artist": "Moby",
        "exclude": _vid(1),
    })
    assert r.status_code == 200
    assert "sim_pool" not in r.json()
    assert len(engine["calls"]) == 1


# ---------- 4. demotion tags: the reference and live never become the next ----------

def _tagged(n: int, **tags) -> Candidate:
    """Candidate with engine ranking-tail tags (Candidate.ref_banned /
    live_demoted) and a high score: ban and demotion move the position,
    not the score."""
    c = _cand(n)
    for key, value in tags.items():
        setattr(c, key, value)
    return c


def test_pool_dict_round_trip_keeps_demotion_tags():
    """The tags travel through the pool store; a plain candidate has both
    False; a store entry without the keys (legacy) reads as not demoted."""
    c = _tagged(7, ref_banned=True, live_demoted=True)
    back = web_pipeline._pool_cand(web_pipeline._pool_dict(c))
    assert back.ref_banned is True and back.live_demoted is True
    plain = web_pipeline._pool_dict(_cand(1))
    assert plain["ref_banned"] is False and plain["live_demoted"] is False
    old = {k: v for k, v in plain.items() if k not in ("ref_banned", "live_demoted")}
    restored = web_pipeline._pool_cand(old)
    assert restored.ref_banned is False and restored.live_demoted is False


def test_sim_pool_never_answers_with_the_reference(client, engine, card_meta):
    """Only references are left in the pool: a real full search, the engine is called."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    engine["out"] = _ok_out(
        [_cand(1), _cand(2), _tagged(9, ref_banned=True)], reference=REF)
    assert c.get("/api/search", params={"q": "похожее на moby"}).status_code == 200
    assert [d["ref_banned"] for d in web_pipeline._refine_pools[sid][0]] == [False, False, True]
    engine["calls"].clear()
    engine["out"] = _ok_out([_cand(i, channel="Daft Punk - Topic")
                             for i in range(6, 9)])
    r = c.get("/api/search", params={
        "q": "похожее на moby", "sim_ref_artist": "Moby",
        "exclude": ",".join(_vid(i) for i in (1, 2)),
    })
    assert r.status_code == 200
    body = r.json()
    assert "sim_pool" not in body
    assert body["card"]["video_id"] != _vid(9)
    assert len(engine["calls"]) == 1


def test_sim_pool_skips_reference_between_shown(client, engine, card_meta):
    """The reference sits in the pool before an unshown plain candidate:
    the plain one is next, without a full search."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    engine["out"] = _ok_out([_cand(1), _tagged(9, ref_banned=True), _cand(2)],
                            reference=REF)
    assert c.get("/api/search", params={"q": "похожее на moby"}).status_code == 200
    engine["calls"].clear()
    r = c.get("/api/search", params={
        "q": "похожее на moby", "sim_ref_artist": "Moby", "exclude": _vid(1),
    })
    body = r.json()
    assert body["sim_pool"] is True and body["card"]["video_id"] == _vid(2)
    assert engine["calls"] == []


def test_sim_pool_live_only_when_no_studio_left(client, engine, card_meta):
    """A live version with a score above the studio one is not served
    while unshown studio candidates remain in the pool; once none are
    left, it is served."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    live = _tagged(8, live_demoted=True)
    live.score = 0.95
    engine["out"] = _ok_out([_cand(1), live, _cand(2)], reference=REF)
    assert c.get("/api/search", params={"q": "похожее на moby"}).status_code == 200
    engine["calls"].clear()
    first = c.get("/api/search", params={
        "q": "похожее на moby", "sim_ref_artist": "Moby", "exclude": _vid(1),
    }).json()
    assert first["sim_pool"] is True and first["card"]["video_id"] == _vid(2)
    second = c.get("/api/search", params={
        "q": "похожее на moby", "sim_ref_artist": "Moby",
        "exclude": ",".join(_vid(i) for i in (1, 2)),
    }).json()
    assert second["sim_pool"] is True and second["card"]["video_id"] == _vid(8)
    assert engine["calls"] == []
