"""Invisible proof-of-work turnstile for flagged visitors (no captchas, no UI).
A flagged visitor (honeypot trap or behaviour tighten) gets a tight limit;
the 429 carries a puzzle {"salt","bits","max_age"} in its JSON. An honest
browser solves it in a fraction of a second (Web Crypto: sha256 of
"salt:nonce" with >= bits leading zero BITS), repeats the request with
the X-Msm-Pow header "<salt>:<nonce>" and gets a pardon for a day; a bot
without JS or too lazy to solve it stays behind the tight limit.

Storage: its own pow.db file in DATA_DIR (WEB_DATA_DIR overrides it, as
in web/app.py), not a table in web-events.db: analytics cleanups
(retention, database rebuilds) must not erase the pardons, and turnstile
cleanups must not touch the raw analytics data; the same argument as in
web/honeypot.py. Schema: issued_salts(salt, ip_hash, ts, used),
pardons(ip_hash, until).

Privacy as in web/analytics.py: the IP is not stored, only the daily
sha256(salt:UTC-day:ip) with the ANALYTICS salt (load_or_create_salt):
the module keeps no salt of its own. Daily hash rotation: pardoned() and
verify() check the hashes of today and yesterday: a 24 h pardon and a
5 min salt never outlive two daily keys, so a midnight change breaks
nothing.

API: issue(ip) -> dict for the "pow" field of the 429 body; verify(ip,
header) -> bool (marks the salt used and grants or extends the pardon
for WEB_POW_PARDON_HOURS, atomically); pardoned(ip) -> bool;
init(data_dir) (lazy TTL sweep), close(). Any verification error is
False without side effects: the turnstile must not forgive someone
else's decision or break the response (call sites and error handling:
web/app.py, _tightened and _rate_limited).

Environment knobs: WEB_POW_BITS (difficulty, default 17),
WEB_POW_SALT_TTL_SEC (salt lifetime, default 300, also the max_age of the
puzzle), WEB_POW_PARDON_HOURS (pardon period, default 24).
"""
import asyncio
import hashlib
import logging
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import aiosqlite

from config import DATA_DIR
from web.analytics import load_or_create_salt

log = logging.getLogger("web.pow")

DEFAULT_BITS = 17            # leading zero BITS of sha256, env WEB_POW_BITS
DEFAULT_SALT_TTL_SEC = 300   # salt lifetime, env WEB_POW_SALT_TTL_SEC
DEFAULT_PARDON_HOURS = 24.0  # pardon period, env WEB_POW_PARDON_HOURS
_SALT_HEX_LEN = 32           # puzzle salt: secrets.token_hex(16)
_NONCE_MAX_LEN = 64          # length cap of the decimal nonce in the header
_HASH_DAYS = 2               # daily hash window: today + yesterday
_HEX = frozenset("0123456789abcdef")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS issued_salts (
    salt TEXT PRIMARY KEY,
    ip_hash TEXT NOT NULL,
    ts REAL NOT NULL,
    used INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_issued_salts_ts ON issued_salts(ts);
CREATE TABLE IF NOT EXISTS pardons (
    ip_hash TEXT PRIMARY KEY,
    until REAL NOT NULL
);
"""

# ---------- module singleton state ----------

_conn: aiosqlite.Connection | None = None
_salt: str | None = None
_dir: Path | None = None
_lock: asyncio.Lock = asyncio.Lock()



_MAX_OUTSTANDING_SALTS = 10   # cap of live (unused) salts per IP
def bits() -> int:
    """Puzzle difficulty in leading zero BITS of sha256 (env WEB_POW_BITS,
    default 17: a fraction of a second for a browser, 2^17/2 hashes on
    average per request for a hammering bot)."""
    raw = os.getenv("WEB_POW_BITS", "").strip()
    try:
        bits = int(raw)
    except ValueError:
        return DEFAULT_BITS
    return bits if bits > 0 else DEFAULT_BITS


def salt_ttl_sec() -> int:
    """Salt lifetime in seconds (env WEB_POW_SALT_TTL_SEC, default 300):
    this exact number goes into the puzzle as max_age."""
    raw = os.getenv("WEB_POW_SALT_TTL_SEC", "").strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_SALT_TTL_SEC


def pardon_hours() -> float:
    """Pardon period in hours (env WEB_POW_PARDON_HOURS, default 24)."""
    raw = os.getenv("WEB_POW_PARDON_HOURS", "").strip()
    try:
        return max(0.0, float(raw))
    except ValueError:
        return DEFAULT_PARDON_HOURS


def _data_dir() -> Path:
    """Data directory as in web/app.py: WEB_DATA_DIR over DATA_DIR."""
    return _dir or Path(os.getenv("WEB_DATA_DIR") or DATA_DIR)


def _utc_today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _ip_hash(salt: str, day_iso: str, ip: str) -> str:
    """sha256(salt:UTC-day:ip), the ip_hash formula of web/analytics.py
    (the same analytics salt, none of the module's own)."""
    return hashlib.sha256(
        f"{salt}:{day_iso}:{ip}".encode("utf-8")).hexdigest()


def _leading_zero_bits(digest: bytes) -> int:
    """Exact count of the leading zero BITS of a digest (not hex zeros):
    byte 0x01 gives 7, 0x80 gives 0, a zero byte gives 8."""
    count = 0
    for byte in digest:
        if byte:
            return count + 8 - byte.bit_length()
        count += 8
    return count


def _parse_header(header: str) -> tuple[str, str] | None:
    """"<salt>:<nonce>" -> (salt, nonce) or None. The salt is strictly 32
    hex chars (as issue returns it), the nonce is an unsigned decimal
    without spaces, ASCII; everything else is dropped before touching the
    database."""
    s = (header or "").strip()
    salt_str, sep, nonce_str = s.partition(":")
    if not sep:
        return None
    nonce_str = nonce_str.strip()
    if len(salt_str) != _SALT_HEX_LEN or not set(salt_str) <= _HEX:
        return None
    if (not nonce_str.isascii() or not nonce_str.isdigit()
            or len(nonce_str) > _NONCE_MAX_LEN):
        return None
    return salt_str, nonce_str


async def _db() -> tuple[aiosqlite.Connection, str]:
    """(connection, salt), lazily: the first request opens pow.db, creates
    the schema and takes the ANALYTICS salt by the same mechanism as the
    honeypot (load_or_create_salt; the module keeps no salt of its own)."""
    global _conn, _salt
    if _conn is None or _salt is None:
        async with _lock:
            if _conn is None or _salt is None:
                d = _data_dir()
                d.mkdir(parents=True, exist_ok=True)
                salt = _salt or load_or_create_salt(d)
                conn = await aiosqlite.connect(d / "pow.db")
                await conn.execute("PRAGMA journal_mode=WAL")
                await conn.executescript(_SCHEMA)
                await conn.commit()
                _conn, _salt = conn, salt
    return _conn, _salt


def _day_hashes(salt: str, ip: str) -> list[str]:
    """Daily hashes of ip inside the _HASH_DAYS window (today + yesterday):
    neither the salt nor the pardon lives longer, so a midnight change
    breaks no check."""
    today = datetime.now(timezone.utc).date()
    return [_ip_hash(salt, (today - timedelta(days=i)).isoformat(), ip)
            for i in range(_HASH_DAYS)]


# ---------- module API ----------

async def init(data_dir=None) -> int:
    """Open the database (if not open yet), create the schema, sweep the
    expired salts (older than WEB_POW_SALT_TTL_SEC, used or not) and the
    expired pardons. Returns the number of removed rows. Idempotent: it
    runs lazily from issue/verify/pardoned and explicitly from the
    lifespan (next to honeypot.init). data_dir overrides the directory
    (tests)."""
    global _dir
    if data_dir is not None:
        _dir = Path(data_dir)
    conn, _ = await _db()
    now = time.time()
    removed = 0
    async with _lock:
        cur = await conn.execute(
            "DELETE FROM issued_salts WHERE ts < ?",
            (now - salt_ttl_sec(),))
        removed += cur.rowcount or 0
        cur = await conn.execute(
            "DELETE FROM pardons WHERE until <= ?", (now,))
        removed += cur.rowcount or 0
        await conn.commit()
    if removed:
        log.info("pow TTL sweep removed %d row(s)", removed)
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


_STATS = {"issued": 0, "verified": 0, "rejected": 0}


def snapshot() -> dict:
    """Turnstile counters since the process start (for web.metrics): puzzles
    issued / solved (pardon granted) / rejected (wrong answer, expired or
    foreign salt)."""
    return dict(_STATS)


async def issue(ip: str) -> dict:
    """Issue a one-time puzzle for ip: a 32 hex salt (secrets.token_hex),
    difficulty bits(), max_age = salt_ttl_sec(). The salt is written to
    the database with the daily hash of ip, lives exactly its TTL and is
    spent by the first successful verify. This exact dict goes into the
    429 body as the "pow" field."""
    conn, salt = await _db()
    # issue cap per IP: a hammering bot cannot inflate issued_salts; above
    # _MAX_OUTSTANDING_SALTS live salts for this IP no new one is issued
    # (the 429 goes out without the pow field, the limit is spent anyway)
    day_keys = _day_hashes(salt, ip)
    ph = ",".join("?" * len(day_keys))
    async with conn.execute(
            f"SELECT COUNT(*) FROM issued_salts "
            f"WHERE used=0 AND ip_hash IN ({ph})", day_keys) as cur:
        (outstanding,) = await cur.fetchone()
    if outstanding >= _MAX_OUTSTANDING_SALTS:
        return {}
    challenge = secrets.token_hex(16)
    _STATS["issued"] += 1
    async with _lock:
        await conn.execute(
            "INSERT INTO issued_salts (salt, ip_hash, ts, used) "
            "VALUES (?,?,?,0)",
            (challenge, _ip_hash(salt, _utc_today(), ip), time.time()))
        await conn.commit()
    return {"salt": challenge, "bits": bits(), "max_age": salt_ttl_sec()}


async def verify(ip: str, header: str) -> bool:
    """Verify the solution "<salt>:<nonce>" (the X-Msm-Pow header) for ip.

    Valid when sha256(salt + ":" + nonce) has >= bits() leading zero BITS,
    the salt was issued to this ip recently (within salt_ttl_sec()) and
    is not spent yet. Success is ATOMIC: the salt is marked used (an
    UPDATE guarded by used=0 settles the replay race) and the pardon is
    set or extended until now + WEB_POW_PARDON_HOURS on the daily hash of
    the requesting ip. Any error is False without side effects: a broken
    header or a foreign salt burns nothing."""
    parsed = _parse_header(header)
    if parsed is None:
        _STATS["rejected"] += 1
        return False
    salt_str, nonce_str = parsed
    digest = hashlib.sha256(
        f"{salt_str}:{nonce_str}".encode("utf-8")).digest()
    if _leading_zero_bits(digest) < bits():
        _STATS["rejected"] += 1
        return False
    conn, salt = await _db()
    now = time.time()
    async with _lock:
        async with conn.execute(
                "SELECT ip_hash, ts, used FROM issued_salts WHERE salt=?",
                (salt_str,)) as cur:
            row = await cur.fetchone()
        if (row is None or row[2] or now - row[1] > salt_ttl_sec()
                or row[0] not in _day_hashes(salt, ip)):
            _STATS["rejected"] += 1
            return False
        cur = await conn.execute(
            "UPDATE issued_salts SET used=1 WHERE salt=? AND used=0",
            (salt_str,))
        if cur.rowcount != 1:
            _STATS["rejected"] += 1
            return False  # replay: the salt is already spent
        await conn.execute(
            "INSERT INTO pardons (ip_hash, until) VALUES (?,?) "
            "ON CONFLICT(ip_hash) DO UPDATE SET until=excluded.until",
            (_ip_hash(salt, _utc_today(), ip),
             now + pardon_hours() * 3600.0))
        await conn.commit()
    _STATS["verified"] += 1
    return True


async def pardoned(ip: str) -> bool:
    """Whether a pardon of ip is in force now (verify passed recently,
    WEB_POW_PARDON_HOURS). Daily hash rotation: the hashes of today and
    yesterday are checked plus the until filter: a midnight change does
    not cancel a pardon, an expired one does not work."""
    if not ip:
        return False
    conn, salt = await _db()
    hashes = _day_hashes(salt, ip)
    placeholders = ",".join("?" * len(hashes))
    async with conn.execute(
            f"SELECT 1 FROM pardons WHERE ip_hash IN ({placeholders}) "
            f"AND until > ? LIMIT 1", (*hashes, time.time())) as cur:
        row = await cur.fetchone()
    return row is not None


def _reset() -> None:
    """Tests only: reset the singleton state (the tests close the open
    connection themselves through close(); the lock is recreated: an
    asyncio.Lock binds to its first loop and does not survive a new one)."""
    global _conn, _salt, _dir, _lock
    _conn, _salt, _dir = None, None, None
    _lock = asyncio.Lock()
