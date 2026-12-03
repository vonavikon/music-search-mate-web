"""Unit tests of the long-lived metadata cache (web/meta_cache.py).

No network and no app: MetaCache writes to tmp_path (the shared conftest
moves WEB_DATA_DIR away, but these tests only need their own directory;
the cache builds the DB path from data_dir itself). Raw rows (last_seen,
hits) are read through a second aiosqlite connection: WAL allows a
reader and a writer while the cache connection is open (as in
test_search_cache.py). Every test creates instances with explicit ttl
and cap values, so the machine env (META_CACHE_TTL_DAYS and the like)
cannot affect the checks."""
import asyncio
import os
import time

import aiosqlite

import web.pipeline as web_pipeline
from services.llm_search import Candidate
from services.metadata import MetaOut, MetadataService
from web.meta_cache import MetaCache, normalize_key

DB_NAME = "meta-cache.db"
DAY = 86400.0


def _db_path(tmp_path) -> str:
    return str(tmp_path / DB_NAME)


def _cache(tmp_path, **kw) -> MetaCache:
    kw.setdefault("ttl_days", 360)
    kw.setdefault("lyrics_neg_ttl_days", 45)
    return MetaCache(tmp_path, **kw)


async def _exec(tmp_path, sql: str, params=()) -> None:
    """Direct write to the cache tables (last_seen is patched in the TTL and
    LRU tests)."""
    async with aiosqlite.connect(_db_path(tmp_path)) as db:
        await db.execute(sql, params)
        await db.commit()


async def _fetchone(tmp_path, sql: str, params=()):
    async with aiosqlite.connect(_db_path(tmp_path)) as db:
        async with db.execute(sql, params) as cur:
            return await cur.fetchone()


def _run(coro):
    return asyncio.run(coro)


# ---------- roundtrip over all four tables ----------

def test_put_get_roundtrip_all_tables(tmp_path):
    """put/get on meta_track / meta_artist / meta_fact / meta_lyrics: the
    values come back verbatim; a bio can be partial (ru only); negative
    lyrics (provider='none') are a real hit without text."""
    cache = _cache(tmp_path)

    async def flow():
        await cache.init()
        base = {"title": "One", "artist": "Metallica", "channel":
                "Metallica - Topic", "duration": 267, "views": 10**8,
                "year": 1988, "album": "...And Justice for All",
                "artwork_url": "https://i.ytimg.com/x.jpg"}
        tracks = [{"n": 1, "t": "Blackened", "d": 296},
                  {"n": 2, "t": "One", "d": 267}]
        await cache.put_track("dQw4w9WgXcQ", base, tracks)
        got = await cache.get_track("dQw4w9WgXcQ")
        assert got == {"base": base, "tracks": tracks, "plays": 0}
        # no track list: tracks is NULL in the DB -> None in the response
        await cache.put_track("plain000000", {"title": "Single"})
        assert (await cache.get_track("plain000000"))["tracks"] is None
        assert await cache.get_track("ghost0000000") is None

        # bio: ru only at first
        await cache.put_bio("Кино", "ru", "Группа из Ленинграда")
        assert await cache.get_bio("Кино") == {"en": None,
                                               "ru": "Группа из Ленинграда"}
        # the key is normalized: another case adds the second language
        await cache.put_bio("КИНО", "en", "Soviet rock band")
        assert await cache.get_bio("кино ") == {"en": "Soviet rock band",
                                                "ru": "Группа из Ленинграда"}
        assert await cache.get_bio("Нет такого") is None

        # fact: the key is normalized, languages are separate
        await cache.put_fact("Metallica", "One", "ru", "«One» 1988 года")
        assert await cache.get_fact("metallica", "one", "ru") == "«One» 1988 года"
        assert await cache.get_fact("Metallica", "One", "en") is None

        # lyrics: positive (synced + plain) and negative (no text)
        await cache.put_lyrics("Metallica", "One", "[00:12.50] строка",
                               "строка", duration_sec=267)
        lyr = await cache.get_lyrics("Metallica", "One")
        assert lyr == {"synced": "[00:12.50] строка", "plain": "строка",
                       "provider": "lrclib", "created_ts": lyr["created_ts"]}
        assert isinstance(lyr["created_ts"], float)
        await cache.put_lyrics("Nirvana", "Polly", None, None,
                               provider="none")
        neg = await cache.get_lyrics("Nirvana", "Polly")
        assert neg == {"synced": None, "plain": None, "provider": "none",
                       "created_ts": neg["created_ts"]}
        assert await cache.get_lyrics("Nirvana", "About a Girl") is None
        await cache.close()

    _run(flow())


# ---------- put_track with tracks=None ----------

def test_put_track_tracks_none_keeps_tracklist(tmp_path):
    """tracks=None is a partial update: the track list is left alone and
    base is rewritten; an explicit [] clears it; plays survives the put."""
    cache = _cache(tmp_path)

    async def flow():
        await cache.init()
        await cache.put_track("v1", {"title": "Альбом"},
                              [{"n": 1, "t": "A", "d": 100}])
        await cache.put_track("v1", {"title": "Альбом v2"}, None)
        got = await cache.get_track("v1")
        assert got["base"] == {"title": "Альбом v2"}
        assert got["tracks"] == [{"n": 1, "t": "A", "d": 100}]
        assert await cache.bump_plays("v1") == 1
        await cache.put_track("v1", {"title": "Альбом v3"})
        got = await cache.get_track("v1")
        assert got["plays"] == 1          # the counter is kept over the fresh JSON
        assert got["tracks"] == [{"n": 1, "t": "A", "d": 100}]
        await cache.put_track("v1", {"title": "Сингл"}, [])  # explicit empty list
        assert (await cache.get_track("v1"))["tracks"] == []
        await cache.close()

    _run(flow())


# ---------- TTL: 360 in general, 45 for negative lyrics ----------

def test_ttl_expired_rows_removed(tmp_path):
    """Aging is simulated by patching last_seen directly in the DB: expired
    rows are removed both lazily by get (a targeted branch) and by the
    startup cleanup of a new instance's init(); negative lyrics live by
    their own TTL (45), the rest by 360."""
    cache = _cache(tmp_path)  # ttl_days=360, lyrics_neg_ttl_days=45

    async def flow():
        await cache.init()
        await cache.put_track("v1", {"title": "T"})
        await cache.put_bio("Metallica", "en", "bio")
        await cache.put_fact("Metallica", "One", "ru", "факт")
        await cache.put_lyrics("Metallica", "One", "[00:01] l", "l")
        await cache.put_lyrics("Nirvana", "Polly", None, None, "none")

        now = time.time()
        old, mid = now - 361 * DAY, now - 46 * DAY
        await _exec(tmp_path, "UPDATE meta_track SET last_seen=?", (old,))
        await _exec(tmp_path, "UPDATE meta_artist SET last_seen=?", (old,))
        await _exec(tmp_path, "UPDATE meta_fact SET last_seen=?", (old,))
        await _exec(tmp_path,
                    "UPDATE meta_lyrics SET last_seen=? WHERE provider<>'none'",
                    (mid,))
        await _exec(tmp_path,
                    "UPDATE meta_lyrics SET last_seen=? WHERE provider='none'",
                    (mid,))

        # lazy get branch: a targeted expiry is a miss plus row removal
        assert await cache.get_track("v1") is None
        assert await cache.get_lyrics("Nirvana", "Polly") is None
        # 46 days < 360: the positive lyrics are alive
        assert (await cache.get_lyrics("Metallica", "One"))["plain"] == "l"
        await cache.close()

        # init() of a new instance runs the startup cleanup for the rest
        cache2 = _cache(tmp_path)
        await cache2.init()
        st = await cache2.stats()
        got_bio = await cache2.get_bio("Metallica")
        got_lyr = await cache2.get_lyrics("Metallica", "One")
        await cache2.close()
        return st, got_bio, got_lyr

    st, got_bio, got_lyr = _run(flow())
    assert st["entries"]["meta_track"] == 0   # removed by the lazy get
    assert st["entries"]["meta_artist"] == 0  # removed by the startup cleanup
    assert st["entries"]["meta_fact"] == 0
    assert st["entries"]["meta_lyrics"] == 1  # the negative one is gone, the positive one is alive
    assert got_bio is None
    assert got_lyr is not None and got_lyr["plain"] == "l"


# ---------- LRU ceiling ----------

def test_ceiling_lru_shrinks_db_and_keeps_fresh(tmp_path):
    """A small MAX_BYTES plus many old entries: on write the DB shrank below
    80% of the cap; rows younger than 7 days survived, old ones are gone."""
    cap = 192 * 1024
    cache = _cache(tmp_path, max_bytes=cap)

    async def flow():
        await cache.init()
        pad = "x" * 900
        old = time.time() - 8 * DAY
        for i in range(500):  # ~0.5 MB: far over the 192 KB cap
            await cache.put_track(f"old{i:04d}", {"title": f"t{i}", "pad": pad})
        # everything written is aged directly (nothing is younger than 7 days)
        await _exec(tmp_path,
                    "UPDATE meta_track SET last_seen=? WHERE video_id LIKE 'old%'",
                    (old,))
        # fresh entries: LRU must not touch them
        for i in range(5):
            await cache.put_track(f"new{i}", {"title": f"new{i}", "pad": pad})
        st = await cache.stats()
        old_left = await _fetchone(
            tmp_path, "SELECT COUNT(*) FROM meta_track "
            "WHERE video_id LIKE 'old%'")
        fresh = await cache.get_track("new4")
        await cache.close()
        return st, old_left, fresh

    st, old_left, fresh = _run(flow())
    assert old_left[0] == 0            # the stale rows are removed in batches
    assert st["entries"]["meta_track"] == 5
    assert fresh is not None and fresh["base"]["title"] == "new4"
    # the DB shrank: the main file is below 90% of the cap (far lower after VACUUM)
    assert os.path.getsize(_db_path(tmp_path)) < cap * 0.9
    assert st["bytes"] < cap * 0.9


# ---------- hits and last_seen grow on get ----------

def test_hits_and_last_seen_grow_on_get(tmp_path):
    """Every get renews last_seen and, where the column exists, grows hits,
    so popular entries outlive TTL and LRU cleanups."""
    cache = _cache(tmp_path)

    async def flow():
        await cache.init()
        await cache.put_track("v1", {"title": "T"}, [{"n": 1, "t": "A", "d": 1}])
        await cache.put_bio("Metallica", "en", "b")
        await cache.put_fact("Metallica", "One", "ru", "f")
        t0 = await _fetchone(tmp_path,
                             "SELECT hits, last_seen FROM meta_track")
        b0 = await _fetchone(tmp_path, "SELECT hits FROM meta_artist")
        f0 = await _fetchone(tmp_path, "SELECT last_seen FROM meta_fact")
        await asyncio.sleep(0.02)
        await cache.get_track("v1")
        await cache.get_track("v1")
        await cache.get_bio("Metallica")
        await cache.get_fact("Metallica", "One", "ru")
        t1 = await _fetchone(tmp_path,
                             "SELECT hits, last_seen FROM meta_track")
        b1 = await _fetchone(tmp_path, "SELECT hits FROM meta_artist")
        f1 = await _fetchone(tmp_path, "SELECT last_seen FROM meta_fact")
        await cache.close()
        return (t0, b0, f0, t1, b1, f1)

    t0, b0, f0, t1, b1, f1 = _run(flow())
    assert t0 == (0, t0[1])
    assert t1[0] == 2            # hits: +1 per get
    assert t1[1] > t0[1]         # last_seen renewed
    assert (b0[0], b1[0]) == (0, 1)
    assert f1[0] > f0[0]         # facts have no hits column, only last_seen


# ---------- bump_plays / top_played ----------

def test_bump_plays_and_top_played(tmp_path):
    """plays++ returns the new value; top_played is sorted descending
    without zero counts; a bump of an unknown video gives 0 and creates no
    row."""
    cache = _cache(tmp_path)

    async def flow():
        await cache.init()
        for vid in ("a", "b", "c"):
            await cache.put_track(vid, {"title": vid})
        first = await cache.bump_plays("a")
        second = await cache.bump_plays("a")
        b = await cache.bump_plays("b")
        ghost = await cache.bump_plays("ghost")
        top2 = await cache.top_played(2)
        top_all = await cache.top_played()
        got = await cache.get_track("a")
        rows = await _fetchone(tmp_path,
                               "SELECT COUNT(*) FROM meta_track "
                               "WHERE video_id='ghost'")
        await cache.close()
        return first, second, b, ghost, top2, top_all, got, rows

    first, second, b, ghost, top2, top_all, got, rows = _run(flow())
    assert (first, second, b) == (1, 2, 1)
    assert ghost == 0 and rows[0] == 0    # no ghost rows are created
    assert top2 == [("a", 2), ("b", 1)]
    assert ("c", 0) not in top_all        # zero counts are left out
    assert got["plays"] == 2


# ---------- normalize_key ----------

def test_normalize_key_variants():
    """NFKC + casefold + strip + whitespace collapse: surface variants of a
    name converge to one key."""
    assert normalize_key("  Metallica  ") == "metallica"
    # fullwidth forms are folded by NFKC
    assert normalize_key("Ｍｅｔａｌｌｉｃａ") == normalize_key("Metallica")
    # combining marks: e + acute accent equals é
    assert normalize_key("Cafe\u0301") == normalize_key("café")
    # inner whitespace of any kind collapses to one space
    assert normalize_key("Rage\t Against  the\nMachine") == \
        normalize_key("rage against the machine")
    assert normalize_key("КИНО") == "кино"   # Cyrillic is folded too


# ---------- concurrent writes ----------

def test_concurrent_puts_do_not_break_db(tmp_path):
    """Several tasks write at once (the single aiosqlite connection
    serializes operations in its own thread): no entry is lost, and an
    upsert of one key from different tasks leaves a valid row."""
    cache = _cache(tmp_path, max_bytes=100 * 1024 ** 3)  # the cap does not interfere

    async def worker(n: int) -> bool:
        for i in range(20):
            await cache.put_track(f"v{n}_{i}", {"title": f"t{n}/{i}", "i": i})
            await cache.put_bio(f"Artist {n}", "en", f"bio {n}")
            await cache.put_bio(f"ARTIST  {n}", "ru", f"био {n}")
            if i % 5 == 0:
                await cache.put_fact(f"Artist {n}", f"Track {i}", "ru", "факт")
        return True

    async def flow():
        await cache.init()
        ok = await asyncio.gather(*(worker(n) for n in range(6)))
        # upsert race on the same video_id from different tasks
        await asyncio.gather(*(cache.put_track("shared", {"title": f"u{n}"})
                               for n in range(6)))
        st = await cache.stats()
        shared = await cache.get_track("shared")
        bio = await cache.get_bio("artist 3")
        await cache.close()
        return ok, st, shared, bio

    ok, st, shared, bio = _run(flow())
    assert all(ok)
    assert st["entries"]["meta_track"] == 6 * 20 + 1
    assert st["entries"]["meta_artist"] == 6          # the keys collapsed into one
    assert st["entries"]["meta_fact"] == 6 * 4        # i=0,5,10,15
    assert shared is not None and shared["base"]["title"].startswith("u")
    assert bio == {"en": "bio 3", "ru": "био 3"}


# ---------- stats ----------

def test_stats_entries_and_bytes(tmp_path):
    """stats(): per-table counts plus the real DB file size (after a WAL
    checkpoint); the file exists and is not empty."""
    cache = _cache(tmp_path)

    async def flow():
        await cache.init()
        await cache.put_track("v1", {"title": "T", "pad": "y" * 500})
        await cache.put_bio("A", "en", "bio")
        st = await cache.stats()
        await cache.close()
        return st

    st = _run(flow())
    assert st["entries"]["meta_track"] == 1
    assert st["entries"]["meta_artist"] == 1
    assert st["entries"]["meta_fact"] == 0
    assert st["entries"]["meta_lyrics"] == 0
    assert isinstance(st["bytes"], int) and st["bytes"] > 0
    assert st["bytes"] == os.path.getsize(_db_path(tmp_path))


# ---------- album_label / album_tracks_total ----------

def test_track_album_fields_roundtrip_and_legacy_rows(tmp_path):
    """The extra album fields live in base_json without a schema migration
    (old rows lack them): put -> get returns them verbatim, and a
    row without them reads as None through .get(), with no error."""
    cache = _cache(tmp_path)

    async def flow():
        await cache.init()
        await cache.put_track("v1", {"artist": "Metallica",
                                     "album": "Master of Puppets",
                                     "album_label": "Elektra Records",
                                     "album_tracks_total": 8})
        got = await cache.get_track("v1")
        assert got["base"]["album_label"] == "Elektra Records"
        assert got["base"]["album_tracks_total"] == 8
        # an old-style row: no fields, .get() silently gives None
        await cache.put_track("old1", {"artist": "Metallica",
                                       "album": "Ride the Lightning"})
        old = await cache.get_track("old1")
        assert old["base"].get("album_label") is None
        assert old["base"].get("album_tracks_total") is None
        await cache.close()

    _run(flow())


def _album_cand() -> Candidate:
    """Winning candidate for the pipeline helpers (as in
    test_album_tracks.py)."""
    return Candidate("abc12345678", "Metallica - Master of Puppets",
                     "Metallica - Topic", 515, 1000, 0.9, source="youtube")


def _album_pipeline(monkeypatch, tmp_path, mb, lfm_tracks):
    """WebPipeline without the network (the fixture pattern of
    test_album_tracks.py): the resolve cascade, Last.fm album_tracks and
    the MusicBrainz _mb_release_info are mocked; the long-lived cache is a
    real MetaCache in tmp_path, so the second pass is served from it (a
    repeat without asking MusicBrainz again)."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")

    async def fake_resolve(self, info, video_id):
        return MetaOut(artist="Metallica", track="Master of Puppets",
                       album="Master of Puppets", year="1986",
                       bio="Американская трэш-метал-группа.",
                       artwork_url="https://itunes/x600.jpg")

    async def fake_album_tracks(self, artist, album):
        return list(lfm_tracks)

    monkeypatch.setattr(MetadataService, "resolve", fake_resolve)
    monkeypatch.setattr(MetadataService, "album_tracks", fake_album_tracks)
    monkeypatch.setattr(web_pipeline, "_mb_release_info", mb)
    pipeline = web_pipeline.WebPipeline.from_env()
    cache = MetaCache(tmp_path)
    pipeline._meta = cache
    return pipeline, cache


def test_pipeline_album_info_from_mb_and_cache(tmp_path, monkeypatch):
    """Live path: the label comes from MusicBrainz and "total tracks" is
    the length of the full Last.fm track list (the MusicBrainz number is
    only a fallback; the card panel is cut to 15 tracks, while total
    counts every album track). The fields are written to the cache by the
    same put_track as base; the second pass is a cache hit: the fields
    come from base_json and MusicBrainz is not asked again."""
    state = {"mb_calls": 0}

    async def fake_mb(artist, album):
        state["mb_calls"] += 1
        assert (artist, album) == ("Metallica", "Master of Puppets")
        return "Elektra Records", 9  # loses to the live len(raw)=20

    lfm = [{"rank": i, "name": f"Track {i}", "duration": 100 + i}
           for i in range(1, 21)]  # 20 tracks: the panel is cut to 15
    pipeline, cache = _album_pipeline(monkeypatch, tmp_path, fake_mb, lfm)

    async def flow():
        meta, tracks, info = await pipeline._enrich_winner(_album_cand(), "en")
        card = web_pipeline._card_json(_album_cand(), meta, tracks, info)
        assert info == {"label": "Elektra Records", "total": 20}
        assert len(card["tracks"]) == 15           # the panel is the cut list
        assert card["album_tracks_total"] == 20    # "total" is the whole album
        assert card["album_label"] == "Elektra Records"
        # second pass: the cache hit returns the fields from base_json, MB is silent
        _, tracks2, info2 = await pipeline._enrich_winner(_album_cand(), "en")
        assert info2 == {"label": "Elektra Records", "total": 20}
        assert tracks2 == tracks
        got = await cache.get_track("abc12345678")  # the fields landed in base_json
        assert got["base"]["album_label"] == "Elektra Records"
        assert got["base"]["album_tracks_total"] == 20
        await cache.close()
        await pipeline.aclose()
        return state["mb_calls"]

    assert _run(flow()) == 1  # MB is asked exactly once


def test_pipeline_album_info_missing_label_card_valid(tmp_path, monkeypatch):
    """No label (MusicBrainz is silent or has no release): album_label is
    absent and the card is valid; without a Last.fm track list there is no
    total either: album_info is None, the fields are absent and no error
    escapes."""
    async def silent_mb(artist, album):
        return None, None

    # Case A: the Last.fm track list is there, MB is silent: only total
    # (the track list length)
    pipeline, cache = _album_pipeline(
        monkeypatch, tmp_path, silent_mb,
        [{"rank": 1, "name": "One", "duration": 267}])

    async def flow_a():
        meta, tracks, info = await pipeline._enrich_winner(_album_cand(), "en")
        card = web_pipeline._card_json(_album_cand(), meta, tracks, info)
        await cache.close()
        await pipeline.aclose()
        return info, card

    info, card = _run(flow_a())
    assert info == {"total": 1}
    assert "album_label" not in card
    assert card["album_tracks_total"] == 1
    assert card["tracks"][0]["t"] == "One"

    # Case B: both sources are silent: no fields at all, the card is alive
    # (the cache is a separate subdirectory: the DB of case A must not hit)
    pipeline2, cache2 = _album_pipeline(monkeypatch, tmp_path / "b",
                                        silent_mb, [])

    async def flow_b():
        meta, tracks, info = await pipeline2._enrich_winner(_album_cand(), "en")
        card = web_pipeline._card_json(_album_cand(), meta, tracks, info)
        await cache2.close()
        await pipeline2.aclose()
        return info, card

    info2, card2 = _run(flow_b())
    assert info2 is None
    assert "album_label" not in card2
    assert "album_tracks_total" not in card2
    assert "tracks" not in card2
    assert card2["album"] == "Master of Puppets"  # the card is valid
    assert card2["artist"] == "Metallica"
