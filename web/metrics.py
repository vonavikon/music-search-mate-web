"""Technical metrics of the site.

All prometheus code of the process lives in this module: registers, buckets,
the ASGI middleware, the IP gate of /metrics and the observe_* hook functions
for the web layer (app/pipeline/media import them directly: the web layer may
depend on web). services/ does not import web: the engine reports its events
through the neutral hooks of services/observability (STAGE_HOOKS,
EXTERNAL_HOOKS, GAUGE_HOOKS plus the breaker registry), and this module
subscribes to them in install() (web.app calls it from create_app); in the
bot process the hooks stay empty.

The cache rule applies here too: "a metric must never bring the site down":
every observe is either guaranteed safe or wrapped in try/except (see
_safe); the middleware swallows its own failures; set_function gauges read
the engine globals only at scrape time and never raise.

Buckets 0.005..150 s (the prometheus defaults are not enough: a 75 s search
and a 150 s prepare must land in the last bucket, not in +Inf).

Cardinality: route is only the 11 fixed templates (route_name), a raw path
(with or without a query) never becomes a label; the outcomes and the names
call/outcome/stage/cache/reason are closed sets.
"""
import ipaddress
import os
import time
from typing import Callable

from prometheus_client import (CONTENT_TYPE_LATEST, REGISTRY, Counter, Gauge,
                               Histogram, generate_latest)
from prometheus_client.core import GaugeMetricFamily

# Custom buckets of durations: from 5 ms (a cache hit)
# to 150 s (the prepare ceiling): p50-p99 are visible both for ms responses
# and for minute-long searches.
_DURATION_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0,
                     7.5, 10.0, 15.0, 20.0, 30.0, 45.0, 60.0, 90.0, 120.0,
                     150.0)

# The same grid in milliseconds for msm_search_latency_ms: the observation is
# took_ms of a search response (the gate budget of 45 s and the ceiling of
# 75 s are inside the grid, not in +Inf; the logic is the same as in
# _DURATION_BUCKETS, the unit is ms).
_LATENCY_MS_BUCKETS = tuple(b * 1000.0 for b in _DURATION_BUCKETS)

# ---------- registers (every metric has the prefix msm_) ----------

HTTP_REQUESTS = Counter(
    "msm_http_requests_total",
    "HTTP-запросы по маршруту (шаблон, не сырой path)", ["route", "method", "status"])
HTTP_DURATION = Histogram(
    "msm_http_request_duration_seconds",
    "Длительность HTTP-запросов по маршруту", ["route", "method"],
    buckets=_DURATION_BUCKETS)
SSE_OUTCOMES = Counter(
    "msm_sse_outcomes_total",
    "Исходы SSE-поиска /api/search/stream", ["outcome"])
EXTERNAL_CALLS = Counter(
    "msm_external_calls_total",
    "Внешние вызовы (llm/ytdlp/lastfm/itunes/...) по исходу", ["call", "outcome"])
EXTERNAL_DURATION = Histogram(
    "msm_external_call_duration_seconds",
    "Длительность внешних вызовов по исходу", ["call", "outcome"],
    buckets=_DURATION_BUCKETS)
STAGE_DURATION = Histogram(
    "msm_stage_duration_seconds",
    "Пер-стадийные тайминги поиска (llm1_extract/yt_search/filter_enrich/llm2_rank)",
    ["stage"], buckets=_DURATION_BUCKETS)
CIRCUIT_OPEN = Gauge(
    "msm_circuit_open",
    "Circuit breaker открыт (1) — fast-fail без вызова", ["breaker"])
CACHE_LOOKUPS = Counter(
    "msm_cache_lookups_total",
    "Пробы кеша по исходу (hit/miss; лирика ещё negative)", ["cache", "result"])
CACHE_HITS = Counter(
    "msm_cache_hits_total",
    "Попадания кеша (hit и negative — контент без внешнего вызова)", ["cache"])
SEARCHES = Counter(
    "msm_searches_total", "Поиски по статусу ответа и кеш-флагу",
    ["status", "cache"])
SEARCH_LATENCY = Histogram(
    "msm_search_latency_ms",
    "Латентность завершённого поиска по интенту (живой поиск и кеш-хит), мс",
    ["intent"], buckets=_LATENCY_MS_BUCKETS)
# Liveness of the tap of the live candidate queue:
# growth on live searches = the queue is alive in batches; a flat zero = an
# engine change killed the tap (the search still works, the queue degraded
# to one batch). Only real batches of the tap are counted, not the fallback
# merge.
CAND_BATCHES = Counter(
    "msm_cand_batches_total",
    "Пачки кандидатов, прошедшие тап живой очереди (0 при живых поисках = "
    "очередь мертва)")
# Instant "Find similar" path from the pool (mirror of the bot's
# _try_sim_from_pool, web/pipeline.py::_sim_from_pool): the same reference
# inside the pool window returned the next candidate without an engine call.
# Growth = saved full searches of 25-38 s; a flat zero during live waves of
# "Find similar" = the path does not fire (the reference does not converge
# or the pool is always exhausted).
SIM_POOL_HITS = Counter(
    "msm_sim_pool_hits_total",
    "Мгновенные выдачи «Похожее» из сохранённого пула сессии (без поиска)")
# "Surprise me" die from the ready list (web/pipeline.py::_dice_from_pool):
# the card is served without the engine and without the model. Growth = die
# clicks that did not go through a full search.
DICE_POOL_HITS = Counter(
    "msm_dice_pool_hits_total",
    "Выдачи кубика «Удиви меня» из готового списка (без поиска)")
# "Yes" / "Nope" reactions tied to a search (web/feedback.py): the "Yes" share
# by search type is computed in VictoriaMetrics as hit / (hit + miss) by the
# intent label.
FEEDBACK = Counter(
    "msm_feedback_total",
    "Реакции «То / Не то», привязанные к поиску сессии", ["verdict", "intent"])
# Cache entries dropped by feedback: "Nope" deletes the answer of its search
# from the cache (web/feedback.py). Growth = the cache heals itself from misses.
CACHE_INVALIDATIONS = Counter(
    "msm_cache_invalidations_total",
    "Записи кеша, удалённые по обратной связи", ["cache", "reason"])
RESOLVES = Counter(
    "msm_resolve_total", "Открытия карточки /api/resolve по исходу и кешу",
    ["outcome", "cache"])
# Card opened by a link to a track of another platform (SoundCloud, Bandcamp,
# VK) pasted into the search field: the outcome by platform. The link address
# itself is written nowhere except the link store.
LINK_RESOLVE = Counter(
    "msm_link_resolve_total",
    "Открытия карточки по ссылке на другую площадку", ["platform", "outcome"])
DOWNLOADS = Counter(
    "msm_downloads_total", "Скачивания /api/download по исходу", ["outcome"])
STREAMS = Counter(
    "msm_streams_total", "Стимы /api/stream по исходу и пути подготовки",
    ["outcome", "path"])
PREPARE_DURATION = Histogram(
    "msm_prepare_duration_seconds",
    "Подготовка аудио по пути (cache/pool/fast/engine)", ["path"],
    buckets=_DURATION_BUCKETS)
FACTS = Counter(
    "msm_facts_total", "Факты /api/fact по исходу и кеш-флагу",
    ["outcome", "cached"])
LYRICS = Counter(
    "msm_lyrics_total", "Лирика /api/lyrics: найдено ли и из кеша ли",
    ["found", "cached"])
YTDLP_ACTIVE = Gauge(
    "msm_ytdlp_active", "Активные загрузки yt-dlp (в слоте семафора)")
YTDLP_WAITING = Gauge(
    "msm_ytdlp_waiting", "Ожидание слота семафора загрузок yt-dlp")
YTDLP_TOTAL = Gauge(
    "msm_ytdlp_total",
    "Счётчики yt-dlp процесса (ok/fail), читаются из services.media при скрейпе",
    ["result"])
# queue of /api/stream preparations: the semaphore of
# WEB_STREAM_PREP_CONCURRENCY plus the wait ceiling (no slot in time -> 503).
# The same pattern as the yt-dlp slot gauges above.
STREAM_PREP_INFLIGHT = Gauge(
    "msm_stream_prep_inflight",
    "Готовки аудио /api/stream сейчас в семафоре (WEB_STREAM_PREP_CONCURRENCY)")
STREAM_PREP_WAITING = Gauge(
    "msm_stream_prep_waiting",
    "Запросы /api/stream ждут слота готовки (потолок ожидания -> 503)")
STREAM_REJECTED = Counter(
    "msm_stream_rejected_total",
    "Отказы /api/stream: rate (429 лимита) | busy (503 потолок очереди готовок)",
    ["reason"])


# ---------- route -> fixed template ----------

# 11 fixed route values (a raw path would break the cardinality of
# VictoriaMetrics). Order matters: /api/search/stream before /api/search.
# Everything unlisted is physically served by the "/" static mount -> 'static'.
_ROUTE_RULES: tuple[tuple[str, str], ...] = (
    ("/api/search/stream", "api_search_stream"),
    ("/api/search", "api_search"),
    ("/api/health", "api_health"),
    ("/api/resolve", "api_resolve"),
    ("/api/stream/", "api_stream"),
    ("/api/download/", "api_download"),
    ("/api/fact", "api_fact"),
    ("/api/lyrics", "api_lyrics"),
    ("/api/events", "api_events"),
)


def route_name(path: str) -> str:
    """Raw path -> one of the 11 fixed names. uvicorn does not put the query
    string into scope['path'], and it is cut off here as well."""
    path = (path or "/").split("?", 1)[0]
    if path == "/":
        return "root"
    for prefix, name in _ROUTE_RULES:
        if path == prefix or path.startswith(
                prefix if prefix.endswith("/") else prefix + "/"):
            return name
    return "static"


# ---------- safe observe hooks (a metric must not bring the site down) ----------

def _safe(fn: Callable, *args, **kwargs) -> None:
    """Any metric failure is swallowed: the site call matters more than watching it."""
    try:
        fn(*args, **kwargs)
    except Exception:
        pass


def observe_http(route: str, method: str, status: int, seconds: float) -> None:
    """Increment requests_total + observe the duration (called by the middleware itself)."""
    _safe(HTTP_REQUESTS.labels(route, method, str(status)).inc)
    _safe(HTTP_DURATION.labels(route, method).observe, seconds)


def observe_sse(outcome: str) -> None:
    """Outcome of the SSE stream: result | error | timeout | cancelled."""
    _safe(SSE_OUTCOMES.labels(outcome).inc)


def observe_external(call: str, outcome: str, seconds: float) -> None:
    """External call: duration + counter. Outcomes: ok | error | timeout |
    circuit_open | empty (a closed set at every call site)."""
    _safe(EXTERNAL_DURATION.labels(call, outcome).observe, seconds)
    _safe(EXTERNAL_CALLS.labels(call, outcome).inc)


def observe_stage(stage: str, seconds: float) -> None:
    """Per-stage timing of a search (a subscriber of the engine STAGE_HOOKS)."""
    _safe(STAGE_DURATION.labels(stage).observe, seconds)


def observe_cache(cache: str, result: str) -> None:
    """Cache lookup: result = hit | miss | negative. hit and negative serve
    content without an external call: both are counted as a hit (the
    lookups/hits pair of the dashboard)."""
    _safe(CACHE_LOOKUPS.labels(cache, result).inc)
    if result in ("hit", "negative"):
        _safe(CACHE_HITS.labels(cache).inc)


def observe_search(status: str, cache_hit: bool) -> None:
    """A search finished with the response status (ok/clarify/.../timeout/error)."""
    _safe(SEARCHES.labels(status, "hit" if cache_hit else "miss").inc)


_KNOWN_INTENTS = frozenset(
    ("this_track", "similar", "mood", "from_source", "surprise"))


def observe_search_latency(intent: str, ms: float) -> None:
    """Latency of a finished search (live and cache hit) by the intent from the
    pipeline response; a missing intent is unknown (without the cache_hit
    label: a cache hit carries intent in the cache entry, the status pair is
    watched by msm_searches). The intents are whitelisted: intent comes from
    the LLM as a free string, without the filter the label would break the
    cardinality of the series; everything outside the five scenario intents
    (legacy included) -> unknown."""
    label = intent if intent in _KNOWN_INTENTS else "unknown"
    _safe(SEARCH_LATENCY.labels(label).observe, ms)


def observe_cand_batch() -> None:
    """A batch of candidates passed the queue tap (web/pipeline.py): growth on a
    live search = the queue is alive, a flat zero = the tap is dead."""
    _safe(CAND_BATCHES.inc)


def observe_sim_pool_hit() -> None:
    """The "Find similar" pool returned the next candidate without a search
    (web/pipeline.py::_sim_from_pool): growth = saved full searches, a flat
    zero during live waves = the instant path does not fire."""
    _safe(SIM_POOL_HITS.inc)


def observe_dice_pool_hit() -> None:
    """The "Surprise me" die served a card from the ready list without a search
    (web/pipeline.py::_dice_from_pool): growth = instant die serves."""
    _safe(DICE_POOL_HITS.inc)


def observe_feedback(verdict: str, intent: str | None) -> None:
    """A "Yes" / "Nope" reaction is accepted and tied to a search (web/feedback.py):
    the verdict is hit|miss, the search type or unknown."""
    _safe(FEEDBACK.labels(verdict, intent or "unknown").inc)


def observe_link_resolve(platform: str, outcome: str) -> None:
    """Card opened by a link to another platform (web/app.py): the outcome ok|error,
    the platform soundcloud|bandcamp|vk (otherwise unknown)."""
    _safe(LINK_RESOLVE.labels(platform or "unknown", outcome).inc)


def observe_cache_invalidation(cache: str, reason: str) -> None:
    """A cache entry is deleted by feedback (web/feedback.py): growth = the cache
    stopped keeping an answer that a visitor rejected."""
    _safe(CACHE_INVALIDATIONS.labels(cache, reason).inc)


def observe_resolve(outcome: str, cache_hit: bool) -> None:
    """Opening a card through /api/resolve: ok | timeout | error."""
    _safe(RESOLVES.labels(outcome, "hit" if cache_hit else "miss").inc)


def observe_download(outcome: str) -> None:
    """Download: ok | error | limited."""
    _safe(DOWNLOADS.labels(outcome).inc)


def observe_stream(outcome: str, path: str) -> None:
    """Stream: outcome = ok | error | timeout, path = cache | pool | fast | engine."""
    _safe(STREAMS.labels(outcome, path).inc)


def observe_prepare(seconds: float, path: str) -> None:
    """Duration of an audio preparation by path (cache/pool/fast/engine)."""
    _safe(PREPARE_DURATION.labels(path).observe, seconds)


def observe_fact(outcome: str, cached: bool) -> None:
    """Fact: outcome = ok | limited | error, cached = whether it came from the cache."""
    _safe(FACTS.labels(outcome, "hit" if cached else "miss").inc)


def observe_lyrics(found: bool, cached: bool) -> None:
    """Lyrics: whether found and whether the cache served it (a negative record included)."""
    _safe(LYRICS.labels("true" if found else "false",
                        "hit" if cached else "miss").inc)


# ---------- gauges of the yt-dlp slots (waiting / work of the semaphore) ----------

_GAUGES: dict[str, Gauge] = {"ytdlp_waiting": YTDLP_WAITING,
                             "ytdlp_active": YTDLP_ACTIVE}


def _on_gauge(name: str, delta: float) -> None:
    """Dispatcher of the engine GAUGE_HOOKS: name -> gauge, delta -> inc/dec."""
    g = _GAUGES.get(name)
    if g is None:
        return
    if delta >= 0:
        _safe(g.inc, delta)
    else:
        _safe(g.dec, -delta)


# ---------- gauges of the /api/stream preparation queue ----------

def stream_prep_waiting_inc() -> None:
    _safe(STREAM_PREP_WAITING.inc)


def stream_prep_waiting_dec() -> None:
    _safe(STREAM_PREP_WAITING.dec)


def stream_prep_inflight_inc() -> None:
    _safe(STREAM_PREP_INFLIGHT.inc)


def stream_prep_inflight_dec() -> None:
    _safe(STREAM_PREP_INFLIGHT.dec)


def observe_stream_rejected(reason: str) -> None:
    """/api/stream refusal: reason = rate (429 of the hourly limit) | busy
    (503: no preparation slot within the wait ceiling)."""
    _safe(STREAM_REJECTED.labels(reason).inc)


# ---------- honeypot traps + behavior gate ----------

def _behavior_threshold() -> float:
    """The effective tighten threshold of web/behavior.py at scrape time: the
    WEB_BEHAVIOR_TIGHTEN_SCORE env with the sanity bounds of behavior._cfg (the
    single source of truth, not a copy here). Module unavailable -> the raw
    env with the default 0.8."""
    try:
        from web.behavior import _cfg
        return float(_cfg()["threshold"])
    except Exception:
        try:
            return float(os.getenv("WEB_BEHAVIOR_TIGHTEN_SCORE", "") or 0.8)
        except ValueError:
            return 0.8


# A separate collector, not a module-level Gauge with values set in
# exposition(): by_path is a dynamic label (children of a gauge, once created,
# are not swept out of REGISTRY, the test _reset of web.honeypot would leave
# ghost series), and the source is read only at scrape time, the same
# principle as the set_function gauges above. A failure of the source -> the
# family is skipped as a whole, the scrape does not fall.
class _SecurityCollector:
    """Honeypot counters (web.honeypot.snapshot(): memory of the same process)
    and the threshold of the behavior gate (the env at scrape time). The
    honeypot/behavior modules do not import metrics, there is no cycle; the
    imports are lazy: web.honeypot pulls aiosqlite/web.analytics, not needed
    before a scrape. describe() is mandatory: without it register() calls
    collect() at the import of the module, and it must be soft at scrape
    time only."""

    def describe(self):
        return [GaugeMetricFamily("msm_honeypot_hits_total",
                                  "Попадания в honeypot-ловушки с момента "
                                  "старта процесса"),
                GaugeMetricFamily("msm_honeypot_hits",
                                  "Попадания в ловушки по пути-приманке "
                                  "(конечное множество путей)", labels=["path"]),
                GaugeMetricFamily("msm_behavior_threshold",
                                  "Порог score вердикта tighten behavior-гейта "
                                  "(env WEB_BEHAVIOR_TIGHTEN_SCORE)"),
                GaugeMetricFamily("msm_behavior_tighten_total",
                                  "Вердикты tighten behavior-гейта с момента "
                                  "старта процесса (включая отдачи из кеша)"),
                GaugeMetricFamily("msm_pow_issued_total",
                                  "PoW-турникет: выдано задач"),
                GaugeMetricFamily("msm_pow_verified_total",
                                  "PoW-турникет: решено (пардон выдан)"),
                GaugeMetricFamily("msm_pow_rejected_total",
                                  "PoW-турникет: отклонено решений")]

    def collect(self):
        try:
            from web import honeypot
            snap = honeypot.snapshot()
            total = GaugeMetricFamily(
                "msm_honeypot_hits_total",
                "Попадания в honeypot-ловушки с момента старта процесса")
            total.add_metric([], float(snap.get("hits_total") or 0))
            yield total
            by_path = GaugeMetricFamily(
                "msm_honeypot_hits",
                "Попадания в ловушки по пути-приманке (конечное множество "
                "путей)", labels=["path"])
            for path, count in (snap.get("by_path") or {}).items():
                by_path.add_metric([str(path)], float(count))
            yield by_path
        except Exception:
            pass
        try:
            threshold = GaugeMetricFamily(
                "msm_behavior_threshold",
                "Порог score вердикта tighten behavior-гейта (env "
                "WEB_BEHAVIOR_TIGHTEN_SCORE)")
            threshold.add_metric([], _behavior_threshold())
            yield threshold
        except Exception:
            pass
        try:
            from web import behavior as _behavior
            tighten = GaugeMetricFamily(
                "msm_behavior_tighten_total",
                "Вердикты tighten behavior-гейта с момента старта процесса "
                "(включая отдачи из кеша)")
            tighten.add_metric(
                [], float(_behavior.snapshot().get("tighten_total") or 0))
            yield tighten
        except Exception:
            pass
        try:
            from web import pow as _pow
            snap = _pow.snapshot()
            for key, title in (
                    ("issued", "PoW-турникет: выдано задач"),
                    ("verified", "PoW-турникет: решено (пардон выдан)"),
                    ("rejected", "PoW-турникет: отклонено решений")):
                fam = GaugeMetricFamily(f"msm_pow_{key}_total", title)
                fam.add_metric([], float(snap.get(key) or 0))
                yield fam
        except Exception:
            pass


REGISTRY.register(_SecurityCollector())


# ---------- ASGI middleware: requests/duration on every route ----------

class MetricsMiddleware:
    """Pure ASGI middleware (the model is SecurityHeadersMiddleware in app.py):
    msm_http_requests_total and msm_http_request_duration_seconds on every
    route, static included (route='static'); the status and the end moment are
    caught in http.response.start / at the end of the call. /metrics itself is
    not counted (noise of the VictoriaMetrics scrape), the response body is
    not wrapped. The duration runs until the body is fully sent: SSE honestly
    shows the life of the stream."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path") or "/"
        if path == "/metrics":
            await self.app(scope, receive, send)
            return
        route = route_name(path)
        method = (scope.get("method") or "").lower()[:8]
        start = time.perf_counter()
        status_box = {"status": 500}

        async def send_wrapper(message):
            try:
                if message["type"] == "http.response.start":
                    status_box["status"] = message.get("status", 500)
            except Exception:
                pass
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            observe_http(route, method, status_box["status"],
                         time.perf_counter() - start)


# ---------- IP gate of /metrics (WEB_METRICS_ALLOW) ----------

def parse_allowlist(raw: str | None) -> list:
    """The WEB_METRICS_ALLOW env (IP/CIDR, comma separated) -> a list of ip_network.
    Garbage entries are skipped silently: the gate stands on valid ones only.
    An empty result = the /metrics route is not mounted at all."""
    nets = []
    for part in (raw or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            nets.append(ipaddress.ip_network(part, strict=False))
        except ValueError:
            continue
    return nets


def ip_allowed(host: str | None, networks: list) -> bool:
    """The direct address of the connection (scope['client'][0]) is inside at
    least one network. Non-IP strings (test hosts) and empty lists are denied."""
    if not networks or not host:
        return False
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    for net in networks:
        try:
            if addr in net:
                return True
        except TypeError:
            continue
    return False


def exposition() -> bytes:
    """The body of the /metrics response (process_*/python_* come with REGISTRY).
    generate_latest also calls _SecurityCollector softly: honeypot.snapshot()
    and the behavior threshold are read at the moment of this call, a failure
    of the source = the family is skipped, the exporter does not fall."""
    return generate_latest(REGISTRY)


CONTENT_TYPE = CONTENT_TYPE_LATEST


# ---------- subscription to the engine hooks + set_function gauges ----------

def _breaker_open(name: str) -> int:
    """State of a breaker from the observability.BREAKERS registry (0/1; on any
    failure 0, so the scrape does not fall)."""
    try:
        from services.observability import BREAKERS
        breaker = BREAKERS.get(name)
        return 1 if breaker is not None and breaker.is_open else 0
    except Exception:
        return 0


def _ytdlp_count(result: str) -> float:
    """The globals of services.media (_YTDLP_OK/_FAIL) through ytdlp_stats()."""
    try:
        from services.media import ytdlp_stats
        return float(ytdlp_stats().get(result, 0))
    except Exception:
        return 0.0


_installed = False


def install() -> None:
    """Subscribe the module to the engine hooks and set the set_function gauges.
    Idempotent; web.app.create_app calls it when the application is built. A
    double subscription would count events twice: the _installed guard."""
    global _installed
    if _installed:
        return
    _installed = True
    try:
        from services import observability as _obs
        _obs.STAGE_HOOKS.append(lambda stage, seconds:
                                observe_stage(stage, seconds))
        _obs.EXTERNAL_HOOKS.append(lambda call, outcome, seconds:
                                   observe_external(call, outcome, seconds))
        _obs.GAUGE_HOOKS.append(_on_gauge)
    except Exception:
        pass
    # breakers of the process: both sides (bothub at the LLM client, yt-dlp at media)
    for breaker in ("bothub", "yt-dlp"):
        _safe(CIRCUIT_OPEN.labels(breaker).set_function,
              lambda name=breaker: _breaker_open(name))
    for result in ("ok", "fail"):
        _safe(YTDLP_TOTAL.labels(result).set_function,
              lambda r=result: _ytdlp_count(r))
