"""Honeypot traps (web/honeypot.py): the store init/record_hit/is_trapped +
the TTL sweep + the collapse of repeats, the HTTP behaviour of the router on
a mini app (a decoy answers with an empty 404/403 without the framework
signature and remembers the IP; a clean IP is not marked), XFF is taken into
account only from a trusted peer (a mirror of the web/app.py logic). The
database goes to tmp through WEB_DATA_DIR (conftest.py), no network:
everything offline.

The traps do not give themselves away: an empty body, no Server header, not
200: checked here explicitly (a hard rule).
"""
import asyncio
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from web import honeypot

_DB_FILE = "honeypot.db"


@pytest.fixture(autouse=True)
def _fresh_honeypot():
    """The module is a singleton: the state (DB/salt/counters/lock) is reset
    between tests. The tests close the open connections themselves: the unit
    flow through close() inside asyncio.run, HTTP through the shutdown of
    the mini app (otherwise an aiosqlite connection lives in a foreign
    event loop)."""
    honeypot._reset()
    yield
    honeypot._reset()


def _db_path() -> Path:
    return Path(os.environ["WEB_DATA_DIR"]) / _DB_FILE


def _mini_app() -> FastAPI:
    """FastAPI + honeypot.router in one line, as in the app, plus the service
    route /__trapped: is_trapped runs in the SAME event loop as the requests
    (an aiosqlite connection depends on the loop)."""
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await honeypot.init()
        yield
        await honeypot.close()

    app = FastAPI(lifespan=lifespan)
    app.include_router(honeypot.router)

    @app.get("/__trapped")
    async def _trapped(ip: str):
        return {"trapped": await honeypot.is_trapped(ip)}

    return app


# ---------- store: init / record_hit / is_trapped ----------

def test_record_and_is_trapped_roundtrip():
    """A hit is remembered, a foreign IP is clean; close shuts the DB down
    correctly."""
    async def flow():
        await honeypot.init()
        await honeypot.record_hit("203.0.113.10", "/wp-login.php")
        assert await honeypot.is_trapped("203.0.113.10") is True
        assert await honeypot.is_trapped("198.51.100.3") is False
        await honeypot.close()
    asyncio.run(flow())


def test_own_db_file_not_web_events():
    """The store: its own honeypot.db in WEB_DATA_DIR, the web-events.db of
    analytics is not created: analytics cleanups do not touch the trap memory."""
    async def flow():
        await honeypot.init()
        await honeypot.record_hit("203.0.113.10", "/.env")
        await honeypot.close()
    asyncio.run(flow())
    assert _db_path().exists()
    assert not (Path(os.environ["WEB_DATA_DIR"]) / "web-events.db").exists()


def test_ip_stored_only_as_hash():
    """No raw IP in the table: only the daily sha256 hash with the same salt as
    analytics (the expectation is computed inside the flow, before close
    resets the salt)."""
    state = {}

    async def flow():
        await honeypot.init()
        await honeypot.record_hit("203.0.113.55", "/.env")
        state["expected"] = honeypot._ip_hash(
            honeypot._salt, honeypot._utc_today(), "203.0.113.55")
        await honeypot.close()
    asyncio.run(flow())
    con = sqlite3.connect(_db_path())
    try:
        rows = con.execute(
            "SELECT ip_hash, path FROM honeypot_hits").fetchall()
    finally:
        con.close()
    assert len(rows) == 1
    ip_hash, path = rows[0]
    assert ip_hash == state["expected"]
    assert len(ip_hash) == 64 and "203.0.113.55" not in ip_hash
    assert path == "/.env"


def test_dedupe_collapses_repeated_hits():
    """A scanner hammers one door: one row in the DB per ip+path within an
    hour, while the snapshot counter counts every request."""
    async def flow():
        await honeypot.init()
        for _ in range(5):
            await honeypot.record_hit("203.0.113.12", "/wp-login.php")
        await honeypot.close()
    asyncio.run(flow())
    con = sqlite3.connect(_db_path())
    try:
        n = con.execute("SELECT COUNT(*) FROM honeypot_hits").fetchone()[0]
    finally:
        con.close()
    assert n == 1
    snap = honeypot.snapshot()
    assert snap["hits_total"] == 5
    assert snap["by_path"]["/wp-login.php"] == 5


# ---------- TTL ----------

def test_ttl_sweep_removes_expired(monkeypatch):
    """WEB_HONEYPOT_TTL_DAYS=7: a row older than 7 days is swept at init,
    is_trapped does not fire for it any more."""
    monkeypatch.setenv("WEB_HONEYPOT_TTL_DAYS", "7")

    async def seed():
        await honeypot.init()
        await honeypot.record_hit("203.0.113.13", "/.env")
        await honeypot.close()
    asyncio.run(seed())

    con = sqlite3.connect(_db_path())
    con.execute("UPDATE honeypot_hits SET ts = ts - 8 * 86400")
    con.commit()
    con.close()

    async def reflow():
        removed = await honeypot.init()
        assert removed == 1
        assert await honeypot.is_trapped("203.0.113.13") is False
        await honeypot.close()
    asyncio.run(reflow())


def test_ttl_zero_forbids_everything(monkeypatch):
    """TTL=0: "nothing is remembered": init sweeps everything, is_trapped is
    always False (the trap answers, but does not mark)."""
    monkeypatch.setenv("WEB_HONEYPOT_TTL_DAYS", "0")

    async def flow():
        await honeypot.init()
        await honeypot.record_hit("203.0.113.14", "/wp-login.php")
        assert await honeypot.is_trapped("203.0.113.14") is False
        await honeypot.close()
    asyncio.run(flow())
    con = sqlite3.connect(_db_path())
    try:
        n = con.execute("SELECT COUNT(*) FROM honeypot_hits").fetchone()[0]
    finally:
        con.close()
    assert n == 0


# ---------- HTTP: mini FastAPI(app + router) ----------

_TRAP_EXPECT = [
    ("/wp-login.php", 404, "GET"),
    ("/wp-admin/", 403, "GET"),
    ("/wp-admin/setup-config.php", 403, "GET"),
    ("/.env", 404, "GET"),
    ("/admin/config.php", 404, "GET"),
    ("/phpmyadmin/", 403, "GET"),
    ("/phpmyadmin/index.php", 403, "GET"),
    ("/.git/config", 404, "GET"),
    ("/xmlrpc.php", 403, "POST"),
]


def test_trap_routes_answer_plain_errors_and_remember_ip():
    """Every decoy: the declared status, an EMPTY body (without the framework
    signature and without the Server header), the IP is remembered; a clean
    IP is not."""
    with TestClient(_mini_app(), client=("203.0.113.20", 44444)) as c:
        for path, status, method in _TRAP_EXPECT:
            r = c.request(method, path)
            assert r.status_code == status, path
            assert r.text == "", path
            assert "server" not in r.headers, path
        trapped = c.get("/__trapped", params={"ip": "203.0.113.20"})
        assert trapped.json() == {"trapped": True}
        clean = c.get("/__trapped", params={"ip": "198.51.100.1"})
        assert clean.json() == {"trapped": False}
        snap = honeypot.snapshot()
        assert snap["hits_total"] == len(_TRAP_EXPECT)
        assert snap["by_path"]["/wp-login.php"] == 1
        # the label is the ROUTE TEMPLATE (a finite cardinality for the
        # catch-all), not the raw path
        assert snap["by_path"]["/wp-admin/{rest:path}"] == 1


def test_normal_paths_do_not_trap():
    """The router does not intercept ordinary paths: the 404 of the mini app
    with a JSON detail (not our empty one), the IP is not marked."""
    with TestClient(_mini_app(), client=("198.51.100.2", 44444)) as c:
        r = c.get("/")
        assert r.status_code == 404
        assert r.json() == {"detail": "Not Found"}
        assert c.get("/api/health").status_code == 404
        assert c.get("/__trapped",
                     params={"ip": "198.51.100.2"}).json() == {"trapped": False}
        assert honeypot.snapshot()["hits_total"] == 0


def test_xff_trusted_proxy_records_real_client():
    """The peer is a trusted proxy (default 127.0.0.1): XFF is honest, the
    real client from XFF is marked, the proxy itself is not written (as
    behind a reverse proxy)."""
    with TestClient(_mini_app(), client=("127.0.0.1", 44444)) as c:
        c.get("/wp-login.php", headers={"X-Forwarded-For": "203.0.113.30"})
        assert c.get("/__trapped",
                     params={"ip": "203.0.113.30"}).json() == {"trapped": True}
        assert c.get("/__trapped",
                     params={"ip": "127.0.0.1"}).json() == {"trapped": False}


def test_xff_spoof_from_untrusted_peer_ignored():
    """A foreign peer with a forged XFF: the header is ignored, the peer
    itself is marked (a mirror of the _client_ip anti-spoof of web/app.py)."""
    with TestClient(_mini_app(), client=("203.0.113.40", 44444)) as c:
        c.get("/.env", headers={"X-Forwarded-For": "6.6.6.6"})
        assert c.get("/__trapped",
                     params={"ip": "6.6.6.6"}).json() == {"trapped": False}
        assert c.get("/__trapped",
                     params={"ip": "203.0.113.40"}).json() == {"trapped": True}


async def test_trusted_ip_is_never_trapped(tmp_path, monkeypatch):
    """An address from WEB_HONEYPOT_TRUSTED_IPS does not count as trapped,
    even when hits are written."""
    import os
    from web import honeypot
    monkeypatch.setattr(honeypot, "_conn", None)
    monkeypatch.setattr(honeypot, "_salt", None)
    monkeypatch.setattr(honeypot, "_dir", tmp_path)
    monkeypatch.setenv("WEB_HONEYPOT_TTL_DAYS", "30")
    monkeypatch.setenv("WEB_HONEYPOT_TRUSTED_IPS", "203.0.113.7, 2001:db8::1")
    await honeypot.record_hit("203.0.113.7", "/.env")
    await honeypot.record_hit("198.51.100.9", "/.env")
    assert not await honeypot.is_trapped("203.0.113.7")     # the trusted address
    assert await honeypot.is_trapped("198.51.100.9")       # a foreign one is marked as usual
    monkeypatch.delenv("WEB_HONEYPOT_TRUSTED_IPS")
    assert await honeypot.is_trapped("203.0.113.7")        # without the list the default rule applies, there is no exemption
    await honeypot.close()
