"""Honeypot traps for scanners and dumb bots: decoy routes that a human
visitor of this site never opens (/wp-login.php, /.env, /phpmyadmin/, ...).
A hit is recorded quietly by IP; the trap response does not give itself
away: an empty 404/403 without a body and without framework signatures,
nothing that invites further probing (no 200, no forms, no links).

Storage: its own honeypot.db file in DATA_DIR (WEB_DATA_DIR overrides it,
as in web/app.py), not a table in web-events.db. Reasons: analytics
cleanups (90 day retention, database rebuilds) must not erase the trap
memory, and trap cleanups must not touch the raw analytics data; a
separate file can also be backed up and vacuumed on its own. One schema:
honeypot_hits(ip_hash, path, ts).

Privacy as in web/analytics.py: the IP is not stored, only
sha256(salt:UTC-day:ip) with the SAME salt (env WEB_SALT, then the
web-events.salt file, then a random one, load_or_create_salt): one salt
per data directory, the hash rotates daily. is_trapped(ip) walks the
daily hashes of the TTL window (default 30 days, env
WEB_HONEYPOT_TTL_DAYS) and also filters by ts; both conditions are
independent, so a midnight change does not rescue an attacker.

Repeats: a scanner hammers one door with thousands of requests, so rows
with the same ip_hash+path younger than an hour are merged (ts slides
forward) and the table stays small. The TTL sweep of old rows runs in
init().

Wiring (ONE line in web/app.py BEFORE the static mount; a mount at "/"
would serve the traps as files):
    from web import honeypot
    app.include_router(honeypot.router)
The router is self-sufficient: the database opens lazily on first use;
init()/close() are optional (init also runs the TTL sweep; close shuts
the connection down cleanly; call them from the lifespan if you like).

Metrics: web/metrics.py is not changed by this module; the hit counter
lives in the module memory, snapshot() returns a dict for a future
export. The traps are not listed in robots.txt/sitemap.xml (the static
files are untouched and nothing links to the decoys).
"""
import asyncio
import hashlib
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import aiosqlite
from fastapi import APIRouter, Request, Response

from config import DATA_DIR
from web.analytics import _utc_today, load_or_create_salt

log = logging.getLogger("web.honeypot")

DEFAULT_TTL_DAYS = 30        # trap memory window, env WEB_HONEYPOT_TTL_DAYS
_DEDUPE_SEC = 3600.0         # repeats of ip+path within an hour are merged
_PATH_MAX = 512              # path length cap in the DB (against junk lengths)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS honeypot_hits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ip_hash TEXT NOT NULL,
    path TEXT NOT NULL,
    ts REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_honeypot_hits_ip_ts
    ON honeypot_hits(ip_hash, ts);
"""

# Traps: (path template, status, methods). The scanner classics
# (/wp-admin/, /wp-login.php, /.env, /admin/config.php, /phpmyadmin/) plus
# two of our own: /.git/config (a leaked repository) and /xmlrpc.php
# (WordPress pingback brute force). The statuses are plausible and dull:
# 404 "nothing here" for files, 403 "closed" for directories; empty body.
# {rest:path} covers deep scanner paths (/phpmyadmin/index.php).
_TRAPS: tuple[tuple[str, int, tuple[str, ...]], ...] = (
    ("/wp-login.php", 404, ("GET", "POST")),
    ("/wp-admin/", 403, ("GET",)),
    ("/wp-admin/{rest:path}", 403, ("GET",)),
    ("/.env", 404, ("GET",)),
    ("/admin/config.php", 404, ("GET",)),
    ("/phpmyadmin/", 403, ("GET",)),
    ("/phpmyadmin/{rest:path}", 403, ("GET",)),
    ("/.git/config", 404, ("GET",)),
    ("/xmlrpc.php", 403, ("GET", "POST")),
)

# ---------- module singleton state ----------

_conn: aiosqlite.Connection | None = None
_salt: str | None = None
_dir: Path | None = None
_lock: asyncio.Lock = asyncio.Lock()

# in-memory counters (snapshot): every trap request, not DB rows
_hits_total = 0
_hits_by_path: dict[str, int] = {}


def ttl_days() -> int:
    """Trap memory window in days (env WEB_HONEYPOT_TTL_DAYS, default 30);
    0 = remember nothing (the trap answers but does not flag)."""
    raw = os.getenv("WEB_HONEYPOT_TTL_DAYS", "").strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return DEFAULT_TTL_DAYS


def _data_dir() -> Path:
    """Data directory as in web/app.py: WEB_DATA_DIR over DATA_DIR."""
    return _dir or Path(os.getenv("WEB_DATA_DIR") or DATA_DIR)


def trusted_ips() -> frozenset:
    """Addresses for which the trap never fires (env WEB_HONEYPOT_TRUSTED_IPS,
    comma-separated). Own addresses are not flagged."""
    raw = os.getenv("WEB_HONEYPOT_TRUSTED_IPS", "")
    return frozenset(part.strip() for part in raw.split(",") if part.strip())


def _ip_hash(salt: str, day_iso: str, ip: str) -> str:
    """sha256(salt:UTC-day:ip), the ip_hash formula of web/analytics.py."""
    return hashlib.sha256(
        f"{salt}:{day_iso}:{ip}".encode("utf-8")).hexdigest()


_TRUSTED_PROXIES_DEFAULT = "127.0.0.1,::1"


def _client_ip(request: Request) -> str:
    """Client IP for the trap record: the shared algorithm of web/netutil.py
    (rightmost untrusted XFF entry; a peer outside the trusted proxies means
    XFF is ignored). Importing netutil here does not create an import cycle."""
    from web import netutil
    peer = request.client.host if request.client else "unknown"
    trusted = netutil.TrustedProxies(
        os.getenv("WEB_TRUSTED_PROXIES", _TRUSTED_PROXIES_DEFAULT))
    return netutil.client_ip(
        peer, request.headers.get("x-forwarded-for", ""), trusted)


async def _db() -> tuple[aiosqlite.Connection, str]:
    """(connection, salt), lazily: the first request opens honeypot.db,
    creates the schema and takes the salt by the same mechanism as the
    analytics."""
    global _conn, _salt
    if _conn is None or _salt is None:
        async with _lock:
            if _conn is None or _salt is None:
                d = _data_dir()
                d.mkdir(parents=True, exist_ok=True)
                salt = _salt or load_or_create_salt(d)
                conn = await aiosqlite.connect(d / "honeypot.db")
                await conn.execute("PRAGMA journal_mode=WAL")
                await conn.executescript(_SCHEMA)
                await conn.commit()
                _conn, _salt = conn, salt
    return _conn, _salt


# ---------- module API ----------

async def init(data_dir=None) -> int:
    """Open the database (if not open yet), create the schema, sweep the rows
    older than the TTL. Returns the number of removed rows. Idempotent: it
    runs lazily from record_hit/is_trapped and explicitly from the lifespan.
    data_dir overrides the directory (tests)."""
    global _dir
    if data_dir is not None:
        _dir = Path(data_dir)
    conn, _ = await _db()
    ttl = ttl_days()
    cur = await conn.execute(
        "DELETE FROM honeypot_hits WHERE ts < ?",
        (time.time() - ttl * 86400,))
    removed = cur.rowcount or 0
    await conn.commit()
    if removed:
        log.info("honeypot TTL sweep removed %d row(s) older than %dd",
                 removed, ttl)
    return removed


async def close() -> None:
    """Close the connection and reset the singleton (the salt is read again
    by the next init; the salt file lives in the data directory)."""
    global _conn, _salt, _dir
    if _conn is not None:
        try:
            await _conn.close()
        except Exception:
            pass
    _conn, _salt, _dir = None, None, None


async def record_hit(ip: str, path: str) -> None:
    """Remember a trap hit by IP (path: which trap). The counter grows on
    every request; in the database, repeats of ip+path within an hour are
    merged (ts slides). TTL=0: nothing is written at all (the trap answers
    but does not flag). A write failure must not break the trap response."""
    global _hits_total
    path = (path or "")[:_PATH_MAX]
    _hits_total += 1
    _hits_by_path[path] = _hits_by_path.get(path, 0) + 1
    if ttl_days() <= 0:
        return
    try:
        conn, salt = await _db()
        h = _ip_hash(salt, _utc_today(), ip)
        now = time.time()
        async with conn.execute(
                "SELECT 1 FROM honeypot_hits WHERE ip_hash=? AND path=? "
                "AND ts>=? LIMIT 1", (h, path, now - _DEDUPE_SEC)) as cur:
            dup = await cur.fetchone()
        if dup is not None:
            await conn.execute(
                "UPDATE honeypot_hits SET ts=? WHERE ip_hash=? AND path=?",
                (now, h, path))
        else:
            await conn.execute(
                "INSERT INTO honeypot_hits (ip_hash, path, ts) "
                "VALUES (?,?,?)", (h, path, now))
        await conn.commit()
    except Exception:
        log.exception("honeypot record failed (%s)", path)


async def is_trapped(ip: str) -> bool:
    """Whether the IP hit a trap during the last ttl_days() days (env
    WEB_HONEYPOT_TTL_DAYS, default 30). The daily hash rotation means every
    daily hash of the window is checked plus the ts filter; neither a
    midnight change nor a forged old day helps an attacker."""
    ttl = ttl_days()
    if ttl <= 0 or not ip or ip in trusted_ips():
        return False
    conn, salt = await _db()
    today = datetime.now(timezone.utc).date()
    hashes = [_ip_hash(salt, (today - timedelta(days=i)).isoformat(), ip)
              for i in range(ttl)]
    placeholders = ",".join("?" * len(hashes))
    async with conn.execute(
            f"SELECT 1 FROM honeypot_hits WHERE ip_hash IN ({placeholders}) "
            f"AND ts >= ? LIMIT 1",
            (*hashes, time.time() - ttl * 86400)) as cur:
        row = await cur.fetchone()
    return row is not None


def snapshot() -> dict:
    """In-memory trap counters for a future export (wired separately in
    web/metrics.py): hits_total plus the breakdown by path."""
    return {"hits_total": _hits_total,
            "by_path": dict(sorted(_hits_by_path.items()))}


def _reset() -> None:
    """Tests only: reset the singleton state and the counters (the tests
    close the open connection themselves through close(); the lock is
    recreated: an asyncio.Lock binds to its first loop and does not survive
    a new one)."""
    global _conn, _salt, _dir, _lock, _hits_total, _hits_by_path
    _conn, _salt, _dir = None, None, None
    _lock = asyncio.Lock()
    _hits_total = 0
    _hits_by_path = {}


# ---------- router (wiring: app.include_router(router)) ----------

async def _trap_response(request: Request, status_code: int) -> Response:
    """Record the IP and answer with an empty 404/403: no body, no
    content-type, no framework headers: a scanner sees an ordinary error,
    not a trap. A write failure (database unavailable) does not change the
    response: the disguise matters more."""
    try:
        # the label is the route TEMPLATE (for example "/wp-admin/{rest:path}"),
        # not the raw path: catch-all traps have an endless path space, and
        # the msm_honeypot_hits{path} metric must keep a finite cardinality
        if not _foreign_page_probe(request):
            route_tpl = getattr(request.scope.get("route"), "path", None)
            await record_hit(_client_ip(request), route_tpl or request.url.path)
    except Exception:
        log.exception("honeypot handler failed")
    return Response(status_code=status_code)


def _image_probe(request: Request) -> bool:
    """A request that the browser itself issued as an image (dest = image, or
    Accept with image/* only): this is how an <img src> pointing at a decoy
    arrives from a foreign page, and how scanner extensions work too. It is
    not a scanner at the visitor's address: same response, the address is
    not flagged. Scanners send Accept: */* without Sec-Fetch-* headers and
    get flagged."""
    if request.method != "GET":
        return False
    if request.headers.get("sec-fetch-dest", "").strip().lower() == "image":
        return True
    accept = request.headers.get("accept", "").lower()
    return accept.startswith("image/") and "text/html" not in accept


def _foreign_page_probe(request: Request) -> bool:
    """A request that the browser sent on behalf of a foreign page: not only
    an image, but also a script, styles, an iframe, a no-cors fetch, a form
    or a link navigation. A scanner working from the visitor's address does
    not send these headers, so the address is not flagged: otherwise an
    attacker's page would lock the visitor out of the search for the trap
    memory period."""
    if request.headers.get("sec-fetch-site", "").strip().lower() == "cross-site":
        return True
    if request.headers.get("origin"):
        return True
    return _image_probe(request)


router = APIRouter()


def _register_trap(path: str, status_code: int,
                   methods: tuple[str, ...]) -> None:
    async def endpoint(request: Request) -> Response:
        return await _trap_response(request, status_code)
    # include_in_schema=False: the decoys are listed nowhere, not even in dev
    router.add_api_route(path, endpoint, methods=list(methods),
                         include_in_schema=False)


for _path, _status, _methods in _TRAPS:
    _register_trap(_path, _status, _methods)
