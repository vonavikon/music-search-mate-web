"""Tests for the PoW turnstile (web/pow.py + integration in web/app.py).

Unit layer (asyncio.run, as in test_honeypot.py): issuing a challenge and an
honest solution (sha256 with bits=8: env WEB_POW_BITS, the default 17 is too
slow for a test), a wrong nonce and garbage headers, salt reuse, an expired
salt, a salt issued to another IP. Integration layer (pattern of
test_gate.py: httpx ASGITransport + a hand-started lifespan): a tight 429
from /api/search carries the pow field; a request with the solution in
X-Msm-Pow goes through the regular ladder; further requests without the
header are pardoned (no 429); tight 429s from /api/search/stream and
/api/stream carry pow too. WEB_DATA_DIR sends pow.db to tmp (conftest.py),
no network. The miner is honest: brute-force sha256 until the required
number of leading zero BITS.
"""
import asyncio
import hashlib
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

import web.app as web_app
import web.behavior
from web import pow

_BITS_TEST = 8
_DB_FILE = "pow.db"


@pytest.fixture(autouse=True)
def _fresh_pow(monkeypatch):
    """The module is a singleton: state (DB/salts/lock) is reset between
    tests; WEB_POW_BITS=8 everywhere, the default 17 would slow mining down.
    Open connections are closed by the tests themselves: unit flows through
    close() inside asyncio.run, HTTP through the shutdown of the app
    lifespan."""
    monkeypatch.setenv("WEB_POW_BITS", str(_BITS_TEST))
    pow._reset()
    yield
    pow._reset()


def _db_path() -> Path:
    return Path(os.environ["WEB_DATA_DIR"]) / _DB_FILE


def _zero_bits(salt_str: str, nonce) -> int:
    digest = hashlib.sha256(f"{salt_str}:{nonce}".encode()).digest()
    return pow._leading_zero_bits(digest)


def _mine(salt_str: str, need_bits: int) -> str:
    """Nonce (decimal form) with >= need_bits leading zero BITS: at bits=8
    about 128 sha256 iterations on average, milliseconds."""
    nonce = 0
    while _zero_bits(salt_str, nonce) < need_bits:
        nonce += 1
    return str(nonce)


def _failing_nonce(salt_str: str, need_bits: int) -> str:
    """A nonce that certainly does NOT solve the challenge (for negative checks)."""
    nonce = 0
    while _zero_bits(salt_str, nonce) >= need_bits:
        nonce += 1
    return str(nonce)


# ---------- bit counting correctness (BITS, not hex zeros) ----------

def test_leading_zero_bits_counts_bits_not_hex_zeros():
    """0x01 -> 7 zero bits, 0x80 -> 0, a zero digest -> 256: there are no
    hex zeros here, the difficulty counts bits."""
    assert pow._leading_zero_bits(b"\x01" + b"\xff" * 31) == 7
    assert pow._leading_zero_bits(b"\x80" + b"\x00" * 31) == 0
    assert pow._leading_zero_bits(b"\x00" * 32) == 256
    assert pow._leading_zero_bits(b"\x0f" + b"\x11" * 31) == 4


# ---------- unit: issue / verify / pardoned ----------

def test_issue_and_verify_honest_solution():
    """Issue: the salt is 32 hex chars, bits comes from env, max_age = TTL
    (default 300). An honest solution gives verify=True; the pardon is set
    only for the requesting IP."""
    async def flow():
        await pow.init()
        ch = await pow.issue("203.0.113.10")
        assert set(ch) == {"salt", "bits", "max_age"}
        assert ch["bits"] == _BITS_TEST
        assert ch["max_age"] == 300
        assert len(ch["salt"]) == 32
        int(ch["salt"], 16)  # strictly hex
        nonce = _mine(ch["salt"], _BITS_TEST)
        assert await pow.verify("203.0.113.10",
                                f"{ch['salt']}:{nonce}") is True
        assert await pow.pardoned("203.0.113.10") is True
        assert await pow.pardoned("198.51.100.7") is False
        await pow.close()
    asyncio.run(flow())


def test_wrong_nonce_and_garbage_header_rejected():
    """A nonce without the required zero bits gives False; garbage headers
    (no colon, non-hex salt, sign/letters in the nonce, empty) give False
    without touching the DB."""
    async def flow():
        await pow.init()
        ch = await pow.issue("203.0.113.11")
        bad = _failing_nonce(ch["salt"], _BITS_TEST)
        assert await pow.verify("203.0.113.11",
                                f"{ch['salt']}:{bad}") is False
        for header in ("", "только-соль", f"{ch['salt']}",
                       f"{'zz' * 16}:1", f"{ch['salt']}:-1",
                       f"{ch['salt']}:abc", f"{ch['salt']}:1 2",
                       f"{ch['salt']}:1:2"):
            assert await pow.verify("203.0.113.11", header) is False, header
        assert await pow.pardoned("203.0.113.11") is False
        await pow.close()
    asyncio.run(flow())


def test_salt_single_use():
    """The salt is single-use: a second verify with the same solution gives False."""
    async def flow():
        await pow.init()
        ch = await pow.issue("203.0.113.12")
        header = f"{ch['salt']}:{_mine(ch['salt'], _BITS_TEST)}"
        assert await pow.verify("203.0.113.12", header) is True
        assert await pow.verify("203.0.113.12", header) is False
        await pow.close()
    asyncio.run(flow())


def test_expired_salt_rejected():
    """A salt older than WEB_POW_SALT_TTL_SEC (default 300) is rejected even
    with an honest solution (ts shifted in the DB itself, as in
    test_honeypot.py)."""
    state = {}

    async def seed():
        await pow.init()
        ch = await pow.issue("203.0.113.13")
        state["header"] = f"{ch['salt']}:{_mine(ch['salt'], _BITS_TEST)}"
        await pow.close()
    asyncio.run(seed())

    con = sqlite3.connect(_db_path())
    con.execute("UPDATE issued_salts SET ts = ts - 301")
    con.commit()
    con.close()

    async def reflow():
        await pow.init()
        assert await pow.verify("203.0.113.13",
                                state["header"]) is False
        assert await pow.pardoned("203.0.113.13") is False
        await pow.close()
    asyncio.run(reflow())


def test_salt_bound_to_requester_ip():
    """A salt issued to another IP is not accepted; the failed attempt does
    not burn the challenge: the same header later passes from the
    requesting IP."""
    async def flow():
        await pow.init()
        ch = await pow.issue("203.0.113.14")
        header = f"{ch['salt']}:{_mine(ch['salt'], _BITS_TEST)}"
        assert await pow.verify("198.51.100.2", header) is False
        assert await pow.verify("203.0.113.14", header) is True
        await pow.close()
    asyncio.run(flow())


def test_ttl_sweep_on_init():
    """init sweeps expired salts and ended pardons and leaves live ones
    alone (ts/until shifted in the DB between two init calls)."""
    state = {}

    async def seed():
        await pow.init()
        ch = await pow.issue("203.0.113.15")
        state["live_salt"] = ch["salt"]
        state["live_header"] = f"{ch['salt']}:{_mine(ch['salt'], _BITS_TEST)}"
        await pow.issue("203.0.113.15")  # the second salt will be expired
        await pow.close()
    asyncio.run(seed())

    con = sqlite3.connect(_db_path())
    stale = con.execute(
        "SELECT salt FROM issued_salts WHERE salt != ?",
        (state["live_salt"],)).fetchone()[0]
    con.execute("UPDATE issued_salts SET ts = ts - 301 WHERE salt = ?",
                (stale,))
    con.execute(
        "INSERT INTO pardons (ip_hash, until) VALUES ('deadbeef', 1)")
    con.commit()
    con.close()

    async def reflow():
        removed = await pow.init()
        assert removed == 2  # the expired salt + the ended pardon
        assert await pow.verify("203.0.113.15",
                                state["live_header"]) is True
        await pow.close()
    asyncio.run(reflow())


# ---------- integration: a tight 429 carries the challenge, a solution pardons ----------

def _vid(i: int) -> str:
    return f"{i:010d}a"


class FakeMedia:
    """prepare succeeds at once; calls are counted (pattern of test_gate.py)."""

    def __init__(self, path):
        self._path = path
        self.ready: set[str] = set()
        self.calls = 0

    def _audio_path(self, video_id: str):
        return self._path if video_id in self.ready else None

    async def prepare(self, video_id: str):
        if video_id not in self.ready:
            self.calls += 1
            self.ready.add(video_id)
        return self._path

    def touch(self, video_id: str) -> None:
        pass


async def _ok_search(q, context=None, exclude=None, excluded_artist="",
                     excluded_title="", restart_streak=0, session_id="",
                     lang="ru"):
    return {"status": "ok", "confidence": "high", "intent": "mood",
            "question": "", "card": {"video_id": "aaaaaaaaaaa",
                                     "title": "t", "artist": "a"}}


def _env(monkeypatch, tmp_path, **env):
    base = {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
            "LASTFM_API_KEY": "", "WEB_CLEANUP_INTERVAL_SEC": "0",
            "WEB_MEDIA_CACHE_DIR": str(tmp_path / "web-media"),
            "WEB_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_BEHAVIOR_CACHE_TTL": "0"}
    base.update(env)
    for k, v in base.items():
        monkeypatch.setenv(k, v)


@asynccontextmanager
async def _client(monkeypatch, tmp_path, media=None, **env):
    _env(monkeypatch, tmp_path, **env)
    app = web_app.create_app()
    async with app.router.lifespan_context(app):
        if media is not None:
            app.state.media = media
        app.state.pipeline = SimpleNamespace(search=_ok_search)
        async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test") as client:
            yield client, app


def _mark_via_behavior(monkeypatch):
    """Every request is marked: the verdict is tighten (web/behavior.py is
    mocked; inside _tightened the honeypot/behavior checks sit behind the
    pardon/verify step)."""
    async def _tight(events_db, uid=None, ip_hash=None, window_minutes=10):
        return {"action": "tighten", "score": 1.0, "reasons": ["test"]}
    monkeypatch.setattr(web.behavior, "verdict", _tight)


async def test_pow_pardon_on_tight_search(monkeypatch, tmp_path):
    """Full cycle: a tight 429 carries the pow challenge; a wrong solution
    does not pardon; a valid X-Msm-Pow goes through the regular ladder (200
    with WEB_TIGHT_PER_HOUR=1); afterwards the pardon holds without the
    header (no 429 on the second request in a row and later)."""
    _mark_via_behavior(monkeypatch)
    async with _client(monkeypatch, tmp_path,
                       WEB_TIGHT_PER_HOUR="1") as (c, app):
        r1 = await c.get("/api/search", params={"q": "a"})
        assert r1.status_code == 200          # first: the only tight slot
        r2 = await c.get("/api/search", params={"q": "b"})
        assert r2.status_code == 429          # the tight limit is used up
        body = r2.json()
        assert "detail" in body and body["retry_after"] >= 1
        assert set(body["pow"]) == {"salt", "bits", "max_age"}
        assert body["pow"]["bits"] == _BITS_TEST
        assert len(body["pow"]["salt"]) == 32
        assert body["pow"]["max_age"] == 300
        salt = body["pow"]["salt"]

        # wrong solution: no pardon, the salt is not burned
        r_bad = await c.get("/api/search", params={"q": "c"},
                            headers={"X-Msm-Pow":
                                     f"{salt}:{_failing_nonce(salt, _BITS_TEST)}"})
        assert r_bad.status_code == 429

        # valid solution: the regular ladder, the pardon is recorded
        r3 = await c.get("/api/search", params={"q": "d"},
                         headers={"X-Msm-Pow":
                                  f"{salt}:{_mine(salt, _BITS_TEST)}"})
        assert r3.status_code == 200

        # further on without the header: the pardon holds, no tight 429
        r4 = await c.get("/api/search", params={"q": "e"})
        assert r4.status_code == 200
        r5 = await c.get("/api/search", params={"q": "f"})
        assert r5.status_code == 200


async def test_pow_field_in_sse_and_stream_tight_429(monkeypatch, tmp_path):
    """The two other tight 429s carry the challenge too: the SSE search (the
    same tight_ip_limiter, its slot already taken by the stream call) and
    the /api/stream preparation (stream_limited)."""
    _mark_via_behavior(monkeypatch)
    track = tmp_path / "t.m4a"
    track.write_bytes(b"ab" * 2048)
    media = FakeMedia(track)
    async with _client(monkeypatch, tmp_path, media,
                       WEB_TIGHT_PER_HOUR="1") as (c, app):
        r1 = await c.get(f"/api/stream/{_vid(1)}")
        assert r1.status_code == 200 and media.calls == 1  # the tight slot is taken

        r_sse = await c.get("/api/search/stream", params={"q": "x"})
        assert r_sse.status_code == 429      # no cache: the tight limit
        assert set(r_sse.json()["pow"]) == {"salt", "bits", "max_age"}

        r2 = await c.get(f"/api/stream/{_vid(2)}")  # new preparation: tight limit
        assert r2.status_code == 429 and media.calls == 1
        body = r2.json()
        assert set(body["pow"]) == {"salt", "bits", "max_age"}
        assert body["pow"]["bits"] == _BITS_TEST
        # the solution from the stream 429 pardons the search too
        salt = body["pow"]["salt"]
        r3 = await c.get("/api/search", params={"q": "g"},
                         headers={"X-Msm-Pow":
                                  f"{salt}:{_mine(salt, _BITS_TEST)}"})
        assert r3.status_code == 200


async def test_unmarked_client_gets_no_pow_field(monkeypatch, tmp_path):
    """A regular ladder 429 for an unmarked client carries no pow field (the
    challenge is issued only by the tight limit)."""
    async def _ok(events_db, uid=None, ip_hash=None, window_minutes=10):
        return {"action": "ok", "score": 0.0, "reasons": []}
    monkeypatch.setattr(web.behavior, "verdict", _ok)
    async with _client(monkeypatch, tmp_path,
                       WEB_RATE_LIMIT_PER_HOUR="1",
                       WEB_SESSION_RATE_LIMIT_PER_HOUR="100000",
                       WEB_SUBNET_RATE_LIMIT_PER_HOUR="100000") as (c, app):
        assert (await c.get("/api/search", params={"q": "a"})).status_code == 200
        r = await c.get("/api/search", params={"q": "b"})
        assert r.status_code == 429
        assert "pow" not in r.json()
