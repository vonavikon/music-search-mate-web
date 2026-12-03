"""Tests of insights_data (the operator dashboard), behavioral bot scoring
(web/insights.py) and the localhost routes /insights + /api/insights. The
fixture database is filled directly through WebEventsDB.insert_events (no
HTTP), the routes through TestClient with the client address replaced (as in
the neighboring localhost tests). No network: analytics lives in tmp
(conftest.py)."""
import json
import sqlite3
import sys
import time
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
from web import analytics as web_analytics
from web import insights as web_insights


# ---------- helpers ----------

def _day_ts(offset_days: int, hour: int = 12) -> float:
    """UTC noon (or hour:00) of the day offset_days ago; it does not depend on
    the time the test runs at (UTC day borders are fixed)."""
    d = datetime.now(timezone.utc).date() - timedelta(days=offset_days)
    return datetime(d.year, d.month, d.day, hour, tzinfo=timezone.utc).timestamp()


def _day_iso(offset_days: int) -> str:
    return (datetime.now(timezone.utc).date()
            - timedelta(days=offset_days)).isoformat()


def _today_mid() -> float:
    """Halfway between UTC midnight and now: always today and in the past.
    The clock comes from datetime.now (not time.time), so the helper follows
    the frozen clock of the frozen_clock fixture."""
    now = datetime.now(timezone.utc)
    start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc).timestamp()
    return (start + now.timestamp()) / 2


class _FrozenDatetime(datetime):
    """datetime with a fixed "now": 12:00 UTC."""
    fixed = datetime(2026, 11, 20, 12, 0, 0, tzinfo=timezone.utc)

    @classmethod
    def now(cls, tz=None):
        return cls.fixed if tz is not None else cls.fixed.replace(tzinfo=None)


@pytest.fixture
def frozen_clock(monkeypatch):
    """A frozen clock for the test with figures. The test must not depend on
    the hour it runs at: between 23:00 and 00:00 UTC the "yesterday 23:00"
    session would fall out of the 24-hour window. "Now" is set both in the
    analytics module (time.time and datetime.now) and in the helpers of this
    file: all day counts run from one point."""
    stamp = _FrozenDatetime.fixed.timestamp()
    monkeypatch.setattr(web_analytics, "time", types.SimpleNamespace(time=lambda: stamp))
    monkeypatch.setattr(web_analytics, "datetime", _FrozenDatetime)
    monkeypatch.setattr(sys.modules[__name__], "datetime", _FrozenDatetime)
    return _FrozenDatetime.fixed


def _row(ts, sid, event, props=None, uid=None, skey=None, src="client",
         is_bot=0, reason=None):
    return (ts, sid, "h", event,
            json.dumps(props or {}, ensure_ascii=False),
            uid, skey, None, None, None, src, is_bot, reason, ts)


def _visit(sid, ua_class="browser", is_bot=0, reason=None):
    return {"sid": sid, "ip_day_hash": "h", "ua_digest": "d",
            "ua_class": ua_class, "is_bot": is_bot, "bot_reason": reason}


UID_A = "a" * 32
UID_B = "b" * 32


async def _seed_insights_fixture(db) -> None:
    """Two people (veteran A with a cohort 9 days ago and newcomer B from
    yesterday), the full set of events: retention days, durations, funnel,
    grid clicks, scroll, languages/devices; plus one UA bot for bot_summary."""
    t_a_first = _day_ts(9)
    t_a_d1 = _day_ts(8)
    t_a_d7 = _day_ts(2)
    t_b_first = _day_ts(1, 23)  # yesterday 23:00, always inside the 24h window
    t_today = _today_mid()

    # A, old session: first activity (cohort), day 1 and day 7 visits
    await db.insert_events([
        _row(t_a_first, "sidA", "session_start",
             {"entry": "organic"}, uid=UID_A, skey="skA1"),
        _row(t_a_first, "sidA", "page_view",
             {"vw": 1440, "vh": 900}, uid=UID_A, skey="skA1"),
        _row(t_a_d1, "sidA", "page_view", {}, uid=UID_A, skey="skA1"),
        _row(t_a_d7, "sidA", "page_view", {}, uid=UID_A, skey="skA1"),
    ], visit=_visit("sidA"))

    # A, today's session: the full funnel path up to sharing
    await db.insert_events([
        _row(t_today, "sidA", "session_start",
             {"entry": "shared"}, uid=UID_A, skey="skA2"),
        _row(t_today, "sidA", "page_view",
             {"vw": 1440, "vh": 900}, uid=UID_A, skey="skA2"),
        _row(t_today, "sidA", "search_done",
             {"status": "ok", "q_norm": "metallica nothing else matters",
              "q_lang": "ru", "took_ms": 1500, "cache_hit": False},
             uid=UID_A, skey="skA2", src="server"),
        _row(t_today, "sidA", "verdict_hit", {}, uid=UID_A, skey="skA2"),
        _row(t_today, "sidA", "share_click",
             {"method": "copy"}, uid=UID_A, skey="skA2"),
        _row(t_today, "sidA", "click",
             {"x": 0.5, "y": 0.4444, "w": 1440, "h": 900, "zone": "card"},
             uid=UID_A, skey="skA2"),
        _row(t_today, "sidA", "click",
             {"x": 0.51, "y": 0.45, "w": 1440, "h": 900, "zone": "card"},
             uid=UID_A, skey="skA2"),
        _row(t_today, "sidA", "scroll_depth", {"v": 0.3}, uid=UID_A, skey="skA2"),
        _row(t_today, "sidA", "scroll_depth", {"v": 0.6}, uid=UID_A, skey="skA2"),
        _row(t_today, "sidA", "session_end",
             {"duration_sec": 120, "searches_n": 1, "verdicts_n": 1},
             uid=UID_A, skey="skA2"),
    ], visit=_visit("sidA"))

    # B, yesterday's session (mobile, en): search + Yes verdict, no sharing
    await db.insert_events([
        _row(t_b_first, "sidB", "session_start",
             {"entry": "history"}, uid=UID_B, skey="skB1"),
        _row(t_b_first, "sidB", "page_view",
             {"vw": 800, "vh": 600}, uid=UID_B, skey="skB1"),
        _row(t_b_first, "sidB", "search_done",
             {"status": "ok", "q_norm": "daft punk", "q_lang": "en",
              "took_ms": 900, "cache_hit": False},
             uid=UID_B, skey="skB1", src="server"),
        _row(t_b_first, "sidB", "verdict_hit", {}, uid=UID_B, skey="skB1"),
        _row(t_b_first, "sidB", "click",
             {"x": 0.25, "y": 0.0667, "w": 800, "h": 600, "zone": "searchbar"},
             uid=UID_B, skey="skB1"),
        _row(t_b_first, "sidB", "click",
             {"x": 0.903, "y": 0.9556, "w": 800, "h": 600, "zone": "player"},
             uid=UID_B, skey="skB1"),
        _row(t_b_first, "sidB", "scroll_depth", {"v": 0.4}, uid=UID_B, skey="skB1"),
        _row(t_b_first, "sidB", "session_end",
             {"duration_sec": 40, "searches_n": 1, "verdicts_n": 1},
             uid=UID_B, skey="skB1"),
    ], visit=_visit("sidB"))

    # B, today's session: entry "pick", an empty search (ghost)
    await db.insert_events([
        _row(t_today, "sidB", "session_start",
             {"entry": "pick"}, uid=UID_B, skey="skB2"),
        _row(t_today, "sidB", "search_done",
             {"status": "empty", "q_norm": "нет такой песни совсем",
              "took_ms": 700, "cache_hit": False},
             uid=UID_B, skey="skB2", src="server"),
    ], visit=_visit("sidB"))

    # UA bot: the event and the visit are marked, they must not get into the human figures
    await db.insert_events([
        _row(t_today, "sidBot", "click",
             {"x": 0.5, "y": 0.4444, "w": 1440, "h": 900, "zone": "card"},
             is_bot=1, reason="ua:search_bot"),
    ], visit=_visit("sidBot", ua_class="search_bot", is_bot=1,
                    reason="ua:search_bot"))


async def _read(db_path: Path, query: str, params=()) -> list:
    con = sqlite3.connect(db_path)
    try:
        return con.execute(query, params).fetchall()
    finally:
        con.close()


# ---------- insights_data ----------

async def test_insights_data_numbers(tmp_path, frozen_clock):
    db = web_analytics.WebEventsDB(tmp_path / "ins.db", salt="s")
    await _seed_insights_fixture(db)
    data = await web_analytics.insights_data(db)
    await db.aclose()

    users = data["users"]
    assert users["dau_today"] == 2          # A and B are active today
    assert users["dau_yesterday"] == 1      # only B (yesterday 23:00)
    assert users["dau_avg7"] == 0.6         # (2+1+1)/7
    assert users["wau"] == 2 and users["mau"] == 2
    assert users["new_7d"] == 1             # B: first event yesterday
    assert users["returning_7d"] == 1       # A: first one 9 days ago

    retention = {r["cohort"]: r for r in data["retention"]}
    vet = retention[_day_iso(9)]
    assert vet["size"] == 1 and vet["d1"] == 100.0 and vet["d7"] == 100.0
    newcomer = retention[_day_iso(1)]
    assert newcomer["size"] == 1 and newcomer["d1"] == 100.0
    assert newcomer["d7"] is None           # the cohort is younger than 7 days

    sessions = data["sessions"]
    assert sessions["count_24h"] == 3       # skA2, skB1 (yesterday 23:00), skB2
    assert sessions["dur_median"] == 80.0   # median of [40, 120]
    assert sessions["dur_p95"] == 116.0     # 40 + 0.95*(120-40)
    assert sessions["searches_per_session_24h"] == 1.0

    steps = {s["step"]: s["n"] for s in data["funnel_7d"]["steps"]}
    assert steps == {"visits": 4, "searched": 3, "hit": 2, "shared": 1}

    by_entry = {e["entry"]: e for e in data["funnel_7d"]["by_entry"]}
    assert by_entry["shared"] == {"entry": "shared", "sessions": 1,
                                  "hit_rate": 100.0}
    assert by_entry["history"]["hit_rate"] == 100.0
    assert by_entry["pick"]["hit_rate"] == 0.0

    top_q = {q["q"]: q["n"] for q in data["queries"]["top_7d"]}
    assert top_q == {"metallica nothing else matters": 1, "daft punk": 1}
    assert data["queries"]["ghost_7d"] == [
        {"q": "нет такой песни совсем", "n": 1}]

    langs = {l["lang"]: l for l in data["langs_devices"]["langs"]}
    assert langs["ru"]["share"] == 50.0 and langs["en"]["share"] == 50.0
    devices = {d["device"]: d for d in data["langs_devices"]["devices"]}
    assert devices["desktop"]["share"] == 50.0
    assert devices["mobile"]["share"] == 50.0

    heat = data["heatmap"]
    assert heat["total"] == 4               # the bot click is not counted
    assert heat["zones"][0] == {"zone": "card", "n": 2}
    assert {z["zone"]: z["n"] for z in heat["zones"]} == \
        {"card": 2, "searchbar": 1, "player": 1}
    assert len(heat["grid"]) == 16 and len(heat["grid"][0]) == 24
    assert heat["grid"][7][12] == 2         # both clicks on the card
    assert heat["grid"][1][6] == 1          # search
    assert heat["grid"][15][21] == 1        # player
    assert sum(sum(row) for row in heat["grid"]) == 4

    assert data["scroll"]["p50"] == 0.5     # median of [0.4, 0.6]

    bots = data["bot_summary_24h"]
    assert bots == {"bots": 1, "humans": 2,
                    "top_reasons": [["ua:search_bot", 1]]}


async def test_insights_data_empty_db_zeroes(tmp_path):
    db = web_analytics.WebEventsDB(tmp_path / "empty.db", salt="s")
    data = await web_analytics.insights_data(db)
    await db.aclose()
    assert data["users"] == {"dau_today": 0, "dau_yesterday": 0, "dau_avg7": 0.0,
                             "wau": 0, "mau": 0, "new_7d": 0, "returning_7d": 0}
    assert data["retention"] == []
    assert data["sessions"]["count_24h"] == 0
    assert data["sessions"]["dur_median"] is None
    assert data["funnel_7d"]["steps"][0]["n"] == 0
    assert data["heatmap"]["grid"] == [[0] * 24 for _ in range(16)]
    assert data["scroll"] == {"p50": None, "p90": None}
    assert data["bot_summary_24h"]["top_reasons"] == []


# ---------- behavior_sweep ----------

async def test_behavior_sweep_marks_patterns(tmp_path):
    db_path = tmp_path / "beh.db"
    db = web_analytics.WebEventsDB(db_path, salt="s")
    now = time.time()

    # a script with a browser UA: server events only, not a single client one
    await db.insert_events([
        _row(now - 600, "sidX", "search_done",
             {"status": "ok", "q_len": 5, "q_lang": "ru"}, src="server"),
        _row(now - 500, "sidX", "resolve_open", {"entry": None}, src="server"),
    ], visit=_visit("sidX"))

    # a machine: 7 client events with a 10 ms interval
    await db.insert_events([
        _row(now - 300 + i * 0.01, "sidY", "click", {"x": 0.1, "y": 0.1})
        for i in range(7)
    ], visit=_visit("sidY"))

    # a living person: client events with human intervals
    await db.insert_events([
        _row(now - 700, "sidZ", "session_start", {"entry": "organic"}),
        _row(now - 600, "sidZ", "page_view", {}),
        _row(now - 100, "sidZ", "search_done",
             {"status": "ok"}, src="server"),
    ], visit=_visit("sidZ"))

    marked = await web_insights.behavior_sweep(db)
    assert marked == 2

    visits = {r[0]: r[1:] for r in await _read(
        db_path, "SELECT sid, is_bot, bot_reason FROM web_visits")}
    assert visits["sidX"] == (1, "behavior:no_events")
    assert visits["sidY"] == (1, "behavior:intervals")
    assert visits["sidZ"][0] == 0

    events = {r[0]: r[1:] for r in await _read(
        db_path,
        "SELECT session_id, is_bot, bot_reason FROM web_events "
        "WHERE session_id IN ('sidX','sidY','sidZ')")}
    assert all(v == (1, "behavior:no_events") for k, v in events.items()
               if k == "sidX")
    assert all(v == (1, "behavior:intervals") for k, v in events.items()
               if k == "sidY")
    assert all(v[0] == 0 for k, v in events.items() if k == "sidZ")

    # daily gate: a second run on the same day is a no-op
    assert await web_insights.behavior_sweep(db) is None
    await db.aclose()


async def test_behavior_sweep_skips_ua_bots_and_no_db(tmp_path):
    db_path = tmp_path / "beh2.db"
    db = web_analytics.WebEventsDB(db_path, salt="s")
    now = time.time()
    # the visit is already marked by the UA classification: not a scoring candidate
    await db.insert_events([
        _row(now - 60, "sidUA", "search_done",
             {"status": "ok"}, src="server"),
    ], visit=_visit("sidUA", ua_class="search_bot", is_bot=1,
                    reason="ua:search_bot"))
    await web_insights.behavior_sweep(db)
    visits = await _read(db_path, "SELECT is_bot, bot_reason FROM web_visits")
    assert visits == [(1, "ua:search_bot")]
    await db.aclose()

    # without a database file: None, the file is not created
    fresh = web_analytics.WebEventsDB(tmp_path / "none.db", salt="s")
    assert await web_insights.behavior_sweep(fresh) is None
    assert not (tmp_path / "none.db").exists()


async def test_behavior_sweep_keeps_do_not_track_visits(tmp_path):
    """A browser under "do not track" (web_visits.dnt=1): server events only,
    and that is not a sign of a script, so no mark. The same visit without
    the flag is marked."""
    db_path = tmp_path / "beh-dnt.db"
    db = web_analytics.WebEventsDB(db_path, salt="s")
    now = time.time()
    await db.insert_events([
        _row(now - 600, "sidD", "search_done", {"status": "ok"}, src="server"),
        _row(now - 500, "sidD", "resolve_open", {"entry": None}, src="server"),
    ], visit=dict(_visit("sidD"), dnt=1))
    await db.insert_events([
        _row(now - 400, "sidN", "search_done", {"status": "ok"}, src="server"),
    ], visit=_visit("sidN"))

    assert await web_insights.behavior_sweep(db) == 1
    visits = await _read(
        db_path, "SELECT sid, is_bot, bot_reason FROM web_visits ORDER BY sid")
    assert visits == [("sidD", 0, None), ("sidN", 1, "behavior:no_events")]
    await db.aclose()


async def test_behaviour_events_lift_the_no_events_mark(tmp_path):
    """The mark is lifted as soon as behavior events arrive from the visit,
    from its events too. One Yes verdict does not lift the mark: reactions
    are sent without telemetry as well."""
    db_path = tmp_path / "beh-lift.db"
    db = web_analytics.WebEventsDB(db_path, salt="s")
    now = time.time()
    for sid in ("sidLate", "sidVerdict"):
        await db.insert_events([
            _row(now - 600, sid, "search_done", {"status": "ok"}, src="server"),
        ], visit=_visit(sid))
    assert await web_insights.behavior_sweep(db) == 2

    # a batch of behavior events that arrived after the marking
    await db.insert_events([
        _row(now - 50, "sidLate", "page_view", {}, uid=UID_A, skey="k1"),
        _row(now - 40, "sidLate", "session_start", {}, uid=UID_A, skey="k1"),
    ], visit=_visit("sidLate"))
    # a reaction only: the mark stays
    await db.insert_events([
        _row(now - 30, "sidVerdict", "verdict_hit", {"video_id": "x"}, uid=UID_B),
    ], visit=_visit("sidVerdict"))

    visits = await _read(
        db_path, "SELECT sid, is_bot, bot_reason FROM web_visits ORDER BY sid")
    assert visits == [("sidLate", 0, None), ("sidVerdict", 1, "behavior:no_events")]
    flagged = await _read(
        db_path, "SELECT session_id, is_bot, bot_reason FROM web_events "
        "WHERE session_id='sidLate' ORDER BY ts")
    assert all(row[1:] == (0, None) for row in flagged)      # and the earlier search events too
    assert len(flagged) == 3
    await db.aclose()


# ---------- routes /insights + /api/insights ----------

def _client(monkeypatch, client_addr=None):
    base = {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
            "LASTFM_API_KEY": "", "WEB_CLEANUP_INTERVAL_SEC": "0",
            "WEB_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000"}
    for k, v in base.items():
        monkeypatch.setenv(k, v)
    if client_addr is not None:
        return TestClient(web_app.create_app(), client=client_addr)
    return TestClient(web_app.create_app())


def test_insights_page_localhost_ok(monkeypatch):
    # The dashboard shell may be absent from the tree: then the route
    # answers 404.
    has_page = (Path(web_app.__file__).resolve().parent / "private" / "insights.html").is_file()
    with _client(monkeypatch, ("127.0.0.1", 50000)) as c:
        r = c.get("/insights")
        if not has_page:
            assert r.status_code == 404
            return
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/html")
        assert "Цифры" in r.text
        assert "insights.js?v=86" in r.text


def test_insights_page_foreign_403(monkeypatch):
    with _client(monkeypatch) as c:  # the testclient is not localhost
        r = c.get("/insights")
        assert r.status_code == 403
        assert r.json() == {"detail": "localhost only"}


def test_api_insights_localhost_ok(monkeypatch):
    with _client(monkeypatch, ("127.0.0.1", 50000)) as c:
        r = c.get("/api/insights")
        assert r.status_code == 200
        body = r.json()
        assert {"users", "retention", "sessions", "funnel_7d", "queries",
                "langs_devices", "heatmap", "scroll",
                "bot_summary_24h"} <= set(body)
        assert body["users"]["dau_today"] == 0  # an empty database gives zeroes, not a 500


def test_api_insights_foreign_403(monkeypatch):
    with _client(monkeypatch) as c:
        r = c.get("/api/insights")
        assert r.status_code == 403
        assert r.json() == {"detail": "localhost only"}
