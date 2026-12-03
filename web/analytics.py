"""Local analytics of the web site: SQLite web_events (schema v2) plus
web_visits (bot classification) plus the daily search counter.

Schema v2 added uid/session_key/session_start_ts/search_id/event_uid/src/
is_bot/bot_reason/ts_recv to the events; an old database migrates by
itself: ALTER TABLE ADD COLUMN behind a PRAGMA table_info check, every new
column with a default, old rows stay alive. src='client' marks the events
of the front end (POST /api/events), src='server' marks the server twins
of the funnel (search_done/resolve_open/download_click), which are written
directly, bypassing the allowlist.

Privacy by default: the IP is never stored, only a sha256(ip + daily salt)
hash; the UA only as a sha1 digest (web/bots.py); the raw web_events live
90 days (retention_sweep from the cleanup loop, at most once a day: the
date of the last sweep lives in the tiny meta table), the aggregates stay
forever.

Database file: DATA_DIR/web-events.db (WEB_DATA_DIR overrides it: the
tests move it to tmp). No external services and no CDN pixels.
"""
import asyncio
import hashlib
import json
import logging
import os
import secrets
import time
from bisect import bisect_left
from datetime import datetime, timedelta, timezone
from pathlib import Path

import aiosqlite

log = logging.getLogger("web.analytics")

# Allowlist of client event names (the v2 contract, 23 names). Unknown names
# are dropped silently in /api/events: analytics must never answer 500.
# Server twins (search_done/resolve_open/download_click) are written directly
# with src='server' and do not pass through the allowlist.
EVENT_NAMES = frozenset({
    "page_view", "session_start", "search_start", "search_done",
    "clarify_shown", "clarify_answered", "resolve_open", "verdict_hit",
    "verdict_miss", "play_start", "play_blocked", "share_click", "svc_click",
    "link_open",
    "download_click", "history_clear", "chip_click", "ghost_seen",
    "lang_switch", "theme_switch", "click", "scroll_depth", "session_end",
    "error_client", "web_vitals", "facts_shown", "youtube_click",
    # the player (dock, queue) and the link in the search field
    "dock_play", "dock_pause", "dock_seek", "dock_open_card",
    "track_next", "track_prev", "repeat_mode",
    "queue_open", "queue_close", "queue_pick", "queue_reorder", "queue_delete",
    "link_unsupported", "similar_click", "volume_set",
    # queue: "Yes" puts a track at the front, search through the queue
    "queue_promote", "queue_filter",
    # inner pages over the app and the player on them
    "info_open", "info_close", "reaction_copy",
    "infodock_play", "infodock_resume",
})

MAX_BATCH = 50            # cap on events in one /api/events batch
MAX_BODY_BYTES = 65536    # body cap of /api/events: above it 413 before parsing
RETENTION_DAYS = 90       # TTL of raw web_events and visits (retention_sweep)
FEEDBACK_RETENTION_DAYS = 180   # "Yes" / "Nope" reactions: kept longer, quality is measured by them
_RETENTION_KEY = "last_retention_sweep"  # meta key with the date of the last sweep

# Base table (v1 shape): on an EXISTING database CREATE IF NOT EXISTS is a
# no-op, the fresh columns are added by _migrate below: one final schema for
# old and new databases.
_SCHEMA_BASE = """
CREATE TABLE IF NOT EXISTS web_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    session_id TEXT NOT NULL,
    ip_hash TEXT NOT NULL,
    event TEXT NOT NULL,
    props TEXT
);
"""

# New v2 columns: (name, declaration). Defaults are mandatory: old rows must
# live without an update. src='client' because the old database accumulated
# mostly front-end batches (there were no server twins except resolve).
_NEW_COLUMNS: tuple[tuple[str, str], ...] = (
    ("uid", "TEXT"),
    ("session_key", "TEXT"),
    ("session_start_ts", "INTEGER"),
    ("search_id", "TEXT"),
    ("event_uid", "TEXT"),
    ("src", "TEXT NOT NULL DEFAULT 'client'"),
    ("is_bot", "INTEGER NOT NULL DEFAULT 0"),
    ("bot_reason", "TEXT"),
    ("ts_recv", "REAL"),
)

# web_visits columns that appeared after the first release of the table: the
# same technique as _NEW_COLUMNS (a default is mandatory: old rows live
# without an update). dnt=1: the browser asked not to be tracked (Sec-GPC or
# DNT headers): in this mode the front end sends no behaviour events, and the
# visit legitimately keeps only server ones (and "Yes" / "Nope" reactions,
# they always go through).
_VISIT_NEW_COLUMNS: tuple[tuple[str, str], ...] = (
    ("dnt", "INTEGER DEFAULT 0"),
)

# Marker of the nightly labelling in web/insights.py ("no client events").
REASON_NO_EVENTS = "behavior:no_events"

# Runs AFTER _migrate: indexes on the new columns cannot be created before the
# columns exist (old database).
_SCHEMA_V2 = """
CREATE INDEX IF NOT EXISTS idx_web_events_ts ON web_events(ts);
CREATE INDEX IF NOT EXISTS idx_web_events_event_ts ON web_events(event, ts);
CREATE INDEX IF NOT EXISTS idx_web_events_uid_ts ON web_events(uid, ts);
CREATE INDEX IF NOT EXISTS idx_web_events_session_key_ts
    ON web_events(session_key, ts);
CREATE TABLE IF NOT EXISTS web_visits (
    sid TEXT PRIMARY KEY,
    first_seen REAL,
    last_seen REAL,
    ip_day_hash TEXT,
    ua_digest TEXT,
    ua_class TEXT DEFAULT 'unknown',
    is_bot INTEGER DEFAULT 0,
    bot_reason TEXT,
    events INTEGER DEFAULT 0,
    dnt INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    val TEXT
);
-- Дневной счётчик поиска (глобальный бюджет web, задача «Глобальный бюджет»):
-- web-поиски НЕ ходят через общий usage-счётчик движка (его инкрементит только
-- bot/handler.py), поэтому свой, с тем же форматом дня UTC.
CREATE TABLE IF NOT EXISTS web_search_usage (
    day TEXT PRIMARY KEY,
    searches INTEGER NOT NULL DEFAULT 0
);
-- Реакции «То / Не то», привязанные к поиску (web/feedback.py):
-- один поиск + один трек = одна строка, повторный клик меняет вердикт.
-- Только идентификаторы, без текста запроса; чистка сырых событий её не
-- трогает. Индекс по search_id нужен и для сверки реакции с её поиском.
CREATE INDEX IF NOT EXISTS idx_web_events_search_id ON web_events(search_id);
CREATE TABLE IF NOT EXISTS web_feedback (
    ts REAL NOT NULL,
    search_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    video_id TEXT NOT NULL,
    intent TEXT,
    verdict TEXT NOT NULL,
    chain_pos INTEGER,
    lang TEXT,
    trace_id TEXT,
    PRIMARY KEY (search_id, video_id)
);
CREATE INDEX IF NOT EXISTS idx_web_feedback_verdict_ts ON web_feedback(verdict, ts);
"""

_SALT_FILE = "web-events.salt"


def _utc_today() -> str:
    """UTC day in ISO form, like the usage counters in services/store.py."""
    return datetime.now(timezone.utc).date().isoformat()


def load_or_create_salt(data_dir) -> str:
    """Salt of the IP hash: the WEB_SALT variable, else a file in DATA_DIR, else a
    random one (saved to the file too). Never logged and never exposed: only hashes."""
    env_salt = os.getenv("WEB_SALT", "").strip()
    if env_salt:
        return env_salt
    path = Path(data_dir) / _SALT_FILE
    try:
        if path.exists():
            saved = path.read_text(encoding="utf-8").strip()
            if saved:
                return saved
        path.parent.mkdir(parents=True, exist_ok=True)
        fresh = secrets.token_hex(32)
        path.write_text(fresh, encoding="utf-8")
        return fresh
    except OSError:
        # file system unavailable: the salt lives for the process (hashes do not
        # match across restarts, but analytics works)
        return secrets.token_hex(32)


def _load_props(blob) -> dict:
    if not blob:
        return {}
    try:
        value = json.loads(blob)
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


class WebEventsDB:
    """SQLite store of web_events (v2) plus web_visits plus the daily search counter.

    One connection per process (aiosqlite drives it in its own thread),
    opened lazily on first use: a start without a write creates no file.
    """

    def __init__(self, db_path, salt: str):
        self._path = Path(db_path)
        self._salt = salt
        self._conn: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    # ---------- connection and migration ----------

    async def _db(self) -> aiosqlite.Connection:
        if self._conn is None:
            async with self._lock:
                if self._conn is None:
                    self._path.parent.mkdir(parents=True, exist_ok=True)
                    conn = await aiosqlite.connect(self._path)
                    await conn.execute("PRAGMA journal_mode=WAL")
                    await conn.executescript(_SCHEMA_BASE)
                    await self._migrate(conn)
                    await conn.executescript(_SCHEMA_V2)
                    await conn.commit()
                    self._conn = conn
        return self._conn

    async def _migrate(self, conn: aiosqlite.Connection) -> None:
        """Adds the v2 columns on an old database (behind a PRAGMA table_info check);
        on a fresh database it is a no-op: the base table was created without them."""
        async with conn.execute("PRAGMA table_info(web_events)") as cur:
            existing = {row[1] for row in await cur.fetchall()}
        for name, decl in _NEW_COLUMNS:
            if name not in existing:
                await conn.execute(
                    f"ALTER TABLE web_events ADD COLUMN {name} {decl}")
        # _SCHEMA_V2 creates web_visits after this migration: on an old
        # database the table exists and the column is added here, on a fresh
        # one _SCHEMA_V2 creates it together with the column.
        async with conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name='web_visits'") as cur:
            has_visits = await cur.fetchone() is not None
        if has_visits:
            async with conn.execute("PRAGMA table_info(web_visits)") as cur:
                visit_cols = {row[1] for row in await cur.fetchall()}
            for name, decl in _VISIT_NEW_COLUMNS:
                if name not in visit_cols:
                    await conn.execute(
                        f"ALTER TABLE web_visits ADD COLUMN {name} {decl}")

    async def aclose(self) -> None:
        if self._conn is not None:
            try:
                await self._conn.close()
            except Exception:
                pass
            self._conn = None

    # ---------- IP hash ----------

    def ip_hash(self, ip: str) -> str:
        """sha256(ip + daily salt): the IP itself is stored nowhere."""
        return hashlib.sha256(
            f"{self._salt}:{_utc_today()}:{ip}".encode("utf-8")).hexdigest()

    # ---------- events and visits ----------

    async def insert_events(self, rows: list[tuple],
                            visit: dict | None = None) -> int:
        """Batch insert of v2 events: one transaction per batch.

        rows: [(ts, session_id, ip_hash, event, props_json, uid, session_key,
                session_start_ts, search_id, event_uid, src, is_bot,
                bot_reason, ts_recv), ...].
        visit (the classification from app.py, web/bots.py): the first visit
        is an INSERT of a web_visits row, every batch moves last_seen forward
        and adds events+len(rows). visit["dnt"] (the browser asked not to be
        tracked) is a sticky flag; with it the nightly "no client events"
        marker is lifted and never set again (web/insights.py); the events
        of such a visit do not go to GA4.

        The "no client events" marker (behavior:no_events) is lifted for an
        ordinary visit as soon as behaviour events arrive from it. A single
        "Yes" / "Nope" reaction does not lift the marker (they are sent
        without telemetry too). The nightly labelling then looks at the
        visit again: it marks machine-like intervals separately.
        """
        if not rows:
            return 0
        db = await self._db()
        await db.executemany(
            "INSERT INTO web_events (ts, session_id, ip_hash, event, props, "
            "uid, session_key, session_start_ts, search_id, event_uid, src, "
            "is_bot, bot_reason, ts_recv) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        if visit is not None:
            now = max(r[0] for r in rows)
            dnt = 1 if visit.get("dnt") else 0
            from web.feedback import EVENTS as _VERDICT_EVENTS
            behaves = any(len(r) > 10 and r[10] == "client"
                          and r[3] not in _VERDICT_EVENTS for r in rows)
            lift = 1 if (dnt or behaves) else 0
            await db.execute(
                "INSERT INTO web_visits (sid, first_seen, last_seen, "
                "ip_day_hash, ua_digest, ua_class, is_bot, bot_reason, events, "
                "dnt) VALUES (?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(sid) DO UPDATE SET "
                "last_seen=MAX(last_seen, excluded.last_seen), "
                "events=events+excluded.events, "
                "dnt=MAX(COALESCE(dnt,0), excluded.dnt), "
                # lift: the browser asked not to be tracked or sent behaviour
                # events
                "is_bot=CASE WHEN ?=1 AND web_visits.bot_reason=? "
                "THEN 0 ELSE web_visits.is_bot END, "
                "bot_reason=CASE WHEN ?=1 AND web_visits.bot_reason=? "
                "THEN NULL ELSE web_visits.bot_reason END",
                (visit.get("sid"), visit.get("first_seen", now), now,
                 visit.get("ip_day_hash"), visit.get("ua_digest"),
                 visit.get("ua_class", "unknown"),
                 1 if visit.get("is_bot") else 0,
                 visit.get("bot_reason"), len(rows), dnt,
                 lift, REASON_NO_EVENTS, lift, REASON_NO_EVENTS))
            if lift:
                cur = await db.execute(
                    "UPDATE web_events SET is_bot=0, bot_reason=NULL "
                    "WHERE session_id=? AND bot_reason=?",
                    (visit.get("sid"), REASON_NO_EVENTS))
                if cur.rowcount:
                    log.info("visit bot mark %r lifted: the visitor asks not "
                             "to be tracked or sent behaviour events "
                             "(%d event(s))", REASON_NO_EVENTS, cur.rowcount)
        await db.commit()
        return len(rows)

    # ---------- retention (TTL of raw events) ----------

    async def retention_sweep(self, days: int = RETENTION_DAYS) -> int:
        """Deletes web_events older than days and truncates the WAL. No aggregates
        here, only raw rows."""
        db = await self._db()
        now = time.time()
        cur = await db.execute(
            "DELETE FROM web_events WHERE ts < ?", (now - days * 86400,))
        removed = cur.rowcount or 0
        # visits with the daily IP hash and the UA digest, and reactions: guest
        # pseudonymous identifiers are not stored forever
        cur = await db.execute(
            "DELETE FROM web_visits WHERE last_seen < ?", (now - days * 86400,))
        visits = cur.rowcount or 0
        cur = await db.execute(
            "DELETE FROM web_feedback WHERE ts < ?",
            (now - FEEDBACK_RETENTION_DAYS * 86400,))
        verdicts = cur.rowcount or 0
        await db.commit()
        await db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        if removed or visits or verdicts:
            log.info("retention sweep removed %d event(s) older than %dd, "
                     "%d visit(s), %d verdict(s) older than %dd",
                     removed, days, visits, verdicts, FEEDBACK_RETENTION_DAYS)
        return removed

    async def maybe_retention(self, days: int = RETENTION_DAYS) -> int | None:
        """The sweep runs at most once a day (the date lives in meta): the cleanup
        loop calls it often, the real work happens once a day. None = already
        swept today (or no database yet: the file is not created for meta alone)."""
        if not self._path.exists():
            return None
        today = _utc_today()
        db = await self._db()
        async with db.execute(
                "SELECT val FROM meta WHERE key=?", (_RETENTION_KEY,)) as cur:
            row = await cur.fetchone()
        if row is not None and row[0] == today:
            return None
        removed = await self.retention_sweep(days)
        await db.execute(
            "INSERT INTO meta (key, val) VALUES (?,?) "
            "ON CONFLICT(key) DO UPDATE SET val=excluded.val",
            (_RETENTION_KEY, today))
        await db.commit()
        return removed

    # ---------- daily search counter (the web budget) ----------

    async def searches_today(self) -> int:
        db = await self._db()
        async with db.execute(
                "SELECT searches FROM web_search_usage WHERE day=?",
                (_utc_today(),)) as cur:
            row = await cur.fetchone()
        return row[0] if row else 0

    async def incr_searches(self) -> None:
        db = await self._db()
        await db.execute(
            "INSERT INTO web_search_usage (day, searches) VALUES (?, 1) "
            "ON CONFLICT(day) DO UPDATE SET searches = searches + 1",
            (_utc_today(),))
        await db.commit()

    # ---------- "Yes" / "Nope" reactions (web/feedback.py) ----------

    async def search_twin(self, search_id: str) -> tuple[str, dict] | None:
        """Server twin of a search (search_done / resolve_open): the session that
        made it and its props. None = the server wrote no such search. A
        reaction of a foreign session does not pass this way."""
        db = await self._db()
        async with db.execute(
                "SELECT session_id, props FROM web_events WHERE search_id=? "
                "AND src='server' AND event IN ('search_done','resolve_open') "
                "ORDER BY ts DESC, id DESC LIMIT 1", (search_id,)) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        return row[0], _load_props(row[1])

    async def record_feedback(self, *, ts: float, search_id: str,
                              session_id: str, video_id: str, verdict: str,
                              intent: str | None = None,
                              chain_pos: int | None = None,
                              lang: str | None = None,
                              trace_id: str | None = None) -> None:
        """Write a reaction: (search, track) is unique, a repeat changes the verdict
        and the time; an empty intent and chain_pos of a new click do not erase the old ones."""
        db = await self._db()
        await db.execute(
            "INSERT INTO web_feedback (ts, search_id, session_id, video_id, "
            "intent, verdict, chain_pos, lang, trace_id) VALUES (?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(search_id, video_id) DO UPDATE SET "
            "verdict=excluded.verdict, "
            "chain_pos=COALESCE(excluded.chain_pos, web_feedback.chain_pos), "
            "ts=excluded.ts, lang=excluded.lang, "
            "intent=COALESCE(excluded.intent, web_feedback.intent)",
            (ts, search_id, session_id, video_id, intent, verdict,
             chain_pos, lang, trace_id))
        await db.commit()


# ---------- "Numbers": the summary behind /api/insights ----------

# The person and the session of every event are resolved by _Identity (below);
# the human numbers use non-bot rows only.
_HUMAN_SQL = "COALESCE(is_bot,0)=0"

# How far in time an event without a session key (a server twin, a reaction
# without identifiers) looks for a client event of its visit to join its
# session. The request that produced the twin comes from the same tab that
# sends events within seconds around it; further away the visit lived
# without them (or the client clock has drifted far), and the twin forms
# its own session by sid.
SESSION_LINK_SEC = 6 * 3600


def _pct(sorted_values: list, q: float) -> float | None:
    """Percentile of a sorted list (linear interpolation); None on an empty window."""
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    pos = (len(sorted_values) - 1) * q
    low = int(pos)
    high = min(low + 1, len(sorted_values) - 1)
    frac = pos - low
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * frac


def _r1(value) -> float | None:
    return round(float(value), 1) if isinstance(value, (int, float)) else None


def _r3(value) -> float | None:
    return round(float(value), 3) if isinstance(value, (int, float)) else None


def _num(value) -> float | None:
    """A number from props or None (bool is not a number)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


class _Identity:
    """The person and the session of every event of "Numbers": one for all figures.

    The person is the uid of the event: the msm_puid cookie from the client
    envelope or from the request that wrote the server twin
    (web/app.py::_visitor_uid). An event without a uid (a browser reaction
    under "do not track") or with the uid=sid fallback (the twin of the
    first request, before cookies existed) inherits the visitor cookie when
    any event of the same visit (msm_sid) has it; without that, the sid.

    The session is the session_key of client events (the key lives in the
    browser tab). A server twin has no key, so an event without one belongs
    to the session of the closest in time client event of the same visit,
    but not further than SESSION_LINK_SEC. Without such an event, its own
    session by sid: this is what a browser under "do not track" looks like,
    with twins and reactions only. Keys of the two kinds never mix: a
    session is a pair ("key", tab key) or ("sid", msm_sid)."""

    def __init__(self) -> None:
        self._uid_of_sid: dict[str, str] = {}
        self._keyed: dict[str, list[tuple[float, str]]] = {}

    async def load(self, conn, since: float) -> None:
        """since: where to take client events with a key from: a linking window
        before the start of the figures window, so an event near its start finds its session."""
        # visit -> visitor cookie; a real cookie beats the sid fallback, of
        # several: the one with more events (on a tie: the greater one)
        best: dict[str, tuple[bool, int, str]] = {}
        async with conn.execute(
                "SELECT session_id, uid, COUNT(*) FROM web_events "
                f"WHERE {_HUMAN_SQL} AND COALESCE(uid,'')<>'' "
                "GROUP BY session_id, uid") as cur:
            for sid, uid, n in await cur.fetchall():
                rank = (uid != sid, n, uid)
                if sid not in best or rank > best[sid]:
                    best[sid] = rank
        self._uid_of_sid = {sid: rank[2] for sid, rank in best.items()}

        keyed = self._keyed
        async with conn.execute(
                "SELECT session_id, ts, session_key FROM web_events "
                f"WHERE {_HUMAN_SQL} AND ts>=? AND src='client' "
                "AND COALESCE(session_key,'')<>''", (since,)) as cur:
            for sid, ts, skey in await cur.fetchall():
                keyed.setdefault(sid, []).append((ts, skey))
        for stamps in keyed.values():
            stamps.sort()

    def person(self, uid, sid: str) -> str:
        if uid and uid != sid:
            return uid
        return self._uid_of_sid.get(sid) or sid

    def session(self, sid: str, skey, ts: float) -> tuple:
        if skey:
            return ("key", skey)
        stamps = self._keyed.get(sid)
        if stamps:
            at = bisect_left(stamps, (ts,))
            near = None          # (distance, key): neighbours left and right
            for i in (at - 1, at):
                if 0 <= i < len(stamps):
                    gap = abs(stamps[i][0] - ts)
                    if gap <= SESSION_LINK_SEC and (near is None or gap < near[0]):
                        near = (gap, stamps[i][1])
            if near is not None:
                return ("key", near[1])
        return ("sid", sid)


async def insights_data(db: "WebEventsDB") -> dict:
    """Product figures behind the operator's /insights page (the "Numbers"
    dashboard). All windows are parameterized from now; people and sessions come
    from _Identity, non-bot visits only.
    Click grid 24x16: the front end sends x/y already normalized to 0..1 (app.js),
    bucket = floor(x*24) x floor(y*16); raw pixels (x>1 with valid w/h) are
    normalized in place."""
    conn = await db._db()
    now = time.time()
    today = datetime.now(timezone.utc).date()
    today_iso = today.isoformat()
    yesterday_iso = (today - timedelta(days=1)).isoformat()
    today_start = datetime(today.year, today.month, today.day,
                           tzinfo=timezone.utc).timestamp()
    w30, w7, w24 = now - 30 * 86400, now - 7 * 86400, now - 86400

    async def q(sql: str, params=()) -> list:
        async with conn.execute(sql, params) as cur:
            return await cur.fetchall()

    # --- identity: who did each event of the window and in which session ---
    ident = _Identity()
    await ident.load(conn, w7 - SESSION_LINK_SEC)

    # --- the 7 day window in one pass: people, sessions, funnel, durations ---
    dau: dict[str, set] = {}            # day -> people
    persons7: set = set()
    sessions7: set = set()
    sessions24: set = set()
    searches24: dict[tuple, int] = {}  # session -> searches in 24 h
    span: dict[tuple, list[float]] = {}  # session -> [first, last]
    dur_by_sess: dict[tuple, float] = {}
    entry_by_sess: dict[tuple, str] = {}
    entry_first: dict[tuple, float] = {}
    max_v: dict[tuple, float] = {}
    searched: set = set()
    hits: set = set()
    shared: set = set()
    # props are needed by three events; for the rest the column is empty, to avoid carrying texts
    async with conn.execute(
            "SELECT ts, session_id, uid, session_key, event, "
            "CASE WHEN event IN ('session_end','session_start','scroll_depth') "
            "THEN props END FROM web_events "
            f"WHERE {_HUMAN_SQL} AND ts>=?", (w7,)) as cur:
        window = await cur.fetchall()
    for ts, sid, uid, skey, event, props_json in window:
        who = ident.person(uid, sid)
        sess = ident.session(sid, skey, ts)
        persons7.add(who)
        sessions7.add(sess)
        if ts >= today_start - 6 * 86400:
            day = datetime.fromtimestamp(int(ts), timezone.utc).date().isoformat()
            dau.setdefault(day, set()).add(who)
        if ts >= w24:
            sessions24.add(sess)
            if event == "search_done":
                searches24[sess] = searches24.get(sess, 0) + 1
        bounds = span.get(sess)
        if bounds is None:
            span[sess] = [ts, ts]
        else:
            if ts < bounds[0]:
                bounds[0] = ts
            if ts > bounds[1]:
                bounds[1] = ts
        if event == "search_done":
            searched.add(sess)
        elif event == "verdict_hit":
            hits.add(sess)
        elif event == "share_click":
            shared.add(sess)
        elif event == "session_end":
            v = _num(_load_props(props_json).get("duration_sec"))
            if v is not None and v > 0:
                dur_by_sess[sess] = max(dur_by_sess.get(sess, 0.0), v)
        elif event == "session_start":
            entry = _load_props(props_json).get("entry")
            if isinstance(entry, str) and entry.strip():
                if sess not in entry_first or ts < entry_first[sess]:
                    entry_first[sess] = ts
                    entry_by_sess[sess] = entry.strip()
        elif event == "scroll_depth":
            v = _num(_load_props(props_json).get("v"))
            if v is not None and v >= 0:
                max_v[sess] = max(max_v.get(sess, 0.0), v)

    # --- people: DAU/WAU/MAU plus new and returning over 7 days ---
    # the DAU window is 7 UTC calendar days including today
    dau_map = {day: len(who) for day, who in dau.items()}
    dau_avg7 = round(sum(dau_map.values()) / 7, 1) if dau_map else 0.0
    wau = len(persons7)
    # MAU, first visits and activity days reach beyond the 7 day window: there
    # unique (uid, sid) pairs are enough, the person is resolved from them by ident
    mau = len({ident.person(uid, sid) for uid, sid in await q(
        f"SELECT uid, session_id FROM web_events WHERE {_HUMAN_SQL} AND ts>=? "
        f"GROUP BY uid, session_id", (w30,))})
    first_seen: dict = {}
    for uid, sid, ts in await q(
            f"SELECT uid, session_id, MIN(ts) FROM web_events WHERE {_HUMAN_SQL} "
            f"GROUP BY uid, session_id"):
        who = ident.person(uid, sid)
        if who not in first_seen or ts < first_seen[who]:
            first_seen[who] = ts
    new_set = {who for who, ts in first_seen.items() if ts >= w7}
    users = {
        "dau_today": dau_map.get(today_iso, 0),
        "dau_yesterday": dau_map.get(yesterday_iso, 0),
        "dau_avg7": dau_avg7,
        "wau": wau, "mau": mau,
        "new_7d": len(new_set),
        "returning_7d": len(persons7 - new_set),
    }

    # --- retention: the last 7 daily cohorts, D1/D7 ---
    days_by_person: dict[str, set] = {}
    first_day: dict[str, str] = {}
    for uid, sid, d in await q(
            f"SELECT uid, session_id, date(ts,'unixepoch') AS d FROM web_events "
            f"WHERE {_HUMAN_SQL} GROUP BY uid, session_id, d"):
        p = ident.person(uid, sid)
        days_by_person.setdefault(p, set()).add(d)
        if p not in first_day or d < first_day[p]:
            first_day[p] = d
    cohorts: dict[str, list] = {}
    for p, d in first_day.items():
        cohorts.setdefault(d, []).append(p)
    retention = []
    for c in sorted(cohorts)[-7:]:
        members = cohorts[c]
        size = len(members)

        def share(day_iso: str) -> float:
            hit = sum(1 for p in members if day_iso in days_by_person[p])
            return 100.0 * hit / size

        base = datetime.fromisoformat(c)
        d1_day = (base + timedelta(days=1)).date().isoformat()
        d7_day = (base + timedelta(days=7)).date().isoformat()
        retention.append({
            "cohort": c, "size": size,
            "d1": _r1(share(d1_day)),
            "d7": _r1(share(d7_day)) if d7_day <= today_iso else None,
        })

    # --- sessions: 24 h count plus durations and searches per session ---
    durations = []
    for sess, (tmin, tmax) in span.items():
        if sess in dur_by_sess:
            durations.append(dur_by_sess[sess])
        elif tmax - tmin > 0:
            durations.append(tmax - tmin)
    durations.sort()
    searches_per_session = sorted(searches24.values())
    sessions = {
        "count_24h": len(sessions24),
        "dur_median": _r1(_pct(durations, 0.5)),
        "dur_p95": _r1(_pct(durations, 0.95)),
        "searches_per_session_24h": _r1(_pct(searches_per_session, 0.5)),
    }

    # --- 7 day funnel by sessions: visit -> search -> "Yes" -> share ---
    visits = len(sessions7)
    entry_sessions: dict[str, int] = {}
    for entry in entry_by_sess.values():
        entry_sessions[entry] = entry_sessions.get(entry, 0) + 1
    by_entry = []
    for entry, n in sorted(entry_sessions.items(),
                           key=lambda kv: (-kv[1], kv[0])):
        hit_n = sum(1 for skey, e in entry_by_sess.items()
                    if e == entry and skey in hits)
        by_entry.append({"entry": entry, "sessions": n,
                         "hit_rate": _r1(100.0 * hit_n / n)})
    funnel = {
        "steps": [{"step": "visits", "n": visits},
                  {"step": "searched", "n": len(searched)},
                  {"step": "hit", "n": len(hits)},
                  {"step": "shared", "n": len(shared)}],
        "by_entry": by_entry,
    }

    # --- queries (q_norm in props: server twins write it as the front end
    # becomes ready), search languages, devices from vw/vh of page_view/session_start ---
    done_rows = await q(f"SELECT src, props FROM web_events "
                        f"WHERE {_HUMAN_SQL} AND ts>=? AND event='search_done'",
                        (w7,))
    top_q: dict[str, int] = {}
    ghost_q: dict[str, int] = {}
    lang_n: dict[str, int] = {}
    for src, props_json in done_rows:
        props = _load_props(props_json)
        status = props.get("status")
        qn = props.get("q_norm")
        qn = qn.strip() if isinstance(qn, str) else ""
        if status == "ok" and src == "server" and qn:
            top_q[qn] = top_q.get(qn, 0) + 1
        if status == "empty" and qn:
            ghost_q[qn] = ghost_q.get(qn, 0) + 1
        lang = props.get("q_lang")
        if src == "server" and isinstance(lang, str) and lang.strip():
            key = lang.strip()
            lang_n[key] = lang_n.get(key, 0) + 1
    pv_rows = await q(f"SELECT props FROM web_events WHERE {_HUMAN_SQL} "
                      f"AND ts>=? AND event IN ('page_view','session_start')",
                      (w7,))
    dev_n: dict[str, int] = {}
    for (props_json,) in pv_rows:
        props = _load_props(props_json)
        vw, vh = _num(props.get("vw")), _num(props.get("vh"))
        if vw and vh and vw > 0 and vh > 0:
            kind = "desktop" if max(vw, vh) > 1024 else "mobile"
            dev_n[kind] = dev_n.get(kind, 0) + 1

    def dist(counter: dict, key_name: str) -> list:
        total = sum(counter.values())
        return [{key_name: k, "n": n, "share": _r1(100.0 * n / total)}
                for k, n in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))]

    queries = {
        "top_7d": [{"q": t, "n": n} for t, n in
                   sorted(top_q.items(), key=lambda kv: (-kv[1], kv[0]))[:10]],
        "ghost_7d": [{"q": t, "n": n} for t, n in
                     sorted(ghost_q.items(), key=lambda kv: (-kv[1], kv[0]))[:5]],
    }
    langs_devices = {
        "langs": dist(lang_n, "lang"),
        "devices": dist(dev_n, "device"),
    }

    # --- click heatmap: zones plus the shared 24x16 grid ---
    click_rows = await q(f"SELECT props FROM web_events WHERE {_HUMAN_SQL} "
                         f"AND ts>=? AND event='click'", (w7,))
    zone_n: dict[str, int] = {}
    grid = [[0] * 24 for _ in range(16)]
    total_clicks = 0
    for (props_json,) in click_rows:
        props = _load_props(props_json)
        total_clicks += 1
        zone = props.get("zone")
        zone = zone.strip() if isinstance(zone, str) and zone.strip() else "other"
        zone_n[zone] = zone_n.get(zone, 0) + 1
        x, y = _num(props.get("x")), _num(props.get("y"))
        if x is None or y is None or x < 0 or y < 0:
            continue
        if x > 1 or y > 1:
            w, h = _num(props.get("w")), _num(props.get("h"))
            if not (w and h and w > 0 and h > 0 and x <= w and y <= h):
                continue
            x, y = x / w, y / h
        grid[min(15, int(y * 16))][min(23, int(x * 24))] += 1
    heatmap = {
        "zones": [{"zone": z, "n": n} for z, n in
                  sorted(zone_n.items(), key=lambda kv: (-kv[1], kv[0]))],
        "grid": grid,
        "total": total_clicks,
    }

    # --- scroll depth: the maximum v per session (v is a 0..1 share) ---
    depths = sorted(max_v.values())
    scroll = {"p50": _r3(_pct(depths, 0.5)), "p90": _r3(_pct(depths, 0.9))}

    # --- bots over 24 h (visits, not events) ---
    visit_rows = await q("SELECT COALESCE(is_bot,0), COALESCE(bot_reason,'') "
                         "FROM web_visits WHERE last_seen>=?", (w24,))
    bots = humans = 0
    reason_n: dict[str, int] = {}
    for is_bot, reason in visit_rows:
        if is_bot:
            bots += 1
            key = reason or "unknown"
            reason_n[key] = reason_n.get(key, 0) + 1
        else:
            humans += 1
    bot_summary = {
        "bots": bots, "humans": humans,
        "top_reasons": [[r, n] for r, n in
                        sorted(reason_n.items(), key=lambda kv: (-kv[1], kv[0]))[:3]],
    }

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "users": users,
        "retention": retention,
        "sessions": sessions,
        "funnel_7d": funnel,
        "queries": queries,
        "langs_devices": langs_devices,
        "heatmap": heatmap,
        "scroll": scroll,
        "bot_summary_24h": bot_summary,
    }
