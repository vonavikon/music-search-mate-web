"""Tests for the real-time behaviour gate (web/behavior.py).

Synthetic profiles are written directly through WebEventsDB.insert_events
(v2 row format, as in test_insights.py): a human (intervals of 1-5 s,
scroll/clicks), a machine (flat 50 ms steps, 40 events), an empty profile, a
pure API script (server twins only), puid rotation under one IP. The cache
is checked with a call counter on _load_events (the second verdict does not
read sqlite). No network: the database lives in tmp (conftest.py), the
module cache is reset before each test. A fixture closes the WebEventsDB
connections, on a failed test too: a live aiosqlite thread keeps the pytest
process from exiting.
"""
import time

import pytest

from web import analytics as web_analytics
from web import behavior as web_behavior

UID_HUMAN = "c" * 32
UID_BOT = "d" * 32
SID_API = "e" * 32
UID_ROT1 = "1" * 32
UID_ROT2 = "2" * 32
IP_HASH = "f" * 64


def _row(ts, event, uid=None, ip=IP_HASH, sid="sidX", src="client"):
    """A v2 row for insert_events (props are not needed by the scoring)."""
    return (ts, sid, ip, event, "{}", uid, "sk1", None, None, None,
            src, 0, None, ts)


def _human_rows(now: float) -> list[tuple]:
    """Human: intervals of 1.1-4.5 s (cycling), the full live event mix
    (clicks, scroll, play, share)."""
    gaps = [1.1, 2.3, 3.7, 1.9, 4.5, 2.8]
    names = ["page_view", "session_start", "click", "search_start",
             "ghost_seen", "search_done", "verdict_hit", "play_start",
             "scroll_depth", "share_click", "click", "scroll_depth"]
    rows = []
    ts = now - 120.0
    for i in range(28):
        rows.append(_row(ts, names[i % len(names)], uid=UID_HUMAN))
        ts += gaps[i % len(gaps)]
    return rows


def _machine_rows(now: float, n=40, step=0.05) -> list[tuple]:
    """Machine: flat step intervals (50 ms), clicks only. The events lie in
    [now-5, now-3]: "now" is the value passed as now."""
    return [_row(now - 5.0 + i * step, "click", uid=UID_BOT)
            for i in range(n)]


@pytest.fixture(autouse=True)
def _fresh_cache():
    """The module cache is global: without a reset the verdict of one test
    would leak into the next (same uid, same TTL)."""
    web_behavior.reset_cache()


@pytest.fixture
async def make_db(tmp_path):
    """Database factory with a guaranteed aclose() in teardown (on a failed
    test too): an unclosed aiosqlite connection hangs as a thread and keeps
    pytest from exiting."""
    made = []

    async def _make(rows, name="behavior.db"):
        db = web_analytics.WebEventsDB(tmp_path / name, salt="s")
        made.append(db)
        if rows:
            await db.insert_events(rows)
        return db

    yield _make
    for db in made:
        await db.aclose()


@pytest.fixture
def load_counter(monkeypatch):
    """SQLite access counter: wraps _load_events; a verdict served from the
    cache does not touch the counter."""
    box = {"n": 0}
    orig = web_behavior._load_events

    async def counting(*args, **kwargs):
        box["n"] += 1
        return await orig(*args, **kwargs)

    monkeypatch.setattr(web_behavior, "_load_events", counting)
    return box


# ---------- basic verdicts ----------

async def test_human_profile_is_ok(make_db):
    """Live profile: intervals of seconds, scroll/clicks/play present -> ok
    with no reason at all."""
    db = await make_db(_human_rows(time.time()))
    v = await web_behavior.verdict(db, uid=UID_HUMAN)
    assert v["action"] == "ok"
    assert v["score"] < 0.8
    assert v["reasons"] == []


async def test_machine_50ms_tightens_with_reasons(make_db):
    """40 clicks at exactly 50 ms -> tighten, the reasons are named."""
    db = await make_db(_machine_rows(time.time()))
    v = await web_behavior.verdict(db, uid=UID_BOT)
    assert v["action"] == "tighten"
    assert v["score"] >= 0.8
    joined = " ".join(v["reasons"])
    assert "short_intervals" in joined
    assert "machine_regular" in joined


async def test_empty_profile_is_ok(make_db):
    """Empty profile (the DB file may not even exist) -> ok, score 0."""
    db = await make_db([])
    v = await web_behavior.verdict(db, uid=UID_HUMAN)
    assert v == {"action": "ok", "score": 0.0, "reasons": []}
    # and with no identifiers at all: a verdict without reading the DB
    v2 = await web_behavior.verdict(db)
    assert v2["action"] == "ok"


async def test_fast_finger_and_autoclicker_extension_stay_ok(make_db):
    """No false positives: fast clicks of 150-360 ms WITH jitter (a quick
    finger / an autoclicker extension) yield at most high_frequency at 0.35,
    below the 0.8 threshold -> ok."""
    now = time.time()
    gaps = [0.15, 0.31, 0.22, 0.28, 0.19, 0.36]
    rows = []
    ts = now - 15.0
    for i in range(45):
        rows.append(_row(ts, "click" if i % 3 else "scroll_depth",
                         uid=UID_HUMAN))
        ts += gaps[i % len(gaps)]
    db = await make_db(rows)
    v = await web_behavior.verdict(db, uid=UID_HUMAN)
    assert v["action"] == "ok"
    assert v["score"] <= 0.5  # only high_frequency could fire


async def test_pure_api_script_tightens(make_db):
    """Script without JS: server twins only (uid=sid), flat 80 ms steps.
    short + regular + no_client (+ frequency) -> tighten."""
    now = time.time()
    rows = [_row(now - 5.0 + i * 0.08, "search_done", uid=SID_API,
                 sid=SID_API, src="server") for i in range(30)]
    db = await make_db(rows)
    v = await web_behavior.verdict(db, uid=SID_API)
    assert v["action"] == "tighten"
    joined = " ".join(v["reasons"])
    assert "no_client_events" in joined
    assert "short_intervals" in joined


async def test_ip_hash_profile_sees_puid_rotation(make_db):
    """puid rotation under the same IP: the verdict by ip_hash sees all 40
    events at 50 ms as one profile (OR semantics of the markers) -> tighten."""
    now = time.time()
    rows = []
    for i in range(40):
        uid = UID_ROT1 if i % 2 else UID_ROT2
        rows.append(_row(now - 5.0 + i * 0.05, "search_start", uid=uid))
    db = await make_db(rows)
    v = await web_behavior.verdict(db, ip_hash=IP_HASH)
    assert v["action"] == "tighten"
    assert v["score"] >= 0.8


# ---------- window and env thresholds ----------

async def test_window_filters_old_events(make_db):
    """A machine storm about 30 minutes ago (a 5 s margin from the edge):
    outside the default 10 min window -> ok; a 30 min window sees it ->
    tighten."""
    base = time.time() - 30 * 60 + 10  # the events land in [now-1795, now-1793]
    db = await make_db(_machine_rows(base))
    v10 = await web_behavior.verdict(db, uid=UID_BOT, window_minutes=10)
    assert v10["action"] == "ok"
    v30 = await web_behavior.verdict(db, uid=UID_BOT, window_minutes=30)
    assert v30["action"] == "tighten"


async def test_threshold_env_tunes_gate(make_db, monkeypatch):
    """WEB_BEHAVIOR_TIGHTEN_SCORE=1.6: the machine (score 0.9) stays ok."""
    monkeypatch.setenv("WEB_BEHAVIOR_TIGHTEN_SCORE", "1.6")
    db = await make_db(_machine_rows(time.time()))
    v = await web_behavior.verdict(db, uid=UID_BOT)
    assert v["action"] == "ok"
    assert 0.0 < v["score"] < 1.6  # the signals are counted, the threshold is not crossed


# ---------- verdict cache ----------

async def test_cache_second_verdict_skips_db(make_db, load_counter):
    """The second verdict for the same subject comes from the cache:
    _load_events runs once per two calls; different subjects miss each
    other's cache entries."""
    now = time.time()
    db = await make_db(_machine_rows(now) + _human_rows(now))
    v1 = await web_behavior.verdict(db, uid=UID_BOT)
    v2 = await web_behavior.verdict(db, uid=UID_BOT)
    assert v1["action"] == "tighten"
    assert v2 == v1  # the cache returns the same verdict verbatim
    assert load_counter["n"] == 1
    vh = await web_behavior.verdict(db, uid=UID_HUMAN)  # another key
    assert vh["action"] == "ok"
    assert load_counter["n"] == 2
    again = await web_behavior.verdict(db, uid=UID_BOT)  # still cached
    assert again["action"] == "tighten"
    assert load_counter["n"] == 2


async def test_cache_ttl_zero_disables_caching(make_db, monkeypatch,
                                               load_counter):
    """WEB_BEHAVIOR_CACHE_TTL=0: every verdict reads the DB."""
    monkeypatch.setenv("WEB_BEHAVIOR_CACHE_TTL", "0")
    db = await make_db(_machine_rows(time.time()))
    await web_behavior.verdict(db, uid=UID_BOT)
    await web_behavior.verdict(db, uid=UID_BOT)
    assert load_counter["n"] == 2


async def test_cache_size_cap_evicts_oldest(make_db, monkeypatch,
                                            load_counter):
    """Size cap of 1: the second subject evicts the first, a repeat of the
    first reads the DB again."""
    monkeypatch.setenv("WEB_BEHAVIOR_CACHE_SIZE", "1")
    now = time.time()
    db = await make_db(_machine_rows(now) + _human_rows(now))
    await web_behavior.verdict(db, uid=UID_BOT)    # load 1, cached
    await web_behavior.verdict(db, uid=UID_HUMAN)  # load 2, evicts the bot
    await web_behavior.verdict(db, uid=UID_BOT)    # load 3: a miss again
    assert load_counter["n"] == 3


async def test_cached_verdict_is_copy_not_shared_ref(make_db, load_counter):
    """The caller may mutate the result (the reasons list included): the
    cache does not notice."""
    db = await make_db(_machine_rows(time.time()))
    v1 = await web_behavior.verdict(db, uid=UID_BOT)
    v1["reasons"].append("caller noise")
    v1["score"] = 99.0
    v2 = await web_behavior.verdict(db, uid=UID_BOT)
    assert v2["score"] < 1.7
    assert "caller noise" not in " ".join(v2["reasons"])
