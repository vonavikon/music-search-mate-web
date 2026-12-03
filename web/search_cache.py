"""Cache of exact repeats of a search.

Only clean first searches are cached (context and exclude empty; web/app.py
decides, this module is just the storage and the keys): refinements and
miss chains always go the live way. Key = sha256("v" + CACHE_SCHEMA + "|" +
norm(q) + "|" + lang), where norm is NFKC, lower, the Cyrillic yo letter folded
to plain e, whitespace collapsed, trailing punctuation cut (.,!?;: and the
ellipsis). TTL is 30 days (env WEB_SEARCH_CACHE_TTL_DAYS, 0 = everything
expires at once). Cacheable statuses: ok / clarify / pick_list.
degraded is not cached: it reflects the momentary state of the LLM (a
failure, a pause of the daily budget), and the repeat must try again.
blocked and empty are not written either; budget_exhausted answers never
are (the engine degrades on exhaustion, but the field is checked too, just
in case).

The CACHE_SCHEMA version in the key isolates generations of responses.
Without a bump, 30-day ok/clarify entries would mask a new engine for a
month, and clarify questions would freeze on old wording. Old rows are
neither cleaned nor migrated: an old key and a new key are both bare
sha256 hex, so a row of a past generation cannot be told apart in the table;
unreachable entries expire by TTL and are removed by the regular
cleanup.

Storage: a separate file search-cache.db next to web-events.db (same
DATA_DIR/WEB_DATA_DIR), not a table in web-events.db. Reasons:
  - different responsibility: web-events.db is analytics with an IP salt and
    its own WebEventsDB connection, the cache is a functional response store;
  - resetting the cache (debugging, a change of the response format) is
    deleting one file, with no loss of analytics and of the daily budget
    counter;
  - two aiosqlite connections to one file work (WAL) but tie the schemas and
    the cleanup of different entities together for no reason.

The cache never breaks search: get/put swallow their own errors (the worst
case is a miss) and only log them. Privacy: the database holds the
normalized key (a hash); the query text itself is not stored.
"""
import asyncio
import hashlib
import json
import logging
import re
import time
import unicodedata
from pathlib import Path

import aiosqlite

log = logging.getLogger("web.search_cache")

# Version of the KEY schema (not of the table). It is part of the sha256
# material, so a bump makes every older entry unreachable: generations are
# isolated, and earlier ok responses do not mask a new engine for their whole
# TTL. Bump it on any change of the shape or behavior of a cached response.
# Old rows get no separate cleanup: every generation is a bare sha256 hex that
# cannot be told apart in the table, so unreachable entries expire by TTL and
# are removed by the regular cleanup.
CACHE_SCHEMA = 4

DEFAULT_TTL_DAYS = 30.0
# Guards the database against abnormally large responses (3-4 KB is the norm);
# values over 64 KB are not written: caching such a response is pointless.
_MAX_VALUE_BYTES = 65536

_SCHEMA = """
CREATE TABLE IF NOT EXISTS search_cache (
    key TEXT PRIMARY KEY,
    lang TEXT NOT NULL DEFAULT '',
    response_json TEXT NOT NULL,
    created_ts REAL NOT NULL,
    hits INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_search_cache_created ON search_cache(created_ts);
"""

# Statuses worth remembering: ok (card), pick_list (a choice to make),
# clarify (a clarification question: the same input asks again on a repeat,
# which is honest and free). degraded/blocked/empty: see the module docstring.
CACHEABLE_STATUSES = frozenset({"ok", "clarify", "pick_list"})

# SSE stage on a cache hit; localized by the _STAGE_RU_EN dictionary in web/app.py.
STAGE_CACHE_HIT = "Из кеша"

# Trailing punctuation that does not change the meaning of a repeat: periods,
# question marks and ellipses at the end ("enjoy the silence..." == "enjoy the silence").
_STRIP_PUNCT = ".,!?;:…"
_WS_RE = re.compile(r"\s+")


def normalize_query(q: str) -> str:
    """Normalize a query for the cache key.

    NFKC (unifies Unicode forms) -> lower -> the Cyrillic yo letter to plain e
    -> whitespace to single spaces -> trailing punctuation cut (together with
    the inner edge spaces). The order matters: whitespace is collapsed first,
    otherwise "words ." would leave a space after the period is cut.
    """
    s = unicodedata.normalize("NFKC", q or "").lower().replace("ё", "е")
    s = _WS_RE.sub(" ", s).strip()
    return s.strip(_STRIP_PUNCT + " \t")


def cache_key(q: str, lang: str) -> str:
    """sha256("v{CACHE_SCHEMA}|" + norm(q) + "|" + lang).

    The schema version is part of the hash material, so a new engine
    generation (a CACHE_SCHEMA bump) leaves old entries unreachable instead of
    masking new responses for a month. ru and en are separate entries;
    repeats of different surface forms ("Depeche Mode  ENJOY..." and
    "depeche mode enjoy") collapse into one.
    """
    return hashlib.sha256(
        f"v{CACHE_SCHEMA}|{normalize_query(q)}|{lang}".encode("utf-8")).hexdigest()


def is_cacheable_response(resp) -> bool:
    """A response can be written to the cache: status ok/clarify/pick_list and
    not budget_exhausted (an exhausted daily budget is not a search result)."""
    if not isinstance(resp, dict):
        return False
    if resp.get("budget_exhausted"):
        return False
    return resp.get("status") in CACHEABLE_STATUSES


class SearchCache:
    """SQLite storage of search responses; one instance per process.

    The connection is lazy (the first get/put creates the file), as in
    WebEventsDB: a start without requests does not touch the disk. All
    methods swallow exceptions: the cache must never break search.
    """

    def __init__(self, db_path, ttl_days: float = DEFAULT_TTL_DAYS):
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
                        "DELETE FROM search_cache WHERE created_ts < ?",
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

    async def get(self, key: str) -> dict | None:
        """Response by key, or None (miss, TTL expired, DB failure).

        A hit increments hits (the cache usefulness counter). The stored
        response is clean, without the per-request fields (took_ms/remaining/cache).
        """
        try:
            db = await self._db()
            async with db.execute(
                    "SELECT response_json, created_ts FROM search_cache "
                    "WHERE key=?", (key,)) as cur:
                row = await cur.fetchone()
            if row is None:
                return None
            blob, created = row
            if time.time() - float(created) > self._ttl_sec:
                await db.execute("DELETE FROM search_cache WHERE key=?", (key,))
                await db.commit()
                return None
            await db.execute(
                "UPDATE search_cache SET hits = hits + 1 WHERE key=?", (key,))
            await db.commit()
            value = json.loads(blob)
            return value if isinstance(value, dict) else None
        except Exception:
            log.warning("search cache get failed", exc_info=True)
            return None

    async def put(self, key: str, lang: str, resp: dict) -> None:
        """Store a response (an overwrite means a fresh response, hits reset to 0).

        The per-request fields (took_ms/remaining/cache) are not stored: each
        request sets them for itself. Errors are swallowed (the cache must not
        break search).
        """
        clean = {k: v for k, v in (resp or {}).items()
                 if k not in ("took_ms", "remaining", "cache")}
        try:
            blob = json.dumps(clean, ensure_ascii=False)
        except (TypeError, ValueError):
            return
        if len(blob.encode("utf-8")) > _MAX_VALUE_BYTES:
            return
        try:
            db = await self._db()
            await db.execute(
                "INSERT INTO search_cache (key, lang, response_json, created_ts, hits) "
                "VALUES (?,?,?,?,0) "
                "ON CONFLICT(key) DO UPDATE SET lang=excluded.lang, "
                "response_json=excluded.response_json, "
                "created_ts=excluded.created_ts, hits=0",
                (key, lang or "", blob, time.time()))
            await db.commit()
        except Exception:
            log.warning("search cache put failed", exc_info=True)

    async def delete(self, key: str) -> bool:
        """Delete an entry (a Nope reaction to the response of that search):
        a bad response must not live in the cache for 30 days. True means the
        entry existed. The caller validates the key (web/feedback.py: only the
        key from the server twin of its own search). Errors are swallowed."""
        try:
            db = await self._db()
            cur = await db.execute("DELETE FROM search_cache WHERE key=?", (key,))
            await db.commit()
            return bool(cur.rowcount)
        except Exception:
            log.warning("search cache delete failed", exc_info=True)
            return False
