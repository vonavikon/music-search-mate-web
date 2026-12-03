"""GA4 Measurement Protocol bridge.

The server sends a narrow subset of web events to GA4 as a SECOND copy
through the Measurement Protocol (https://www.google-analytics.com/mp/collect):
no client-side scripts, the CSP does not change. Identity: client_id = puid
(the msm_puid cookie, the future GA4 client_id one to one), or
session_key/sid when there is no puid.

ENABLED ONLY with both variables set: WEB_GA4_MEASUREMENT_ID (G-XXXX...)
and WEB_GA4_API_SECRET; WEB_GA4_ENABLED=0 switches it off even with the
keys present.

What goes to GA4 (GA4_EVENT_NAMES: the funnel and conversions only):
session_start, search_start, search_done, resolve_open, verdict_hit,
share_click, svc_click, download_click. Query texts NEVER leave the
server: only the allowlisted props reach GA4 (q_len/q_lang/status);
session_start additionally carries dr (ref_origin). Bot events (is_bot)
are not sent. timestamp_micros is not set: GA4 takes the real receipt
time itself.

Reliability: enqueue() never blocks (put_nowait, a full queue = a silent
drop), any bridge failure is swallowed with a log line: analytics must
not break or delay a response. A background flusher runs every 20 s (or
at 25 events), batches <= 25 events, groups them by client_id (a GA4
payload carries one client_id per request), 3 attempts with 2/8 s
backoff, then a drop.

The network is touched ONLY through _post_json: the tests substitute this
function (web/ga4.py itself never goes to the network under tests)."""
import asyncio
import logging
import os
import re
from urllib.parse import quote

import httpx

log = logging.getLogger("web.ga4")

# Measurement Protocol endpoint (v2). The secret and the id go as query parameters.
_ENDPOINT = "https://www.google-analytics.com/mp/collect"

# The subset of events that goes to GA4: the funnel plus conversions
# (verdict_hit/share_click). page_view, junk clicks, session_end and the
# rest of EVENT_NAMES (web/analytics.py) stay in their own SQLite only.
GA4_EVENT_NAMES = frozenset({
    "session_start", "search_start", "search_done", "resolve_open",
    "verdict_hit", "share_click", "svc_click", "download_click",
})

# Props allowed into GA4: q_len/q_lang/status. q, q_norm, texts, urls:
# never (privacy: GA4 is third-party tracking).
_PARAM_ALLOWLIST = ("q_len", "q_lang", "status")

_MEASUREMENT_ID_RE = re.compile(r"^G-[A-Za-z0-9]{4,}$")

_QUEUE_MAX = 500          # queue cap: beyond it a silent drop (RAM protection)
_BATCH_MAX = 25           # events per flush pass (the GA4 limit is 25 per request; grouping by client_id keeps within it)
_FLUSH_INTERVAL_SEC = 20.0  # flusher cadence when idle
_HTTP_TIMEOUT_SEC = 5.0   # timeout of one POST
_RETRY_DELAYS_SEC = (2.0, 8.0)  # pauses between the 3 attempts, then a drop

# Module singleton state (like web/metrics.py): configured in the create_app
# lifespan, enqueue is called from the web_events insertion points.
_enabled = False
_measurement_id = ""
_api_secret = ""
_queue: asyncio.Queue | None = None
_wake: asyncio.Event | None = None
_task: asyncio.Task | None = None


def configure() -> bool:
    """Reads the environment: the bridge is on iff id and secret are present and
    it is not switched off. Called from start(); separately for tests."""
    global _enabled, _measurement_id, _api_secret
    mid = (os.getenv("WEB_GA4_MEASUREMENT_ID") or "").strip()
    secret = (os.getenv("WEB_GA4_API_SECRET") or "").strip()
    forced_off = (os.getenv("WEB_GA4_ENABLED") or "").strip().lower() in (
        "0", "false", "no", "off")
    if (not mid or not secret or forced_off
            or not _MEASUREMENT_ID_RE.match(mid)):
        _enabled = False
        _measurement_id = ""
        _api_secret = ""
        return False
    _enabled = True
    _measurement_id = mid
    _api_secret = secret
    return True


def start() -> bool:
    """Start the bridge (lifespan startup): configure() plus a background flusher
    task. Without keys it is a no-op and no task is created."""
    if not configure():
        log.info("ga4 bridge disabled (no keys or WEB_GA4_ENABLED=0)")
        return False
    global _queue, _wake, _task
    _queue = asyncio.Queue(maxsize=_QUEUE_MAX)
    _wake = asyncio.Event()
    _task = asyncio.create_task(_flusher())
    log.info("ga4 bridge enabled (measurement_id=%s)", _measurement_id)
    return True


async def shutdown() -> None:
    """Stop the flusher task (lifespan shutdown). The queue is dropped on
    shutdown: undelivered events of at most 25 seconds are not worth a
    blocking shutdown chain."""
    global _enabled, _queue, _wake, _task
    _enabled = False
    task, _task = _task, None
    if task is not None:
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
    _queue = None
    _wake = None
    log.info("ga4 bridge stopped")


def enqueue(event: dict) -> None:
    """Non-blocking enqueue of an event into the GA4 queue. The format is the
    web_events row: {name, props, uid, session_key, session_start_ts,
    search_id, is_bot}. The bridge filters by itself: foreign names, bots
    and events without an identifier (client_id = uid or session_key) are
    skipped. Never raises and never blocks (put_nowait, a silent drop when
    the queue is full)."""
    if not _enabled or _queue is None:
        return
    try:
        if event.get("is_bot"):
            return
        name = event.get("name")
        if not isinstance(name, str) or name not in GA4_EVENT_NAMES:
            return
        client_id = str(event.get("uid") or event.get("session_key")
                        or "").strip()
        if not client_id:
            return
        params: dict = {}
        props = event.get("props")
        if isinstance(props, dict):
            for key in _PARAM_ALLOWLIST:
                value = props.get(key)
                if value is not None:
                    params[key] = value
        # session_id (a number) joins GA4 sessions; the server twins have no
        # session_start_ts, so the parameter is omitted
        sst = event.get("session_start_ts")
        if isinstance(sst, (int, float)) and not isinstance(sst, bool) \
                and sst > 0:
            params["session_id"] = int(sst)
        # an active user without the client-side gtag: a standard MP technique
        params["engagement_time_msec"] = 100
        if name == "session_start" and isinstance(props, dict):
            ref = str(props.get("ref_origin") or "").strip()
            if ref:
                params["dr"] = ref  # document referrer of the entry (origin only)
        _queue.put_nowait({
            "client_id": client_id,
            "name": name,
            "params": params,
        })
        # early wake-up: no need to accumulate 25 events
        if _wake is not None and _queue.qsize() >= _BATCH_MAX:
            _wake.set()
    except asyncio.QueueFull:
        pass  # overflow: silent drop (the daily cap is small anyway)
    except Exception:
        pass  # the bridge must not break the caller


async def _flusher() -> None:
    """Cadence: sleep up to 20 s OR until the wake-up (25 in the queue), then
    drain the queue in batches of <= 25 (until it is empty)."""
    while True:
        try:
            if _wake is not None:
                try:
                    await asyncio.wait_for(_wake.wait(),
                                           timeout=_FLUSH_INTERVAL_SEC)
                except (asyncio.TimeoutError, TimeoutError):
                    pass
                _wake.clear()
            else:  # pragma: no cover: shutdown between iterations
                await asyncio.sleep(_FLUSH_INTERVAL_SEC)
            while _queue is not None and not _queue.empty():
                await flush_pending()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("ga4 flusher iteration failed")
            await asyncio.sleep(_FLUSH_INTERVAL_SEC)


async def flush_pending() -> int:
    """Take up to 25 events from the queue, group them by client_id (a GA4
    payload = one client_id) and send them. Returns the number of events
    taken."""
    if _queue is None:
        return 0
    batch = []
    while len(batch) < _BATCH_MAX and not _queue.empty():
        try:
            batch.append(_queue.get_nowait())
        except asyncio.QueueEmpty:
            break
    if not batch:
        return 0
    groups: dict[str, list[dict]] = {}
    for ev in batch:
        groups.setdefault(ev["client_id"], []).append(ev)
    for client_id, events in groups.items():
        payload = {
            "client_id": client_id,
            "events": [{"name": e["name"], "params": e["params"]}
                       for e in events],
        }
        # timestamp_micros is deliberately NOT set: the real receipt time is used
        await _send_with_retries(payload)
    return len(batch)


async def _send_with_retries(payload: dict) -> None:
    """POST /mp/collect: 2xx is ok; otherwise 3 attempts with 2/8 s backoff
    and a drop (a warning without secrets). Network exceptions are
    swallowed in _post_json."""
    url = (f"{_ENDPOINT}?measurement_id={quote(_measurement_id, safe='')}"
           f"&api_secret={quote(_api_secret, safe='')}")
    for attempt in range(len(_RETRY_DELAYS_SEC) + 1):
        try:
            ok = await _post_json(url, payload)
        except Exception:
            ok = False  # safety net: a test double must not raise
        if ok:
            return
        if attempt < len(_RETRY_DELAYS_SEC):
            await asyncio.sleep(_RETRY_DELAYS_SEC[attempt])
    log.warning("ga4 bridge dropped %d event(s) after retries",
                len(payload.get("events") or []))


async def _post_json(url: str, payload: dict) -> bool:
    """The only place where the bridge goes to the network (the tests
    substitute it). httpx is already an engine dependency (the metadata
    cascade uses it)."""
    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT_SEC) as client:
            resp = await client.post(url, json=payload)
            return 200 <= resp.status_code < 300
    except Exception:
        return False
