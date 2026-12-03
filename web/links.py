"""Storage of links to tracks on other platforms.

A SoundCloud, Bandcamp or VK link pasted into the search field yields a card,
like a YouTube video link does. The card needs an identifier of the same kind
as a video (11 characters of [A-Za-z0-9_-]): the queue, the share link, the
Nope reaction and the audio from /api/stream/<id> all work with it. The
identifier is deterministic (services/url_policy.py::link_id_for), and the
link URL itself lives only here: the site resolves the identifier back to the
URL when it fetches the audio or draws a card from a share link.

Privacy: the link URL is written neither to web_events nor to the log; this
store is the only place that holds it. Records unused for 30 days are removed
by the site's sweep task.

Storage: a separate file web-links.db next to web-events.db, SQLite, with a
lazy connection (the file appears on first use).
"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import time
from pathlib import Path

import aiosqlite

from services.url_policy import link_id_for, valid_link_id

log = logging.getLogger("web.links")

UNUSED_DAYS = 30

_SCHEMA = """
CREATE TABLE IF NOT EXISTS web_links (
    link_id TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    platform TEXT NOT NULL,
    title TEXT,
    artist TEXT,
    channel TEXT,
    duration INTEGER,
    created_ts REAL NOT NULL,
    used_ts REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_web_links_url ON web_links(url);
CREATE INDEX IF NOT EXISTS idx_web_links_used ON web_links(used_ts);
"""

_MAX_ATTEMPTS = 4


class LinkIdExhausted(Exception):
    """Every digest window is taken by other links.

    The 43 base64url characters give only three full windows; the fourth is
    shorter. With sha256 this is extremely unlikely; the caller answers 500
    and overwrites nothing.
    """


def record_from_meta(platform: str, url: str, info: dict) -> dict:
    """Build a store record from the engine response (MediaService.extract_url_meta).

    Track title: the track field when present (Bandcamp repeats the artist
    inside title), else title. Artist: artist, else the channel that uploaded
    the track.
    """
    def _text(key: str) -> str:
        value = (info or {}).get(key)
        return value.strip() if isinstance(value, str) else ""

    channel = _text("channel")
    try:
        duration = int((info or {}).get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0
    return {
        "url": url,
        "platform": platform,
        "title": _text("track") or _text("title"),
        "artist": _text("artist") or channel,
        "channel": channel,
        "duration": duration,
    }


class LinkStore:
    """SQLite store of "identifier -> link URL and track metadata";
    one instance per application process.

    save/get/find_by_url raise on a database failure: the caller (routes in
    web/app.py) catches the error and answers with an error response instead
    of crashing the site. The connection is lazy.
    """

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._db: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    async def _conn(self) -> aiosqlite.Connection:
        async with self._lock:
            if self._db is None:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                db = await aiosqlite.connect(self._path)
                db.row_factory = aiosqlite.Row
                await db.execute("PRAGMA journal_mode=WAL")
                await db.execute("PRAGMA synchronous=NORMAL")
                await db.executescript(_SCHEMA)
                await db.commit()
                self._db = db
            return self._db

    async def aclose(self) -> None:
        async with self._lock:
            if self._db is not None:
                try:
                    await self._db.close()
                finally:
                    self._db = None

    @staticmethod
    def _record(row: aiosqlite.Row) -> dict:
        return {
            "link_id": row["link_id"], "url": row["url"],
            "platform": row["platform"], "title": row["title"],
            "artist": row["artist"], "channel": row["channel"],
            "duration": row["duration"], "created_ts": row["created_ts"],
            "used_ts": row["used_ts"],
        }

    async def _update(self, db: aiosqlite.Connection, link_id: str,
                      record: dict, now: float) -> None:
        async with self._lock:
            await db.execute(
                "UPDATE web_links SET platform=?, title=?, artist=?, channel=?, "
                "duration=?, used_ts=? WHERE link_id=?",
                (record["platform"], record.get("title"), record.get("artist"),
                 record.get("channel"), int(record.get("duration") or 0), now,
                 link_id))
            await db.commit()

    async def save(self, record: dict) -> str:
        """Store a link and return its identifier.

        The same link stored again keeps its identifier and refreshes the
        track metadata. If the identifier of the first attempt belongs to a
        different link, the next window of the same digest is taken (up to
        four attempts); another link's record is never overwritten.
        """
        url = record["url"]
        platform = record["platform"]
        now = time.time()
        db = await self._conn()
        existing = await self.find_by_url(url)
        if existing is not None:
            await self._update(db, existing["link_id"], record, now)
            return existing["link_id"]
        for attempt in range(_MAX_ATTEMPTS):
            candidate = link_id_for(platform, url, attempt)
            if not valid_link_id(candidate):
                break
            try:
                async with self._lock:
                    cur = await db.execute(
                        "INSERT INTO web_links (link_id, url, platform, title, "
                        "artist, channel, duration, created_ts, used_ts) "
                        "VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(link_id) DO NOTHING",
                        (candidate, url, platform, record.get("title"),
                         record.get("artist"), record.get("channel"),
                         int(record.get("duration") or 0), now, now))
                    await db.commit()
            except sqlite3.IntegrityError:
                # a concurrent request stored the same link under a different window
                again = await self.find_by_url(url)
                if again is not None:
                    return again["link_id"]
                continue
            if cur.rowcount == 1:
                return candidate
            row = await self._by_id(db, candidate)
            if row is not None and row["url"] == url:
                return candidate            # stored by a concurrent request
        raise LinkIdExhausted(f"no free id window for a {platform} link")

    async def _by_id(self, db: aiosqlite.Connection, link_id: str):
        async with db.execute("SELECT * FROM web_links WHERE link_id=?",
                              (link_id,)) as cur:
            return await cur.fetchone()

    async def get(self, link_id: str) -> dict | None:
        """Record by identifier; a read counts as use.

        used_ts moves forward, so the record lives another 30 days. A value
        that cannot be an identifier never reaches the database.
        """
        if not valid_link_id(link_id):
            return None
        db = await self._conn()
        row = await self._by_id(db, link_id)
        if row is None:
            return None
        now = time.time()
        async with self._lock:
            await db.execute("UPDATE web_links SET used_ts=? WHERE link_id=?",
                             (now, link_id))
            await db.commit()
        rec = self._record(row)
        rec["used_ts"] = now
        return rec

    async def find_by_url(self, url: str) -> dict | None:
        db = await self._conn()
        async with db.execute("SELECT * FROM web_links WHERE url=?",
                              (url,)) as cur:
            row = await cur.fetchone()
        return self._record(row) if row is not None else None

    async def sweep(self, unused_days: float = UNUSED_DAYS) -> int:
        """Delete records unused for unused_days; return how many were deleted."""
        db = await self._conn()
        cutoff = time.time() - unused_days * 86400
        async with self._lock:
            cur = await db.execute("DELETE FROM web_links WHERE used_ts<?",
                                   (cutoff,))
            await db.commit()
            return cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
