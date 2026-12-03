"""Tests of the technical metrics (web/metrics.py).

/metrics sits behind the WEB_METRICS_ALLOW IP gate; route labels are
templates only (never the raw path); counters grow from live requests;
set_function gauges survive a scrape; observe hooks never raise. The
Prometheus registry is process-wide, so the tests compare sample values
before and after, not absolute numbers.

The honeypot series (msm_honeypot_*) and the behavior gate threshold
(msm_behavior_threshold) are collected by _SecurityCollector on every
scrape; a failing honeypot.snapshot() skips the family without breaking
the exporter."""
import asyncio

from fastapi.testclient import TestClient
from prometheus_client import REGISTRY, generate_latest

import web.app as web_app
from web import metrics as web_metrics


def _make_client(monkeypatch, client=("127.0.0.1", 50000), **env):
    """App as in test_api.py (empty keys, the ladder off), but with a
    controllable TestClient address (the /metrics gate looks at
    scope['client'][0]) and an arbitrary env on top."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SESSION_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SUBNET_RATE_LIMIT_PER_HOUR", "100000")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    app = web_app.create_app()
    return TestClient(app, client=client)


def _sample_total(text: str, metric: str, **labels) -> float:
    """Value of the sample metric{all labels} from the export text (0 when
    the series does not exist yet: a labeled counter appears on the first
    increment)."""
    want = ",".join(f'{k}="{v}"' for k, v in sorted(labels.items()))
    for line in text.splitlines():
        if line.startswith(metric + "{") and want in line:
            return float(line.rsplit(" ", 1)[1])
    return 0.0


# ---------- /metrics: IP gate ----------

def test_metrics_allowed_for_localhost(monkeypatch):
    """Default WEB_METRICS_ALLOW='127.0.0.1,::1': a local client sees the
    export, and the text has msm_http_requests_total after a live request."""
    with _make_client(monkeypatch) as c:
        assert c.get("/api/health").status_code == 200
        r = c.get("/metrics")
    assert r.status_code == 200
    assert "msm_http_requests_total" in r.text
    assert "msm_http_request_duration_seconds" in r.text


def test_metrics_off_not_mounted(monkeypatch):
    """WEB_METRICS_ALLOW='off': the route is not mounted at all, so 404 and
    not 403 (off means it does not exist)."""
    with _make_client(monkeypatch, WEB_METRICS_ALLOW="off") as c:
        assert c.get("/metrics").status_code == 404


def test_metrics_empty_not_mounted(monkeypatch):
    """An empty WEB_METRICS_ALLOW means the same "off" (404)."""
    with _make_client(monkeypatch, WEB_METRICS_ALLOW="") as c:
        assert c.get("/metrics").status_code == 404


def test_metrics_foreign_ip_forbidden(monkeypatch):
    """A foreign address (scope['client'][0] outside the gate) gets 403, no
    export."""
    with _make_client(monkeypatch,
                      client=("203.0.113.7", 44444)) as c:
        r = c.get("/metrics")
    assert r.status_code == 403
    assert "msm_http_requests_total" not in r.text


def test_metrics_cidr_allow(monkeypatch):
    """WEB_METRICS_ALLOW accepts CIDRs: an address from the network gets 200."""
    with _make_client(monkeypatch, WEB_METRICS_ALLOW="10.0.0.0/8",
                      client=("10.1.2.3", 44444)) as c:
        assert c.get("/metrics").status_code == 200


# ---------- counters: route templates and growth ----------

def test_api_health_increments_requests_total(monkeypatch):
    """/api/health through the TestClient grows msm_http_requests_total by
    exactly 1 with route='api_health' (method and status in the other labels)."""
    with _make_client(monkeypatch) as c:
        before = generate_latest(REGISTRY).decode()
        assert c.get("/api/health").status_code == 200
        after = generate_latest(REGISTRY).decode()
    b = _sample_total(before, "msm_http_requests_total",
                      route="api_health", method="get", status="200")
    a = _sample_total(after, "msm_http_requests_total",
                      route="api_health", method="get", status="200")
    assert a == b + 1


def test_route_is_template_never_raw_path(monkeypatch):
    """Query strings never reach the route label: no '?' inside the labels
    of msm_http_requests_total in the whole export, and /api/search/stream
    matches its own template (not api_search). An empty q gets 400 before
    any cache or engine call, so there is no network."""
    with _make_client(monkeypatch) as c:
        c.get("/api/health?x=1&y=%20")
        assert c.get("/api/search/stream").status_code == 400
        after = generate_latest(REGISTRY).decode()
    for line in after.splitlines():
        if line.startswith("msm_http_requests_total"):
            assert "?" not in line.split(" ")[0], line
    assert _sample_total(after, "msm_http_requests_total",
                         route="api_search_stream") > 0


def test_route_name_mapping():
    """The prefix dictionary maps to 11 fixed templates (never a raw path)."""
    assert web_metrics.route_name("/") == "root"
    assert web_metrics.route_name("/api/health") == "api_health"
    assert web_metrics.route_name("/api/search") == "api_search"
    assert web_metrics.route_name("/api/search/stream") == "api_search_stream"
    assert web_metrics.route_name("/api/stream/abc12345678") == "api_stream"
    assert web_metrics.route_name("/api/download/abc12345678") == "api_download"
    assert web_metrics.route_name("/api/fact") == "api_fact"
    assert web_metrics.route_name("/api/lyrics") == "api_lyrics"
    assert web_metrics.route_name("/api/events") == "api_events"
    assert web_metrics.route_name("/app.js") == "static"
    assert web_metrics.route_name("/api/unknown-endpoint") == "static"
    assert web_metrics.route_name("/api/searchx") == "static"


# ---------- set_function gauges and observe safety ----------

def test_set_function_gauges_survive_scrape(monkeypatch):
    """Gauges with set_function (circuit breakers, yt-dlp counters) read the
    engine globals only on a scrape and never break it; before a scrape
    their existence triggers nothing (the /metrics request itself is the
    first scrape)."""
    with _make_client(monkeypatch) as c:
        r = c.get("/metrics")
    assert r.status_code == 200
    assert "msm_circuit_open" in r.text
    assert "msm_ytdlp_total" in r.text
    # 0/1 values without exceptions: the scrape went through
    assert 'msm_circuit_open{breaker="bothub"}' in r.text


def test_observe_helpers_never_raise():
    """Rule for the metrics helpers: every observe swallows its own failures
    (bad labels do not raise) and needs no setup or subscribers."""
    web_metrics.observe_sse("result")
    web_metrics.observe_external("llm", "ok", 0.1)
    web_metrics.observe_stage("llm1_extract", 0.5)
    web_metrics.observe_cache("search", "hit")
    web_metrics.observe_cache(None, "hit")  # invalid label: silent
    web_metrics.observe_search("ok", True)
    web_metrics.observe_resolve("ok", False)
    web_metrics.observe_download("ok")
    web_metrics.observe_stream("ok", "fast")
    web_metrics.observe_prepare(0.1, "engine")
    web_metrics.observe_fact("ok", True)
    web_metrics.observe_lyrics(True, False)
    web_metrics.observe_http("root", "get", 200, 0.01)
    web_metrics.observe_search_latency("similar", 1250.0)
    web_metrics.observe_search_latency(None, 40.0)  # no intent: unknown
    web_metrics.observe_cand_batch()
    # the yt-dlp gauges move the same way as in production (services/media.py
    # calls emit_gauge), not through test-only wrappers
    from services import observability as obs
    obs.emit_gauge("ytdlp_waiting", 1)
    obs.emit_gauge("ytdlp_waiting", -1)
    obs.emit_gauge("ytdlp_active", 1)
    obs.emit_gauge("ytdlp_active", -1)


def test_hooks_emit_without_subscriber_errors():
    """The engine's neutral hooks (observability) never raise, with a
    subscriber or with a failing one: a metric must not take the site down."""
    from services import observability as obs
    obs.emit_stage("yt_search", 0.1)
    obs.emit_external("lastfm", "ok", 0.2)
    obs.emit_gauge("ytdlp_active", 1)
    obs.emit_gauge("ytdlp_active", -1)

    def _boom(*_args):
        raise RuntimeError("subscriber is broken")

    obs.STAGE_HOOKS.append(_boom)
    try:
        obs.emit_stage("yt_search", 0.1)  # a failing subscriber does not break the hook
    finally:
        obs.STAGE_HOOKS.remove(_boom)


# ---------- latency by intent and the candidate tap ----------

def test_search_latency_series_by_intent():
    """msm_search_latency_ms{intent}: a histogram with a millisecond grid
    (the same geometry as the _duration neighbors, up to 150000 and not
    +Inf); a missing response intent falls into unknown."""
    web_metrics.observe_search_latency("similar", 1250.0)
    web_metrics.observe_search_latency(None, 40.0)
    web_metrics.observe_search_latency("", 40.0)
    text = generate_latest(REGISTRY).decode()
    assert _sample_total(text, "msm_search_latency_ms_count",
                         intent="similar") >= 1
    assert _sample_total(text, "msm_search_latency_ms_count",
                         intent="unknown") >= 2
    # the top of the grid is inside the export (ms, not seconds)
    assert 'msm_search_latency_ms_bucket{intent="similar",le="150000.0"}' in text


def test_search_latency_observed_live_and_cache_hit(monkeypatch, quiet_card_meta):
    """/api/search observes msm_search_latency_ms{intent} both on a live
    search and on a repeat served from the cache (the intent comes from the
    pipeline response; the cache entry carries the same intent). There is
    no cache_hit label: status pairs are tracked by msm_searches_total.
    The card cascade is silenced by quiet_card_meta: it plays no part here,
    and without the stub a search with a winner goes to iTunes."""
    from services.llm_search import Candidate, SearchOut
    import web.pipeline as web_pipeline

    async def fake_search(description, bothub, **kw):
        return SearchOut(intent="similar", signals={}, queries=["q"], assoc=[],
                         candidates=[Candidate("abc12345678", "A - T",
                                               "A - Topic", 240, 1000, 0.9,
                                               source="youtube")],
                         best_index=0, confidence="high")

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    with _make_client(monkeypatch) as c:
        before = _sample_total(generate_latest(REGISTRY).decode(),
                               "msm_search_latency_ms_count", intent="similar")
        r1 = c.get("/api/search", params={"q": "x"})
        r2 = c.get("/api/search", params={"q": "x"})  # a plain repeat: a cache hit
        after = _sample_total(generate_latest(REGISTRY).decode(),
                              "msm_search_latency_ms_count", intent="similar")
    assert r1.json()["status"] == "ok"
    assert r2.json().get("cache") is True
    assert after == before + 2


def test_cand_tap_deliver_counts_batches():
    """The queue tap (web/pipeline._cand_tap_deliver) increments
    msm_cand_batches_total for every batch that reaches a subscriber of the
    live search; an empty batch and a batch without listeners are not
    counted. The counter has no labels and is read with _sample_value
    (unlabeled series, like the honeypot ones)."""
    import web.pipeline as web_pipeline

    def _sink(cands):  # the test never reaches emit delivery: loop=None
        return None

    lst = web_pipeline._CandListener(frozenset({"tap-q"}), None, _sink)
    web_pipeline._tap_listeners.append(lst)
    try:
        before = _sample_value(generate_latest(REGISTRY).decode(),
                               "msm_cand_batches_total")
        web_pipeline._cand_tap_deliver(
            "tap-q", [{"video_id": "abc12345678", "title": "T",
                       "channel": "A - Topic"}])
        web_pipeline._cand_tap_deliver("tap-q", [])  # empty: not counted
        web_pipeline._cand_tap_deliver(  # another query: no listeners
            "other-q", [{"video_id": "z9"}])
        after = _sample_value(generate_latest(REGISTRY).decode(),
                              "msm_cand_batches_total")
    finally:
        web_pipeline._tap_listeners.remove(lst)
    assert after == before + 1
    assert lst.batches == 1


# ---------- honeypot + behavior (the security collector) ----------

def _sample_value(text: str, metric: str, **labels) -> float:
    """Value of the sample metric from the export text, with labels or
    without them (msm_honeypot_hits_total is unlabeled, unlike the counter
    neighbors); 0.0 when the series does not exist. HELP and TYPE lines do
    not match: the head of a sample is exactly the name (or name{labels}),
    without '# HELP'."""
    want = ",".join(f'{k}="{v}"' for k, v in sorted(labels.items()))
    for line in text.splitlines():
        head, _, value = line.rpartition(" ")
        if not head or not value:
            continue
        if want:
            if head.startswith(metric + "{") and want in head:
                return float(value)
        elif head == metric:
            return float(value)
    return 0.0


def _record_honeypot_hits(*hits: tuple[str, str]) -> None:
    """The record_hit flow as in test_honeypot.py: init in WEB_DATA_DIR
    (moved to tmp by the autouse conftest fixture), the records, close.
    The web.honeypot singleton is one per process, so the counters are
    reset on both sides (as the autouse fixture of test_honeypot.py does);
    after the flow they stay for exposition()."""
    from web import honeypot

    async def flow():
        await honeypot.init()
        for ip, path in hits:
            await honeypot.record_hit(ip, path)
        await honeypot.close()

    honeypot._reset()
    asyncio.run(flow())


def _honeypot_teardown() -> None:
    from web import honeypot
    honeypot._reset()


def test_exposition_includes_honeypot_series():
    """After record_hit, exposition() has msm_honeypot_hits_total equal to
    snapshot().hits_total and msm_honeypot_hits{path} for every path."""
    from web import honeypot

    try:
        _record_honeypot_hits(("203.0.113.60", "/wp-login.php"),
                              ("203.0.113.61", "/.env"))
        snap = honeypot.snapshot()
        assert snap["hits_total"] == 2
        text = web_metrics.exposition().decode()
        assert _sample_value(text, "msm_honeypot_hits_total") == 2.0
        assert _sample_value(text, "msm_honeypot_hits",
                             path="/wp-login.php") == 1.0
        assert _sample_value(text, "msm_honeypot_hits", path="/.env") == 1.0
        # trap paths are a finite set: no raw paths in the export at all,
        # the series covers only the paths actually recorded
        assert _sample_value(text, "msm_honeypot_hits",
                             path="/phpmyadmin/") == 0.0
    finally:
        _honeypot_teardown()


def test_honeypot_metrics_served_behind_gate(monkeypatch):
    """A live request to a trap through the full app (the router is already
    mounted): /wp-login.php returns an empty 404, and /metrics behind the
    same IP gate shows the grown msm_honeypot_* (the collector reads
    snapshot on a scrape)."""
    try:
        with _make_client(monkeypatch) as c:
            before = _sample_value(c.get("/metrics").text,
                                   "msm_honeypot_hits_total")
            trap = c.get("/wp-login.php")
            assert trap.status_code == 404
            assert trap.text == ""
            after = c.get("/metrics").text
        assert _sample_value(after, "msm_honeypot_hits_total") == before + 1
        assert _sample_value(after, "msm_honeypot_hits",
                             path="/wp-login.php") >= 1.0
    finally:
        _honeypot_teardown()


def test_exposition_survives_honeypot_snapshot_failure(monkeypatch):
    """When honeypot.snapshot() raises, the msm_honeypot_* families are
    absent from the export (the series is skipped), but exposition() does
    not fail and the rest (msm_behavior_threshold) is served: a metric must
    not take the site down."""
    from web import honeypot

    def _boom():
        raise RuntimeError("snapshot is broken")

    monkeypatch.setattr(honeypot, "snapshot", _boom)
    text = web_metrics.exposition().decode()
    assert "msm_honeypot" not in text
    assert "msm_behavior_threshold" in text
    assert _sample_value(text, "msm_behavior_threshold") > 0


def test_behavior_threshold_metric_follows_env(monkeypatch):
    """msm_behavior_threshold equals WEB_BEHAVIOR_TIGHTEN_SCORE at the time
    of exposition(): it is read on every scrape and is the effective gate
    threshold (the sanity bounds of web/behavior.py), not the raw env."""
    monkeypatch.setenv("WEB_BEHAVIOR_TIGHTEN_SCORE", "1.25")
    assert _sample_value(web_metrics.exposition().decode(),
                         "msm_behavior_threshold") == 1.25
    monkeypatch.setenv("WEB_BEHAVIOR_TIGHTEN_SCORE", "9")  # clamped to 1.7
    assert _sample_value(web_metrics.exposition().decode(),
                         "msm_behavior_threshold") == 1.7
    monkeypatch.delenv("WEB_BEHAVIOR_TIGHTEN_SCORE", raising=False)
    assert _sample_value(web_metrics.exposition().decode(),
                         "msm_behavior_threshold") == 0.8


def test_security_counters_pow_and_behavior(monkeypatch):
    """msm_pow_* and msm_behavior_tighten_total are present and grow from
    real pow calls (issue and verify); the series swallow exceptions and
    the exporter does not fail."""
    import asyncio
    import hashlib
    from prometheus_client import REGISTRY
    from web import pow as web_pow

    monkeypatch.setenv("WEB_POW_BITS", "8")

    def _solve(ch):
        n = 0
        while n < 300000:
            h = hashlib.sha256(f"{ch['salt']}:{n}".encode()).hexdigest()
            if int(h, 16) < (1 << (256 - ch["bits"])):
                return n
            n += 1
        return None

    async def _flow():
        web_pow._reset()
        await web_pow.init()
        try:
            ch = await web_pow.issue("10.9.9.9")
            n = _solve(ch)
            assert n is not None
            await web_pow.verify("10.9.9.8", f"{ch['salt']}:{n + 1}")  # wrong
            return await web_pow.verify("10.9.9.9", f"{ch['salt']}:{n}")
        finally:
            # the PoW DB is opened outside the app lifespan: without close()
            # its non-daemon aiosqlite thread keeps the process from exiting
            # when this file is the last one in the run
            await web_pow.close()

    assert asyncio.run(_flow()) is True
    text = web_metrics.exposition()
    if isinstance(text, bytes):
        text = text.decode()
    for name in ("msm_pow_issued_total", "msm_pow_verified_total",
                 "msm_pow_rejected_total", "msm_behavior_tighten_total"):
        assert name in text
    assert REGISTRY.get_sample_value("msm_pow_issued_total") >= 1
    assert REGISTRY.get_sample_value("msm_pow_verified_total") >= 1
    assert REGISTRY.get_sample_value("msm_pow_rejected_total") >= 1
