"""Real-time behaviour gate.

The nightly behavior_sweep (web/insights.py) sees machine-like intervals
after the fact; this module moves the same ideas to the moment of the
request: by uid (puid from the msm_puid cookie or, without it, sid; the
server twins write the uid with the same priority, web/app.py::_visitor_uid)
and/or ip_hash (daily sha256, web_events.ip_hash) it reads the window of
the latest events from web_events and returns a verdict for the limit
ladder:

    {"action": "ok"|"tighten", "score": 0.0..1.7, "reasons": ["..."]}

Signals (additive weights, score >= WEB_BEHAVIOR_TIGHTEN_SCORE -> tighten):
- short_intervals   +0.50  share of intervals < 100 ms between the events of
                           the subject (>= 12 intervals and share >= 0.5; the
                           behavior:intervals heuristic of behavior_sweep
                           reused);
- machine_regular   +0.40  machine regularity: the coefficient of variation
                           of the intervals (pstdev/mean) < 0.08 with >= 12
                           intervals; a live finger gives a CV of ~0.2+,
                           timers and auto-clickers ~0;
- high_frequency    +0.35  a sustained rate > 3 events per second over the
                           whole activity span with >= 20 events (not per
                           batch: the span includes typing and reading
                           pauses, a human does not produce that);
- no_client_events  +0.25  server twins only (>= 5) and not a single client
                           event: the site is an SPA, a live browser sends at
                           least page_view/session_start (behavior:no_events
                           reused);
- no_human_events   +0.20  >= 20 client events and not a single "human" one
                           (scroll/click/play/share): a live UI inevitably
                           has clicks and scroll_depth.

Threshold philosophy: there must be no false positives. One "weak" signal
(no_human, no_client or high_frequency alone, or their sum of 0.55-0.75)
never gives tighten at the 0.8 threshold: a human with a fast finger or an
auto-clicker extension with jittered intervals stays ok. tighten requires a
combination of "hard" signals: short AND/OR regular intervals (0.9+), or a
storm together with a sign of a non-live profile.

Intervals are computed from the event ts (the client time of the event,
not the ts_recv of the batch: batching does not break the spacing), equal
ts values are merged (duplicate batches from front-end retries do not
produce fake zero intervals). Limitation: the client ts can be forged, a
careful script with randomized ts gets past the gate in the moment (the
nightly sweep and the IP ladder by volume catch it later).

The verdict cache lives in memory (TTL WEB_BEHAVIOR_CACHE_TTL, 45 s by
default, 0 = off; cap WEB_BEHAVIOR_CACHE_SIZE, 4096 by default, oldest
entries evicted): sqlite is not touched on every request. Thread-safe
(threading.Lock, sections without await). Key = (uid, ip_hash, window).

Wiring (the module itself does not touch app.py): in the /api/search and
/api/search/stream handlers (optionally /api/resolve) BEFORE
_ladder_register, for example:

    from web import behavior
    v = await behavior.verdict(app.state.events,
        uid=request.cookies.get("msm_puid") or _sid(request),
        ip_hash=app.state.events.ip_hash(ip),
        window_minutes=10)
    if v["action"] == "tighten":
        log.info("behavior tighten: %s", v["reasons"])
        # reduced quota, x0.2 at every ladder level, for this sid/ip

uid is the puid, or the sid without it (the server twins write the uid
with the same priority); ip_hash is computed by the same events.ip_hash(ip)
that wrote the events.
The 45 s cache keeps the check cheap: the heavy SELECT runs at most once
per TTL per subject. Every threshold below is set through the environment
and read on every call.
"""
import logging
import os
import statistics
import threading
import time
from collections import OrderedDict

log = logging.getLogger("web.behavior")

# ---------- signals and weights (see the module docstring) ----------

W_SHORT_INTERVALS = 0.50   # share of intervals < 100 ms
W_MACHINE_REGULAR = 0.40   # CV of the intervals ~ 0 with enough data
W_HIGH_FREQUENCY = 0.35    # sustained event rate over the span
W_NO_CLIENT = 0.25         # server twins only
W_NO_HUMAN = 0.20          # not a single "human" client event

# Client events of a live UI: any click on the document (event='click' with
# coordinates), scroll marks, play, sharing, switches. The names come from
# the allowlist web/analytics.EVENT_NAMES (app.js msmTrack).
HUMAN_EVENTS = frozenset({
    "click", "scroll_depth", "session_end", "play_start", "play_blocked",
    "share_click", "svc_click", "download_click", "chip_click",
    "lang_switch", "theme_switch", "history_clear",
})

_MAX_ROWS = 2000           # row cap of the window: no full table scan
_MIN_SPAN_SEC = 2.0        # below a 2 s span the rate is not judged (a batch spike)

_CACHE: OrderedDict[tuple, tuple[float, dict]] = OrderedDict()
_CACHE_LOCK = threading.Lock()


# ---------- env thresholds (read on every call: tuning without a restart in tests) ----------

def _env_float(name: str, default: float, lo: float, hi: float) -> float:
    try:
        value = float(os.getenv(name, "") or default)
    except ValueError:
        return default
    return max(lo, min(hi, value))


def _env_int(name: str, default: int, lo: int, hi: int) -> int:
    try:
        value = int(float(os.getenv(name, "") or default))
    except ValueError:
        return default
    return max(lo, min(hi, value))


def _cfg() -> dict:
    """All thresholds of one verdict (env over default; clamped to the sanity
    bounds, so a broken env value cannot switch the gate or the cache off
    completely)."""
    return {
        "threshold": _env_float("WEB_BEHAVIOR_TIGHTEN_SCORE", 0.8, 0.3, 1.7),
        "short_gap_sec":
            _env_float("WEB_BEHAVIOR_SHORT_GAP_MS", 100.0, 10.0, 1000.0) / 1000.0,
        "short_share": _env_float("WEB_BEHAVIOR_SHORT_SHARE", 0.5, 0.2, 1.0),
        "min_gaps": _env_int("WEB_BEHAVIOR_MIN_GAPS", 12, 5, 1000),
        "regular_cv": _env_float("WEB_BEHAVIOR_REGULARITY_CV", 0.08, 0.01, 0.5),
        "rate_per_sec": _env_float("WEB_BEHAVIOR_RATE_PER_SEC", 3.0, 0.5, 50.0),
        "rate_min_events": _env_int("WEB_BEHAVIOR_RATE_MIN_EVENTS", 20, 5, 5000),
        "no_client_min": _env_int("WEB_BEHAVIOR_NO_CLIENT_MIN", 5, 1, 1000),
        "human_min_events": _env_int("WEB_BEHAVIOR_HUMAN_MIN_EVENTS", 20, 5, 5000),
        "cache_ttl": _env_float("WEB_BEHAVIOR_CACHE_TTL", 45.0, 0.0, 300.0),
        "cache_size": _env_int("WEB_BEHAVIOR_CACHE_SIZE", 4096, 1, 100000),
    }


# ---------- reading the event window ----------


_TIGHTEN_COUNT = 0


def _count_tighten() -> None:
    global _TIGHTEN_COUNT
    _TIGHTEN_COUNT += 1


def snapshot() -> dict:
    """Behaviour gate counters since the process start (for web.metrics):
    tighten_total is how many times the "machine" verdict was returned
    (including repeat returns from the cache: every tightening of a real
    request)."""
    return {"tighten_total": _TIGHTEN_COUNT}


async def _load_events(events_db, uid: str | None, ip_hash: str | None,
                       since: float) -> list[tuple[float, str, str]]:
    """The latest _MAX_ROWS events of the window subject (ts ascending).
    A direct SELECT through events_db._db(), like insights_data: WebEventsDB
    itself has no read method by uid/ip, and analytics.py must not change.
    Database file not created yet -> empty; the database is not created for
    a verdict."""
    path = getattr(events_db, "_path", None)
    if path is not None and not path.exists():
        return []
    conn = await events_db._db()
    subject = []
    if uid is not None:
        subject.append("uid=?")
    if ip_hash is not None:
        subject.append("ip_hash=?")
    where = "ts>=?" + (f" AND ({' OR '.join(subject)})" if subject else "")
    params: list = [since]
    if uid is not None:
        params.append(uid)
    if ip_hash is not None:
        params.append(ip_hash)
    params.append(_MAX_ROWS)
    async with conn.execute(
            f"SELECT ts, event, src FROM web_events WHERE {where} "
            f"ORDER BY ts DESC LIMIT ?", params) as cur:
        rows = await cur.fetchall()
    rows.reverse()
    return [(float(ts), str(event), src or "client") for ts, event, src in rows]


# ---------- pure profile scoring ----------

def _score_profile(rows: list[tuple[float, str, str]], cfg: dict
                   ) -> tuple[float, list[str]]:
    """Signals of one profile; returns (score, reasons). A pure function:
    rows -> verdict, no database and no clock (the window is already
    filtered in _load_events)."""
    if not rows:
        return 0.0, []
    score = 0.0
    reasons: list[str] = []

    # equal ts values are merged: a batch retry does not produce fake zeros
    stamps = sorted({ts for ts, _, _ in rows})
    gaps = [b - a for a, b in zip(stamps, stamps[1:]) if b > a]
    n_gaps = len(gaps)

    # 1) abnormally short intervals (behavior:intervals reused, but as a share
    #    and not a median: less sensitive to one human pause inside a storm)
    if n_gaps >= cfg["min_gaps"]:
        short_n = sum(1 for g in gaps if g < cfg["short_gap_sec"])
        share = short_n / n_gaps
        if share >= cfg["short_share"]:
            score += W_SHORT_INTERVALS
            reasons.append(
                f"short_intervals {int(share * 100)}% of {n_gaps} gaps "
                f"< {int(cfg['short_gap_sec'] * 1000)}ms")

    # 2) machine regularity: pstdev/mean is ~0 for a timer, >= 0.2 for a finger
    if n_gaps >= cfg["min_gaps"]:
        mean = statistics.fmean(gaps)
        if mean > 0:
            cv = statistics.pstdev(gaps) / mean
            if cv < cfg["regular_cv"]:
                score += W_MACHINE_REGULAR
                reasons.append(
                    f"machine_regular cv={cv:.3f} < {cfg['regular_cv']} "
                    f"over {n_gaps} gaps (mean {mean * 1000:.0f}ms)")

    # 3) sustained rate over the activity span (typing and reading pauses included)
    span = stamps[-1] - stamps[0] if len(stamps) >= 2 else 0.0
    if len(rows) >= cfg["rate_min_events"] and span >= _MIN_SPAN_SEC:
        rate = (len(rows) - 1) / span
        if rate > cfg["rate_per_sec"]:
            score += W_HIGH_FREQUENCY
            reasons.append(
                f"high_frequency {rate:.1f} ev/sec over {span:.1f}s "
                f"({len(rows)} events)")

    # 4) server twins only: a live SPA browser always sends client events
    client_events = [event for _, event, src in rows if src == "client"]
    server_n = len(rows) - len(client_events)
    if not client_events and server_n >= cfg["no_client_min"]:
        score += W_NO_CLIENT
        reasons.append(f"no_client_events {server_n} server, 0 client")

    # 5) not a single "human" event with a large client profile
    if len(client_events) >= cfg["human_min_events"]:
        human_n = sum(1 for e in client_events if e in HUMAN_EVENTS)
        if human_n == 0:
            score += W_NO_HUMAN
            reasons.append(
                f"no_human_events {len(client_events)} client events "
                f"without scroll/click/play")

    return round(score, 2), reasons


# ---------- verdict cache ----------

def reset_cache() -> None:
    """Full cache reset (tests)."""
    with _CACHE_LOCK:
        _CACHE.clear()


def _cache_key(uid: str | None, ip_hash: str | None, window_minutes: float):
    return (uid or "", ip_hash or "", round(float(window_minutes), 3))


def _copy_verdict(verdict_dict: dict) -> dict:
    """A copy with its own reasons list: the caller and the cache each mutate
    their own instance and never step on each other."""
    return {"action": verdict_dict["action"],
            "score": verdict_dict["score"],
            "reasons": list(verdict_dict["reasons"])}


def _cache_get(key: tuple, ttl: float, now: float) -> dict | None:
    if ttl <= 0:
        return None
    with _CACHE_LOCK:
        entry = _CACHE.get(key)
        if entry is None:
            return None
        cached_at, cached = entry
        if now - cached_at > ttl:
            del _CACHE[key]
            return None
        return _copy_verdict(cached)


def _cache_put(key: tuple, verdict_dict: dict, ttl: float, size: int,
               now: float) -> None:
    if ttl <= 0:
        return
    with _CACHE_LOCK:
        _CACHE[key] = (now, _copy_verdict(verdict_dict))
        _CACHE.move_to_end(key)
        while len(_CACHE) > size:
            _CACHE.popitem(last=False)


# ---------- verdict ----------

async def verdict(events_db, uid: str | None = None,
                  ip_hash: str | None = None,
                  window_minutes: float = 10) -> dict:
    """How suspicious the subject is right now, for the limit ladder.

    uid: the puid (cookie msm_puid, the uid column of client events in
    web_events) or the sid when the cookie is missing (the server twins
    write their uid with the same priority). ip_hash: the daily sha256 from
    events_db.ip_hash(ip). Both may be given: the profile = the events of
    ANY of the labels (a puid rotation under the same IP is seen whole).
    Possible returns:
      {"action": "ok",      "score": 0.0, "reasons": []}   clean profile;
      {"action": "tighten", "score": 0.9, "reasons": ["short_intervals ...",
        "machine_regular ..."]}  reduce the quota (x0.2 by the caller's
        decision).
    Database errors must not break the request: any read failure -> ok with
    score 0.0 (the gate is conservative, the limit ladder stays the main
    protection).
    """
    uid = (uid or "").strip() or None
    ip_hash = (ip_hash or "").strip() or None
    if uid is None and ip_hash is None:
        return {"action": "ok", "score": 0.0, "reasons": []}

    cfg = _cfg()
    key = _cache_key(uid, ip_hash, window_minutes)
    now = time.time()
    cached = _cache_get(key, cfg["cache_ttl"], now)
    if cached is not None:
        if cached.get("action") == "tighten":
            _count_tighten()
        return cached

    try:
        rows = await _load_events(events_db, uid, ip_hash,
                                  now - max(0.0, window_minutes) * 60)
    except Exception:
        log.exception("behavior verdict: events read failed (uid=%s)",
                      "yes" if uid else "no")
        return {"action": "ok", "score": 0.0, "reasons": []}

    score, reasons = _score_profile(rows, cfg)
    result = {
        "action": "tighten" if score >= cfg["threshold"] else "ok",
        "score": score,
        "reasons": reasons,
    }
    if result["action"] == "tighten":
        _count_tighten()
        log.info("behavior tighten score=%.2f uid=%s: %s",
                 score, (uid or "-")[:8], "; ".join(reasons))
    _cache_put(key, result, cfg["cache_ttl"], cfg["cache_size"], now)
    return _copy_verdict(result)
