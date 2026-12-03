"""Long-lived metadata cache.

The first external calls are expensive: a yt-dlp extract, a Last.fm bio,
an LLM translation of the bio (money: bought once), facts, lyrics. This
module is the LOCAL store of everything the external sources have
already returned: the data survives restarts, TTL 360 days
(META_CACHE_TTL_DAYS), a 20 GB cap (META_CACHE_MAX_BYTES) with an LRU
sweep by last_seen. Rows are written by other modules (pipeline/app)
after the first live calls; the getters are point SELECTs by primary key
and must stay fast.

Storage: a SEPARATE meta-cache.db file in the same DATA_DIR as
search-cache.db and resolve-cache.db (same reasons: a cache reset = one
file deleted, own TTLs and sweeps do not mix with other entities). The
constructor receives the directory (the same way app.py passes the file
path to the neighbours), the file name is fixed here.

Tables: meta_track (the card by video_id plus the audio pool play
counter), meta_artist (the bio in en plus the translation in ru bought
once), meta_fact (the fact by artist+track+lang), meta_lyrics (LRC/plain
text; a NEGATIVE row with provider='none', "no lyrics", lives shorter:
LYRICS_NEG_TTL_DAYS, 45 by default, so the absence is rechecked from time
to time while ordinary rows live 360 days).

Sweeps never break or slow down a write: the TTL sweep runs in init()
and lazily on writes at most once per 10 minutes; the cap is checked on
a write when the database has grown past 90% of MAX_BYTES: the oldest
rows by last_seen are deleted in batches of 1000 (except rows younger
than 7 days) until the size drops below 80%. Popular rows live on: every
get updates last_seen (and hits where the column exists). The cache
never breaks an answer: database errors are swallowed and logged (the
worst case is a miss).
"""
import asyncio
import json
import logging
import time
from pathlib import Path

import aiosqlite

# The artist/track key and the environment readers are the ones of the bot cache
# (services/meta_cache.py): the site and the bot write into the shared cache with the same keys.
from services.meta_cache import _env_float, normalize_key

log = logging.getLogger("web.meta_cache")

DEFAULT_TTL_DAYS = 360.0
DEFAULT_NEG_TTL_DAYS = 45.0
DEFAULT_MAX_BYTES = 20 * 1024 ** 3

# Lazy TTL sweep on writes: at most once per 10 minutes.
CLEANUP_INTERVAL_SEC = 600.0
# Cap: above 90% of MAX_BYTES the LRU sweep starts, below 80% it stops.
_CEILING_HIGH = 0.9
_CEILING_LOW = 0.8
# The LRU sweep never touches rows younger than 7 days (fresh rows stay protected).
_CEILING_PROTECT_SEC = 7.0 * 86400.0
# Rows deleted per LRU sweep iteration.
_LRU_BATCH = 1000
# Protects the database from abnormally large values (a card is ~1-2 KB, a bio
# or lyrics a few KB); nothing above 64 KB is written, as in the neighbouring caches.
_MAX_VALUE_BYTES = 65536

_TABLES = ("meta_track", "meta_artist", "meta_fact", "meta_lyrics")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta_track (
    video_id   TEXT PRIMARY KEY,
    base_json  TEXT NOT NULL,
    tracks_json TEXT,
    plays      INTEGER NOT NULL DEFAULT 0,
    created_ts REAL NOT NULL,
    last_seen  REAL NOT NULL,
    hits       INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS meta_artist (
    artist_key TEXT PRIMARY KEY,
    bio_en     TEXT,
    bio_ru     TEXT,
    created_ts REAL NOT NULL,
    last_seen  REAL NOT NULL,
    hits       INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS meta_fact (
    artist_key TEXT NOT NULL,
    track_key  TEXT NOT NULL,
    lang       TEXT NOT NULL,
    fact       TEXT NOT NULL,
    created_ts REAL NOT NULL,
    last_seen  REAL NOT NULL,
    PRIMARY KEY (artist_key, track_key, lang)
);
CREATE TABLE IF NOT EXISTS meta_lyrics (
    artist_key  TEXT NOT NULL,
    track_key   TEXT NOT NULL,
    synced_lrc  TEXT,
    plain       TEXT,
    provider    TEXT NOT NULL,
    duration_sec INTEGER,
    created_ts  REAL NOT NULL,
    last_seen   REAL NOT NULL,
    PRIMARY KEY (artist_key, track_key)
);
CREATE INDEX IF NOT EXISTS idx_meta_track_seen ON meta_track(last_seen);
CREATE INDEX IF NOT EXISTS idx_meta_artist_seen ON meta_artist(last_seen);
CREATE INDEX IF NOT EXISTS idx_meta_fact_seen ON meta_fact(last_seen);
CREATE INDEX IF NOT EXISTS idx_meta_lyrics_seen ON meta_lyrics(last_seen);
"""


class MetaCache:
    """SQLite metadata store; one instance per process.

    init()/close(): the neighbours are lazy until the first get/put, and
    so is this class: the methods can be called without init(), the
    connection opens by itself. All methods swallow exceptions: the cache
    must not break a card, lyrics or a bio.
    """

    def __init__(self, data_dir: str | Path,
                 ttl_days: float | None = None,
                 lyrics_neg_ttl_days: float | None = None,
                 max_bytes: int | None = None) -> None:
        self._dir = Path(data_dir)
        self._path = self._dir / "meta-cache.db"
        ttl = _env_float("META_CACHE_TTL_DAYS", DEFAULT_TTL_DAYS) \
            if ttl_days is None else float(ttl_days)
        neg = _env_float("LYRICS_NEG_TTL_DAYS", DEFAULT_NEG_TTL_DAYS) \
            if lyrics_neg_ttl_days is None else float(lyrics_neg_ttl_days)
        cap = _env_float("META_CACHE_MAX_BYTES", DEFAULT_MAX_BYTES) \
            if max_bytes is None else float(max_bytes)
        self._ttl_sec = max(0.0, ttl) * 86400.0
        self._neg_ttl_sec = max(0.0, neg) * 86400.0
        self._max_bytes = int(cap)
        self._high_water = self._max_bytes * _CEILING_HIGH
        self._low_water = self._max_bytes * _CEILING_LOW
        self._conn: aiosqlite.Connection | None = None
        self._conn_lock = asyncio.Lock()
        self._cleanup_lock = asyncio.Lock()
        self._last_cleanup = 0.0

    # ---------- lifecycle ----------

    async def init(self) -> None:
        """Open the database: the schema plus a start-up sweep (TTL and cap).

        A restart with an expired cache or one grown past the cap is
        brought back to normal at once, not by the first get. Errors are
        swallowed (after that it runs lazily).
        """
        try:
            db = await self._db()
            async with self._cleanup_lock:
                await self._cleanup_expired(db)
                await self._enforce_ceiling(db)
                self._last_cleanup = time.time()
        except Exception:
            log.warning("meta cache init cleanup failed", exc_info=True)

    async def close(self) -> None:
        """Close the connection (the lifespan stops the web app)."""
        if self._conn is not None:
            try:
                await self._conn.close()
            except Exception:
                pass
            self._conn = None

    # the neighbours call aclose: the alias stays for symmetry
    aclose = close

    async def _db(self) -> aiosqlite.Connection:
        if self._conn is None:
            async with self._conn_lock:
                if self._conn is None:
                    self._dir.mkdir(parents=True, exist_ok=True)
                    conn = await aiosqlite.connect(self._path)
                    await conn.execute("PRAGMA journal_mode=WAL")
                    await conn.executescript(_SCHEMA)
                    self._conn = conn
        return self._conn

    # ---------- meta_track ----------

    async def get_track(self, video_id: str) -> dict | None:
        """The card by video_id or None (miss / TTL expired / database failure).

        Returns {'base': dict, 'tracks': list|None, 'plays': int}. A hit
        increments hits and extends last_seen with a separate UPDATE
        (popular rows live on past the LRU sweep).
        """
        try:
            db = await self._db()
            async with db.execute(
                    "SELECT base_json, tracks_json, plays, last_seen "
                    "FROM meta_track WHERE video_id=?", (video_id,)) as cur:
                row = await cur.fetchone()
            if row is None:
                return None
            base_blob, tracks_blob, plays, last_seen = row
            if self._expired(last_seen):
                await db.execute(
                    "DELETE FROM meta_track WHERE video_id=?", (video_id,))
                await db.commit()
                return None
            base = json.loads(base_blob)
            if not isinstance(base, dict):
                return None
            tracks = json.loads(tracks_blob) if tracks_blob else None
            await db.execute(
                "UPDATE meta_track SET hits=hits+1, last_seen=? "
                "WHERE video_id=?", (time.time(), video_id))
            await db.commit()
            return {"base": base, "tracks": tracks, "plays": int(plays)}
        except Exception:
            log.warning("meta cache get_track failed", exc_info=True)
            return None

    async def put_track(self, video_id: str, base: dict,
                        tracks: list | None = None) -> None:
        """Write or update the card (upsert).

        tracks=None leaves the existing track list untouched (a partial
        update after a live call), an explicit list (including an empty [])
        overwrites it. plays/created_ts/hits of the existing row are not
        touched: the play counter is worth more than a fresh JSON. Errors
        are swallowed (the cache does not break an answer).
        """
        try:
            base_blob = json.dumps(base or {}, ensure_ascii=False)
        except (TypeError, ValueError):
            return
        if len(base_blob.encode("utf-8")) > _MAX_VALUE_BYTES:
            return
        tracks_blob = None
        if tracks is not None:
            try:
                tracks_blob = json.dumps(tracks, ensure_ascii=False)
            except (TypeError, ValueError):
                return
            if len(tracks_blob.encode("utf-8")) > _MAX_VALUE_BYTES:
                return
        try:
            db = await self._db()
            now = time.time()
            await db.execute(
                "INSERT INTO meta_track (video_id, base_json, tracks_json, "
                "plays, created_ts, last_seen, hits) VALUES (?,?,?,0,?,?,0) "
                "ON CONFLICT(video_id) DO UPDATE SET "
                "base_json=excluded.base_json, "
                "tracks_json=COALESCE(excluded.tracks_json, "
                "meta_track.tracks_json), last_seen=excluded.last_seen",
                (video_id, base_blob, tracks_blob, now, now))
            await db.commit()
            await self._maintain_after_write()
        except Exception:
            log.warning("meta cache put_track failed", exc_info=True)

    async def bump_plays(self, video_id: str) -> int:
        """plays++ with the new value; 0 when the card does not exist yet (the audio
        pool may start before the first put: the counter starts with the put)."""
        try:
            db = await self._db()
            cur = await db.execute(
                "UPDATE meta_track SET plays=plays+1 "
                "WHERE video_id=? RETURNING plays", (video_id,))
            row = await cur.fetchone()
            await db.commit()
            return int(row[0]) if row else 0
        except Exception:
            log.warning("meta cache bump_plays failed", exc_info=True)
            return 0

    async def top_played(self, limit: int = 200) -> list[tuple[str, int]]:
        """(video_id, plays) ordered by plays descending: the core of the honest
        rotation of the audio pool; never includes zero rows."""
        try:
            db = await self._db()
            async with db.execute(
                    "SELECT video_id, plays FROM meta_track WHERE plays>0 "
                    "ORDER BY plays DESC, video_id LIMIT ?",
                    (max(0, int(limit)),)) as cur:
                return [(r[0], int(r[1])) for r in await cur.fetchall()]
        except Exception:
            log.warning("meta cache top_played failed", exc_info=True)
            return []

    # ---------- meta_artist ----------

    async def get_bio(self, artist: str) -> dict | None:
        """Artist bio: {'en': str|None, 'ru': str|None} or None (miss).

        A partial bio is allowed: the ru translation is bought separately
        from the en original. A hit increments hits and extends last_seen.
        """
        key = normalize_key(artist)
        if not key:
            return None
        try:
            db = await self._db()
            async with db.execute(
                    "SELECT bio_en, bio_ru, last_seen FROM meta_artist "
                    "WHERE artist_key=?", (key,)) as cur:
                row = await cur.fetchone()
            if row is None:
                return None
            bio_en, bio_ru, last_seen = row
            if self._expired(last_seen):
                await db.execute(
                    "DELETE FROM meta_artist WHERE artist_key=?", (key,))
                await db.commit()
                return None
            if bio_en is None and bio_ru is None:
                return None  # an empty row is never useful
            await db.execute(
                "UPDATE meta_artist SET hits=hits+1, last_seen=? "
                "WHERE artist_key=?", (time.time(), key))
            await db.commit()
            return {"en": bio_en, "ru": bio_ru}
        except Exception:
            log.warning("meta cache get_bio failed", exc_info=True)
            return None

    async def put_bio(self, artist: str, lang: str, bio: str) -> None:
        """Write the bio of the GIVEN language only ('en'|'ru'): the upsert does
        not touch the other language (the ru translation is bought separately)."""
        key = normalize_key(artist)
        lang = (lang or "").strip().lower()
        col = {"en": "bio_en", "ru": "bio_ru"}.get(lang)
        if not key or col is None or not isinstance(bio, str) or not bio:
            return
        if len(bio.encode("utf-8")) > _MAX_VALUE_BYTES:
            return
        try:
            db = await self._db()
            now = time.time()
            await db.execute(
                f"INSERT INTO meta_artist (artist_key, {col}, created_ts, "
                "last_seen, hits) VALUES (?,?,?,?,0) "
                "ON CONFLICT(artist_key) DO UPDATE SET "
                f"{col}=excluded.{col}, last_seen=excluded.last_seen",
                (key, bio, now, now))
            await db.commit()
            await self._maintain_after_write()
        except Exception:
            log.warning("meta cache put_bio failed", exc_info=True)

    # ---------- meta_fact ----------

    async def get_fact(self, artist: str, track: str, lang: str) -> str | None:
        """The fact by (artist, track, lang) or None; a get extends last_seen
        (facts have no hits column: the sweep goes by last_seen only)."""
        key, tkey = normalize_key(artist), normalize_key(track)
        lang = (lang or "").strip().lower()
        if not key or not tkey or not lang:
            return None
        try:
            db = await self._db()
            async with db.execute(
                    "SELECT fact, last_seen FROM meta_fact "
                    "WHERE artist_key=? AND track_key=? AND lang=?",
                    (key, tkey, lang)) as cur:
                row = await cur.fetchone()
            if row is None:
                return None
            fact, last_seen = row
            if self._expired(last_seen):
                await db.execute(
                    "DELETE FROM meta_fact WHERE artist_key=? AND "
                    "track_key=? AND lang=?", (key, tkey, lang))
                await db.commit()
                return None
            await db.execute(
                "UPDATE meta_fact SET last_seen=? WHERE artist_key=? AND "
                "track_key=? AND lang=?", (time.time(), key, tkey, lang))
            await db.commit()
            return fact
        except Exception:
            log.warning("meta cache get_fact failed", exc_info=True)
            return None

    async def put_fact(self, artist: str, track: str, lang: str,
                       fact: str) -> None:
        """Write the fact (upsert; lang is stored as given: 'ru'/'en')."""
        key, tkey = normalize_key(artist), normalize_key(track)
        lang = (lang or "").strip().lower()
        if not key or not tkey or not lang:
            return
        if not isinstance(fact, str) or not fact:
            return
        if len(fact.encode("utf-8")) > _MAX_VALUE_BYTES:
            return
        try:
            db = await self._db()
            now = time.time()
            await db.execute(
                "INSERT INTO meta_fact (artist_key, track_key, lang, fact, "
                "created_ts, last_seen) VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(artist_key, track_key, lang) DO UPDATE SET "
                "fact=excluded.fact, last_seen=excluded.last_seen",
                (key, tkey, lang, fact, now, now))
            await db.commit()
            await self._maintain_after_write()
        except Exception:
            log.warning("meta cache put_fact failed", exc_info=True)

    # ---------- meta_lyrics ----------

    async def get_lyrics(self, artist: str, track: str) -> dict | None:
        """Lyrics by (artist, track): {'synced': str|None, 'plain': str|None,
        'provider': str, 'created_ts': float} or None.

        A negative row (provider='none') is a hit too: "no lyrics" is
        returned to the caller honestly (no external call needed), but it
        lives under the short LYRICS_NEG_TTL_DAYS.
        """
        key, tkey = normalize_key(artist), normalize_key(track)
        if not key or not tkey:
            return None
        try:
            db = await self._db()
            async with db.execute(
                    "SELECT synced_lrc, plain, provider, created_ts, "
                    "last_seen FROM meta_lyrics WHERE artist_key=? AND "
                    "track_key=?", (key, tkey)) as cur:
                row = await cur.fetchone()
            if row is None:
                return None
            synced, plain, provider, created_ts, last_seen = row
            if self._expired(last_seen, provider):
                await db.execute(
                    "DELETE FROM meta_lyrics WHERE artist_key=? AND "
                    "track_key=?", (key, tkey))
                await db.commit()
                return None
            await db.execute(
                "UPDATE meta_lyrics SET last_seen=? WHERE artist_key=? AND "
                "track_key=?", (time.time(), key, tkey))
            await db.commit()
            return {"synced": synced, "plain": plain,
                    "provider": provider, "created_ts": float(created_ts)}
        except Exception:
            log.warning("meta cache get_lyrics failed", exc_info=True)
            return None

    async def put_lyrics(self, artist: str, track: str,
                         synced: str | None, plain: str | None,
                         provider: str = "lrclib",
                         duration_sec: int | None = None) -> None:
        """Write the lyrics (upsert by artist+track).

        A negative row is synced=plain=None, provider='none': the external
        source answered "no", no need to ask again (but the TTL is shorter)."""
        key, tkey = normalize_key(artist), normalize_key(track)
        if not key or not tkey or not isinstance(provider, str) or not provider:
            return
        for text in (synced, plain):
            if text is not None and len(text.encode("utf-8")) > _MAX_VALUE_BYTES:
                return
        try:
            db = await self._db()
            now = time.time()
            await db.execute(
                "INSERT INTO meta_lyrics (artist_key, track_key, synced_lrc, "
                "plain, provider, duration_sec, created_ts, last_seen) "
                "VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT(artist_key, track_key) DO UPDATE SET "
                "synced_lrc=excluded.synced_lrc, plain=excluded.plain, "
                "provider=excluded.provider, "
                "duration_sec=excluded.duration_sec, "
                "last_seen=excluded.last_seen",
                (key, tkey, synced, plain, provider, duration_sec, now, now))
            await db.commit()
            await self._maintain_after_write()
        except Exception:
            log.warning("meta cache put_lyrics failed", exc_info=True)

    # ---------- statistics ----------

    async def stats(self) -> dict:
        """{'entries': {table: count}, 'bytes': database file size}.

        Runs wal_checkpoint(TRUNCATE) before measuring: in WAL mode fresh
        rows sit in the -wal file, and the main file size without a
        checkpoint would lie (the cap and the monitoring need the truth)."""
        entries: dict[str, int] = {}
        try:
            db = await self._db()
            for table in _TABLES:
                async with db.execute(
                        f"SELECT COUNT(*) FROM {table}") as cur:
                    entries[table] = int((await cur.fetchone())[0])
            return {"entries": entries, "bytes": await self._db_bytes()}
        except Exception:
            log.warning("meta cache stats failed", exc_info=True)
            return {"entries": entries, "bytes": 0}

    # ---------- sweeps ----------

    def _expired(self, last_seen: float, provider: str | None = None) -> bool:
        """Whether the TTL of a row has expired: negative lyrics (provider='none')
        live by their own short timer, everything else by the common one."""
        ttl = self._neg_ttl_sec if provider == "none" else self._ttl_sec
        return time.time() - float(last_seen) > ttl

    async def _maintain_after_write(self) -> None:
        """Lazy maintenance after a write.

        The TTL sweep runs at most once per CLEANUP_INTERVAL_SEC (and right
        away on the first call when init() was not called). The cap is
        checked on every write, but with a cheap stat without a checkpoint
        first: the heavy sweep starts only when the file has really grown
        past 90%.
        """
        try:
            if time.time() - self._last_cleanup >= CLEANUP_INTERVAL_SEC:
                async with self._cleanup_lock:
                    if time.time() - self._last_cleanup >= CLEANUP_INTERVAL_SEC:
                        db = await self._db()
                        await self._cleanup_expired(db)
                        await self._enforce_ceiling(db)
                        self._last_cleanup = time.time()
                        return
            if self._quick_bytes() > self._high_water:
                async with self._cleanup_lock:
                    db = await self._db()
                    await self._enforce_ceiling(db)
        except Exception:
            log.warning("meta cache post-write maintenance failed",
                        exc_info=True)

    async def _cleanup_expired(self, db: aiosqlite.Connection) -> None:
        """DELETE everything whose last_seen is older than its own TTL.

        last_seen is extended by every get, so only unclaimed rows go.
        Negative lyrics are swept by LYRICS_NEG_TTL_DAYS.
        """
        now = time.time()
        old, neg_old = now - self._ttl_sec, now - self._neg_ttl_sec
        await db.execute(
            "DELETE FROM meta_track WHERE last_seen < ?", (old,))
        await db.execute(
            "DELETE FROM meta_artist WHERE last_seen < ?", (old,))
        await db.execute(
            "DELETE FROM meta_fact WHERE last_seen < ?", (old,))
        await db.execute(
            "DELETE FROM meta_lyrics WHERE provider<>'none' AND "
            "last_seen < ?", (old,))
        await db.execute(
            "DELETE FROM meta_lyrics WHERE provider='none' AND "
            "last_seen < ?", (neg_old,))
        await db.commit()

    async def _enforce_ceiling(self, db: aiosqlite.Connection) -> None:
        """LRU cap: above 90% of MAX_BYTES delete the oldest rows by last_seen
        in batches of _LRU_BATCH rows (rows younger than 7 days are
        untouchable), VACUUM and read the honest size, until it drops
        below 80%. When there is nothing left to delete (everything is
        young), stop: a slight overshoot is better than losing fresh rows."""
        size = await self._db_bytes()
        if size <= self._high_water:
            return
        log.warning("meta cache %.1fMB exceeds 90%% of %dMB cap - "
                    "LRU cleanup started", size / 1048576.0, self._max_bytes // 1048576)
        cutoff = time.time() - _CEILING_PROTECT_SEC
        removed_total = 0
        for _ in range(1000):  # guard against an endless loop
            size = await self._db_bytes()
            if size <= self._low_water:
                break
            removed = 0
            for table in _TABLES:
                cur = await db.execute(
                    f"DELETE FROM {table} WHERE rowid IN (SELECT rowid FROM "
                    f"{table} WHERE last_seen < ? ORDER BY last_seen LIMIT ?)",
                    (cutoff, _LRU_BATCH))
                removed += max(0, cur.rowcount or 0)
            await db.commit()
            if removed == 0:
                break  # no old rows: only young ones, leave them
            removed_total += removed
            await db.execute("VACUUM")
        if removed_total:
            log.warning("meta cache LRU cleanup removed %d row(s), "
                        "now %.1fMB", removed_total,
                        (await self._db_bytes()) / 1048576.0)

    def _quick_bytes(self) -> int:
        """Cheap database size (main file + -wal) without a checkpoint, for the
        cap check on every write: two stats are cheaper than any SQL."""
        total = 0
        for suffix in ("", "-wal"):
            try:
                total += self._path.with_name(self._path.name + suffix) \
                    .stat().st_size
            except OSError:
                pass
        return total

    async def _db_bytes(self) -> int:
        """Honest size of the main file: wal_checkpoint(TRUNCATE) first,
        otherwise fresh rows would stay in -wal and the size would read low."""
        if self._conn is not None:
            try:
                await self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except Exception:
                pass
        try:
            return self._path.stat().st_size
        except OSError:
            return 0
