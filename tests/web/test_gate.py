"""Marked subjects get a tight limit.

Integration of web/honeypot.py and web/behavior.py into the ladders of
/api/search and /api/stream (app._tightened + tight_ip_limiter,
WEB_TIGHT_PER_HOUR):
(1) a honeypot trap on the live app: GET /wp-login.php -> 404 without a
body, the IP is written, the next search goes through the tight limit (the
second one 429);
(2) a behavior verdict tighten -> the same tight limit on the search;
(3) the verdict ok -> the ordinary generous ladder, as many requests as
one likes;
(4) the stream: a marked subject gets a tight limit on preparations (the
second one 429, the preparation did not start), a cache hit of a ready
file stays free.
The media layer and the env are as in test_stream_limits.py (FakeMedia, a
manual lifespan, the WEB_DATA_DIR isolation in conftest.py).
"""
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx

import web.app as web_app
import web.behavior
import web.honeypot


def _vid(i: int) -> str:
    return f"{i:010d}a"


class FakeMedia:
    """A preparation is an instant success; call counters."""

    def __init__(self, path):
        self._path = path
        self.ready: set[str] = set()
        self.calls = 0

    def _audio_path(self, video_id: str):
        return self._path if video_id in self.ready else None

    async def prepare(self, video_id: str):
        if video_id not in self.ready:  # a preparation; a hit of a ready one is free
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


# ---------- a honeypot trap on the live app -> a tight limit ----------

async def test_honeypot_trap_tightens_search(monkeypatch, tmp_path):
    track = tmp_path / "t.m4a"
    track.write_bytes(b"ab" * 2048)
    media = FakeMedia(track)
    async with _client(monkeypatch, tmp_path, media,
                       WEB_TIGHT_PER_HOUR="1") as (c, app):
        r = await c.get("/wp-login.php")
        assert r.status_code == 404 and not r.content
        assert await web.honeypot.is_trapped("127.0.0.1")
        r1 = await c.get("/api/search", params={"q": "song about rain"})
        assert r1.status_code == 200          # the first one: the tight slot is taken
        r2 = await c.get("/api/search", params={"q": "another query"})
        assert r2.status_code == 429          # second: the tight limit is exhausted
        assert r2.headers.get("Retry-After")


# ---------- the behavior verdict -> a tight limit ----------

async def test_behavior_tighten_limits_search(monkeypatch, tmp_path):
    async def _tight(events_db, uid=None, ip_hash=None, window_minutes=10):
        return {"action": "tighten", "score": 1.2,
                "reasons": ["short_intervals", "machine_regular"]}
    monkeypatch.setattr(web.behavior, "verdict", _tight)
    async with _client(monkeypatch, tmp_path,
                       WEB_TIGHT_PER_HOUR="1") as (c, app):
        r1 = await c.get("/api/search", params={"q": "x"}); assert r1.status_code == 200
        r2 = await c.get("/api/search", params={"q": "y"}); assert r2.status_code == 429


async def test_behavior_ok_keeps_ladder(monkeypatch, tmp_path):
    """The verdict ok (or empty data) -> the ordinary generous ladder."""
    async def _ok(events_db, uid=None, ip_hash=None, window_minutes=10):
        return {"action": "ok", "score": 0.0, "reasons": []}
    monkeypatch.setattr(web.behavior, "verdict", _ok)
    async with _client(monkeypatch, tmp_path) as (c, app):
        codes = []
        for i in range(5):
            r = await c.get("/api/search", params={"q": f"q{i}"})
            codes.append(r.status_code)
        assert codes == [200] * 5             # the test ladder is 100000/h


# ---------- stream: a marked subject gets a tight limit on preparations ----------

async def test_stream_tight_for_marked(monkeypatch, tmp_path):
    async def _tight(events_db, uid=None, ip_hash=None, window_minutes=10):
        return {"action": "tighten", "score": 1.0, "reasons": ["test"]}
    monkeypatch.setattr(web.behavior, "verdict", _tight)
    track = tmp_path / "t.m4a"
    track.write_bytes(b"ab" * 2048)
    media = FakeMedia(track)
    async with _client(monkeypatch, tmp_path, media,
                       WEB_TIGHT_PER_HOUR="1") as (c, app):
        r1 = await c.get(f"/api/stream/{_vid(1)}")
        assert r1.status_code == 200 and media.calls == 1
        r2 = await c.get(f"/api/stream/{_vid(2)}")   # a new preparation: tight limit
        assert r2.status_code == 429 and media.calls == 1
        r3 = await c.get(f"/api/stream/{_vid(1)}")   # a ready file: free
        assert r3.status_code == 200 and media.calls == 1


# ---------- a check failure = not marked (the gate is conservative) ----------

async def test_gate_failure_means_not_marked(monkeypatch, tmp_path):
    async def _boom(events_db, uid=None, ip_hash=None, window_minutes=10):
        raise RuntimeError("db down")
    monkeypatch.setattr(web.behavior, "verdict", _boom)
    async def _trap_boom(ip):
        raise RuntimeError("db down")
    monkeypatch.setattr(web.honeypot, "is_trapped", _trap_boom)
    async with _client(monkeypatch, tmp_path) as (c, app):
        codes = []
        for i in range(3):
            r = await c.get("/api/search", params={"q": f"q{i}"})
            codes.append(r.status_code)
        assert codes == [200] * 3
