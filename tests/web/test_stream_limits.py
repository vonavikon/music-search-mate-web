"""Tests for the preparation limit and queue of /api/stream (security).

The expensive route is guarded two ways. (1) The hourly limit
WEB_STREAM_PER_HOUR per IP (plus the x5 subnet limit
WEB_STREAM_SUBNET_PER_HOUR) spends slots only on preparations: a cache miss
is detected cheaply BEFORE a slot is taken (a probe over
WebMedia._audio_path), and repeat listening to a ready file (Range seeks
included) is free. (2) The preparations themselves go through a global
semaphore WEB_STREAM_PREP_CONCURRENCY with a queue and a wait ceiling
WEB_STREAM_PREP_WAIT_SEC: a request that waits too long receives 503
"audio is being prepared". Metrics: msm_stream_prep_inflight/waiting
(gauges), msm_stream_rejected_total{reason=rate|busy}.

Media layer: FakeMedia (prepare = asyncio.sleep + concurrency counters;
_audio_path mirrors WebMedia: Path of the ready file or None). The app is
real, there is no network (WEB_DATA_DIR isolation in conftest.py). Requests
go through httpx.ASGITransport in one event loop: asyncio.gather gives real
route concurrency (TestClient runs requests one at a time).
"""
import asyncio
from contextlib import asynccontextmanager

import httpx
import pytest
from prometheus_client import REGISTRY

import web.app as web_app
from web import metrics as web_metrics  # noqa: F401 - the import registers the metrics


def _vid(i: int) -> str:
    """Distinct valid video_id values (11 characters of [0-9a])."""
    return f"{i:010d}a"


class FakeMedia:
    """Stand-in for app.state.media: prepare = asyncio.sleep(delay) + counters.

    A cache hit (id in ready) returns at once and does not count as a
    preparation, like WebMedia.prepare on a ready file. gauge_snapshots
    records msm_stream_prep_inflight at each preparation: the route
    increments the gauge BEFORE calling prepare, so the snapshots see the
    real semaphore depth.
    """

    def __init__(self, path, delay: float = 0.15):
        self._path = path
        self.delay = delay
        self.ready: set[str] = set()
        self.calls = 0
        self.inflight = 0
        self.max_inflight = 0
        self.gauge_snapshots: list[float] = []

    def _audio_path(self, video_id: str):
        return self._path if video_id in self.ready else None

    async def prepare(self, video_id: str):
        if video_id in self.ready:  # cache hit: immediate, no preparation
            return self._path
        self.calls += 1
        self.inflight += 1
        self.max_inflight = max(self.max_inflight, self.inflight)
        self.gauge_snapshots.append(_sample("msm_stream_prep_inflight"))
        try:
            await asyncio.sleep(self.delay)
            self.ready.add(video_id)
            return self._path
        finally:
            self.inflight -= 1

    def touch(self, video_id: str) -> None:
        pass


def _sample(name: str, **labels) -> float:
    """Sample value from the global REGISTRY (0 when the series does not exist yet)."""
    return REGISTRY.get_sample_value(name, labels or None) or 0.0


@pytest.fixture
def track(tmp_path):
    """A ready audio file: audio_response stats it and slices it by Range."""
    p = tmp_path / "track.m4a"
    p.write_bytes(b"ab" * 4096)
    return p


def _env(monkeypatch, tmp_path, **env):
    """Env knobs: the search/download rate-limit ladder is off, the rest is test config."""
    base = {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
            "LASTFM_API_KEY": "", "WEB_CLEANUP_INTERVAL_SEC": "0",
            "WEB_MEDIA_CACHE_DIR": str(tmp_path / "web-media"),
            "WEB_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000"}
    base.update(env)
    for k, v in base.items():
        monkeypatch.setenv(k, v)


@asynccontextmanager
async def _client(monkeypatch, tmp_path, media, **env):
    """Real app + a replaced app.state.media + an async client.

    The lifespan starts by hand (app.router.lifespan_context); it also sets
    the real meta_cache (bump_plays in tmp), and the state is cleaned up on
    exit.
    """
    _env(monkeypatch, tmp_path, **env)
    app = web_app.create_app()
    async with app.router.lifespan_context(app):
        app.state.media = media
        async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test") as client:
            yield client


# ---------- (a) preparation semaphore ----------

async def test_prep_semaphore_caps_concurrency(monkeypatch, tmp_path, track):
    """10 concurrent expensive requests: at most 3 preparations inside the
    semaphore (WEB_STREAM_PREP_CONCURRENCY), the rest wait in the queue; the
    wait ceiling never triggers, all 10 end with 200, exactly 10
    preparations."""
    media = FakeMedia(track, delay=0.15)
    async with _client(monkeypatch, tmp_path, media,
                       WEB_STREAM_PREP_CONCURRENCY="3",
                       WEB_STREAM_PREP_WAIT_SEC="10") as c:
        responses = await asyncio.gather(*(
            c.get(f"/api/stream/{_vid(i)}") for i in range(10)))
    assert [r.status_code for r in responses] == [200] * 10
    assert media.calls == 10            # each request prepared its own track
    assert media.max_inflight == 3      # the semaphore admits exactly three
    assert max(media.gauge_snapshots) == 3  # msm_stream_prep_inflight is truthful


async def test_ready_file_served_without_semaphore(monkeypatch, tmp_path,
                                                   track):
    """A ready file is served outside the semaphore and the limit: the only
    slot is taken by a long preparation, yet hits on the ready file do not
    wait (no 503) and start no preparation (calls == 1)."""
    media = FakeMedia(track, delay=0.4)
    media.ready.add(_vid(0))            # this track is already cached
    async with _client(monkeypatch, tmp_path, media,
                       WEB_STREAM_PREP_CONCURRENCY="1",
                       WEB_STREAM_PREP_WAIT_SEC="0.05") as c:
        cook = asyncio.create_task(c.get(f"/api/stream/{_vid(1)}"))
        await asyncio.sleep(0.1)        # the preparation has taken the only slot
        hits = await asyncio.gather(*(
            c.get(f"/api/stream/{_vid(0)}") for _ in range(3)))
        assert all(r.status_code == 200 for r in hits)
        assert (await cook).status_code == 200
    assert media.calls == 1             # the hits prepared nothing


# ---------- (b) queue wait ceiling ----------

async def test_prep_queue_ceiling_503(monkeypatch, tmp_path, track):
    """Semaphore 1, preparation 0.5 s, wait ceiling 0.05 s: one request
    prepares, two time out with 503 «аудио готовится, попробуйте через минуту»
    (RU: "audio is being prepared, try again in a minute"; RU/EN by lang), and
    exactly one preparation runs (timed-out requests prepare nothing)."""
    media = FakeMedia(track, delay=0.5)
    async with _client(monkeypatch, tmp_path, media,
                       WEB_STREAM_PREP_CONCURRENCY="1",
                       WEB_STREAM_PREP_WAIT_SEC="0.05") as c:
        responses = await asyncio.gather(
            c.get(f"/api/stream/{_vid(0)}"),
            c.get(f"/api/stream/{_vid(1)}?lang=en"),
            c.get(f"/api/stream/{_vid(2)}"))
    assert sorted(r.status_code for r in responses) == [200, 503, 503]
    assert media.calls == 1
    for r in responses:
        if r.status_code != 503:
            continue
        if "lang=en" in str(r.request.url):
            assert r.json()["detail"] == \
                "Audio is being prepared, try again in a minute."
        else:
            assert r.json()["detail"] == \
                "Аудио готовится, попробуйте через минуту."


# ---------- (c) hourly limit per IP ----------

async def test_stream_rate_limit_429(monkeypatch, tmp_path, track):
    """WEB_STREAM_PER_HOUR=2: two preparations pass (X-RateLimit-Remaining
    drops 1 -> 0), the third gets 429 with a readable
    detail/retry_after/remaining=0 and the Retry-After/X-RateLimit-Remaining
    headers; the fake does not prepare the third."""
    media = FakeMedia(track, delay=0.0)
    async with _client(monkeypatch, tmp_path, media,
                       WEB_STREAM_PER_HOUR="2") as c:
        first = await c.get(f"/api/stream/{_vid(0)}")
        assert first.status_code == 200
        assert first.headers["x-ratelimit-remaining"] == "1"
        second = await c.get(f"/api/stream/{_vid(1)}")
        assert second.status_code == 200
        assert second.headers["x-ratelimit-remaining"] == "0"
        third = await c.get(f"/api/stream/{_vid(2)}")
        assert third.status_code == 429
        body = third.json()
        assert body["detail"] == \
            "Слишком много треков за час, подождите немного и попробуйте снова."
        assert body["remaining"] == 0
        assert isinstance(body["retry_after"], int) and body["retry_after"] >= 1
        assert int(third.headers["retry-after"]) == body["retry_after"]
        assert third.headers["x-ratelimit-remaining"] == "0"
        # EN localization of the same rejection
        en = await c.get(f"/api/stream/{_vid(3)}?lang=en")
        assert en.status_code == 429
        assert en.json()["detail"] == \
            "Too many tracks this hour, please wait and try again."
    assert media.calls == 2             # the third is rejected BEFORE any preparation


# ---------- (d) cache hits are free ----------

async def test_stream_cache_hits_free(monkeypatch, tmp_path, track):
    """Limit 2/h: repeat listening and Range seeks of a ready file spend no
    slots (remaining does not drop on hits), and after the limit is used up
    a hit still passes: the cache probe runs BEFORE a slot is taken (as in
    resolve)."""
    media = FakeMedia(track, delay=0.0)
    async with _client(monkeypatch, tmp_path, media,
                       WEB_STREAM_PER_HOUR="2") as c:
        first = await c.get(f"/api/stream/{_vid(0)}")
        assert first.status_code == 200
        assert first.headers["x-ratelimit-remaining"] == "1"
        for _ in range(3):              # listen again + seeks: free
            hit = await c.get(f"/api/stream/{_vid(0)}",
                              headers={"Range": "bytes=0-99"})
            assert hit.status_code == 206
            assert hit.headers["x-ratelimit-remaining"] == "1"
        second = await c.get(f"/api/stream/{_vid(1)}")   # second preparation
        assert second.status_code == 200
        assert second.headers["x-ratelimit-remaining"] == "0"
        # limit used up: a new preparation gets 429, but a hit on the ready file passes
        assert (await c.get(f"/api/stream/{_vid(2)}")).status_code == 429
        assert (await c.get(f"/api/stream/{_vid(0)}")).status_code == 200
    assert media.calls == 2             # exactly two preparations, the hits stay outside


# ---------- (e) queue metrics ----------

async def test_stream_metrics_rejected_and_gauges(monkeypatch, tmp_path,
                                                  track):
    """msm_stream_rejected_total{reason=rate} grows on 429 and {reason=busy}
    on 503 (exactly by the number of rejections); the gauges
    msm_stream_prep_inflight/waiting return to zero after the burst (no inc
    without a matching dec)."""
    rate0 = _sample("msm_stream_rejected_total", reason="rate")
    busy0 = _sample("msm_stream_rejected_total", reason="busy")

    media = FakeMedia(track, delay=0.0)
    async with _client(monkeypatch, tmp_path, media,
                       WEB_STREAM_PER_HOUR="1") as c:
        assert (await c.get(f"/api/stream/{_vid(0)}")).status_code == 200
        assert (await c.get(f"/api/stream/{_vid(1)}")).status_code == 429
    assert _sample("msm_stream_rejected_total", reason="rate") == rate0 + 1

    media = FakeMedia(track, delay=0.4)
    async with _client(monkeypatch, tmp_path, media,
                       WEB_STREAM_PER_HOUR="10",
                       WEB_STREAM_PREP_CONCURRENCY="1",
                       WEB_STREAM_PREP_WAIT_SEC="0.05") as c:
        rs = await asyncio.gather(*(
            c.get(f"/api/stream/{_vid(i)}") for i in range(3)))
    assert sorted(r.status_code for r in rs) == [200, 503, 503]
    assert _sample("msm_stream_rejected_total", reason="busy") == busy0 + 2

    assert _sample("msm_stream_prep_inflight") == 0
    assert _sample("msm_stream_prep_waiting") == 0
