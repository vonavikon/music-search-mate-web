"""Tests for the MSM daily web digest (scripts/web_daily_digest.py; the bot
digest is a separate scripts/daily_digest.py and is not covered here).

Fixture SQLite databases are created in tmp: the v1 schema (without the v2
columns, to exercise the fallbacks) and the v2 schema
(uid/session_key/src/is_bot/bot_reason, bots on a separate line). No network
is needed and none is allowed: dry-run and a missing token/chat must not
call send_digest (replaced with a sentinel)."""
import importlib.util
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "web_daily_digest.py"
_spec = importlib.util.spec_from_file_location("web_daily_digest", _SCRIPT)
dd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dd)

# v1 (web/analytics.py): the only columns before the v2 schema
_V1_COLUMNS = ("(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, "
               "session_id TEXT NOT NULL, ip_hash TEXT NOT NULL, "
               "event TEXT NOT NULL, props TEXT)")
# v2 adds the identity/bot columns
_V2_COLUMNS = ("uid TEXT", "session_key TEXT", "session_start_ts INTEGER",
               "search_id TEXT", "event_uid TEXT", "src TEXT",
               "is_bot INTEGER", "bot_reason TEXT")


def make_db(path, v2=False):
    con = sqlite3.connect(path)
    con.execute(f"CREATE TABLE web_events {_V1_COLUMNS}")
    for col in (_V2_COLUMNS if v2 else ()):
        con.execute(f"ALTER TABLE web_events ADD COLUMN {col}")
    return con


def add(con, *, ts, event, session_id, uid=None, session_key=None, src=None,
        is_bot=None, bot_reason=None, props=None):
    """Insert one event; props is a dict (packed as JSON) or a raw string (garbage)."""
    row = {"ts": ts, "session_id": session_id, "ip_hash": "h", "event": event}
    if props is None:
        row["props"] = None
    elif isinstance(props, str):
        row["props"] = props
    else:
        row["props"] = json.dumps(props, ensure_ascii=False)
    for key, val in (("uid", uid), ("session_key", session_key), ("src", src),
                     ("is_bot", is_bot), ("bot_reason", bot_reason)):
        if val is not None:
            row[key] = val
    names = ",".join(row)
    marks = ",".join("?" * len(row))
    con.execute(f"INSERT INTO web_events ({names}) VALUES ({marks})", tuple(row.values()))


def _no_send(monkeypatch):
    """No network: any send attempt fails the test."""
    def boom(*args, **kwargs):
        raise AssertionError("send_digest вызван, сеть запрещена")
    monkeypatch.setattr(dd, "send_digest", boom)


def _no_env(monkeypatch):
    monkeypatch.delenv("WEB_DIGEST_BOT_TOKEN", raising=False)
    monkeypatch.delenv("WEB_DIGEST_CHAT_ID", raising=False)


@pytest.fixture
def v2_db(tmp_path):
    """One day with the full mix of v2 schema events: 2 people (1 new),
    3 visits, 8 searches, verdicts, shares, bots, garbage props and one
    event outside the day (the window end is exclusive)."""
    label, start, end = dd.day_window(1)
    con = make_db(tmp_path / "web-events.db", v2=True)
    h = lambda sec: start + sec  # seconds from the start of the day

    # alice: returning user (first event a week earlier), 2 visits in the day
    add(con, ts=h(-7 * 86400), event="page_view", session_id="sid-old",
        uid="alice", session_key="sk-old", src="client")
    for i, sk in enumerate(("sk-a1", "sk-a2")):
        add(con, ts=h(60 + i), event="page_view", session_id=f"sid-a{i}",
            uid="alice", session_key=sk, src="client")
    # bob: new person, 1 visit
    add(con, ts=h(120), event="page_view", session_id="sid-b",
        uid="bob", session_key="sk-b", src="client")

    # searches: ok 4 (3 server-side with q_norm, 1 client-side without), empty 2,
    # clarify 1, error 1 (other)
    for i in range(2):
        add(con, ts=h(200 + i), event="search_done", session_id="sid-a0",
            uid="alice", session_key="sk-a1", src="server",
            props={"status": "ok", "q_norm": "radiohead creep"})
    add(con, ts=h(300), event="search_done", session_id="sid-b", uid="bob",
        session_key="sk-b", src="server",
        props={"status": "ok", "q_norm": "<script>alert(1)</script>"})
    add(con, ts=h(310), event="search_done", session_id="sid-a1", uid="alice",
        session_key="sk-a2", src="client", props={"status": "ok"})
    for i in range(2):
        add(con, ts=h(320 + i), event="search_done", session_id="sid-b",
            uid="bob", session_key="sk-b", src="client", props={"status": "empty"})
    add(con, ts=h(330), event="search_done", session_id="sid-a0", uid="alice",
        session_key="sk-a1", src="client", props={"status": "clarify"})
    add(con, ts=h(340), event="search_done", session_id="sid-a1", uid="alice",
        session_key="sk-a2", src="server",
        props={"status": "error", "q_norm": "zzz-error-query"})

    for _ in range(3):
        add(con, ts=h(350), event="verdict_hit", session_id="sid-b",
            uid="bob", session_key="sk-b", src="client")
    for _ in range(2):
        add(con, ts=h(360), event="verdict_miss", session_id="sid-b",
            uid="bob", session_key="sk-b", src="client")
    for _ in range(2):
        add(con, ts=h(370), event="share_click", session_id="sid-b",
            uid="bob", session_key="sk-b", src="client")
    for _ in range(5):
        add(con, ts=h(380), event="resolve_open", session_id="sid-a0",
            uid="alice", session_key="sk-a1", src="server", props={"entry": "shared"})
    add(con, ts=h(385), event="resolve_open", session_id="sid-a0",
        uid="alice", session_key="sk-a1", src="server", props={"entry": "pick"})

    # sessions: median of [10, 252, 300] = 252, rendered as 4m 12s; garbage is ignored
    for d in (10, 252, 300):
        add(con, ts=h(400 + d), event="session_end", session_id="sid-a0",
            uid="alice", session_key="sk-a1", src="client", props={"duration_sec": d})
    add(con, ts=h(500), event="session_end", session_id="sid-a1",
        uid="alice", session_key="sk-a2", src="client", props={})
    add(con, ts=h(510), event="session_end", session_id="sid-b",
        uid="bob", session_key="sk-b", src="client", props="{not json")

    # bots: 3 visits, top reason googlebot (2); their searches are not counted
    for i, (sk, reason) in enumerate((("sk-bot-1", "behavior"),
                                      ("sk-bot-2", "googlebot"),
                                      ("sk-bot-3", "googlebot"))):
        add(con, ts=h(600 + i), event="page_view", session_id=f"sid-bot{i}",
            uid=f"bot{i}", session_key=sk, src="client", is_bot=1, bot_reason=reason)
    add(con, ts=h(610), event="search_done", session_id="sid-bot0", uid="bot0",
        session_key="sk-bot-1", src="server", is_bot=1, bot_reason="behavior",
        props={"status": "ok", "q_norm": "bot query"})

    # tomorrow (the window end is exclusive): must not reach the digest
    add(con, ts=end + 30, event="search_done", session_id="sid-tmrw",
        uid="tmrw", session_key="sk-tmrw", src="server",
        props={"status": "ok", "q_norm": "from tomorrow"})

    con.commit()
    con.close()
    return {"path": str(tmp_path / "web-events.db"), "label": label}


def test_digest_text_v2_schema(v2_db, capsys, monkeypatch):
    """Full text: key lines with numbers, bots on a separate line, the top list escaped."""
    _no_env(monkeypatch)
    _no_send(monkeypatch)
    rc = dd.main(["--db", v2_db["path"], "--dry-run"])
    assert rc == 0
    out = capsys.readouterr().out
    assert f"MSM Web, сутки за {v2_db['label']} (UTC)" in out
    assert "Людей: 2 (новых 1), визитов 3" in out
    assert "Поиски: 8 (точно 4, пусто 2, уточнений 1, прочее 1)" in out
    assert "Вердикты: То 3 / Не то 2" in out
    assert "Поделились 2, по ссылкам пришли 5" in out
    assert "Средняя сессия 4м 12с" in out
    assert ("Топ запросов: radiohead creep 2, "
            "&lt;script&gt;alert(1)&lt;/script&gt; 1") in out
    assert "<script>" not in out  # no raw HTML leaked
    assert "Ботов отфильтровано: 3 (googlebot 2)" in out
    assert "bot query" not in out          # bots stay out of the human numbers
    assert "from tomorrow" not in out      # the window end is exclusive
    assert "zzz-error-query" not in out    # the error status does not enter the ok top list


def test_digest_old_schema_fallback(tmp_path, capsys, monkeypatch):
    """The v1 schema without the v2 columns: people counted by session_id,
    no bot line, no top queries block (no q_norm)."""
    _no_env(monkeypatch)
    _no_send(monkeypatch)
    label, start, end = dd.day_window(1)
    db = tmp_path / "web-events.db"
    con = make_db(db, v2=False)
    add(con, ts=start - 5 * 86400, event="page_load", session_id="sid-1")
    add(con, ts=start + 10, event="search_start", session_id="sid-1")
    add(con, ts=start + 20, event="search_done", session_id="sid-1",
        props={"status": "ok"})
    add(con, ts=start + 30, event="session_end", session_id="sid-1",
        props={"duration_sec": 45})
    add(con, ts=start + 40, event="search_done", session_id="sid-2",
        props={"status": "empty"})
    con.commit()
    con.close()

    rc = dd.main(["--db", str(db), "--dry-run"])
    assert rc == 0
    out = capsys.readouterr().out
    assert f"сутки за {label} (UTC)" in out
    assert "Людей: 2 (новых 1), визитов 2" in out  # no uid, so session_id is used
    assert "Поиски: 2 (точно 1, пусто 1, уточнений 0)" in out
    assert "Средняя сессия 45с" in out
    assert "Топ запросов" not in out  # no q_norm, so no block
    assert "Ботов" not in out         # no is_bot column, so no bot line


def test_no_token_behaves_as_dry_run(v2_db, capsys, monkeypatch):
    """No token/chat and no --dry-run: stdout + a note, no network access."""
    _no_env(monkeypatch)
    calls = []
    monkeypatch.setattr(dd, "send_digest",
                        lambda *a, **k: calls.append(a) or True)
    rc = dd.main(["--db", v2_db["path"]])
    assert rc == 0
    assert not calls
    captured = capsys.readouterr()
    assert "Людей: 2 (новых 1), визитов 3" in captured.out
    assert "не отправлено" in captured.err
    assert "WEB_DIGEST_BOT_TOKEN" in captured.err


def test_missing_db_is_error_not_crash(tmp_path, capsys):
    rc = dd.main(["--db", str(tmp_path / "nope.db"), "--dry-run"])
    assert rc == 1
    assert "нет базы" in capsys.readouterr().err


def test_day_window_shape():
    label, start, end = dd.day_window(1)
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", label)
    assert end - start == 86400.0
    today = datetime.now(timezone.utc).date()
    assert label == (today - timedelta(days=1)).isoformat()
    # days_ago=0 is the current (incomplete) day
    assert dd.day_window(0)[0] == today.isoformat()


def test_fmt_duration():
    assert dd.fmt_duration(252) == "4м 12с"
    assert dd.fmt_duration(45) == "45с"
    assert dd.fmt_duration(120) == "2м"
    assert dd.fmt_duration(3700) == "1ч 1м 40с"
    assert dd.fmt_duration(0) == "0с"
