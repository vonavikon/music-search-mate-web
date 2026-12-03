"""Behavioral bot scoring.

A nightly second classification layer on top of the user agent (web/bots.py).
It checks the web_visits rows of the last 48 hours that are not marked as bots
and have a non-bot ua_class:

- behavior:no_events: the session has server events (search_done, resolve_open
  and download_click are written only for real requests) but no client events.
  A live browser always sends at least page_view or session_start. The
  exception is a browser that asked not to be tracked (web_visits.dnt=1): the
  front end honors the request, so the visit legitimately has only server
  events and reactions.
- behavior:intervals: more than 5 client events with a median gap under
  100 ms, faster than a person can act.

"Client" means behavior events. The Yes / Nope reactions do not count, and a
browser that asked not to be tracked sends only those. The dnt flag exempts a
visit from no_events only: a script that sends the DNT header and still posts
machine clicks is marked by intervals, as it would be without the header.

The mark is denormalized into web_visits.is_bot/bot_reason and into every
event of the session. Bots are still not blocked, only subtracted from human
counts. The sweep runs at most once a day, guarded by a meta key (same
mechanism as retention in web/analytics.maybe_retention), and is called from
the cleanup loop in web/app.py.
"""
import logging
import statistics
import time

from web.analytics import REASON_NO_EVENTS, _utc_today
from web.bots import BOT_CLASSES
from web.feedback import EVENTS as VERDICT_EVENTS

log = logging.getLogger("web.insights")

BEHAVIOR_KEY = "last_behavior_sweep"  # meta key with the date of the last sweep
VISIT_WINDOW_SEC = 48 * 3600          # visits of the last 48 hours are checked
MIN_EVENTS = 5                        # below this the intervals are not evaluated
MEDIAN_INTERVAL_SEC = 0.1             # median gap under 100 ms between client events


async def behavior_sweep(db) -> int | None:
    """Mark behavioral bots; return the number of marked visits.

    None means the sweep already ran today or the database does not exist yet.
    """
    if not db._path.exists():
        return None
    today = _utc_today()
    conn = await db._db()
    async with conn.execute(
            "SELECT val FROM meta WHERE key=?", (BEHAVIOR_KEY,)) as cur:
        row = await cur.fetchone()
    if row is not None and row[0] == today:
        return None

    bot_classes = ",".join("?" for _ in BOT_CLASSES)
    # every non-bot visit of the window is a candidate, with or without the dnt
    # flag: the flag alone does not exempt a visit (see the module docstring)
    async with conn.execute(
            f"SELECT sid, COALESCE(dnt,0) FROM web_visits WHERE COALESCE(is_bot,0)=0 "
            f"AND last_seen>=? AND (ua_class IS NULL OR ua_class NOT IN "
            f"({bot_classes}))",
            (time.time() - VISIT_WINDOW_SEC, *BOT_CLASSES)) as cur:
        candidates = await cur.fetchall()

    marked = 0
    for sid, dnt in candidates:
        async with conn.execute(
                "SELECT ts, src, event FROM web_events WHERE session_id=?",
                (sid,)) as cur:
            events = await cur.fetchall()
        # behavior = client events without the Yes / Nope reactions
        client_ts = sorted(ts for ts, src, event in events
                           if src == "client" and event not in VERDICT_EVENTS)
        has_server = any(src == "server" for _, src, _ in events)
        reason = None
        if not client_ts and has_server:
            # server events only: a live browser sends at least page_view, but
            # a browser that asked not to be tracked does not, which is no sign
            # of a script
            if not dnt:
                reason = REASON_NO_EVENTS
        elif len(client_ts) > MIN_EVENTS:
            gaps = [b - a for a, b in zip(client_ts, client_ts[1:])]
            if gaps and statistics.median(gaps) < MEDIAN_INTERVAL_SEC:
                reason = "behavior:intervals"
        if reason is None:
            continue
        await conn.execute(
            "UPDATE web_visits SET is_bot=1, bot_reason=? "
            "WHERE sid=? AND COALESCE(is_bot,0)=0", (reason, sid))
        await conn.execute(
            "UPDATE web_events SET is_bot=1, bot_reason=? "
            "WHERE session_id=? AND COALESCE(is_bot,0)=0", (reason, sid))
        marked += 1

    await conn.execute(
        "INSERT INTO meta (key, val) VALUES (?,?) "
        "ON CONFLICT(key) DO UPDATE SET val=excluded.val",
        (BEHAVIOR_KEY, today))
    await conn.commit()
    if marked:
        log.info("behavior sweep marked %d visit(s) as bots", marked)
    return marked
