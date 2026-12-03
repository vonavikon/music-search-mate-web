"""Nope refine without the refine flag: q is sent again, with the exclusions
(exclude/excluded_*/restart_streak), and the front end sends no context.
Checks that without refine a full new search runs with the exclusions
(refine=1 and the pool are covered in tests/web/test_refine_pool.py), that
a miss-chain q is not referential and no context reaches the engine prompt,
that the context format is compatible with the engine renderer, and that
web.pipeline wires the engine rerank_pool.
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import (
    Candidate,
    SearchOut,
    _format_context_block,
    _is_referential,
    rerank_pool as engine_rerank_pool,
)
from services.metadata import MetadataService

VID = "aaaaaaaaaa1"  # 11 chars of [A-Za-z0-9_-], a valid exclude value

_PIPELINE_PY = Path(web_pipeline.__file__)


# ---------- fixtures (same pattern as test_miss_exclusions.py) ----------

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
            "context": context,
            "excluded_ids": excluded_ids,
            "excluded_artists": excluded_artists,
            "excluded_titles": excluded_titles,
            "restart_streak": restart_streak,
        })
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


@pytest.fixture
def card_meta(monkeypatch):
    """Card cascade without network."""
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


# ---------- context format: aligned with the engine, consumable by it ----------

def test_context_item_renders_in_engine_formatter():
    """_context_item returns a dict with exactly the keys of the
    store.recent_context() rows (services/store.py), and the engine
    _format_context_block (the only context reader in search_candidates)
    renders it without a KeyError: web context is structurally compatible
    with the engine. The placeholder outcome="none" prints as "no answer"
    (not "nope"): the miss meaning cannot be sent to the server yet."""
    item = web_pipeline._context_item("Daft Punk")
    assert set(item) == {"description", "intent", "best_title", "ts",
                         "outcome"}
    assert item["description"] == "Daft Punk"
    assert item["intent"] is None and item["best_title"] == ""
    assert item["outcome"] == "none"
    assert isinstance(item["ts"], float)
    block = _format_context_block([item])  # engine renderer, not a local copy
    assert "«Daft Punk»" in block
    assert "(исход: без ответа)" in block


# ---------- no implicit re-rank: the referentiality gate ----------

def test_miss_chain_query_not_referential_context_ignored():
    """The q of a web miss chain REPEATS the original query (state.lastQuery).
    For self-sufficient named queries the engine _is_referential is False,
    so the context (even if the front end starts sending it) never reaches
    the LLM#1 prompt: there is no "narrowing by context" for such queries.
    The only referential form is a refine WITHOUT an anchor in the text
    ("more like this"); the web layer produces no such queries: manual input
    names an entity, the miss chain repeats the original q, and Find similar
    sends "similar to X" with the anchor inside."""
    named_miss_q = [
        "Daft Punk",                                   # 2 words, a name
        "Metallica Nothing Else Matters",              # 4+ words
        "A Whiter Shade of Pale Procol Harum",
    ]
    for q in named_miss_q:
        assert _is_referential(q) is False, q
    # The web Find similar query ("similar to X") is self-sufficient too:
    # the anchor is named in the query itself, so the engine needs no context
    # (and the exact-form "similar" word in the engine referential regex does
    # not match the inflected form used in that query).
    assert _is_referential("похожее на Daft Punk") is False
    assert _is_referential("similar to Daft Punk") is False
    # a live refine WITHOUT an anchor in the text: the only form where
    # the engine weaves the context into the LLM#1 prompt
    assert _is_referential("ещё такого же") is True


# ---------- the web miss chain = a full new search ----------

def test_miss_chain_is_full_engine_search_no_pool(client, engine, card_meta):
    """Live /api/search with the miss-chain params but WITHOUT refine
    (refine=0: an older front end or a direct API call; the front end sends
    no context): the engine sees a FULL search of the same q with the
    exclusions (context=None), and rerank is not called. Guards the default:
    with the refine flag off the behavior is the old one and Nope pays the
    full price; the fast path turns on only with an explicit refine=1
    (covered in tests/web/test_refine_pool.py)."""
    engine["out"] = SearchOut(
        intent="this_track", signals={}, queries=["q"], assoc=[],
        candidates=[Candidate(VID, "Artist - Track", "Artist - Topic",
                              200, 1000, 0.9, source="youtube")],
        best_index=0, confidence="high")
    r = client.get("/api/search", params={
        "q": "A Whiter Shade of Pale Procol Harum",
        "exclude": VID,
        "excluded_artist": "Procol Harum - Topic",
        "excluded_title": "A Whiter Shade of Pale (2007 Remaster)",
        "restart_streak": "2",
    })
    assert r.status_code == 200
    call = engine["calls"][0]
    assert call["description"] == "A Whiter Shade of Pale Procol Harum"
    assert call["context"] is None  # the front end sends none: the engine searches from scratch
    assert call["excluded_ids"] == {VID}
    assert call["excluded_artists"] == {"procol harum"}
    assert call["restart_streak"] == 2


def test_web_layer_wires_engine_rerank_pool():
    """Tripwire: the web layer wires the engine rerank_pool. The import
    points at the function of services/llm_search.py (not at a private
    copy), and the module calls it by name (test mocks patch
    web.pipeline.rerank_pool). If a refactor breaks this seam (a rename, a
    shadowing copy), the test fails and forces a conscious update of it
    and test_refine_pool.py."""
    assert web_pipeline.rerank_pool is engine_rerank_pool
    src = _PIPELINE_PY.read_text(encoding="utf-8")
    assert "rerank_pool(" in src  # the call lives in the module itself
    # no local copy of the implementation: the engine one only
    assert "async def rerank_pool" not in src
