"""Yes and Nope verdicts from a browser that asks not to be tracked.

app.js honors Sec-GPC/DNT: behavior analytics is off as a whole (msmTrack
sends nothing). A verdict belongs to the search flow and is always sent, by
msmTrackEssential: at once, one per request and outside the shared buffer,
whose batch limit must not drop it when behavior events use it up. With
tracking on, the envelope carries the visitor identifiers (puid,
session_key, session_start_ts, event_uid); with do-not-track it carries
none. The server accepts it as for any browser: a web_feedback row, a
score in Langfuse, a cache reset on Nope.

Server rules:
- Sec-GPC/DNT request: a behavior event is neither stored nor sent to GA4,
  whatever the page sent (the page does not always see the browser signal);
  a verdict is stored with puid / session_key / session_start_ts / event_uid
  cleared. Search link and cache reset are the same as for any browser.
- A batch of verdicts only is counted by separate limiters
  (WEB_EVENTS_VERDICT_*_HOURLY), other batches by the general ones. A body
  over 64 KB gets 413 before parsing. A refused verdict batch logs one
  WARNING with the limiter level and the verdict name.
- A Sec-GPC/DNT browser gets no msm_puid visitor cookie; it does get
  msm_sid (rate limits, verdict-to-search link).
- Visitor identity in analytics and the nightly labeling are covered by
  test_insights_identity.py.

Layers checked (no network: sockets are closed by the shared fixture
tests/conftest.py::_no_network, the engine is mocked, analytics lives in
tmp):
1. app.js source: the msmTrackEssential contract, exactly two verdict
   senders, the GPC/DNT gate, no other senders;
2. server: storage and search link, limiters and 413, cookies;
3. GA4 bridge: no event name leaves a DNT browser request.
"""
import asyncio
import json
import logging
import os
import re
import sqlite3
import time
import types
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut
from web import analytics as web_analytics
from web import ga4 as web_ga4
from web import sessions as web_sessions

VID = "abc12345678"          # 11 characters of [A-Za-z0-9_-]
_BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
               "AppleWebKit/605.1.15 (KHTML, like Gecko) "
               "Version/17.1 Safari/605.1.15")
PUID = "b" * 32
SRC = Path(__file__).resolve().parents[2] / "web" / "static" / "app.js"

# Both headers read by msmDntOff in app.js and by _dnt_off on the server.
DNT_HEADERS = [pytest.param({"DNT": "1"}, id="dnt"),
               pytest.param({"Sec-GPC": "1"}, id="gpc")]

# Sources the untracked path must never read: the visitor cookie, the
# session keys in sessionStorage and the envelope fields.
IDENTIFIER_SOURCES = (
    "msmCookiePuid", "document.cookie", "sessionStorage", "sesStore",
    "MSM_SK_KEY", "MSM_ST_KEY", "msm_sk", "msm_st", "msmKey", "msmStartTs",
    "msmUuid", "puid", "session_key", "session_start_ts", "event_uid",
)

FEEDBACK_COLS = "search_id, session_id, video_id, verdict, intent, chain_pos, lang"
TRACE_COL = ", trace_id"

# /api/events body limit: one byte more gets 413.
MAX_BODY = 65536


# ---------- helpers ----------

def _cand(vid=VID):
    return Candidate(vid, "Artist - Track", "Artist - Topic", 240, 1000, 0.9,
                     source="youtube")


def _out(vid=VID, intent="this_track"):
    return SearchOut(intent=intent, signals={}, queries=["q"], assoc=[],
                     candidates=[_cand(vid)], best_index=0, confidence="high")


@pytest.fixture
def engine(monkeypatch, quiet_card_meta):
    """The search engine is mocked; the card cascade is silenced by the
    quiet_card_meta fixture from conftest: otherwise every search with a
    winner would call iTunes, hidden by the local socket ban and invisible in
    the result."""
    state = {"calls": 0, "out": _out()}

    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          excluded_artists=None, excluded_titles=None,
                          on_progress=None, metadata_svc=None, trace=None):
        state["calls"] += 1
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


# All limits are generous; limiter tests set their own level (None in
# make_client removes the variable, so the default value applies).
ENV = {
    "BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "", "LASTFM_API_KEY": "",
    "WEB_CLEANUP_INTERVAL_SEC": "0",
    "WEB_RATE_LIMIT_PER_HOUR": "100000",
    "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
    "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000",
    "WEB_EVENTS_BATCHES_PER_HOUR": "100000",
    "WEB_EVENTS_IP_HOURLY": "100000",
    "WEB_EVENTS_SUBNET_HOURLY": "100000",
    "WEB_EVENTS_VERDICT_SESSION_HOURLY": "100000",
    "WEB_EVENTS_VERDICT_IP_HOURLY": "100000",
    "WEB_EVENTS_VERDICT_SUBNET_HOURLY": "100000",
}

# Default values for the general limiters and for the verdict limiters.
GENERAL_LIMITS = {"WEB_EVENTS_BATCHES_PER_HOUR": None, "WEB_EVENTS_IP_HOURLY": None,
                  "WEB_EVENTS_SUBNET_HOURLY": None}
VERDICT_LIMITS = {"WEB_EVENTS_VERDICT_SESSION_HOURLY": None,
                  "WEB_EVENTS_VERDICT_IP_HOURLY": None,
                  "WEB_EVENTS_VERDICT_SUBNET_HOURLY": None}

GA4_KEYS = ("WEB_GA4_MEASUREMENT_ID", "WEB_GA4_API_SECRET", "WEB_GA4_ENABLED")


@pytest.fixture(autouse=True)
def _ga4_clean(monkeypatch):
    """The GA4 bridge is off without its keys (the module singleton must not
    leak between tests); bridge globals are reset after the test even when the
    test itself changed them."""
    for key in GA4_KEYS:
        monkeypatch.delenv(key, raising=False)
    yield
    web_ga4._enabled = False
    web_ga4._measurement_id = ""
    web_ga4._api_secret = ""
    web_ga4._task = None
    web_ga4._queue = None
    web_ga4._wake = None


@pytest.fixture
def make_client(monkeypatch, engine):
    """App with its lifecycle started (stores live in app.state).

    _make(env=..., sid=True, client_addr=None): env overrides ENV (None removes
    the variable, so the default applies); sid=False starts without an msm_sid
    cookie and the site issues it (for cookie tests); client_addr is the direct
    client address (127.0.0.1 is a trusted proxy, then X-Forwarded-For is
    read). Several clients in one test are several visitors on one database.
    """
    made = []

    def _make(env=None, sid=True, client_addr=None):
        # The app is not built until the engine is patched.
        assert web_pipeline.search_candidates.__name__ == "fake_search", (
            "движок поиска не подменён — приложение не собираем")
        for key, value in ENV.items():
            monkeypatch.setenv(key, value)
        for key, value in (env or {}).items():
            if value is None:
                monkeypatch.delenv(key, raising=False)
            else:
                monkeypatch.setenv(key, str(value))
        c = TestClient(web_app.create_app(),
                       **({"client": client_addr} if client_addr else {}))
        c.__enter__()
        if sid:
            c.cookies.set("msm_sid", uuid.uuid4().hex)
        made.append(c)
        return c

    yield _make
    for c in reversed(made):
        c.__exit__(None, None, None)


@pytest.fixture
def seen_metrics(monkeypatch):
    seen = {"feedback": [], "invalidated": []}
    monkeypatch.setattr(web_app.metrics, "observe_feedback",
                        lambda v, i: seen["feedback"].append((v, i)))
    monkeypatch.setattr(web_app.metrics, "observe_cache_invalidation",
                        lambda cache, reason: seen["invalidated"].append((cache, reason)))
    return seen


@pytest.fixture
def scores(monkeypatch):
    """Langfuse scoring stub with a deterministic wait.

    The handler submits the score to a thread pool (run_in_executor) and
    responds without waiting for it. A counter wraps run_in_executor, so after
    the response the number of submissions is known and wait() only waits for
    each one to run: no fixed sleep and no window for a late call."""
    box = types.SimpleNamespace(calls=[], submitted=[])

    def fake_score(*args):
        box.calls.append(args)

    monkeypatch.setattr(web_app, "score_feedback", fake_score)

    real = asyncio.BaseEventLoop.run_in_executor

    def counting(self, executor, func, /, *args, **kwargs):
        if func is fake_score:
            box.submitted.append(args)
        return real(self, executor, func, *args, **kwargs)

    monkeypatch.setattr(asyncio.BaseEventLoop, "run_in_executor", counting)

    def wait(timeout=5.0):
        deadline = time.time() + timeout
        while len(box.calls) < len(box.submitted) and time.time() < deadline:
            time.sleep(0.01)
        return list(box.calls), len(box.submitted)

    box.wait = wait
    return box


def _q() -> str:
    """Unique query: the search cache lives in a file and outlives tests."""
    return "song " + uuid.uuid4().hex[:10]


def _db_path() -> Path:
    return Path(os.environ["WEB_DATA_DIR"]) / "web-events.db"


def _rows(query: str, params=()) -> list:
    """Read web-events.db over a second connection (WAL: app commits are visible)."""
    con = sqlite3.connect(_db_path())
    try:
        return con.execute(query, params).fetchall()
    finally:
        con.close()


async def _count(table: str) -> int:
    """Row count of an analytics table.

    The store opens lazily: when no event was written, the file has no tables
    yet, so an empty schema is created by a connection on the loop of the test
    itself (same approach as test_insights.py)."""
    db = web_analytics.WebEventsDB(_db_path(), salt="s")
    try:
        async with (await db._db()).execute(f"SELECT COUNT(*) FROM {table}") as cur:
            return (await cur.fetchone())[0]
    finally:
        await db.aclose()


def _search(c, q=None, headers=None, **params) -> dict:
    r = c.get("/api/search", params={"q": q or _q(), **params}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _item(kind: str, **props) -> dict:
    """Exactly what msmTrackEssential sends under do-not-track (app.js): no
    puid / session_key / session_start_ts / event_uid."""
    return {"event": kind, "ts": int(time.time() * 1000), "props": props}


def _full_item(kind: str, **props) -> dict:
    """The same event from an ordinary browser: the full msmTrack envelope."""
    return {"event": kind, "ts": int(time.time() * 1000), "puid": PUID,
            "session_key": "sk-1", "session_start_ts": 1760000000,
            "event_uid": "e-1", "props": props}


def _envelope(kind: str, **props) -> list:
    """A batch of one event: how a verdict is sent."""
    return [_item(kind, **props)]


def _full(kind: str, **props) -> list:
    return [_full_item(kind, **props)]


def _post(c, body, headers=None):
    return c.post("/api/events", json=body, headers=headers)


CLICK = [{"event": "click", "props": {}}]                      # general batch
VERDICT = [{"event": "verdict_hit", "props": {"video_id": VID}}]  # verdict only


def _body_of_size(total: int) -> bytes:
    """Valid JSON batch of exactly total bytes: eight clicks with the weight in
    props.pad (each event keeps props under the 8192 limit, so it is stored)."""
    n = 8
    base = json.dumps([{"event": "click", "props": {"pad": ""}} for _ in range(n)])
    each, extra = divmod(total - len(base), n)
    pads = [each] * n
    pads[0] += extra
    return json.dumps([{"event": "click", "props": {"pad": "a" * p}} for p in pads]).encode()


def _warnings(caplog) -> list:
    return [r.getMessage() for r in caplog.records
            if r.name == "web.app" and r.levelno == logging.WARNING]


# ---------- 1. app.js source ----------

def _src() -> str:
    return SRC.read_text(encoding="utf-8")


def _fn_src(head: str) -> str:
    """Arrow function source from its declaration line to the next declaration
    of the same level, without block comments."""
    src = _src()
    start = src.index(head)
    end = src.index("\n  const ", start + len(head))
    return re.sub(r"/\*.*?\*/", "", src[start:end], flags=re.S)


def _body(fn: str) -> str:
    """Arrow function code that follows "=> {"."""
    return fn.split("=> {", 1)[1].strip()


# The four fields msmTrackEssential sets only when tracking is on.
IDENTIFIER_LINES = {
    "puid": "item.puid = msmCookiePuid();",
    "session_key": "item.session_key = msmKey;",
    "session_start_ts": "item.session_start_ts = msmStartTs;",
    "event_uid": "item.event_uid = msmUuid();",
}


def test_essential_sender_declared_next_to_batcher():
    """msmTrackEssential is declared after msmTrack and before msmSend, in one
    analytics sender block."""
    src = _src()
    assert "const msmTrackEssential = (event, props)" in src
    track = src.index("const msmTrack = (event, props)")
    essential = src.index("const msmTrackEssential = (event, props)")
    send = src.index("const msmSend = (batch)")
    assert track < essential < send


def test_only_two_verdict_calls_use_essential_sender():
    """Exactly two verdicts, Yes and Nope, are sent through msmTrackEssential;
    they are not sent through msmTrack, and no other event uses it."""
    src = _src()
    assert src.count("msmTrackEssential('verdict_hit'") == 1
    assert src.count("msmTrackEssential('verdict_miss'") == 1
    assert "msmTrack('verdict_" not in src
    assert len(re.findall(r"msmTrackEssential\(", src)) == 2


def test_essential_always_one_request_identifiers_only_when_tracked():
    """msmTrackEssential contract: each call sends one POST at once with
    keepalive and an array of exactly one {event, ts, props}, bypassing the
    buffer. Visitor identifiers (puid, session_key, session_start_ts,
    event_uid) are added only when tracking is on; the do-not-track path never
    reads them. No retries, no timers, no exception escapes."""
    fn = _fn_src("const msmTrackEssential = (event, props)")
    body = _body(fn)
    gate = re.search(r"if \(msmOn\) \{\n(.*?)\n {6}\}\n", body, flags=re.S)
    assert gate, "нет блока «if (msmOn) { ... }»"
    inside, outside = gate.group(1), body[:gate.start()] + body[gate.end():]

    assert "const item = { event: event, ts: Date.now(), props: props || {} };" in outside
    for name, line in IDENTIFIER_LINES.items():
        assert inside.count(line) == 1, name      # set when tracking is on
        assert line not in outside                # and only when it is on
    # Outside the gate: no identifier source and no write to item.
    leaked = [name for name in IDENTIFIER_SOURCES if name in outside]
    assert leaked == [], "путь без отслеживания читает: %s" % ", ".join(leaked)
    assert not re.search(r"\bitem\.\w+\s*=", outside)

    assert body.count("fetch(MSM_EVENT_URL, {") == 1     # one request per call
    fetch_at = outside.index("fetch(MSM_EVENT_URL, {")   # and it is outside the gate
    tail = outside[fetch_at:]
    assert "method: 'POST'" in tail
    assert "keepalive: true" in tail
    assert "headers: { 'Content-Type': 'application/json' }" in tail
    assert "body: JSON.stringify([item])," in tail       # one event per request
    assert ").catch(" in tail   # a network failure or a non-2xx leaves no unhandled promise
    # (the browser itself logs the failed request; it is not a page error)
    # no other tracking branch: the request goes out for any msmOn
    assert "msmOn" not in outside and "return" not in outside

    for token in ("msmBuf", "msmSend", "msmFlush", "msmFlushLeave",
                  "sendBeacon", "setTimeout", "setInterval", "msmTrack("):
        assert token not in body, token
    assert body.startswith("try {")
    assert body.endswith("} catch (e) {  }\n  };")


def test_tracking_off_gate_untouched_and_no_other_sender():
    """One GPC/DNT gate per page; msmTrack sends nothing when tracking is off.
    /api/events has three senders: msmTrackEssential, the msmSend batch (two
    calls, both behind the gate) and the sendBeacon fallback in msmFlushLeave.
    The endpoint is one literal, the MSM_EVENT_URL constant, so a sender with
    a literal '/api/events' cannot escape the count."""
    src = _src()
    assert "globalPrivacyControl" in src and "doNotTrack" in src
    assert "let msmOn = !msmDntOff();" in src
    assert len(re.findall(r"\bmsmOn\s*=[^=]", src)) == 1
    assert _body(_fn_src("const msmTrack = (event, props)")).startswith(
        "if (!msmOn) return;")

    assert len(re.findall(r"\bmsmSend\(", src)) == 2      # exactly two calls
    for name in ("msmFlush", "msmFlushLeave"):
        assert _body(_fn_src("const %s = " % name)).startswith("if (!msmOn"), name
    assert len(re.findall(r"fetch\(MSM_EVENT_URL,", src)) == 2
    assert len(re.findall(r"sendBeacon\(MSM_EVENT_URL,", src)) == 1
    assert src.count("/api/events") == 1
    assert "const MSM_EVENT_URL = '/api/events';" in src


# ---------- 2. server: verdict from a DNT browser ----------

def _miss_flow(make_client, headers, envelope):
    """A separate visitor: a live search, then Nope on its result.
    Returns what was written for the search and the visitor of this run."""
    c = make_client()
    res = _search(c, q=_q(), headers=headers)
    r = _post(c, envelope("verdict_miss", search_id=res["search_id"],
                          video_id=VID, intent="this_track", chain_pos=0),
              headers=headers)
    assert r.status_code == 200 and r.json() == {"accepted": 1}
    return {
        "sid": c.cookies.get("msm_sid"),
        "search_id": res["search_id"],
        "feedback": _rows("SELECT " + FEEDBACK_COLS + TRACE_COL + " FROM web_feedback "
                          "WHERE search_id=?", (res["search_id"],)),
        "event": _rows("SELECT event, src, search_id, props FROM web_events "
                       "WHERE event='verdict_miss' AND search_id=?",
                       (res["search_id"],)),
    }


@pytest.mark.parametrize("dnt_header", DNT_HEADERS)
def test_dnt_verdict_recorded_like_normal_browser(monkeypatch, engine, dnt_header, make_client):
    """Same flow (search + Nope) from an ordinary browser and from a
    do-not-track browser: web_feedback rows match in every field except the
    search and session ids; the trace of the live search is written in both
    cases."""
    headers = {"User-Agent": _BROWSER_UA, **dnt_header}
    normal = _miss_flow(make_client, {"User-Agent": _BROWSER_UA}, _full)
    dnt = _miss_flow(make_client, headers, _envelope)

    for flow in (normal, dnt):
        assert len(flow["feedback"]) == 1
        search_id, sid, vid, verdict, intent, chain, lang, trace = flow["feedback"][0]
        assert search_id == flow["search_id"] and sid == flow["sid"]
        assert (vid, verdict, intent, chain, lang) == (VID, "miss", "this_track", 0, "ru")
        assert isinstance(trace, str) and len(trace) == 32   # trace of the live search
    assert dnt["feedback"][0][2:7] == normal["feedback"][0][2:7]

    # The event itself: client-side, with the search id in a column and the same props.
    for flow in (normal, dnt):
        assert len(flow["event"]) == 1
        event, src, search_id, props_json = flow["event"][0]
        assert (event, src, search_id) == ("verdict_miss", "client", flow["search_id"])
        assert '"video_id": "abc12345678"' in props_json
    # Identifier columns hold exactly what the client sent.
    sql = ("SELECT uid, session_key, session_start_ts, event_uid FROM web_events "
           "WHERE event='verdict_miss' AND search_id=?")
    assert _rows(sql, (dnt["search_id"],)) == [(None, None, None, None)]
    assert _rows(sql, (normal["search_id"],)) == [(PUID, "sk-1", 1760000000, "e-1")]


@pytest.mark.parametrize("dnt_header", DNT_HEADERS)
def test_dnt_miss_removes_cached_answer(monkeypatch, engine, seen_metrics, dnt_header, make_client):
    """Nope from a DNT browser on a cached answer: the verdict is stored and
    the vote counts as for any browser. The cache entry is removed from the
    third address, and the next identical search goes through the engine."""
    headers = {"User-Agent": _BROWSER_UA, **dnt_header}
    c = make_client()
    q = _q()
    first = _search(c, q=q, headers=headers)
    hit = _search(c, q=q, headers=headers)
    assert hit.get("cache") is True and hit["search_id"] != first["search_id"]

    r = _post(c, _envelope("verdict_miss", search_id=hit["search_id"],
                           video_id=VID, intent="this_track", chain_pos=0),
              headers=headers)
    assert r.status_code == 200 and r.json() == {"accepted": 1}

    assert _rows("SELECT " + FEEDBACK_COLS + TRACE_COL + " FROM web_feedback") == [
        (hit["search_id"], c.cookies.get("msm_sid"), VID, "miss", "this_track", 0, "ru", None)]
    assert seen_metrics["feedback"] == [("miss", "this_track")]
    assert seen_metrics["invalidated"] == []
    assert _search(c, q=q, headers=headers).get("cache") is True

    for addr in (("203.0.113.10", 5000), ("198.51.100.11", 5000)):
        other = make_client(client_addr=addr)
        other_hit = _search(other, q=q, headers=headers)
        assert other_hit.get("cache") is True
        r = _post(other, _envelope("verdict_miss", search_id=other_hit["search_id"],
                                   video_id=VID), headers=headers)
        assert r.status_code == 200 and r.json() == {"accepted": 1}
    assert seen_metrics["invalidated"] == [("search", "feedback")]
    after = _search(c, q=q, headers=headers)
    assert after.get("cache") is not True and engine["calls"] == 2


def test_dnt_verdict_scored_in_langfuse(monkeypatch, engine, scores, make_client):
    """The search trace is scored in Langfuse without identifiers too: exactly
    one call with the hit flag and the track rank; a retry is not submitted."""
    c = make_client()
    res = _search(c, headers={"DNT": "1"})
    r = _post(c, _envelope("verdict_hit", search_id=res["search_id"],
                           video_id=VID, intent="this_track", chain_pos=3),
              headers={"DNT": "1"})
    assert r.status_code == 200
    calls, submitted = scores.wait()
    assert submitted == 1 and len(calls) == 1
    trace_id, hit, rank, vid = calls[0]
    assert len(trace_id) == 32 and hit is True and rank == 3 and vid == VID


@pytest.mark.parametrize("variant", [
    pytest.param("absent", id="fields-absent"),   # the client sends no fields
    pytest.param("empty", id="fields-empty"),     # the same fields with empty values
])
def test_essential_envelope_without_identifiers_accepted(monkeypatch, engine, variant, make_client):
    """An envelope without puid / session_key / session_start_ts / event_uid
    (fields absent or empty) is accepted: 200, the verdict is stored and linked
    to its search, identifier columns are NULL. Without ts the server time is
    used."""
    c = make_client()
    res = _search(c, headers={"DNT": "1"})
    item = {"event": "verdict_hit", "props": {
        "search_id": res["search_id"], "video_id": VID, "intent": "this_track", "chain_pos": 0}}
    if variant == "empty":
        item.update(puid="", session_key="", session_start_ts=None, event_uid=None)
    r = _post(c, [item], headers={"DNT": "1"})
    assert r.status_code == 200 and r.json() == {"accepted": 1}
    assert _rows("SELECT verdict FROM web_feedback") == [("hit",)]
    fresh, *row = _rows("SELECT ABS(ts - strftime('%s', 'now')) < 60, event, src, "
                        "search_id, uid, session_key, session_start_ts, event_uid "
                        "FROM web_events WHERE event='verdict_hit'")[0]
    assert fresh == 1                            # no ts: server time
    assert tuple(row) == ("verdict_hit", "client", res["search_id"],
                          None, None, None, None)


def test_dnt_verdict_of_other_session_is_rejected(monkeypatch, engine, seen_metrics, make_client):
    """Without identifiers the search link rests on the session cookie alone:
    a verdict from a DNT browser on someone else's search is not stored and
    does not touch the cache."""
    headers = {"DNT": "1"}
    c = make_client()
    q = _q()
    _search(c, q=q, headers=headers)
    hit = _search(c, q=q, headers=headers)
    assert hit.get("cache") is True

    c.cookies.set("msm_sid", uuid.uuid4().hex)   # another visitor
    r = _post(c, _envelope("verdict_miss", search_id=hit["search_id"], video_id=VID),
              headers=headers)
    assert r.status_code == 200 and r.json() == {"accepted": 1}
    assert _rows("SELECT COUNT(*) FROM web_feedback") == [(0,)]
    assert seen_metrics["feedback"] == [] and seen_metrics["invalidated"] == []
    assert _rows("SELECT search_id FROM web_events WHERE event='verdict_miss'") == [(None,)]
    assert _search(c, q=q, headers=headers).get("cache") is True


def test_dnt_visit_keeps_flag_after_verdict(monkeypatch, engine, make_client):
    """A DNT browser visit keeps dnt=1 after its verdict, so the nightly
    labeling (web/insights.py) still does not count the visit as a script."""
    c = make_client()
    res = _search(c, headers={"Sec-GPC": "1"})
    _post(c, _envelope("verdict_hit", search_id=res["search_id"], video_id=VID),
          headers={"Sec-GPC": "1"})
    assert _rows("SELECT dnt FROM web_visits") == [(1,)]


# ---------- 2a. what is stored from a do-not-track request ----------

@pytest.mark.parametrize("dnt_header", DNT_HEADERS)
def test_dnt_drops_behaviour_and_deidentifies_verdicts(
        monkeypatch, engine, dnt_header, make_client):
    """A Sec-GPC/DNT request brings a general batch with identifiers (the page
    may not see the browser signal): behavior events are not stored; verdicts
    are stored linked to the search and without puid / session_key /
    session_start_ts / event_uid, whatever the client sent. The visit has
    dnt=1 and holds only the server twin and verdicts. Nothing reaches GA4."""
    ga4_calls = []
    monkeypatch.setattr(web_app.ga4, "enqueue", lambda ev: ga4_calls.append(ev["name"]))
    headers = {"User-Agent": _BROWSER_UA, **dnt_header}
    c = make_client()
    res = _search(c, headers=headers)
    r = _post(c, [
        _full_item("page_view", vw=1280, vh=800),
        _full_item("session_start", entry="organic"),
        _full_item("search_done", status="ok"),       # the server twin has the same event name
        _full_item("verdict_hit", search_id=res["search_id"], video_id=VID,
                   intent="this_track", chain_pos=0),
        {"event": "verdict_miss", "ts": int(time.time() * 1000), "puid": PUID,
         "session_key": "sk-1", "session_start_ts": 1760000000, "event_uid": "e-2",
         "props": {"video_id": VID}},
    ], headers=headers)
    assert r.status_code == 200 and r.json() == {"accepted": 2}

    sql = ("SELECT event, uid, session_key, session_start_ts, event_uid, src "
           "FROM web_events ORDER BY id")
    assert _rows(sql) == [
        ("search_done", c.cookies.get("msm_sid"), None, None, None, "server"),
        ("verdict_hit", None, None, None, None, "client"),
        ("verdict_miss", None, None, None, None, "client"),
    ]
    assert _rows("SELECT search_id FROM web_events WHERE event='verdict_hit'") == [
        (res["search_id"],)]
    assert _rows("SELECT verdict FROM web_feedback") == [("hit",)]
    assert _rows("SELECT dnt, events FROM web_visits") == [(1, 3)]
    assert ga4_calls == []


@pytest.mark.parametrize("dnt_header", DNT_HEADERS)
async def test_dnt_behaviour_only_batch_stores_nothing(monkeypatch, engine, dnt_header, make_client):
    """A batch without verdicts from a do-not-track request writes neither
    events nor a visit (the store is not opened at all); the response accepts
    0."""
    c = make_client()
    r = _post(c, [_full_item("page_view"), _full_item("click", x=0.5)], headers=dnt_header)
    assert r.status_code == 200 and r.json() == {"accepted": 0}
    assert not _db_path().exists() or await _count("web_events") == 0
    assert await _count("web_visits") == 0


def test_dnt_mixed_batch_counts_as_verdict_batch(monkeypatch, engine, make_client):
    """A mixed batch from a DNT browser holds verdicts only, so it is counted
    by the verdict limiter and not the general one (here squeezed to one): the
    general budget is untouched and a batch without verdicts still passes."""
    c = make_client(env={"WEB_EVENTS_BATCHES_PER_HOUR": "1"})
    headers = {"DNT": "1"}
    mixed = [{"event": "click", "props": {}},
             {"event": "verdict_hit", "props": {"video_id": VID}}]
    for _ in range(3):
        assert _post(c, mixed, headers=headers).json() == {"accepted": 1}
    assert _post(c, CLICK, headers=headers).json() == {"accepted": 0}
    assert _post(c, CLICK, headers=headers).status_code == 429


# ---------- 2b. batch limiters and the body limit ----------

def test_general_budget_does_not_touch_verdict_batches(monkeypatch, engine, make_client):
    """Default limits: the 61st general batch in an hour gets 429, verdict
    batches are still accepted after that, and the general limiter stays
    closed."""
    c = make_client(env=GENERAL_LIMITS | VERDICT_LIMITS)
    for _ in range(60):
        assert _post(c, CLICK).status_code == 200
    assert _post(c, CLICK).status_code == 429          # 61st general batch
    for _ in range(3):
        assert _post(c, VERDICT).json() == {"accepted": 1}
    assert _post(c, CLICK).status_code == 429


def test_mixed_batch_counts_against_general_limiters(monkeypatch, engine, make_client, caplog):
    """A mixed batch (verdict + click) is general: these batches use up the
    general limiter (3) and leave the verdict limiter (2) untouched. The 429
    response for a verdict batch is the same as for a general one."""
    c = make_client(env={"WEB_EVENTS_BATCHES_PER_HOUR": "3",
                         "WEB_EVENTS_VERDICT_SESSION_HOURLY": "2"})
    mixed = [{"event": "verdict_hit", "props": {"video_id": VID}},
             {"event": "click", "props": {}}]
    with caplog.at_level(logging.WARNING):
        for _ in range(3):
            assert _post(c, mixed).json() == {"accepted": 2}
        general_429 = _post(c, mixed)
        assert general_429.status_code == 429          # fourth mixed batch
        assert _post(c, VERDICT).json() == {"accepted": 1}   # verdict budget is free
        assert _post(c, VERDICT).json() == {"accepted": 1}
        verdict_429 = _post(c, VERDICT)
        assert _post(c, CLICK).status_code == 429      # general limiter is still closed
    assert verdict_429.status_code == 429
    assert verdict_429.json() == general_429.json() == {
        "detail": "Слишком много запросов, подождите немного и попробуйте снова."}
    # A general 429 logs nothing; a verdict batch logs one WARNING with the level.
    assert len(_warnings(caplog)) == 1
    assert "level=session" in _warnings(caplog)[0] and "verdict_hit" in _warnings(caplog)[0]


def test_verdict_budget_241st_is_429_with_one_warning(
        monkeypatch, engine, make_client, caplog):
    """The default verdict limit is 240: the 241st verdict batch in an hour
    gets 429 and exactly one WARNING with the level and the verdict name,
    without the search text; the response body is the same as for a general
    refusal."""
    c = make_client(env=VERDICT_LIMITS, client_addr=("127.0.0.1", 50000))
    search_id = "c" * 32
    verdict = [{"event": "verdict_hit", "props": {"search_id": search_id, "video_id": VID}}]

    def xff(i):       # each request from its own address, so the ip and subnet levels do not interfere
        return {"X-Forwarded-For": f"10.{i // 250}.{i % 250}.7"}

    with caplog.at_level(logging.WARNING):
        for i in range(240):
            assert _post(c, verdict, headers=xff(i)).status_code == 200, i
        refused = _post(c, verdict, headers=xff(240))
    assert refused.status_code == 429 and refused.json() == {
        "detail": "Слишком много запросов, подождите немного и попробуйте снова."}
    warned = _warnings(caplog)
    assert len(warned) == 1
    assert "level=session" in warned[0] and "verdict_hit" in warned[0]
    assert search_id not in warned[0] and VID not in warned[0]
    assert _rows("SELECT COUNT(*) FROM web_events WHERE event='verdict_hit'") == [(240,)]

    # Refusal at the ip level: the limiter is squeezed to 5, a new session each time.
    same_ip = {"X-Forwarded-For": "11.0.0.9"}
    with caplog.at_level(logging.WARNING):
        c2 = make_client(env={"WEB_EVENTS_VERDICT_IP_HOURLY": "5"},
                         client_addr=("127.0.0.1", 50000))
        for i in range(5):
            assert _post(c2, VERDICT, headers=same_ip | {"Cookie": f"msm_sid={i:032x}"}).status_code == 200
        refused = _post(c2, VERDICT, headers=same_ip | {"Cookie": "msm_sid=" + "f" * 32})
    assert refused.status_code == 429
    warned = _warnings(caplog)
    assert len(warned) == 2 and "level=ip" in warned[1] and "verdict_hit" in warned[1]

    # Refusal at the subnet level: squeezed to 3, different sessions and addresses within one /24.
    with caplog.at_level(logging.WARNING):
        c3 = make_client(env={"WEB_EVENTS_VERDICT_SUBNET_HOURLY": "3"},
                         client_addr=("127.0.0.1", 50000))
        for i in range(3):
            assert _post(c3, VERDICT, headers={
                "X-Forwarded-For": f"9.9.3.{i}", "Cookie": f"msm_sid={i:032x}"}).status_code == 200
        refused = _post(c3, VERDICT, headers={
            "X-Forwarded-For": "9.9.3.99", "Cookie": "msm_sid=" + "e" * 32})
    assert refused.status_code == 429
    warned = _warnings(caplog)
    assert len(warned) == 3 and "level=subnet" in warned[2] and "verdict_hit" in warned[2]


def test_oversized_body_is_413_before_any_parse(monkeypatch, engine, make_client):
    """A body over 64 KB gets 413 before parsing: garbage instead of JSON does
    not give 400 and no limiter slot is spent. A declared Content-Length is
    refused without reading the body; without Content-Length (chunked) the
    limit is enforced while reading. Exactly 64 KB is accepted."""
    reads = []                                   # how many times the body was read
    real_read = web_app._body_up_to

    async def spy_read(request, limit):
        reads.append(limit)
        return await real_read(request, limit)

    monkeypatch.setattr(web_app, "_body_up_to", spy_read)
    c = make_client(env={"WEB_EVENTS_BATCHES_PER_HOUR": "2"})
    json_type = {"Content-Type": "application/json"}
    too_large = {"detail": "body too large"}

    over = c.post("/api/events", content=b"x" * (MAX_BODY + 1), headers=json_type)
    assert over.status_code == 413 and over.json() == too_large
    assert reads == []                           # Content-Length known: no read

    at_limit = _body_of_size(MAX_BODY)
    assert len(at_limit) == MAX_BODY
    r = c.post("/api/events", content=at_limit, headers=json_type)
    assert r.status_code == 200 and r.json() == {"accepted": 8}
    assert reads == [MAX_BODY]

    def chunks():
        yield b"x" * 40000
        yield b"x" * 40000

    chunked = c.post("/api/events", content=chunks(), headers=json_type)
    assert chunked.status_code == 413 and chunked.json() == too_large
    assert len(reads) == 2                       # here the body had to be read

    assert _post(c, CLICK).status_code == 200      # second general slot is free
    assert _post(c, CLICK).status_code == 429      # there is no third
    assert _rows("SELECT COUNT(*) FROM web_events") == [(9,)]


def test_flood_with_both_budgets_burnt_is_refused_without_reading(
        monkeypatch, engine, make_client):
    """Flood guard. The batch type is known only after parsing, so a request
    over the limits would otherwise be read and parsed, up to 64 KB each. A
    client burnt by address in both limiter families gets 429 before the body
    is read (even with an oversized body: 429, not 413). While at least one
    family is open, the body is read as usual."""
    reads = []                                   # how many times the body was read
    real_read = web_app._body_up_to

    async def spy_read(request, limit):
        reads.append(limit)
        return await real_read(request, limit)

    monkeypatch.setattr(web_app, "_body_up_to", spy_read)
    json_type = {"Content-Type": "application/json"}
    limited = {"detail": "Слишком много запросов, подождите немного и попробуйте снова."}

    c = make_client(env={"WEB_EVENTS_IP_HOURLY": "2", "WEB_EVENTS_VERDICT_IP_HOURLY": "2"})
    for _ in range(2):
        assert _post(c, CLICK).status_code == 200      # the general family is burnt for this address
    for _ in range(2):
        assert _post(c, VERDICT).status_code == 200    # and the verdict family too
    n_reads = len(reads)
    refused = c.post("/api/events", content=b"x" * (MAX_BODY + 1), headers=json_type)
    assert refused.status_code == 429 and refused.json() == limited   # the guard runs before the size check
    assert _post(c, VERDICT).status_code == 429
    assert _post(c, CLICK).status_code == 429
    assert len(reads) == n_reads                 # none of the three bodies was read

    # One family (verdicts) open: an over-limit general batch is read and only
    # then gets 429, while a verdict passes.
    c2 = make_client(env={"WEB_EVENTS_IP_HOURLY": "1"})
    assert _post(c2, CLICK).status_code == 200
    assert _post(c2, CLICK).status_code == 429
    assert _post(c2, VERDICT).json() == {"accepted": 1}   # a verdict without a search id is stored and counted
    assert len(reads) == n_reads + 3


# ---------- 2c. cookies of a do-not-track browser ----------

def _cookie_names(response) -> list:
    return [h.split("=", 1)[0] for h in response.headers.get_list("set-cookie")]


@pytest.mark.parametrize("dnt_header", DNT_HEADERS)
def test_no_visitor_cookie_for_do_not_track_browser(monkeypatch, engine, dnt_header, make_client):
    """A Sec-GPC/DNT browser gets only msm_sid (rate limits and verdict link);
    msm_puid is issued neither by the first response nor later. The same
    browser without the signal gets the visitor cookie and keeps its
    session."""
    headers = {"User-Agent": _BROWSER_UA, **dnt_header}
    c = make_client(sid=False)
    first = c.get("/", headers=headers)
    assert first.status_code == 200
    assert _cookie_names(first) == ["msm_sid"]
    sid = c.cookies.get("msm_sid")
    assert sid and "msm_puid" not in c.cookies

    again = c.get("/", headers=headers)
    assert _cookie_names(again) == [] and "msm_puid" not in c.cookies

    later = c.get("/", headers={"User-Agent": _BROWSER_UA})
    assert _cookie_names(later) == ["msm_puid"]
    assert c.cookies.get("msm_sid") == sid and len(c.cookies.get("msm_puid", "")) == 32


def test_both_cookies_for_ordinary_browser(monkeypatch, engine, make_client):
    """Without the signal the first response sets both cookies; a repeated one sets none."""
    c = make_client(sid=False)
    first = c.get("/", headers={"User-Agent": _BROWSER_UA})
    assert _cookie_names(first) == ["msm_sid", "msm_puid"]
    assert _cookie_names(c.get("/", headers={"User-Agent": _BROWSER_UA})) == []


@pytest.mark.parametrize("dnt_header", DNT_HEADERS)
def test_earlier_visitor_cookie_is_not_reissued_under_do_not_track(
        monkeypatch, engine, dnt_header, make_client):
    """A visitor cookie issued earlier is neither reissued nor cleared; server
    twins of the same visit keep its uid, verdicts under do-not-track do
    not."""
    c = make_client(sid=False)
    c.get("/", headers={"User-Agent": _BROWSER_UA})
    puid = c.cookies.get("msm_puid")
    headers = {"User-Agent": _BROWSER_UA, **dnt_header}
    assert _cookie_names(c.get("/", headers=headers)) == []
    assert c.cookies.get("msm_puid") == puid

    res = _search(c, headers=headers)
    _post(c, _envelope("verdict_hit", search_id=res["search_id"], video_id=VID),
          headers=headers)
    assert _rows("SELECT event, uid FROM web_events ORDER BY id") == [
        ("search_done", puid), ("verdict_hit", None)]


@pytest.mark.parametrize("signal", [pytest.param(b"dnt", id="dnt"),
                                    pytest.param(b"sec-gpc", id="gpc")])
async def test_signal_is_seen_even_after_the_cookie_header(signal):
    """Direct middleware call with headers ordered cookie first, signal
    second: the cookie shortcut must not hide the signal. No visitor cookie is
    issued; only a missing msm_sid is reissued."""
    seen = {}

    async def app(scope, receive, send):
        seen["state"] = dict(scope["state"])
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def receive():         # the middleware does not read the body
        return {"type": "http.request", "body": b""}

    async def send(message):
        seen.setdefault("messages", []).append(message)

    sid = uuid.uuid4().hex
    scope = {"type": "http", "path": "/", "headers": [
        (b"cookie", f"msm_sid={sid}".encode()), (signal, b"1")]}
    await web_sessions.SessionCookieMiddleware(app)(scope, receive, send)
    assert seen["state"]["msm_sid"] == sid
    assert len(seen["state"]["msm_puid"]) == 32       # in memory only
    assert seen["messages"][0]["headers"] == []       # nothing to reissue


@pytest.mark.parametrize("value, expected", [
    pytest.param(b"1", True, id="bytes-1"),
    pytest.param(b" 1 ", True, id="bytes-spaces"),
    pytest.param("1", True, id="str-1"),
    pytest.param(b"true", False, id="bytes-true"),
    pytest.param(b"0", False, id="bytes-0"),
    pytest.param(b"", False, id="bytes-empty"),
    pytest.param(None, False, id="absent"),
])
def test_signal_rule_is_exactly_one(value, expected):
    """The signal is exactly the value 1 (surrounding spaces ignored); "true",
    "0" and an empty value are not a signal. One rule for both headers and
    both readers (the visitor cookie and _dnt_off)."""
    assert web_sessions.asks_not_to_track(value, None) is expected
    assert web_sessions.asks_not_to_track(None, value) is expected
    assert web_sessions.asks_not_to_track(None, None) is False


@pytest.mark.parametrize("header", [pytest.param({"DNT": "true"}, id="dnt-true"),
                                    pytest.param({"Sec-GPC": "0"}, id="gpc-0")])
def test_other_header_values_are_not_a_signal(monkeypatch, engine, make_client, header):
    """A value other than 1 means an ordinary browser: both cookies are set."""
    c = make_client(sid=False)
    first = c.get("/", headers={"User-Agent": _BROWSER_UA, **header})
    assert _cookie_names(first) == ["msm_sid", "msm_puid"]


# ---------- 3. GA4 bridge: nothing from a DNT request ----------

GA4_NAMES = sorted(web_ga4.GA4_EVENT_NAMES)


def _ga4_batch(item=_full_item) -> list:
    """Every name of the GA4 subset (from the bridge's own list) and two names outside it."""
    names = ["page_view", *GA4_NAMES, "click"]
    return [item(name) for name in names]


# How many events of the batch above survive storage in a do-not-track request.
DNT_KEPT = sum(1 for name in ["page_view", *GA4_NAMES, "click"]
               if name in web_app.web_feedback.EVENTS)


@pytest.mark.parametrize("dnt_header", DNT_HEADERS)
def test_dnt_request_enqueues_nothing_to_ga4(monkeypatch, engine, dnt_header, make_client):
    """DNT / Sec-GPC request: enqueue is never called, neither for verdicts
    nor for funnel names, even when the envelope carries puid and session_key
    (the gate follows the browser signal, not the absence of fields). Only
    verdicts are stored. An ordinary request is unaffected."""
    calls = []
    monkeypatch.setattr(web_app.ga4, "enqueue", lambda ev: calls.append(ev["name"]))
    assert web_app.ga4 is web_ga4   # the handler calls enqueue of this same module
    c = make_client()
    ua = {"User-Agent": _BROWSER_UA}
    batch = _ga4_batch()
    assert _post(c, batch, headers={**ua, **dnt_header}).json() == {"accepted": DNT_KEPT}
    assert _post(c, _envelope("verdict_hit", chain_pos=0),
                 headers={**ua, **dnt_header}).json() == {"accepted": 1}
    assert calls == []
    # The events themselves are stored: verdicts only.
    assert _rows("SELECT event FROM web_events WHERE src='client' ORDER BY id") == [
        ("verdict_hit",), ("verdict_hit",)]

    assert _post(c, batch, headers=ua).json() == {"accepted": len(batch)}
    assert calls == GA4_NAMES


@pytest.mark.parametrize("dnt_header", DNT_HEADERS)
def test_dnt_server_twin_stays_out_of_ga4(monkeypatch, engine, dnt_header, make_client):
    """The server twin of the search (search_done, written by the site) from a
    DNT request does not reach the bridge: a third-party system would get the
    session sid of a visitor who asked not to be tracked. An ordinary request
    is unaffected."""
    calls = []
    monkeypatch.setattr(web_app.ga4, "enqueue", lambda ev: calls.append(ev["name"]))
    c = make_client()
    res = _search(c, headers={**{"User-Agent": _BROWSER_UA}, **dnt_header})
    assert res["status"] == "ok"
    assert calls == []
    assert _rows("SELECT COUNT(*) FROM web_events WHERE src='server'")[0][0] >= 1
    _search(c, headers={"User-Agent": _BROWSER_UA})
    assert calls and set(calls) <= set(GA4_NAMES)


def test_dnt_batch_stays_out_of_real_ga4_queue(monkeypatch, engine, make_client):
    """The real bridge (enabled by keys, network stubbed): no event from a DNT
    request reaches its queue; an ordinary request queues the GA4 subset. An
    envelope without identifiers is skipped even in an ordinary request: the
    bridge has nothing to build client_id from."""
    monkeypatch.setenv("WEB_GA4_MEASUREMENT_ID", "G-TEST12345")
    monkeypatch.setenv("WEB_GA4_API_SECRET", "test-secret-1234567890")
    posted = []

    async def fake_post(url, payload):
        posted.append(payload)
        return True
    monkeypatch.setattr(web_ga4, "_post_json", fake_post)
    c = make_client()
    assert web_ga4._enabled and web_ga4._queue is not None
    ua = {"User-Agent": _BROWSER_UA}
    n = len(_ga4_batch())

    assert _post(c, _ga4_batch(), headers={**ua, "DNT": "1"}).json() == {"accepted": DNT_KEPT}
    assert _post(c, _ga4_batch(_item), headers={**ua, "Sec-GPC": "1"}).json() == {
        "accepted": DNT_KEPT}
    assert web_ga4._queue.qsize() == 0 and posted == []

    assert _post(c, _ga4_batch(_item), headers=ua).json() == {"accepted": n}
    assert web_ga4._queue.qsize() == 0 and posted == []   # no client_id: skipped by the bridge
    assert _post(c, _ga4_batch(), headers=ua).json() == {"accepted": n}
    asyncio.run(web_ga4.flush_pending())
    assert web_ga4._queue.qsize() == 0
    assert [e["name"] for e in posted[0]["events"]] == GA4_NAMES
    assert len(posted) == 1 and posted[0]["client_id"] == PUID
