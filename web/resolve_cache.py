"""Cache of /api/resolve cards (share links /?v=&q=).

A card share link (/?v=<video_id>&q=<text>) is opened many times. Without the
cache each opening runs yt-dlp extract plus the metadata cascade (up to 60 s)
and burns a slot of the limit ladder. A successful card is stored, and a
repeat is served at once and for free (before the ladder, no slot burned).
Key = sha256(video_id + '|' + lang). The card does not depend on q (q goes
only to traces and analytics). lang is kept in the key as a margin: the card
bio is localized (translation in web/pipeline.py::translate_bio_ru), and ru
and en cards must not replace each other. TTL is 30 days
(env WEB_RESOLVE_CACHE_TTL_DAYS, 0 = everything expires at once).

Only a successful resolve is cached. Exceptions, timeouts and an empty
extract (the endpoint answers 502) are handled in web/app.py; only a ready
card reaches this module. A resolve is never written to search_cache (exact
repeats of a search): it is not a search result.

Storage: a separate file resolve-cache.db next to web-events.db and
search-cache.db (same DATA_DIR/WEB_DATA_DIR), for the same reason as
search_cache: resetting the cache is deleting one file, with no loss of
analytics, the daily budget or other entities.

The cache never breaks resolve: get/put swallow their own errors (the worst
case is a miss) and only log them.
Privacy: the database holds the hash key only; the video_id and the query
text are not stored. The video_id is public in the share link URL, but a
hash is kept, as search_cache keeps the hash of the query.
"""
import asyncio
import hashlib
import json
import logging
import time
from pathlib import Path

import aiosqlite

log = logging.getLogger("web.resolve_cache")

DEFAULT_TTL_DAYS = 30.0
# A card is about 1-2 KB (12 fields + bio up to _BIO_MAX_CHARS); values over
# 64 KB are not written: a "card" that large means something broke upstream.
_MAX_VALUE_BYTES = 65536

_SCHEMA = """
CREATE TABLE IF NOT EXISTS resolve_cache (
    key TEXT PRIMARY KEY,
    lang TEXT NOT NULL DEFAULT '',
    card_json TEXT NOT NULL,
    created_ts REAL NOT NULL,
    hits INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_resolve_cache_created ON resolve_cache(created_ts);
"""


def cache_key(vid: str, lang: str) -> str:
    """sha256(video_id + '|' + lang).

    The endpoint has already validated vid against _YT_ID_RE
    (11 characters of [A-Za-z0-9_-]); only the hash key is built here.
    """
    return hashlib.sha256(
        f"{vid}|{lang}".encode("utf-8")).hexdigest()


class ResolveCache:
    """SQLite storage of resolve cards; one instance per process.

    The connection is lazy (the first get/put creates the file), as in
    SearchCache: a start without requests does not touch the disk. All
    methods swallow exceptions: the cache must never break card delivery.
    """

    def __init__(self, db_path: str | Path,
                 ttl_days: float = DEFAULT_TTL_DAYS) -> None:
        self._path = Path(db_path)
        self._ttl_sec = max(0.0, float(ttl_days)) * 86400.0
        self._conn: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    async def _db(self) -> aiosqlite.Connection:
        if self._conn is None:
            async with self._lock:
                if self._conn is None:
                    self._path.parent.mkdir(parents=True, exist_ok=True)
                    conn = await aiosqlite.connect(self._path)
                    await conn.execute("PRAGMA journal_mode=WAL")
                    await conn.executescript(_SCHEMA)
                    # one-time cleanup of expired rows when the process starts;
                    # later expired rows are deleted lazily in get()
                    await conn.execute(
                        "DELETE FROM resolve_cache WHERE created_ts < ?",
                        (time.time() - self._ttl_sec,))
                    await conn.commit()
                    self._conn = conn
        return self._conn

    async def aclose(self) -> None:
        if self._conn is not None:
            try:
                await self._conn.close()
            except Exception:
                pass
            self._conn = None

    async def get(self, vid: str, lang: str) -> dict | None:
        """Card by (video_id, lang), or None (miss, TTL expired, DB failure).

        A hit increments hits, the cache usefulness counter: how many times
        share links were opened for free.
        """
        try:
            db = await self._db()
            async with db.execute(
                    "SELECT card_json, created_ts FROM resolve_cache "
                    "WHERE key=?", (cache_key(vid, lang),)) as cur:
                row = await cur.fetchone()
            if row is None:
                return None
            blob, created = row
            if time.time() - float(created) > self._ttl_sec:
                await db.execute(
                    "DELETE FROM resolve_cache WHERE key=?",
                    (cache_key(vid, lang),))
                await db.commit()
                return None
            await db.execute(
                "UPDATE resolve_cache SET hits = hits + 1 WHERE key=?",
                (cache_key(vid, lang),))
            await db.commit()
            card = json.loads(blob)
            return card if isinstance(card, dict) else None
        except Exception:
            log.warning("resolve cache get failed", exc_info=True)
            return None

    async def put(self, vid: str, lang: str, card: dict) -> None:
        """Store a successful card (an overwrite means fresh data, hits reset to 0).

        card carries no per-request fields (it is the plain dict of
        pipeline.resolve); each request sets remaining for itself. Errors are
        swallowed (the cache must not break resolve).
        """
        try:
            blob = json.dumps(card or {}, ensure_ascii=False)
        except (TypeError, ValueError):
            return
        if len(blob.encode("utf-8")) > _MAX_VALUE_BYTES:
            return
        try:
            db = await self._db()
            await db.execute(
                "INSERT INTO resolve_cache (key, lang, card_json, created_ts, hits) "
                "VALUES (?,?,?,?,0) "
                "ON CONFLICT(key) DO UPDATE SET lang=excluded.lang, "
                "card_json=excluded.card_json, "
                "created_ts=excluded.created_ts, hits=0",
                (cache_key(vid, lang), lang or "", blob, time.time()))
            await db.commit()
        except Exception:
            log.warning("resolve cache put failed", exc_info=True)
