"""Tests of the live candidate queue in SSE /api/search/stream: `event: cand`
frames carry batches {v,t,a,art} that the engine goes through; the front end
shows a queue of flipping covers and at the end puts the winner's cover in
the center.

Contract:
- frame `event: cand\\ndata: {"cands":[{...},...]}\\n\\n`: data on one line,
  JSON without ensure_ascii (unicode as is);
- item {"v": video_id, "t": title, "a": artist, "art": url|null};
- batches go out as they arrive (each finished YouTube request of queries
  + the ranked top after ranking, winner first);
- dedup by v over the whole search, CAND_QUEUE_MAX=16 entries at most in
  total;
- ONLY until result/error: after the final frame the generator yields nothing;
- stage events and the final result do not change (an older front end gets
  no named events in onmessage at all).

No network here: the pipeline is mocked at two levels. Endpoint tests replace
WebPipeline.search (two batches with a duplicate and a limit overflow),
pipeline tests run the real queue mechanism (the seam
services.llm_search.search_metadata + the tap services.search._extract_one)
over a mini engine with the same call shape as services/pipelines/legacy.py.
"""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
import services.search as services_search
from services.llm_search import Candidate, SearchOut
from services.metadata import MetaOut, MetadataService

VID = "E0ozmU9cJDg"  # 11 characters, as in real video_id values


# ---------- shared fixtures and helpers (style of test_album_tracks.py) ----------

@pytest.fixture
def no_meta(monkeypatch):
    """The card cascade without network (pipeline tests call the real
    WebPipeline.search: the winner enrichment path must not reach the network)."""
    async def fake_resolve(self, info, video_id):
        return MetaOut(artist="Artist", track="Song", artwork_url="")

    monkeypatch.setattr(MetadataService, "resolve", fake_resolve)


@pytest.fixture
def pipe_env(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    # empty tracing keys: _tracing.init stays off (as in test_api.py), no
    # Langfuse network calls from the pipeline tests
    for key in ("WEB_LANGFUSE_PUBLIC_KEY", "WEB_LANGFUSE_SECRET_KEY"):
        monkeypatch.setenv(key, "")


def _client(monkeypatch):
    """The application with the limit ladder off and empty keys."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SESSION_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SUBNET_RATE_LIMIT_PER_HOUR", "100000")
    return TestClient(web_app.create_app())


def _frames(text: str) -> list:
    """SSE text -> [(first line of the frame, payload dict|None), ...]."""
    out = []
    for chunk in text.split("\n\n"):
        if not chunk.strip():
            continue
        lines = chunk.splitlines()
        head = lines[0]
        data = next((l for l in lines if l.startswith("data: ")), None)
        payload = json.loads(data[len("data: "):]) if data else None
        out.append((head, payload))
    return out


def _out():
    return SearchOut(intent="this_track", signals={}, queries=["q"], assoc=[],
                     candidates=[Candidate(VID, "Artist - Song", "Artist - Topic",
                                           100, 1, 0.9, source="youtube")],
                     best_index=0, confidence="high")


# ---------- 1. endpoint: two batches, dedup, limit 16, format, order ----------

def test_stream_cand_events_dedup_limit_and_format(monkeypatch):
    """Two batches from the pipeline -> two event: cand frames; the duplicate
    by v is not sent, 16 at most in total; the fields are exactly {v,t,a,art};
    frames only between the stage and result, nothing after result."""

    async def fake_search(self, q, context="", exclude="", on_progress=None,
                          excluded_artist="", excluded_title="",
                          restart_streak=0, session_id="", on_trace=None,
                          on_track=None, lang="ru", on_candidates=None):
        assert on_candidates is not None  # the endpoint subscribed to the queue
        if on_progress:
            await on_progress("intro", "Понял, копаю…")
        # batch 1: 8 candidates
        await on_candidates([{"v": f"AAAAAAAAAA{i}", "t": f"T{i}",
                               "a": "Artist", "art": None} for i in range(1, 9)])
        # batch 2: a duplicate of the first + 11 new -> 19 unique, limit 16
        await on_candidates(
            [{"v": "AAAAAAAAAA1", "t": "T1", "a": "Artist", "art": None}] +
            [{"v": f"BBBBBBBBBB{i:02d}", "t": f"U{i}", "a": "Artist",
              "art": f"https://i.ytimg.com/vi/BBBBBBBBBB{i:02d}/hqdefault.jpg"}
             for i in range(1, 12)])
        await on_track(VID, "Artist - Song")
        return web_pipeline.build_response(_out())

    monkeypatch.setattr(web_pipeline.WebPipeline, "search", fake_search)
    with _client(monkeypatch) as c:
        text = c.get("/api/search/stream", params={"q": "song"}).text

    frames = _frames(text)
    heads = [h for h, _ in frames]
    # order: stage -> batches -> track -> result, result is the last frame
    assert heads[0] == "data: " + json.dumps({"type": "stage", "text": "Понял, копаю…"},
                                             ensure_ascii=False)
    cand_idx = [i for i, (h, _) in enumerate(frames) if h == "event: cand"]
    assert len(cand_idx) == 2
    assert 0 < cand_idx[0] < cand_idx[1] < len(frames) - 1
    assert heads[-1].startswith("data: ") and '"type": "result"' in heads[-1]

    cands = []
    for i in cand_idx:
        head, payload = frames[i]
        assert head == "event: cand"
        assert set(payload.keys()) == {"cands"}
        cands.extend(payload["cands"])
    # dedup by v: the duplicate from the second batch did not pass; limit: 16, the tail is cut
    assert len(cands) == web_app.CAND_QUEUE_MAX == 16
    vs = [c["v"] for c in cands]
    assert len(set(vs)) == 16
    assert "BBBBBBBBBB09" not in vs and "BBBBBBBBBB10" not in vs
    # field format: exactly v/t/a/art, the values of the first batch travel as is
    for i, c in enumerate(cands[:8], start=1):
        assert c == {"v": f"AAAAAAAAAA{i}", "t": f"T{i}",
                     "a": "Artist", "art": None}
    assert cands[8] == {"v": "BBBBBBBBBB01", "t": "U1", "a": "Artist",
                        "art": "https://i.ytimg.com/vi/BBBBBBBBBB01/hqdefault.jpg"}
    # the existing events keep their names: stage/track/result have NO event: line
    for h, _ in frames:
        if h != "event: cand":
            assert h.startswith("data: ")


def test_stream_cand_later_batches_fully_dropped_after_limit(monkeypatch):
    """The limit is used up by the first batch, the second yields NOT A SINGLE
    entry: no empty event: cand frame is sent at all (no junk stubs for the
    front end)."""

    async def fake_search(self, q, context="", exclude="", on_progress=None,
                          excluded_artist="", excluded_title="",
                          restart_streak=0, session_id="", on_trace=None,
                          on_track=None, lang="ru", on_candidates=None):
        await on_candidates([{"v": f"CCCCCCCCCC{i}", "t": "t", "a": "a",
                              "art": None} for i in range(web_app.CAND_QUEUE_MAX)])
        await on_candidates([{"v": "CCCCCCCCCC1", "t": "t", "a": "a", "art": None},
                             {"v": "DDDDDDDDDD1", "t": "t", "a": "a", "art": None}])
        return web_pipeline.build_response(_out())

    monkeypatch.setattr(web_pipeline.WebPipeline, "search", fake_search)
    with _client(monkeypatch) as c:
        text = c.get("/api/search/stream", params={"q": "song"}).text
    cand_frames = [p for h, p in _frames(text) if h == "event: cand"]
    assert len(cand_frames) == 1
    assert len(cand_frames[0]["cands"]) == web_app.CAND_QUEUE_MAX
    assert "DDDDDDDDDD1" not in text  # nothing new after the limit is used up


# ---------- 2. backward compatibility: without the callback the stream is unchanged ----------

def test_stream_without_candidate_batches_unchanged(monkeypatch):
    """A pipeline that does not use the queue (the legacy path / degraded):
    not a single event: cand, the frame sequence is the same as without it."""

    async def fake_search(self, q, context="", exclude="", on_progress=None,
                          excluded_artist="", excluded_title="",
                          restart_streak=0, session_id="", on_trace=None,
                          on_track=None, lang="ru", on_candidates=None):
        await on_progress("intro", "Понял, копаю…")
        await on_track(VID, "Artist - Song")
        return web_pipeline.build_response(_out())

    monkeypatch.setattr(web_pipeline.WebPipeline, "search", fake_search)
    with _client(monkeypatch) as c:
        text = c.get("/api/search/stream", params={"q": "song"}).text
    assert "event:" not in text  # not a single named event
    kinds = [p.get("type") for _, p in _frames(text)]
    assert kinds == ["stage", "track", "result"]
    assert '"type": "result"' in text


def test_stream_cache_hit_sends_no_cand_events(monkeypatch):
    """A cache hit is a ready result only, the queue is not started (the
    repeat is instant, there are no covers to flip through)."""
    calls = {"n": 0}

    async def fake_search(self, q, context="", exclude="", on_progress=None,
                          excluded_artist="", excluded_title="",
                          restart_streak=0, session_id="", on_trace=None,
                          on_track=None, lang="ru", on_candidates=None):
        calls["n"] += 1
        await on_progress("intro", "Понял, копаю…")
        return web_pipeline.build_response(_out())

    monkeypatch.setattr(web_pipeline.WebPipeline, "search", fake_search)
    with _client(monkeypatch) as c:
        first = c.get("/api/search/stream", params={"q": "repeat me"}).text
        second = c.get("/api/search/stream", params={"q": "repeat me"}).text
    assert calls["n"] == 1                     # the second request is served from the cache
    assert '"cache": true' in second
    assert "event: cand" not in second
    kinds = [p.get("type") for _, p in _frames(second)]
    assert kinds == ["result"]
    assert '"type": "stage"' in first          # the live path carried the stage too


# ---------- 3. pipeline: the real queue mechanism (seam + tap) ----------

_RAW_BY_QUERY = {
    "query one": [
        {"video_id": "aaaaaaaaaa1", "title": "Song One [Official Audio]",
         "channel": "Artist - Topic", "duration": 100, "views": 1},
        {"video_id": "aaaaaaaaaa2", "title": "Song Two", "channel": "ArtistVEVO",
         "duration": 200, "views": 2},
    ],
    "query two": [
        {"video_id": "bbbbbbbbbb1", "title": "Other Song (HD)",
         "channel": "Other Channel", "duration": 300, "views": 3},
    ],
}


def _mini_engine(monkeypatch, side_task: bool = False):
    """A mini engine with the call shape of legacy.py: _search_youtube takes
    search_metadata lazily from the seam services.llm_search, and that runs
    each query through services.search._extract_one in an executor thread
    (where the tap lives). side_task=True calls the seam in create_task, as
    the yt-dlp probe of the engine does."""
    monkeypatch.setattr(web_pipeline, "_CAND_EXTRACT_ONE_ORIG",
                        lambda q, per_query: [dict(r) for r in _RAW_BY_QUERY[q]])

    async def fake_engine_sm(queries, per_query=20, on_progress=None):
        loop = asyncio.get_running_loop()
        merged = []
        for q in queries:
            batch = await loop.run_in_executor(
                None, services_search._extract_one, q, per_query)
            merged.extend(batch)
            await asyncio.sleep(0)  # flush the tap delivery into the loop
        return merged

    async def call_sm():
        from services.llm_search import search_metadata  # the seam, as in legacy.py
        return await search_metadata(list(_RAW_BY_QUERY), per_query=20)

    async def fake_search_candidates(description, bothub, **kw):
        raw = await (asyncio.create_task(call_sm()) if side_task else call_sm())
        cands = [Candidate(r["video_id"], r["title"], r["channel"],
                           r["duration"], r["views"], float(i), source="youtube")
                 for i, r in enumerate(raw)]
        cands.append(Candidate("sc000000001", "SC Song", "SC Artist",
                               50, 5, 99.0, source="soundcloud"))
        return SearchOut(intent="this_track", signals={},
                         queries=list(_RAW_BY_QUERY), assoc=[],
                         candidates=cands, best_index=2, confidence="high")

    monkeypatch.setattr(web_pipeline, "_engine_search_metadata", fake_engine_sm)
    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search_candidates)


def _run_pipe_search(on_candidates):
    async def scenario():
        pipe = web_pipeline.WebPipeline(web_pipeline._build_config())
        try:
            return await pipe.search("find song", on_candidates=on_candidates)
        finally:
            await pipe.aclose()
    return asyncio.run(scenario())


def test_pipeline_tap_delivers_per_query_batches(monkeypatch, pipe_env, no_meta):
    """The queue mechanism: one batch per finished query (in completion
    order) + the ranked top after LLM#2 (winner first); format {v,t,a,art}:
    t is clean_title, a is the channel without "- Topic"/VEVO, art is ytimg;
    for SoundCloud art=null. The search response does not change."""
    web_pipeline._install_cand_tap()
    _mini_engine(monkeypatch)
    got: list = []

    async def collect(cands):
        got.append(cands)

    resp = _run_pipe_search(collect)

    assert [len(b) for b in got] == [2, 1, 4]  # query one, query two, ranked
    first = got[0]
    assert first[0] == {"v": "aaaaaaaaaa1", "t": "Song One",
                        "a": "Artist",
                        "art": "https://i.ytimg.com/vi/aaaaaaaaaa1/hqdefault.jpg"}
    assert first[1]["a"] == "Artist"          # ArtistVEVO -> without the suffix
    assert got[1][0] == {"v": "bbbbbbbbbb1", "t": "Other Song",
                         "a": "Other Channel",
                         "art": "https://i.ytimg.com/vi/bbbbbbbbbb1/hqdefault.jpg"}
    ranked = got[2]
    assert ranked[0]["v"] == "bbbbbbbbbb1"    # the winner (best_index=2) first
    assert ranked[1]["v"] == "sc000000001"    # the strongest of the rest by score
    assert ranked[1]["art"] is None           # SoundCloud without a real cover
    # the search response itself is untouched by the queue mechanism
    assert resp["status"] == "ok"
    assert resp["card"]["video_id"] == "bbbbbbbbbb1"


def test_pipeline_fallback_merged_batch_when_tap_silent(monkeypatch, pipe_env,
                                                        no_meta):
    """The tap did not fire (_extract_one changed or mocked): the seam yields
    ONE merged batch from the final pool: the queue works without per-query
    events too."""
    web_pipeline._install_cand_tap()

    async def silent_engine_sm(queries, per_query=20, on_progress=None):
        return [dict(r) for r in _RAW_BY_QUERY["query one"]] + \
               [dict(r) for r in _RAW_BY_QUERY["query two"]]

    async def fake_search_candidates(description, bothub, **kw):
        # as in legacy.py: through the SEAM services.llm_search.search_metadata
        # (the wrapper delegates to the silent engine mock, the tap is never called)
        from services.llm_search import search_metadata as sm
        raw = await sm(list(_RAW_BY_QUERY), per_query=20)
        cands = [Candidate(r["video_id"], r["title"], r["channel"],
                           100, 1, 1.0, source="youtube") for r in raw]
        return SearchOut(intent="this_track", signals={},
                         queries=list(_RAW_BY_QUERY), assoc=[],
                         candidates=cands, best_index=0, confidence="high")

    monkeypatch.setattr(web_pipeline, "_engine_search_metadata", silent_engine_sm)
    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search_candidates)
    got: list = []

    async def collect(cands):
        got.append(cands)

    resp = _run_pipe_search(collect)
    assert [len(b) for b in got] == [3, 3]    # merged pool + ranked top
    assert {c["v"] for c in got[0]} == {"aaaaaaaaaa1", "aaaaaaaaaa2", "bbbbbbbbbb1"}
    assert resp["status"] == "ok"


def test_pipeline_side_task_searches_are_not_streamed(monkeypatch, pipe_env,
                                                      no_meta):
    """Side searches of the engine (the yt-dlp probe in create_task) get no
    queue: the sink is bound to the task of the live search, foreign batches
    do not leak."""
    web_pipeline._install_cand_tap()
    _mini_engine(monkeypatch, side_task=True)
    got: list = []

    async def collect(cands):
        got.append(cands)

    resp = _run_pipe_search(collect)
    assert [len(b) for b in got] == [4]       # ranked top only
    assert got[0][0]["v"] == "bbbbbbbbbb1"
    assert resp["status"] == "ok"


def test_pipeline_subscriber_failure_never_breaks_search(monkeypatch, pipe_env,
                                                         no_meta):
    """The queue callback raises, the search answers as if nothing happened:
    covers have no right to break a search (delivery from an executor thread
    included)."""
    web_pipeline._install_cand_tap()
    _mini_engine(monkeypatch)
    boom = {"armed": True}

    async def angry(cands):
        if boom["armed"]:
            boom["armed"] = False
            raise RuntimeError("queue subscriber boom")

    resp = _run_pipe_search(angry)
    assert resp["status"] == "ok"
    assert resp["card"]["video_id"] == "bbbbbbbbbb1"
