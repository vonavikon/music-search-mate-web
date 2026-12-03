"""The "Surprise me" dice from a ready list (web/dice_pool.py and
web/pipeline.py::_dice_from_pool).

Levels of the checks:
1. track choice: an unknown phrase -> None; shown tracks are skipped; when
   all are shown, the choice is made from the whole list; the choice is
   uniform;
2. pipeline: an enabled phrase is served from the list without the engine,
   a phrase without tracks and a garbage number -> the regular full search;
   the Nope exclusions work for the list too; the card is built by the
   regular enrichment of the winner; on_track fires before the enrichment;
   the metric grows;
3. the endpoints (/api/search and the stream) are checked in test_dice_api.py.
"""
import types

import pytest

import web.metrics as web_metrics
import web.pipeline as web_pipeline
from web import dice_pool
from services.llm_search import SearchOut
from services.metadata import MetaOut, MetadataService


def _t(vid: str, artist: str, track: str) -> dict:
    return {"video_id": vid, "artist": artist, "track": track,
            "title": f"{artist} - {track} (Official Audio)",
            "channel": f"{artist} - Topic", "duration": 180, "views": 10}


POOL = {
    (1, "ru"): (_t("aaaaaaaaaa1", "Artist A", "Track One"),
                _t("aaaaaaaaaa2", "Artist B", "Track Two"),
                _t("aaaaaaaaaa3", "Artist C", "Track Three")),
    (1, "en"): (_t("cccccccccc1", "Artist D", "Track Four"),),
    (2, "en"): (_t("dddddddddd1", "Artist E", "Track Five"),),
}


@pytest.fixture
def pool(monkeypatch):
    monkeypatch.setattr(dice_pool, "DICE_TRACKS",
                        {k: tuple(dict(t) for t in v) for k, v in POOL.items()})


@pytest.fixture
def engine(monkeypatch):
    """Replaces the full engine search (the full signature)."""
    state = {"out": SearchOut(intent="this_track", signals={}, queries=["q"],
                              assoc=[], candidates=[], best_index=-1,
                              confidence="high"),
             "calls": []}

    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          excluded_artists=None, excluded_titles=None,
                          restart_streak=0, on_progress=None,
                          metadata_svc=None, trace=None):
        state["calls"].append({"description": description})
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


def _pipe() -> web_pipeline.WebPipeline:
    """A WebPipeline without the heavy __init__: the dice path needs only the
    budget counter and the winner enrichment; empty tracing keys, so that
    the check of the fall to the full search reaches the end without
    Langfuse."""
    pipe = object.__new__(web_pipeline.WebPipeline)
    pipe._metadata = None
    pipe._bothub = None
    pipe._meta = None
    pipe._shared = None
    pipe._no_llm = False
    pipe._cfg = types.SimpleNamespace(bothub_api_key="", langfuse_public_key="",
                                      langfuse_secret_key="", langfuse_host="")
    pipe._usage = None
    pipe._budget = 0
    return pipe


# ---------- 1. track choice ----------

def test_pick_unknown_prompt_or_lang(pool):
    assert dice_pool.dice_pick(99, "ru") is None          # the phrase is not in the list
    assert dice_pool.dice_pick(2, "ru") is None           # the phrase is there, the language is not
    assert dice_pool.dice_pick("abc", "ru") is None       # garbage instead of the number
    assert dice_pool.dice_pick(None, "ru") is None


def test_pick_falls_back_to_russian_list(pool):
    """An unknown language (garbage in lang) reads the Russian set, not emptiness."""
    assert dice_pool.dice_pick(1, "fr")["video_id"].startswith("aaaaaaaaaa")


def test_pick_skips_shown_and_repeats_only_when_exhausted(pool):
    """Shown tracks are not repeated while unshown ones remain; when all are
    shown, the choice is made from the whole list."""
    seen = set()
    for _ in range(3):
        pick = dice_pool.dice_pick(1, "ru", seen)
        assert pick["video_id"] not in seen
        seen.add(pick["video_id"])
    assert seen == {"aaaaaaaaaa1", "aaaaaaaaaa2", "aaaaaaaaaa3"}
    assert dice_pool.dice_pick(1, "ru", seen)["video_id"] in seen
    assert dice_pool.dice_pick(1, "ru", ["", "  ", None, "мусор"])["video_id"]


def test_pick_is_uniform_across_tracks(pool):
    """Fair randomness: over a long series every track comes up."""
    counts = {"aaaaaaaaaa1": 0, "aaaaaaaaaa2": 0, "aaaaaaaaaa3": 0}
    for _ in range(600):
        counts[dice_pool.dice_pick(1, "ru")["video_id"]] += 1
    assert all(n > 120 for n in counts.values()), counts


def test_pick_returns_list_entry_unchanged(pool):
    """The list entry is returned in full, with the release fields."""
    pick = dice_pool.dice_pick(1, "en")
    assert pick["artist"] == "Artist D" and pick["track"] == "Track Four"
    assert pick["title"].endswith("(Official Audio)") and pick["duration"] == 180


# ---------- 2. pipeline ----------

async def test_dice_prompt_served_without_engine(pool, engine):
    pipe = _pipe()
    resp = await pipe.search("фраза кубика", dice_prompt=1)
    assert resp["status"] == "ok" and resp["dice_pool"] is True
    assert resp["dice_prompt"] == 1 and resp["intent"] == "surprise"
    assert resp["confidence"] == "medium" and resp["picks"] == []
    assert resp["card"]["video_id"].startswith("aaaaaaaaaa")
    assert "finalists" not in resp and "reasoning" not in resp
    assert engine["calls"] == []   # the engine was not called


async def test_dice_uses_language(pool, engine):
    pipe = _pipe()
    ru = await pipe.search("фраза", lang="ru", dice_prompt=1)
    en = await pipe.search("phrase", lang="en", dice_prompt=1)
    assert ru["card"]["video_id"].startswith("aaaaaaaaaa")
    assert en["card"]["video_id"] == "cccccccccc1"


async def test_dice_respects_exclusions(pool, engine):
    """exclude (the Nope verdicts and the history of shown tracks) removes tracks from the choice."""
    pipe = _pipe()
    resp = await pipe.search("фраза", exclude="aaaaaaaaaa1,aaaaaaaaaa2",
                             dice_prompt=1)
    assert resp["card"]["video_id"] == "aaaaaaaaaa3"


@pytest.mark.parametrize("prompt", [7, 0, -1, "abc", None])
async def test_dice_without_tracks_or_garbage_runs_full_search(
        pool, engine, prompt):
    """A phrase without tracks and a garbage number: an honest full search,
    not an empty dice answer and not an error."""
    pipe = _pipe()
    resp = await pipe.search("фраза", dice_prompt=prompt)
    assert "dice_pool" not in resp and resp["status"] == "empty"
    assert len(engine["calls"]) == 1
    assert await pipe._dice_from_pool(7, None, "ru", None) is None


async def test_dice_card_falls_back_to_release_names(pool, engine):
    """The metadata cascade gave nothing: the card is built from the video
    title, the "Official Audio" mark does not stay in it."""
    pipe = _pipe()
    resp = await pipe.search("phrase", lang="en", dice_prompt=1)   # the en set: one track
    card = resp["card"]
    assert card["video_id"] == "cccccccccc1"
    assert card["artist"] == "Artist D"
    assert "Track Four" in card["title"] and "Official" not in card["title"]
    assert card["duration"] == 180 and card["views"] == 10


async def test_dice_card_uses_cached_metadata(pool, engine, monkeypatch, tmp_path):
    """There is an entry in the card cache: the artist and the album come from it."""
    from web.meta_cache import MetaCache

    async def _noop(artist, track, metadata_svc):
        return ""
    monkeypatch.setattr(web_pipeline, "canonize_artist", _noop)
    local = MetaCache(tmp_path)
    await local.put_track("cccccccccc1",
                          {"artist": "Artist D", "track": "Track Four",
                           "album": "Album Y"}, ["1", "2"])
    pipe = _pipe()
    pipe._meta = local
    resp = await pipe.search("phrase", lang="en", dice_prompt=1)
    assert resp["card"]["video_id"] == "cccccccccc1"
    assert resp["card"]["artist"] == "Artist D" and resp["card"]["album"] == "Album Y"
    await local.close()


async def test_dice_on_track_fires_before_enrichment(pool, engine, monkeypatch):
    order = []

    async def on_track(video_id, title):
        order.append(("track", video_id))

    async def fake_enrich(self, cand, lang, llm_on=True):
        order.append(("enrich", cand.video_id))
        return MetaOut(artist="Artist A", track="Track One"), None, None

    monkeypatch.setattr(web_pipeline.WebPipeline, "_enrich_winner", fake_enrich)
    pipe = _pipe()
    resp = await pipe.search("фраза", exclude="aaaaaaaaaa2,aaaaaaaaaa3",
                             dice_prompt=1, on_track=on_track)
    assert order == [("track", "aaaaaaaaaa1"), ("enrich", "aaaaaaaaaa1")]
    assert resp["card"]["video_id"] == "aaaaaaaaaa1"


async def test_dice_metric_and_search_latency_grow(pool, engine, monkeypatch):
    seen = {"dice": 0, "latency": []}
    monkeypatch.setattr(web_metrics, "observe_dice_pool_hit",
                        lambda: seen.__setitem__("dice", seen["dice"] + 1))
    monkeypatch.setattr(web_metrics, "observe_search_latency",
                        lambda intent, ms: seen["latency"].append(intent))
    pipe = _pipe()
    await pipe.search("фраза", dice_prompt=1)
    assert seen["dice"] == 1 and seen["latency"] == ["surprise"]
    await pipe.search("фраза", dice_prompt=7)   # the metric does not touch the full search
    assert seen["dice"] == 1 and seen["latency"] == ["surprise"]


async def test_dice_is_free_for_daily_budget(pool, engine):
    """Serving from the list does not spend the daily search budget: the
    counter is read (the guard of the bio translation needs it), no slot is
    taken."""
    calls = []

    class Usage:
        async def searches_today(self):
            calls.append("today")
            return 0

        async def incr_searches(self):
            calls.append("incr")

    pipe = _pipe()
    pipe._usage = Usage()
    pipe._budget = 10
    await pipe.search("фраза", dice_prompt=1)
    assert calls == ["today"]
