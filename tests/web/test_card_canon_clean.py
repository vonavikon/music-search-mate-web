"""Canonization of soundtrack artists and channel cleanup in the web card
assembly.

web/pipeline.py calls the engine cleaners exactly as the bot does in cards
(bot/handler.py): clean_channel_name BEFORE the cascade (the clean channel
goes to both channel and uploader, plus the id), canonize_artist(meta.artist,
meta.track, metadata_svc) after the live resolve and on cache hits; an empty
answer changes nothing, a failure is swallowed. The engine functions are
stubbed here to a predictable value: the entry point of the tests is the
web layer (fields, order, cache paths), the engine itself is tested by its
own suites. No network: resolve/album_tracks are stubbed, MusicBrainz is
silent through the common conftest fixture.
"""
import pytest

import web.pipeline as web_pipeline
from services.llm_search import Candidate
from services.metadata import MetaOut, MetadataService
from web.meta_cache import MetaCache

VID = "abc12345678"
OLD_VID = "old0000000A"


def _cand(channel="Pixies - Topic", title="Pixies - Where Is My Mind?",
          video_id=VID) -> Candidate:
    return Candidate(video_id, title, channel, 267, 10**6, 0.9,
                     source="youtube")


def _canon(monkeypatch, reply):
    """Stub for web.pipeline.canonize_artist (the imported name): records
    the calls (artist, track, metadata_svc), answers reply (a string) or
    raises reply (an exception): a predictable value without the engine."""
    calls = []

    async def fake(artist, track, metadata_svc):
        calls.append((artist, track, metadata_svc))
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(web_pipeline, "canonize_artist", fake)
    return calls


def _pipeline(monkeypatch) -> web_pipeline.WebPipeline:
    """WebPipeline offline (the pattern of test_meta_cache._album_pipeline):
    the engine keys are empty before from_env, the long-lived cache is off
    (None): the live path of the card assembly is checked."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    return web_pipeline.WebPipeline.from_env()


def _resolve(monkeypatch, meta_out, seen=None):
    """Stub for the cascade: resolve always answers meta_out (or None); the
    seen dict collects the info dicts of the calls (channel cleanup check)."""

    async def fake_resolve(self, info, video_id):
        if seen is not None:
            seen.update(info)
            seen["_video_id"] = video_id
        return meta_out

    monkeypatch.setattr(MetadataService, "resolve", fake_resolve)


# ---------- channel cleanup by name_clean before the cascade ----------

async def test_channel_cleaned_before_cascade(monkeypatch):
    """The channel is cleaned BEFORE the cascade and goes to both fields
    (channel and uploader) plus the id: the same info shape as the bot in
    the early card: "Pixies Official" -> "Pixies", otherwise Last.fm misses
    on the junk suffix."""
    seen: dict = {}
    _resolve(monkeypatch, MetaOut(artist="Pixies", track="Where Is My Mind?"),
             seen)
    pipeline = _pipeline(monkeypatch)
    meta = await pipeline._card_meta(_cand(channel="Pixies Official"))
    assert seen["channel"] == "Pixies"
    assert seen["uploader"] == "Pixies"
    assert seen["title"] == "Pixies - Where Is My Mind?"
    assert seen["id"] == VID and seen["_video_id"] == VID
    assert meta.artist == "Pixies"
    await pipeline.aclose()


async def test_channel_none_feeds_unknown_artist(monkeypatch):
    """A None channel (a SoundCloud candidate without a channel and the
    like): name_clean gives the "Unknown Artist" marker to channel and
    uploader: the cascade does not go by it, no separate handling of None
    is needed (or "" as in the bot)."""
    seen: dict = {}
    _resolve(monkeypatch, None, seen)
    pipeline = _pipeline(monkeypatch)
    assert await pipeline._card_meta(_cand(channel=None)) is None
    assert seen["channel"] == "Unknown Artist"
    assert seen["uploader"] == "Unknown Artist"
    await pipeline.aclose()


# ---------- canonization of the soundtrack artist ----------

async def test_soundtrack_artist_canonized_live(monkeypatch):
    """Live path: the split put the film into the artist slot: canonize_artist
    (the engine, stubbed to "Pixies") replaces the artist in the card; the
    call is exactly as in the bot: (meta.artist, meta.track, metadata_svc)."""
    _resolve(monkeypatch, MetaOut(artist="Fight Club (1999)",
                                  track="Where Is My Mind?",
                                  bio="Dust Brothers biography text"))
    calls = _canon(monkeypatch, "Pixies")
    pipeline = _pipeline(monkeypatch)
    meta, tracks, album_info = await pipeline._enrich_winner(_cand(), "en")
    card = web_pipeline._card_json(_cand(), meta, tracks, album_info)
    assert meta.artist == "Pixies"
    assert card["artist"] == "Pixies"
    assert card["bio"] == "Dust Brothers biography text"  # the rest is alive
    assert len(calls) == 1
    assert calls[0][0] == "Fight Club (1999)"
    assert calls[0][1] == "Where Is My Mind?"
    assert calls[0][2] is pipeline._metadata
    await pipeline.aclose()


async def test_canonical_artist_written_to_meta_cache(monkeypatch, tmp_path):
    """The cache stores the canonized value: base in meta_track is written
    with "Pixies" (canonization BEFORE the base snapshot, as the bot put_track
    after canonize_artist); the L2 bio is written under the canonical key."""
    _resolve(monkeypatch, MetaOut(artist="Fight Club (1999)",
                                  track="Where Is My Mind?",
                                  bio="Dust Brothers biography"))
    _canon(monkeypatch, "Pixies")
    pipeline = _pipeline(monkeypatch)
    cache = MetaCache(tmp_path)
    pipeline._meta = cache
    meta, _, _ = await pipeline._enrich_winner(_cand(), "en")
    assert meta.artist == "Pixies"
    got = await cache.get_track(VID)
    assert got["base"]["artist"] == "Pixies"
    assert got["base"]["track"] == "Where Is My Mind?"
    await cache.close()
    await pipeline.aclose()


async def test_cache_hit_canonizes_legacy_rows(monkeypatch, tmp_path):
    """A cache hit is canonized on read (as the bot in cache cards): a row
    with the film as the artist is canonized WITHOUT the live cascade
    (resolve is stubbed to an AssertionError)."""
    _resolve(monkeypatch, None)  # the live path must not be called
    calls = _canon(monkeypatch, "Pixies")
    pipeline = _pipeline(monkeypatch)
    cache = MetaCache(tmp_path)
    pipeline._meta = cache
    await cache.put_track(OLD_VID, {"artist": "Fight Club (1999)",
                                    "track": "Where Is My Mind?"}, None)
    meta, tracks, album_info = await pipeline._enrich_winner(
        _cand(video_id=OLD_VID), "en")
    assert meta.artist == "Pixies"
    assert tracks is None and album_info is None  # a hit without album sources
    card = web_pipeline._card_json(_cand(video_id=OLD_VID), meta,
                                   tracks, album_info)
    assert card["artist"] == "Pixies"
    assert len(calls) == 1
    assert calls[0][0] == "Fight Club (1999)"
    await cache.close()
    await pipeline.aclose()


async def test_canon_empty_or_failure_leaves_artist(monkeypatch):
    """An empty engine answer (a plain artist: the fast path without network)
    and a canonize_artist failure change nothing: the artist of the cascade
    stays, the card does not fall (try/except with a debug log, as in the bot)."""
    film_meta = MetaOut(artist="Fight Club (1999)",
                        track="Where Is My Mind?")
    _resolve(monkeypatch, film_meta)
    for reply in ("", RuntimeError("lastfm unreachable")):
        _canon(monkeypatch, reply)
        pipeline = _pipeline(monkeypatch)
        meta, _, _ = await pipeline._enrich_winner(_cand(), "en")
        card = web_pipeline._card_json(_cand(), meta, None, None)
        assert meta.artist == "Fight Club (1999)"
        assert card["artist"] == "Fight Club (1999)"
        await pipeline.aclose()


# ---------- None paths ----------

async def test_none_paths_do_not_crash(monkeypatch):
    """The cascade was silent (None): canonization is skipped, the card is
    assembled from the fallbacks; None fields of MetaOut go into the call as
    they are (the engine normalizes them itself); a None candidate: a quiet
    skip."""
    _resolve(monkeypatch, None)
    calls = _canon(monkeypatch, "")
    pipeline = _pipeline(monkeypatch)

    meta, tracks, album_info = await pipeline._card_meta_cached(_cand())
    assert meta is None and tracks is None and album_info is None
    assert calls == []  # a None card is not canonized
    card = web_pipeline._card_json(_cand(), None)
    assert card["artist"] == "Pixies"  # fallback: the channel without "- Topic"
    assert card["bio"] == ""
    assert card["artwork_url"] == f"https://i.ytimg.com/vi/{VID}/hqdefault.jpg"

    m = MetaOut(artist=None, track=None)
    await pipeline._canon_card_artist(m, _cand())
    assert calls == [(None, None, pipeline._metadata)]
    assert m.artist is None  # the empty engine answer replaced nothing

    await pipeline._canon_card_artist(MetaOut(artist="A", track="B"), None)
    assert len(calls) == 1  # the None candidate is skipped
    await pipeline.aclose()
