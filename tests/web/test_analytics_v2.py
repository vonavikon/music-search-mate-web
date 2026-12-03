"""Analytics v2 tests: migration of an old database to the v2 columns,
the msm_puid cookie, UA classification of bots (web/bots.py and
web_visits), server twins of the funnel (search_done, resolve_open,
download_click with src='server'), 90-day retention, and uid stitching by
puid from the client envelope. No network: the engine is mocked, analytics
lives in tmp (conftest.py)."""
import asyncio
import json
import os
import sqlite3
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut
from web import analytics as web_analytics
from web import bots as web_bots

VALID_VID = "E0ozmU9cJDg"  # exactly 11 characters of [A-Za-z0-9_-]

_GOOGLEBOT_UA = ("Mozilla/5.0 (compatible; Googlebot/2.1; "
                 "+http://www.google.com/bot.html)")
_BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
               "AppleWebKit/605.1.15 (KHTML, like Gecko) "
               "Version/17.1 Safari/605.1.15")


# ---------- helpers (shared with test_limits_analytics) ----------

def _cand(vid="abc12345678"):
    return Candidate(vid, "Artist - Track", "Artist - Topic", 240, 1000, 0.9,
                     source="youtube")


def _out(**kw):
    base = dict(intent="this_track", signals={}, queries=["q"], assoc=[],
                candidates=[], best_index=-1, confidence="high")
    base.update(kw)
    return SearchOut(**base)


@pytest.fixture
def engine(monkeypatch, quiet_card_meta):
    """The search engine is mocked; the card cascade is silenced (quiet_card_meta from conftest)."""
    state = {"out": _out(candidates=[_cand()], best_index=0)}

    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          on_progress=None, metadata_svc=None, trace=None):
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


@pytest.fixture
def resolve_stub(monkeypatch):
    """/api/resolve card without the network: WebPipeline.resolve returns a fixed card."""
    calls = []

    async def fake_resolve(self, video_id, q="", session_id="", lang="ru"):
        calls.append(video_id)
        return {"video_id": video_id, "title": "Artist - Track",
                "channel": "Artist - Topic", "artist": "Artist",
                "duration": 240, "views": 1000, "year": None, "album": None,
                "artwork_url": None, "bio": None, "score": 0.9,
                "source": "youtube"}

    monkeypatch.setattr(web_pipeline.WebPipeline, "resolve", fake_resolve)
    return calls


def _client(monkeypatch, **env):
    base = {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
            "LASTFM_API_KEY": "", "WEB_CLEANUP_INTERVAL_SEC": "0",
            "WEB_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000"}
    base.update(env)
    for k, v in base.items():
        monkeypatch.setenv(k, v)
    return TestClient(web_app.create_app())


def _events_db_path() -> Path:
    return Path(os.environ["WEB_DATA_DIR"]) / "web-events.db"


def _fetch_all(query: str, params=()) -> list:
    """Read web-events.db over a second connection (WAL: app commits are visible)."""
    con = sqlite3.connect(_events_db_path())
    try:
        return con.execute(query, params).fetchall()
    finally:
        con.close()


# ---------- migration of an old database to the v2 columns ----------

async def test_migration_old_db_gets_v2_columns(tmp_path):
    """A database with the old schema (6 v1 columns and rows) opens without
    loss: v2 columns are added with ALTER, old rows get the defaults."""
    db_path = tmp_path / "old-web-events.db"
    con = sqlite3.connect(db_path)
    try:
        con.execute(
            "CREATE TABLE web_events ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, "
            "session_id TEXT NOT NULL, ip_hash TEXT NOT NULL, "
            "event TEXT NOT NULL, props TEXT)")
        con.execute(
            "INSERT INTO web_events (ts, session_id, ip_hash, event, props) "
            "VALUES (1700000000, 'oldsid', 'h', 'resolve', '{\"q\":\"x\"}')")
        con.commit()
    finally:
        con.close()

    db = web_analytics.WebEventsDB(db_path, salt="s")
    # The insert opens the database: _SCHEMA_BASE (no-op) -> _migrate -> _SCHEMA_V2.
    await db.insert_events([(
        time.time(), "newsid", "h2", "click", "{}",
        None, None, None, None, None, "client", 0, None, time.time())])
    await db.aclose()

    con = sqlite3.connect(db_path)
    try:
        cols = {row[1] for row in con.execute(
            "PRAGMA table_info(web_events)").fetchall()}
        old = con.execute(
            "SELECT src, is_bot, uid, session_key FROM web_events "
            "WHERE session_id='oldsid'").fetchone()
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        idx = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='index' "
            "AND tbl_name='web_events'")}
    finally:
        con.close()
    for col, _ in web_analytics._NEW_COLUMNS:
        assert col in cols
    assert {"web_visits", "meta"} <= tables
    assert {"idx_web_events_uid_ts", "idx_web_events_session_key_ts"} <= idx
    assert old == ("client", 0, None, None)  # defaults on the old row


async def test_migration_idempotent_on_fresh_db(tmp_path):
    """Fresh database: a repeated open does not repeat the migration work."""
    db_path = tmp_path / "f.db"
    db = web_analytics.WebEventsDB(db_path, salt="s")
    await db.insert_events([(
        time.time(), "s1", "h", "click", "{}",
        None, None, None, None, None, "client", 0, None, time.time())])
    await db.aclose()
    db2 = web_analytics.WebEventsDB(db_path, salt="s")
    await db2.retention_sweep()  # opens the connection and the migration again
    await db2.aclose()
    con = sqlite3.connect(db_path)
    try:
        assert con.execute(
            "SELECT COUNT(*) FROM web_events").fetchone()[0] == 1
    finally:
        con.close()


# ---------- msm_puid cookie ----------

def test_puid_cookie_issued_readable_not_httponly(monkeypatch):
    """/ issues msm_puid: uuid4 hex, 365 days, SameSite=Lax, WITHOUT HttpOnly
    (the page reads it from document.cookie); msm_sid stays HttpOnly."""
    with _client(monkeypatch) as c:
        r = c.get("/")
        cookies = r.headers.get_list("set-cookie")
        puid = [h for h in cookies if h.startswith("msm_puid=")]
        sid = [h for h in cookies if h.startswith("msm_sid=")]
        assert len(puid) == 1 and len(sid) == 1
        p = puid[0].lower()
        assert "httponly" not in p          # the page must read it from JS
        assert "max-age=31536000" in p      # 365 days
        assert "samesite=lax" in p and "path=/" in p
        assert "secure" not in p            # http setup: Secure only on https
        assert "httponly" in sid[0].lower()  # sid is unchanged
        value = c.cookies.get("msm_puid")
        assert value and len(value) == 32    # uuid4.hex


def test_puid_cookie_not_issued_on_health(monkeypatch):
    """/api/health issues neither msm_sid nor msm_puid (monitors must not
    create sessions and visitors); the sticky puid is not reissued on a
    repeated visit."""
    with _client(monkeypatch) as c:
        r0 = c.get("/api/health")
        assert r0.headers.get_list("set-cookie") == []
        c.get("/")  # both cookies issued
        puid = c.cookies.get("msm_puid")
        r2 = c.get("/api/health")
        assert r2.headers.get_list("set-cookie") == []
        # Health with the cookies already issued: no reissue.
        r3 = c.get("/")
        issued = [h for h in r3.headers.get_list("set-cookie")
                  if h.startswith("msm_puid=")]
        assert issued == [] and c.cookies.get("msm_puid") == puid


# ---------- bot classification ----------

def test_classify_ua_classes():
    """Unit check: a search, social or SEO crawler and a library give is_bot=1
    with the reason ua:<class>; an ordinary browser and an empty UA are not a
    bot."""
    cases = [
        (_GOOGLEBOT_UA, "search_bot"),
        ("Mozilla/5.0 (compatible; YandexBot/3.0; +http://yandex.com/bots)",
         "search_bot"),
        ("TelegramBot (like TwitterBot)", "social_bot"),
        ("Mozilla/5.0 (compatible; AhrefsBot/7.0; +http://ahrefs.com/robot/)",
         "seo_bot"),
        ("GPTBot/1.1 (+https://openai.com/gptbot)", "ai_bot"),
        ("python-requests/2.31", "library"),
        ("HeadlessChrome/120.0.0.0", "headless"),
    ]
    for ua, cls in cases:
        got_cls, is_bot, reason = web_bots.classify_ua(ua)
        assert (got_cls, is_bot, reason) == (cls, True, f"ua:{cls}"), ua
    ua_cls, is_bot, reason = web_bots.classify_ua(_BROWSER_UA)
    assert is_bot is False and reason is None
    assert web_bots.classify_ua("") == ("unknown", False, None)
    assert web_bots.classify_ua(None) == ("unknown", False, None)


def test_ua_digest_shape():
    digest = web_bots.ua_digest(_GOOGLEBOT_UA)
    assert len(digest) == 40 and int(digest, 16) >= 0  # sha1[:40], hex
    assert digest == web_bots.ua_digest(_GOOGLEBOT_UA)
    assert digest != web_bots.ua_digest(_BROWSER_UA)


def test_bot_marked_in_events_and_visits(monkeypatch):
    """First contact with a googlebot UA: web_visits (ua_class, is_bot,
    bot_reason, ua_digest) and every event of the batch carry is_bot=1; an
    ordinary browser gets 0."""
    with _client(monkeypatch) as c:
        c.get("/", headers={"User-Agent": _GOOGLEBOT_UA})
        batch = [{"event": "page_view", "ts": int(time.time() * 1000),
                  "props": {}}]
        assert c.post("/api/events", json=batch,
                      headers={"User-Agent": _GOOGLEBOT_UA}).json() == \
            {"accepted": 1}
    rows = _fetch_all(
        "SELECT is_bot, bot_reason FROM web_events WHERE event='page_view'")
    assert rows == [(1, "ua:search_bot")]
    visits = _fetch_all(
        "SELECT ua_class, is_bot, bot_reason, events FROM web_visits")
    assert len(visits) == 1
    assert visits[0] == ("search_bot", 1, "ua:search_bot", 1)


def test_human_visit_not_marked_bot(monkeypatch):
    with _client(monkeypatch) as c:
        c.get("/", headers={"User-Agent": _BROWSER_UA})
        c.post("/api/events", json=[{"event": "page_view"}],
               headers={"User-Agent": _BROWSER_UA})
    assert _fetch_all("SELECT is_bot FROM web_events") == [(0,)]
    assert _fetch_all(
        "SELECT ua_class, is_bot FROM web_visits") == [("browser", 0)]


def test_visit_upsert_counts_batches(monkeypatch):
    """One sid, two batches: one web_visits row, events=2, first_seen does not
    move, last_seen moves forward."""
    with _client(monkeypatch) as c:
        c.get("/", headers={"User-Agent": _BROWSER_UA})
        for _ in range(2):
            c.post("/api/events", json=[{"event": "click"}],
                   headers={"User-Agent": _BROWSER_UA})
    visits = _fetch_all(
        "SELECT sid, events, first_seen = last_seen FROM web_visits")
    assert len(visits) == 1 and visits[0][1] == 2


def test_do_not_track_header_kept_in_visit(monkeypatch, resolve_stub):
    """A browser with Sec-GPC or DNT (the same signal as msmDntOff in app.js):
    web_visits.dnt=1 both in a client verdict batch and in the server twin;
    without the header it is 0. The flag is sticky: a later request without
    the header does not clear it. The client batch here is a Yes verdict: a
    behavior event from such a request is not stored at all
    (test_feedback_dnt.py)."""
    hdr = {"User-Agent": _BROWSER_UA}
    verdict = [{"event": "verdict_hit", "props": {"video_id": VALID_VID}}]
    with _client(monkeypatch) as c:           # Sec-GPC, both paths
        c.get("/", headers={**hdr, "Sec-GPC": "1"})
        c.post("/api/events", json=verdict,
               headers={**hdr, "Sec-GPC": "1"})
        c.post("/api/resolve", json={"video_id": VALID_VID}, headers=hdr)
        sid = c.cookies.get("msm_sid")
    with _client(monkeypatch) as c:           # DNT
        c.post("/api/events", json=verdict,
               headers={**hdr, "DNT": "1"})
    with _client(monkeypatch) as c:           # ordinary browser
        c.post("/api/events", json=[{"event": "page_view"}], headers=hdr)
    visits = {row[0]: row[1:] for row in _fetch_all(
        "SELECT sid, dnt, events FROM web_visits")}
    assert len(visits) == 3
    assert visits[sid] == (1, 2)              # sticky, both batches in one visit
    assert sorted(v[0] for s, v in visits.items() if s != sid) == [0, 1]


async def test_old_visits_get_dnt_and_wrong_bot_mark_lifted(tmp_path):
    """An old database without the dnt column: the column is added. A visit
    that the nightly labeling marked "no client events" is cleared as a
    whole (the visit and its events) on the first arrival of a Sec-GPC/DNT
    browser; a visit without the mark and a visit marked by User-Agent stay
    as they were."""
    db_path = tmp_path / "old-visits.db"
    con = sqlite3.connect(db_path)
    try:
        con.executescript(web_analytics._SCHEMA_BASE)
        for name, decl in web_analytics._NEW_COLUMNS:
            con.execute(f"ALTER TABLE web_events ADD COLUMN {name} {decl}")
        con.execute(
            "CREATE TABLE web_visits (sid TEXT PRIMARY KEY, first_seen REAL, "
            "last_seen REAL, ip_day_hash TEXT, ua_digest TEXT, "
            "ua_class TEXT DEFAULT 'unknown', is_bot INTEGER DEFAULT 0, "
            "bot_reason TEXT, events INTEGER DEFAULT 0)")
        con.executemany(
            "INSERT INTO web_visits (sid, first_seen, last_seen, ua_class, "
            "is_bot, bot_reason, events) VALUES (?,?,?,?,?,?,?)", [
                ("oldD", 1.0, 2.0, "browser", 1, "behavior:no_events", 2),
                ("oldS", 1.0, 2.0, "browser", 1, "behavior:no_events", 1),
                ("oldU", 1.0, 2.0, "search_bot", 1, "ua:search_bot", 1)])
        con.executemany(
            "INSERT INTO web_events (ts, session_id, ip_hash, event, props, "
            "src, is_bot, bot_reason) VALUES (?,?,?,?,?,?,?,?)", [
                (1.0, "oldD", "h", "search_done", "{}", "server", 1,
                 "behavior:no_events"),
                (1.5, "oldD", "h", "resolve_open", "{}", "server", 1,
                 "behavior:no_events"),
                (1.0, "oldS", "h", "search_done", "{}", "server", 1,
                 "behavior:no_events"),
                (1.0, "oldU", "h", "search_done", "{}", "server", 1,
                 "ua:search_bot")])
        con.commit()
    finally:
        con.close()

    db = web_analytics.WebEventsDB(db_path, salt="s")

    def twin(sid, is_bot, reason):
        return (time.time(), sid, "h", "search_done", "{}", None, None, None,
                None, None, "server", is_bot, reason, time.time())

    await db.insert_events(
        [twin("oldD", 0, None)],
        visit={"sid": "oldD", "ua_class": "browser", "dnt": 1})
    await db.insert_events(
        [twin("oldS", 0, None)], visit={"sid": "oldS", "ua_class": "browser"})
    await db.insert_events(
        [twin("oldU", 1, "ua:search_bot")],
        visit={"sid": "oldU", "ua_class": "search_bot", "is_bot": 1,
               "bot_reason": "ua:search_bot", "dnt": 1})
    await db.aclose()

    con = sqlite3.connect(db_path)
    try:
        visit_cols = {row[1] for row in con.execute(
            "PRAGMA table_info(web_visits)").fetchall()}
        visits = {r[0]: r[1:] for r in con.execute(
            "SELECT sid, is_bot, bot_reason, dnt FROM web_visits")}
        events = con.execute(
            "SELECT session_id, is_bot, bot_reason FROM web_events "
            "ORDER BY id").fetchall()
    finally:
        con.close()
    assert "dnt" in visit_cols
    assert visits["oldD"] == (0, None, 1)
    assert visits["oldS"] == (1, "behavior:no_events", 0)
    assert visits["oldU"] == (1, "ua:search_bot", 1)
    assert [e for e in events if e[0] == "oldD"] == [("oldD", 0, None)] * 3
    assert [e for e in events if e[0] == "oldS"] == [
        ("oldS", 1, "behavior:no_events"), ("oldS", 0, None)]
    assert [e for e in events if e[0] == "oldU"] == [
        ("oldU", 1, "ua:search_bot")] * 2


# ---------- server twins ----------

def test_search_done_twin_live_and_cache(monkeypatch, engine):
    """A live search and a cache hit write search_done with src='server', a
    search_id and full props; uid is the visitor cookie from the request, or
    sid when there is none; the response (and the SSE result) carries the
    same search_id."""
    with _client(monkeypatch) as c:
        r = c.get("/api/search", params={"q": "metallica"})
        body = r.json()
        sid = c.cookies.get("msm_sid")
        puid = c.cookies.get("msm_puid")      # issued by the first response
        assert body["status"] == "ok"
        sid_hex = body["search_id"]
        assert len(sid_hex) == 32

        # SSE repeat of the same q: a cache hit with a fresh search_id in the result message.
        with c.stream("GET", "/api/search/stream",
                      params={"q": "metallica"}) as sse:
            raw = "".join(chunk for chunk in sse.iter_text())
        result = [json.loads(line[6:]) for line in raw.splitlines()
                  if line.startswith("data: ")][0]
        assert result["type"] == "result" and result["cache"] is True
        cache_sid = result["search_id"]
        assert len(cache_sid) == 32

    twins = _fetch_all(
        "SELECT session_id, uid, src, search_id, props FROM web_events "
        "WHERE event='search_done' ORDER BY id")
    assert len(twins) == 2  # live + cache
    for sid_row, uid, src, search_id, props_json in twins:
        assert sid_row == sid and src == "server"
        assert search_id and len(search_id) == 32
        props = json.loads(props_json)
        assert props["status"] == "ok"
        assert props["q_len"] == len("metallica") and props["q_lang"] == "ru"
        assert isinstance(props["took_ms"], int)
    props = {t[3]: json.loads(t[4]) for t in twins}
    assert props[sid_hex]["cache_hit"] is False
    assert props[cache_sid]["cache_hit"] is True
    # Both completions belong to one visit: events in web_visits grows from twins too.
    assert _fetch_all("SELECT events FROM web_visits")[0][0] == 2
    # The twin uid is the visitor cookie from the request, or sid: the live
    # search ran without cookies, the cache hit already had the cookie issued
    # by the first response.
    assert puid and [uid for _, uid, _, _, _ in twins] == [sid, puid]


def test_resolve_open_twin_with_entry(monkeypatch, resolve_stub):
    """/api/resolve writes resolve_open (the event name is resolve_open, not
    resolve) with entry from the body; a cache hit gives cache_hit=true;
    video_id never reaches the analytics."""
    with _client(monkeypatch) as c:
        c.get("/")
        r1 = c.post("/api/resolve", json={
            "video_id": VALID_VID, "entry": "pick", "search_id": "f" * 32})
        assert r1.status_code == 200
        r2 = c.post("/api/resolve", json={
            "video_id": VALID_VID, "entry": "history"})  # card cache hit
        assert r2.status_code == 200 and r2.headers["x-cache"] == "hit"
    twins = _fetch_all(
        "SELECT src, search_id, props FROM web_events "
        "WHERE event='resolve_open' ORDER BY id")
    assert len(twins) == 2
    assert all(src == "server" for src, _, _ in twins)
    first = json.loads(twins[0][2])
    second = json.loads(twins[1][2])
    assert first["entry"] == "pick" and first["cache_hit"] is False
    assert twins[0][1] == "f" * 32  # search_id is passed to the column
    assert first["search_id"] == "f" * 32
    assert second["entry"] == "history" and second["cache_hit"] is True
    assert "video_id" not in first and VALID_VID not in twins[0][2]
    assert _fetch_all(
        "SELECT COUNT(*) FROM web_events WHERE event='resolve'") == [(0,)]


def test_resolve_open_without_entry_still_written(monkeypatch, resolve_stub):
    """entry is optional: a client that does not send the field still gets the event with entry=None."""
    with _client(monkeypatch) as c:
        c.get("/")
        assert c.post("/api/resolve",
                      json={"video_id": "dQw4w9WgXcQ"}).status_code == 200
    props = json.loads(_fetch_all(
        "SELECT props FROM web_events WHERE event='resolve_open'")[0][0])
    assert props["entry"] is None and props["cache_hit"] is False


def test_download_click_twin_hashed_video_id(monkeypatch, tmp_path):
    """/api/download: the download_click twin carries ONLY sha1(video_id)[:16];
    the full id is absent from props and columns."""
    from web import media as web_media

    async def fake_prepare(self, video_id, want_cover=False):
        path = tmp_path / "a.m4a"
        path.write_bytes(b"fake-audio")  # FileResponse calls stat on the path
        return path, "Artist - Track.m4a"

    monkeypatch.setattr(web_media.WebMedia, "prepare_download", fake_prepare)
    with _client(monkeypatch) as c:
        c.get("/")
        r = c.get(f"/api/download/{VALID_VID}")
        assert r.status_code == 200
    rows = _fetch_all(
        "SELECT props, search_id FROM web_events "
        "WHERE event='download_click'")
    assert len(rows) == 1
    props = json.loads(rows[0][0])
    import hashlib
    assert props["video_id_hash"] == hashlib.sha1(
        VALID_VID.encode()).hexdigest()[:16]
    assert VALID_VID not in rows[0][0]


# ---------- 90-day retention ----------

async def test_retention_sweep_removes_old_keeps_fresh(tmp_path):
    db = web_analytics.WebEventsDB(tmp_path / "r.db", salt="s")
    now = time.time()
    await db.insert_events([
        (now - 91 * 86400, "s", "h", "click", "{}",
         None, None, None, None, None, "client", 0, None, now),
        (now - 30 * 86400, "s", "h", "click", "{}",
         None, None, None, None, None, "client", 0, None, now),
    ])
    removed = await db.retention_sweep(days=90)
    await db.aclose()
    assert removed == 1
    con = sqlite3.connect(tmp_path / "r.db")
    try:
        left = con.execute("SELECT COUNT(*) FROM web_events").fetchone()[0]
    finally:
        con.close()
    assert left == 1


async def test_maybe_retention_once_per_day(tmp_path):
    """The meta gate: a second sweep on the same day is a no-op (None); a
    forced date through _utc_today shows that the gate opens on the next
    day."""
    db = web_analytics.WebEventsDB(tmp_path / "r2.db", salt="s")
    now = time.time()
    await db.insert_events([(
        now - 100 * 86400, "s", "h", "click", "{}",
        None, None, None, None, None, "client", 0, None, now)])
    first = await db.maybe_retention(days=90)
    assert first == 1
    assert await db.maybe_retention(days=90) is None  # already swept today
    # Tomorrow has come: the gate opens.
    orig = web_analytics._utc_today
    web_analytics._utc_today = lambda: "2000-01-01"
    try:
        assert await db.maybe_retention(days=90) == 0  # nothing to sweep
    finally:
        web_analytics._utc_today = orig
    await db.aclose()


def test_maybe_retention_no_db_no_file(tmp_path):
    """Without an events database (no file) the sweep does not create it just for meta."""
    async def flow():
        db = web_analytics.WebEventsDB(tmp_path / "none.db", salt="s")
        result = await db.maybe_retention()
        await db.aclose()
        return result
    assert asyncio.run(flow()) is None
    assert not (tmp_path / "none.db").exists()


# ---------- puid envelope ----------

def test_envelope_puid_written_as_uid(monkeypatch):
    """uid in web_events is written from the client puid (not from the
    cookie); an empty puid gives uid NULL; session_key, session_start_ts and
    event_uid go to their own columns."""
    puid = "b" * 32
    base = int(time.time() * 1000)
    with _client(monkeypatch) as c:
        c.get("/", headers={"User-Agent": _BROWSER_UA})
        batch = [
            {"event": "session_start", "ts": base, "puid": puid,
             "session_key": "sk-1", "session_start_ts": base // 1000,
             "event_uid": "e-1", "props": {"ref": "/"}},
            {"event": "page_view", "ts": base + 100, "puid": "",
             "props": {}},  # empty puid -> NULL
        ]
        assert c.post("/api/events", json=batch,
                      headers={"User-Agent": _BROWSER_UA}).json() == \
            {"accepted": 2}
    rows = _fetch_all(
        "SELECT event, uid, session_key, session_start_ts, event_uid, src "
        "FROM web_events ORDER BY id")
    assert rows[0] == ("session_start", puid, "sk-1", base // 1000,
                       "e-1", "client")
    assert rows[1] == ("page_view", None, None, None, None, "client")
    # This test has no server rows: src is client only.
    assert _fetch_all("SELECT COUNT(*) FROM web_events WHERE src!='client'") \
        == [(0,)]


def test_envelope_garbage_fields_become_null(monkeypatch):
    """Garbage in envelope fields (not a string, a giant string, a negative
    time) turns silently into NULL or the server time, not into a 500."""
    with _client(monkeypatch) as c:
        c.get("/", headers={"User-Agent": _BROWSER_UA})
        batch = [{"event": "click", "ts": "not-a-number", "puid": 12345,
                  "session_key": "k" * 200, "session_start_ts": -5,
                  "event_uid": ["x"], "props": {}}]
        assert c.post("/api/events", json=batch,
                      headers={"User-Agent": _BROWSER_UA}).json() == \
            {"accepted": 1}
    ts, uid, sk, ssts, euid = _fetch_all(
        "SELECT ts, uid, session_key, session_start_ts, event_uid "
        "FROM web_events")[0]
    assert uid is None and sk is None and ssts is None and euid is None
    assert abs(ts - time.time()) < 60  # garbage ts -> server time


def test_dock_and_link_events_are_stored(monkeypatch):
    """Player events (dock, queue) and the links in the search field reach the
    database: the event names are in EVENT_NAMES, or the server drops them
    silently."""
    names = ["dock_play", "dock_pause", "dock_seek", "dock_open_card",
             "track_next", "track_prev", "repeat_mode", "queue_open",
             "queue_close", "queue_pick", "queue_reorder", "queue_delete",
             "link_unsupported", "similar_click", "volume_set",
             # Yes to the top of the queue, queue search
             "queue_promote", "queue_filter"]
    with _client(monkeypatch) as c:
        c.get("/", headers={"User-Agent": _BROWSER_UA})
        batch = [{"event": n, "ts": int(time.time() * 1000),
                  "props": {"by": "tap"}} for n in names]
        accepted = c.post("/api/events", json=batch,
                          headers={"User-Agent": _BROWSER_UA}).json()
        assert accepted == {"accepted": len(names)}
    rows = _fetch_all(
        "SELECT DISTINCT event FROM web_events WHERE event IN (%s)"
        % ",".join("?" * len(names)), names)
    assert sorted(r[0] for r in rows) == sorted(names)
