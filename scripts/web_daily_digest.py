#!/usr/bin/env python3
"""Daily web digest: site statistics for one day, sent to Telegram.

Reads web-events.db (SELECT only) and sums up one UTC day: people and visits,
the search funnel, verdicts, shares, top queries, session duration and bots.
The digest is sent with the Bot API sendMessage method (parse_mode=HTML;
dynamic strings are escaped with html.escape). Stdlib only: the script runs
from cron inside the container and must not need extra packages.

Older databases may lack the columns uid, session_key, src, is_bot and
bot_reason. Every column is checked with PRAGMA table_info, and a missing
column has a fallback: uid NULL -> session_id, session_key NULL -> session_id,
no is_bot -> no bot line in the digest, no src -> top queries count every
search_done event with status ok and a q_norm.

Usage: python3 scripts/web_daily_digest.py [--db PATH] [--chat CHAT_ID]
         [--dry-run] [--days-ago N]
Sending needs both WEB_DIGEST_BOT_TOKEN and WEB_DIGEST_CHAT_ID (or --chat).
Without them, and without --dry-run, the digest is only printed to stdout and
a note is written to stderr.
"""
import argparse
import html
import json
import os
import sqlite3
import statistics
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

TG_API = "https://api.telegram.org/bot{token}/sendMessage"
HTTP_TIMEOUT = 10   # seconds per POST to the Bot API
SEND_ATTEMPTS = 2   # send attempts in total (1 retry)


def parse_args(argv):
    p = argparse.ArgumentParser(description="Дневной веб-дайджест MSM в Telegram")
    p.add_argument("--db", help="путь к web-events.db "
                                "(дефолт $WEB_DATA_DIR/web-events.db, WEB_DATA_DIR=data)")
    p.add_argument("--chat", help="chat_id получателя (дефолт env WEB_DIGEST_CHAT_ID)")
    p.add_argument("--dry-run", action="store_true",
                   help="напечатать сводку в stdout, ничего не отправлять")
    p.add_argument("--days-ago", type=int, default=1, metavar="N",
                   help="сколько UTC-суток назад суммируем (1 = вчера, дефолт 1)")
    args = p.parse_args(argv)
    if args.days_ago < 0:
        p.error("--days-ago должно быть >= 0")
    return args


def day_window(days_ago):
    """The UTC day days_ago days back as (ISO date, start ts, end ts).
    The end is exclusive."""
    day = datetime.now(timezone.utc).date() - timedelta(days=days_ago)
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp()
    return day.isoformat(), start, start + 86400.0


def connect_ro(path):
    """Read-only connection. A WAL database without -shm (the app is stopped)
    cannot be opened with mode=ro, so a normal connection is used instead:
    only SELECT is run anyway."""
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        con.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
        return con
    except sqlite3.OperationalError:
        con.close()
        return sqlite3.connect(path)


def detect_schema(con):
    """Which optional columns web_events has (checked with PRAGMA table_info),
    plus the SQL expressions that identify a person and a visit."""
    cols = {row[1] for row in con.execute("PRAGMA table_info(web_events)")}
    return {
        # person: stable id from the msm_puid cookie;
        # NULL, empty or no column -> session_id
        "person": "COALESCE(NULLIF(uid, ''), session_id)" if "uid" in cols else "session_id",
        # visit: server-side session key; NULL, empty or no column -> session_id
        "visit": ("COALESCE(NULLIF(session_key, ''), session_id)"
                  if "session_key" in cols else "session_id"),
        "bots": "is_bot" in cols,                 # no column -> no bot line
        "bot_ok": "COALESCE(is_bot, 0) = 0" if "is_bot" in cols else "1 = 1",
        "bot_is": "COALESCE(is_bot, 0) = 1" if "is_bot" in cols else None,
        "bot_reason": "bot_reason" in cols,
        "src": "src" in cols,
    }


def _props(blob):
    """Event props: a JSON object, or {} for any other value."""
    if not blob:
        return {}
    try:
        value = json.loads(blob)
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def collect_metrics(con, start, end):
    """All metrics of the day [start, end). A day holds little data, so statuses
    and props are parsed in Python and the sqlite JSON1 extension is not needed."""
    m = {"schema": {}, "visits": 0, "people": 0, "people_new": 0,
         "ok": 0, "empty": 0, "clarify": 0, "other": 0,
         "hit": 0, "miss": 0, "shares": 0, "shared_opens": 0,
         "top": [], "durations": [], "bot_visits": 0, "bot_top": None}
    has_table = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='web_events'"
    ).fetchone()
    if not has_table:
        return m  # new database without the table: all zeros
    sch = detect_schema(con)
    m["schema"] = sch
    w = "ts >= ? AND ts < ?"

    def one(sql, *args):
        return con.execute(sql, args).fetchone()[0]

    m["visits"] = one(f"SELECT COUNT(DISTINCT {sch['visit']}) FROM web_events "
                      f"WHERE {w} AND {sch['bot_ok']}", start, end)
    m["people"] = one(f"SELECT COUNT(DISTINCT {sch['person']}) FROM web_events "
                      f"WHERE {w} AND {sch['bot_ok']}", start, end)
    # new people: those whose first visit ever (MIN(ts) over the whole database)
    # falls into this day
    m["people_new"] = one(
        f"SELECT COUNT(*) FROM (SELECT {sch['person']} AS p, MIN(ts) AS f "
        f"FROM web_events WHERE {sch['bot_ok']} GROUP BY p) WHERE f >= ? AND f < ?",
        start, end)
    for key, event in (("hit", "verdict_hit"), ("miss", "verdict_miss"),
                       ("shares", "share_click")):
        m[key] = one(f"SELECT COUNT(*) FROM web_events "
                     f"WHERE {w} AND event = ? AND {sch['bot_ok']}",
                     start, end, event)

    # searches from any src, split by props.status (ok/empty/clarify/other);
    # top queries count only server-side ok events with q_norm, so the numbers
    # do not depend on browser blockers
    status_map = {"ok": "ok", "empty": "empty", "clarify": "clarify"}
    src_sel = ", src" if sch["src"] else ""
    queries = Counter()
    for props_blob, *rest in con.execute(
            f"SELECT props{src_sel} FROM web_events "
            f"WHERE {w} AND event = 'search_done' AND {sch['bot_ok']}",
            (start, end)):
        props = _props(props_blob)
        raw = props.get("status")
        status = status_map.get(raw.strip().lower()) if isinstance(raw, str) else None
        m[status or "other"] += 1
        if status == "ok" and (not sch["src"] or (rest and rest[0] == "server")):
            q_norm = props.get("q_norm")
            if isinstance(q_norm, str) and q_norm.strip():
                queries[q_norm.strip()] += 1
    m["top"] = sorted(queries.items(), key=lambda kv: (-kv[1], kv[0]))[:3]

    # opens of shared links: resolve_open with entry=shared
    # (pick and history entries are not counted)
    for (props_blob,) in con.execute(
            f"SELECT props FROM web_events "
            f"WHERE {w} AND event = 'resolve_open' AND {sch['bot_ok']}", (start, end)):
        if _props(props_blob).get("entry") == "shared":
            m["shared_opens"] += 1

    # session duration: median of props.duration_sec over session_end events
    for (props_blob,) in con.execute(
            f"SELECT props FROM web_events "
            f"WHERE {w} AND event = 'session_end' AND {sch['bot_ok']}", (start, end)):
        d = _props(props_blob).get("duration_sec")
        if isinstance(d, (int, float)) and not isinstance(d, bool) and d >= 0:
            m["durations"].append(float(d))

    if sch["bots"]:
        m["bot_visits"] = one(f"SELECT COUNT(DISTINCT {sch['visit']}) FROM web_events "
                              f"WHERE {w} AND {sch['bot_is']}", start, end)
        if sch["bot_reason"]:
            row = con.execute(
                f"SELECT bot_reason, COUNT(DISTINCT {sch['visit']}) AS c FROM web_events "
                f"WHERE {w} AND {sch['bot_is']} AND COALESCE(bot_reason, '') <> '' "
                f"GROUP BY bot_reason ORDER BY c DESC, bot_reason LIMIT 1",
                (start, end)).fetchone()
            if row:
                m["bot_top"] = (row[0], row[1])
    return m


def fmt_duration(sec):
    """Formats seconds with Russian unit letters, shown here as h, m and s:
    252 -> 4m 12s, 45 -> 45s, 120 -> 2m, 3700 -> 1h 1m 40s."""
    sec = int(round(sec))
    hours, rem = divmod(sec, 3600)
    minutes, seconds = divmod(rem, 60)
    out = []
    if hours:
        out.append(f"{hours}ч")
    if hours or minutes:
        out.append(f"{minutes}м")
    if seconds or not out:
        out.append(f"{seconds}с")
    return " ".join(out)


def format_digest(day_label, m):
    total = m["ok"] + m["empty"] + m["clarify"] + m["other"]
    split = [f"точно {m['ok']}", f"пусто {m['empty']}", f"уточнений {m['clarify']}"]
    if m["other"]:
        split.append(f"прочее {m['other']}")
    lines = [
        f"MSM Web, сутки за {day_label} (UTC)",
        f"Людей: {m['people']} (новых {m['people_new']}), визитов {m['visits']}",
        f"Поиски: {total} (" + ", ".join(split) + ")",
        f"Вердикты: То {m['hit']} / Не то {m['miss']}",
        f"Поделились {m['shares']}, по ссылкам пришли {m['shared_opens']}",
    ]
    if m["durations"]:
        lines.append("Средняя сессия " + fmt_duration(statistics.median(m["durations"])))
    if m["top"]:  # no q_norm: no top block
        lines.append("Топ запросов: " +
                     ", ".join(f"{html.escape(q)} {n}" for q, n in m["top"]))
    if m["schema"].get("bots"):  # no is_bot column: no bot line
        tail = (f" ({html.escape(m['bot_top'][0])} {m['bot_top'][1]})"
                if m["bot_top"] else "")
        lines.append(f"Ботов отфильтровано: {m['bot_visits']}{tail}")
    return "\n".join(lines)


def send_digest(text, token, chat_id):
    """POST sendMessage (HTML), 10 s timeout, one retry; True only if the API
    answers ok."""
    payload = json.dumps({"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                          "disable_web_page_preview": True}).encode("utf-8")
    err = "unknown"
    for attempt in range(1, SEND_ATTEMPTS + 1):
        try:
            req = urllib.request.Request(
                TG_API.format(token=token), data=payload,
                headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            if body.get("ok"):
                return True
            err = f"api ok=false: {body.get('description', body)}"
        except (urllib.error.URLError, OSError, ValueError) as e:
            err = repr(e)
        if attempt < SEND_ATTEMPTS:
            time.sleep(2)
    print(f"digest send failed: {err}", file=sys.stderr)
    return False


def main(argv=None):
    args = parse_args(argv)
    db_path = args.db or str(Path(os.getenv("WEB_DATA_DIR", "data")) / "web-events.db")
    if not os.path.exists(db_path):
        print(f"нет базы {db_path}", file=sys.stderr)
        return 1
    label, start, end = day_window(args.days_ago)
    con = connect_ro(db_path)
    try:
        metrics = collect_metrics(con, start, end)
    finally:
        con.close()
    text = format_digest(label, metrics)

    token = os.getenv("WEB_DIGEST_BOT_TOKEN", "").strip()
    chat = (args.chat or os.getenv("WEB_DIGEST_CHAT_ID", "")).strip()
    if args.dry_run or not token or not chat:
        print(text)
        missing = [name for name, val in
                   (("WEB_DIGEST_BOT_TOKEN", token),
                    ("chat (--chat / WEB_DIGEST_CHAT_ID)", chat)) if not val]
        note = "флаг --dry-run" if args.dry_run else "нет " + " и ".join(missing)
        sys.stdout.flush()
        print(f"[не отправлено: {note}]", file=sys.stderr)
        return 0
    return 0 if send_digest(text, token, chat) else 1


if __name__ == "__main__":
    sys.exit(main())
