"""Refine pool for the Nope flow: the web layer keeps the top candidates
of a successful search in an in-process store keyed by msm_sid, and
refine=1 re-ranks the stored pool with the engine rerank_pool (one LLM#2
call, no LLM#1 and no ytsearch) instead of paying the full Nope price.

What is checked here:
- store: after an ok search the pool is saved (serializable dicts of
  Candidate fields, at most 20, intent kept next to it); unsuccessful
  outcomes (clarify, blocked, degraded, empty) leave no pool;
- refine=1 with a live pool: rerank_pool is called, search_candidates is
  not, and the response is built as on the full path (ok card);
- fallbacks: pool empty or fewer than three candidates left after the
  exclusions, TTL expired (default 900 s, WEB_REFINE_POOL_TTL_SEC
  overrides it), ranker silent, refine without a saved pool, garbage
  refine flag; each falls back to an honest full search, with no 400/429;
- exclusions: a rejected video_id is absent from the pool passed to
  rerank; the local _pool_title_keys copy equals the engine _title_keys
  on real titles (title gate, checked like _ref_key);
- app.js front end (string checks, same pattern as test_front_layout.py):
  the miss branch sends refine: 1 and buildApiUrl puts it into the query.
"""
import asyncio
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import (
    Candidate,
    SearchOut,
    _title_keys as engine_title_keys,
)
from services.metadata import MetadataService

VID = "aaaaaaaaaa1"  # 11 chars of [A-Za-z0-9_-], a valid exclude value

_APP_JS = Path(__file__).resolve().parents[2] / "web" / "static" / "app.js"


def _sid() -> str:
    """Session id the middleware accepts (uuid4.hex, as the cookie carries)."""
    return uuid.uuid4().hex


def _cand(n: int, channel: str = "Artist - Topic", title: str = None) -> Candidate:
    return Candidate(f"{VID[:10]}{n}", title or f"Artist - Track {n}",
                     channel, 200, 1000, 0.9 - n * 0.01, source="youtube")


def _ok_out(cands, intent: str = "this_track") -> SearchOut:
    return SearchOut(intent=intent, signals={}, queries=["q"], assoc=[],
                     candidates=cands, best_index=0, confidence="high")


@pytest.fixture(autouse=True)
def _clean_pool_store():
    """The store is module level and outlives tests: each test starts clean."""
    web_pipeline._refine_pools.clear()
    yield
    web_pipeline._refine_pools.clear()


@pytest.fixture
def engine(monkeypatch):
    """Stub for search_candidates with the full engine signature."""
    state = {"out": SearchOut(intent="this_track", signals={}, queries=["q"],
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
def rerank(monkeypatch):
    """Stub for rerank_pool: records pool/exclusions/intent and returns
    state['out'] (None by default, which means the ranker stayed silent)."""
    state = {"out": None, "calls": []}

    async def fake_rerank(description, bothub, pool, excluded_ids=None,
                          reference=None, intent=None, trace=None):
        state["calls"].append({
            "description": description,
            "pool": list(pool),
            "excluded_ids": excluded_ids,
            "reference": reference,
            "intent": intent,
        })
        return state["out"]

    monkeypatch.setattr(web_pipeline, "rerank_pool", fake_rerank)
    return state


@pytest.fixture
def card_meta(monkeypatch):
    """Card cascade without network (as in test_api.py)."""
    state = {"meta": None}

    async def fake_resolve(self, info, video_id):
        return state["meta"]

    monkeypatch.setattr(MetadataService, "resolve", fake_resolve)
    return state


@pytest.fixture
def client(monkeypatch):
    """App without API keys and with the rate-limit ladder switched off."""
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


# ---------- store ----------

def test_ok_search_saves_pool(client, engine, card_meta):
    """A successful search (ok, candidates not empty) leaves a session pool:
    serializable dicts, at most 20, with the ts and intent of the search."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    engine["out"] = _ok_out([_cand(i) for i in range(1, 6)])
    r = c.get("/api/search", params={"q": "procol harum"})
    assert r.status_code == 200
    assert sid in web_pipeline._refine_pools
    # [:3]: the entry also carries ref_key/reference for the sim-pool path
    pool, ts, intent = web_pipeline._refine_pools[sid][:3]
    assert len(pool) == 5
    assert intent == "this_track"
    assert isinstance(ts, float)
    first = pool[0]
    # ref_banned / live_demoted: demotion marks of the ranking tail,
    # read by the instant "Find similar" answer from the pool
    assert set(first) == {"video_id", "title", "channel", "duration", "views",
                          "score", "source", "canonical_year",
                          "canonical_album", "rationale",
                          "ref_banned", "live_demoted"}
    assert first["ref_banned"] is False and first["live_demoted"] is False
    assert first["video_id"] == f"{VID[:10]}1"
    assert first["source"] == "youtube"
    assert isinstance(first["duration"], int) and isinstance(first["views"], int)
    assert isinstance(first["score"], float)


def test_pool_capped_at_20(client, engine, card_meta):
    """A long harvest is cut to 20 candidates: rerank reads no more than
    that, and one session cannot bloat the store."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    engine["out"] = _ok_out([_cand(i) for i in range(1, 31)])
    assert c.get("/api/search", params={"q": "test"}).status_code == 200
    assert len(web_pipeline._refine_pools[sid][0]) == 20


def test_unsuccessful_search_keeps_pool_empty(client, engine, card_meta):
    """Unsuccessful outcomes leave no pool: clarify, blocked, degraded and
    an empty candidate list give refine nothing to start from."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    cases = [
        SearchOut(intent="this_track", signals={}, queries=["q"], assoc=[],
                  candidates=[_cand(1)], best_index=-1, confidence="low",
                  need_clarify=True, clarify_question="какая?"),
        SearchOut(intent="this_track", signals={}, queries=["q"], assoc=[],
                  candidates=[_cand(1)], best_index=-1, confidence="low",
                  block="destructive"),
        SearchOut(intent=None, signals={}, queries=["q"], assoc=[],
                  candidates=[_cand(1)], best_index=0, confidence="low",
                  degraded=True),
        SearchOut(intent="this_track", signals={}, queries=["q"], assoc=[],
                  candidates=[], best_index=-1, confidence="low"),
    ]
    for out in cases:
        web_pipeline._refine_pools.clear()
        engine["out"] = out
        assert c.get("/api/search", params={"q": "test"}).status_code == 200
        assert sid not in web_pipeline._refine_pools, out


def test_pool_without_session_not_saved(client, engine, card_meta):
    """An empty sid (unit level: direct call without a session) leaves no
    entry. Over HTTP there is no anonymous case: the middleware issues msm_sid
    on the first visit, and the pool of that fresh session is written under
    its sid (the next Nope of the session already goes through refine)."""
    web_pipeline._refine_pool_save("", _ok_out([_cand(1)]))
    assert web_pipeline._refine_pools == {}
    engine["out"] = _ok_out([_cand(1)])
    assert client.get("/api/search", params={"q": "test"}).status_code == 200
    fresh_sid = client.cookies.get("msm_sid")
    assert fresh_sid and fresh_sid in web_pipeline._refine_pools


# ---------- refine=1 with a live pool ----------

def test_refine_reranks_pool_without_full_search(client, engine, rerank,
                                                 card_meta):
    """refine=1 with a live pool: ONLY rerank_pool is called (the full
    search_candidates would pay for LLM#1/ytsearch); rerank gets q, the
    pool intent and reference=None; the response is built as usual, an ok
    card with the re-rank winner, as on the full path."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    engine["out"] = _ok_out([_cand(i) for i in range(1, 6)], intent="similar")
    assert c.get("/api/search", params={"q": "похожее на moby"}).status_code == 200
    engine["calls"].clear()  # seeding done: only the refine call is checked below
    winner = Candidate("bbbbbbbbbb1", "Moby - Natural Blues",
                       "Moby - Topic", 250, 2000, 0.95, source="youtube")
    rerank["out"] = _ok_out([winner, _cand(2), _cand(3)], intent="similar")
    r = c.get("/api/search", params={"q": "похожее на moby", "refine": "1"})
    assert r.status_code == 200
    assert len(rerank["calls"]) == 1
    assert engine["calls"] == []  # exactly one search in total, the one before refine
    assert not r.json().get("cache")  # refine bypasses the repeat cache
    call = rerank["calls"][0]
    assert call["description"] == "похожее на moby"
    assert call["intent"] == "similar"  # the pool intent, not the default
    assert call["reference"] is None
    body = r.json()
    assert body["status"] == "ok"
    assert body["card"]["video_id"] == "bbbbbbbbbb1"
    assert body["card"]["title"] == "Moby - Natural Blues"
    assert body["finalists"][0]["video_id"] == "bbbbbbbbbb1"


def test_refine_rerank_silent_full_search(client, engine, rerank, card_meta):
    """rerank_pool returned None (ranker silent) means a full search: the
    engine is called, the response is 200, and the pool is refreshed by
    that full search."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    engine["out"] = _ok_out([_cand(i) for i in range(1, 6)])
    assert c.get("/api/search", params={"q": "test"}).status_code == 200
    engine["calls"].clear()
    rerank["out"] = None
    engine["out"] = _ok_out([_cand(i) for i in range(6, 9)])
    r = c.get("/api/search", params={"q": "test", "refine": "1"})
    assert r.status_code == 200
    assert len(rerank["calls"]) == 1
    assert len(engine["calls"]) == 1  # full search after the ranker stayed silent
    assert r.json()["status"] == "ok"
    # pool refreshed by the new full search
    assert web_pipeline._refine_pools[sid][0][0]["video_id"] == f"{VID[:10]}6"


def test_refine_rerank_error_full_search(client, engine, rerank, card_meta,
                                         monkeypatch):
    """A rerank_pool failure (network, exception) does not break refine:
    full search and 200, the error goes to the log only."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    engine["out"] = _ok_out([_cand(i) for i in range(1, 6)])
    assert c.get("/api/search", params={"q": "test"}).status_code == 200
    engine["calls"].clear()

    async def broken_rerank(*args, **kwargs):
        raise RuntimeError("rank exploded")

    monkeypatch.setattr(web_pipeline, "rerank_pool", broken_rerank)
    engine["out"] = _ok_out([_cand(i) for i in range(6, 9)])
    r = c.get("/api/search", params={"q": "test", "refine": "1"})
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert len(engine["calls"]) == 1


# ---------- fallbacks ----------

def test_refine_pool_below_three_full_search(client, engine, rerank,
                                             card_meta):
    """Fewer than three candidates left after the exclusions means a full
    search: rerank_pool is not even called, the engine sees the miss params."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    # 3 candidates of one artist: excluded_artist removes all three
    web_pipeline._refine_pools[sid] = (
        [{"video_id": f"{VID[:10]}{i}", "title": f"Artist - Track {i}",
          "channel": "Wrong - Topic", "duration": 200, "views": 1,
          "score": 0.9, "source": "youtube", "canonical_year": "",
          "canonical_album": "", "rationale": ""} for i in (1, 2, 3)],
        time.time(), "similar")
    engine["out"] = _ok_out([_cand(i) for i in range(6, 9)])
    r = c.get("/api/search", params={
        "q": "test", "refine": "1",
        "excluded_artist": "Wrong - Topic",
    })
    assert r.status_code == 200
    assert rerank["calls"] == []
    assert len(engine["calls"]) == 1
    assert engine["calls"][0]["excluded_ids"] is None
    assert r.json()["status"] == "ok"


def test_refine_pool_ttl_expired_full_search(client, engine, rerank,
                                             card_meta):
    """Default TTL of 900 s expired means a full search; the expired entry is
    removed by the lazy cleanup on read (the seam is called directly: the
    full search after the fallback would overwrite the pool with fresh
    candidates)."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    web_pipeline._refine_pools[sid] = (_pool_dicts(5),
                                        time.time() - 901.0, "similar")
    engine["out"] = _ok_out([_cand(i) for i in range(6, 9)])
    r = c.get("/api/search", params={"q": "test", "refine": "1"})
    assert r.status_code == 200
    assert rerank["calls"] == []
    assert len(engine["calls"]) == 1
    # fallback done; the pool is already fresh (rewritten by the full search)
    assert web_pipeline._refine_pools[sid][0][0]["video_id"] == f"{VID[:10]}6"
    # cleanup on read: direct call of the seam with an expired entry
    sid2 = _sid()
    web_pipeline._refine_pools[sid2] = (_pool_dicts(5),
                                         time.time() - 901.0, "similar")
    pipe = client.app.state.pipeline
    out = asyncio.run(pipe._rerank_from_pool("test", sid2, None, None,
                                             None, None, False))
    assert out is None
    assert sid2 not in web_pipeline._refine_pools


def test_refine_pool_ttl_env_extends(client, engine, rerank, card_meta,
                                     monkeypatch):
    """WEB_REFINE_POOL_TTL_SEC extends the pool life: the same age of 901 s
    is still alive with TTL 3600, and refine goes to rerank without a full
    search. The env var is read on access, not on import."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    web_pipeline._refine_pools[sid] = (_pool_dicts(5),
                                        time.time() - 901.0, "similar")
    monkeypatch.setenv("WEB_REFINE_POOL_TTL_SEC", "3600")
    winner = Candidate("bbbbbbbbbb1", "Artist - Other", "Artist - Topic",
                       200, 1000, 0.9, source="youtube")
    rerank["out"] = _ok_out([winner, _cand(2), _cand(3)])
    r = c.get("/api/search", params={"q": "test", "refine": "1"})
    assert r.status_code == 200
    assert len(rerank["calls"]) == 1
    assert engine["calls"] == []
    assert r.json()["card"]["video_id"] == "bbbbbbbbbb1"


def test_refine_ttl_env_garbage_uses_default(client, engine, rerank,
                                              card_meta, monkeypatch):
    """Garbage in WEB_REFINE_POOL_TTL_SEC silently gives the default 900 s:
    a 901 s old pool is dead, full search."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    web_pipeline._refine_pools[sid] = (_pool_dicts(5),
                                        time.time() - 901.0, "similar")
    monkeypatch.setenv("WEB_REFINE_POOL_TTL_SEC", "soon")
    engine["out"] = _ok_out([_cand(i) for i in range(6, 9)])
    r = c.get("/api/search", params={"q": "test", "refine": "1"})
    assert r.status_code == 200
    assert rerank["calls"] == []
    assert len(engine["calls"]) == 1


def test_refine_without_pool_full_search(client, engine, rerank, card_meta):
    """refine=1 without a saved pool means a full search on the first try:
    no 400, no 429, no rerank call; after the successful outcome the pool
    exists and the next refine already goes to rerank."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    engine["out"] = _ok_out([_cand(i) for i in range(1, 6)])
    r = c.get("/api/search", params={"q": "test", "refine": "1"})
    assert r.status_code == 200
    assert r.status_code not in (400, 429)
    assert rerank["calls"] == []
    assert len(engine["calls"]) == 1
    assert sid in web_pipeline._refine_pools
    # the second refine on the fresh pool is already the fast one
    winner = Candidate("bbbbbbbbbb1", "Artist - Next", "Artist - Topic",
                       200, 1000, 0.9, source="youtube")
    rerank["out"] = _ok_out([winner, _cand(2), _cand(3)])
    r2 = c.get("/api/search", params={"q": "test", "refine": "1"})
    assert r2.status_code == 200
    assert len(rerank["calls"]) == 1
    assert len(engine["calls"]) == 1


def test_refine_garbage_flag_is_zero(client, engine, rerank, card_meta):
    """Garbage in refine ("abc") silently gives 0: a plain full search with
    no 422/400 and no rerank call; a repeat of the same request is served
    from the exact-repeat cache (a garbage flag does not bypass the cache
    key)."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    engine["out"] = _ok_out([_cand(i) for i in range(1, 6)])
    r = c.get("/api/search", params={"q": "test", "refine": "abc"})
    assert r.status_code == 200
    assert rerank["calls"] == []
    assert len(engine["calls"]) == 1
    r2 = c.get("/api/search", params={"q": "test", "refine": "abc"})
    assert r2.status_code == 200
    assert r2.json().get("cache") is True
    assert len(engine["calls"]) == 1  # repeat served from the cache, the engine is silent


# ---------- exclusions from the pool ----------

def test_refine_excluded_ids_absent_in_rerank_pool(client, engine, rerank,
                                                   card_meta):
    """Rejected video_id values are absent from the pool passed to rerank:
    they are removed before ranking, so a shown card is never repeated."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    web_pipeline._refine_pools[sid] = (_pool_dicts(6), time.time(), "similar")
    winner = Candidate("bbbbbbbbbb1", "Artist - Next", "Artist - Topic",
                       200, 1000, 0.9, source="youtube")
    rerank["out"] = _ok_out([winner, _cand(2), _cand(3)])
    rejected = f"{VID[:10]}2,{VID[:10]}4"
    r = c.get("/api/search", params={"q": "test", "refine": "1",
                                     "exclude": rejected})
    assert r.status_code == 200
    pool_ids = [c.video_id for c in rerank["calls"][0]["pool"]]
    assert f"{VID[:10]}2" not in pool_ids
    assert f"{VID[:10]}4" not in pool_ids
    assert len(pool_ids) == 4  # 6 minus the two rejected


def test_refine_excludes_artist_and_title_from_pool(client, engine, rerank,
                                                    card_meta):
    """Engine gates applied to the pool: excluded_artist removes the channel
    with its " - Topic" suffix dropped, excluded_title catches the same song
    from another channel (channel-independent title keys)."""
    sid = _sid()
    c = _client_with_sid(client, sid)
    pool = [
        _pool_dict_of(_cand(1, channel="Wrong - Topic")),
        _pool_dict_of(Candidate(f"{VID[:10]}2", "Bootleg - Same Song",
                                "Bootleg Chan", 200, 10, 0.5,
                                source="youtube")),
        _pool_dict_of(Candidate(f"{VID[:10]}3", "Другая песня",
                                "Artist - Topic", 200, 10, 0.5,
                                source="youtube")),
        _pool_dict_of(Candidate(f"{VID[:10]}4", "Ещё песня",
                                "Artist - Topic", 200, 10, 0.5,
                                source="youtube")),
        _pool_dict_of(Candidate(f"{VID[:10]}5", "Третья песня",
                                "Artist - Topic", 200, 10, 0.5,
                                source="youtube")),
    ]
    web_pipeline._refine_pools[sid] = (pool, time.time(), "similar")
    winner = Candidate("bbbbbbbbbb1", "Artist - Next", "Artist - Topic",
                       200, 1000, 0.9, source="youtube")
    rerank["out"] = _ok_out([winner, _cand(3), _cand(4)])
    r = c.get("/api/search", params={
        "q": "test", "refine": "1",
        "excluded_artist": "Wrong - Topic",
        "excluded_title": "Same Song (2007 Remaster)",
    })
    assert r.status_code == 200
    pool_ids = [c.video_id for c in rerank["calls"][0]["pool"]]
    assert f"{VID[:10]}1" not in pool_ids   # artist rejected
    assert f"{VID[:10]}2" not in pool_ids   # same song from another channel
    assert pool_ids == [f"{VID[:10]}3", f"{VID[:10]}4", f"{VID[:10]}5"]


def test_pool_title_keys_copy_equals_engine():
    """The local _pool_title_keys copy gives the same keys as the engine
    _title_keys on real YouTube titles: a mismatch would silently break the
    pool title gate (checked like _ref_key)."""
    titles = [
        "A Whiter Shade of Pale (2007 Remaster)",
        "PROCOL HARUM - A Whiter Shade of Pale",
        "Song [Beat-Club 1967]",
        "Artist - Track (Official Video) [HD]",
        "Кино - Группа крови",
        "Moby - Natural Blues (Official Audio)",
        "Daft Punk - Harder, Better, Faster, Stronger",
        "Track",
        "",
    ]
    for t in titles:
        assert web_pipeline._pool_title_keys(t) == engine_title_keys(t), t


# ---------- front end: the miss branch sends refine=1 ----------

def test_appjs_miss_branch_sets_refine():
    """The miss branch of app.js passes refine: 1 to doSearch (the only
    source of the flag: manual input and Find similar do not set it)."""
    src = _app_js()
    assert src.count("refine: 1,") == 1
    # the flag is set in the miss branch, next to restartStreak
    idx = src.find("restartStreak: state.missStreak,")
    assert idx > 0
    window = src[idx:idx + 120]
    assert "refine: 1" in window


def test_appjs_build_api_url_sends_refine():
    """buildApiUrl puts refine=1 into the query only when the flag is set:
    other calls (without opts.refine) carry no such parameter."""
    src = _app_js()
    assert src.count("p.set('refine', '1')") == 1
    assert "if (opts.refine)" in src


def test_appjs_no_refine_comments():
    """app.js has no refine comments: the front-end file follows its own
    rule of code only."""
    for line in _app_js().splitlines():
        if "refine" in line:
            assert "//" not in line, line


# ---------- helpers ----------

def _pool_dicts(n: int) -> list:
    return [_pool_dict_of(_cand(i)) for i in range(1, n + 1)]


def _pool_dict_of(c: Candidate) -> dict:
    return {
        "video_id": c.video_id,
        "title": c.title,
        "channel": c.channel,
        "duration": int(c.duration or 0),
        "views": int(c.views or 0),
        "score": float(c.score or 0.0),
        "source": c.source or "youtube",
        "canonical_year": c.canonical_year or "",
        "canonical_album": c.canonical_album or "",
        "rationale": c.rationale or "",
    }


def _app_js() -> str:
    return _APP_JS.read_text(encoding="utf-8")
