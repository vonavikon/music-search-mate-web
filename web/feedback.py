"""Yes / Nope feedback on the site, bound to a search.

The web counterpart of the Telegram bot callback: a feedback row, a score on
the search trace in Langfuse (services.tracing.score_feedback) and a cache
reset on Nope.

Binding: a reaction is accepted only for a search made by the same session.
The server looks up its own twin of the search (search_done or resolve_open
with the same search_id) and compares the session. A foreign or invented
search_id is dropped silently: one visitor can neither delete another
visitor's cache entry nor create a score for it.

A cache hit is free and returns its own search_id, so without a counter any
address could delete any cached search with two requests (the whole cache in
a minute). An entry is reset when Nope votes for it from MISS_EVICTS distinct
addresses within half an hour (WEB_CACHE_MISS_EVICTS, default 3). One address
alone is not enough, wherever it clicks. On top of that, an address gets at
most EVICTS_PER_HOUR_IP votes per hour.

What is reset: Nope deletes the search cache entry if the response of that
search came from the cache or was put into it (the key is stored on the
twin). A bad response stops living in the cache for 30 days. A search without
a cache entry resets nothing.

The web_feedback table lives in web-events.db next to the events. It holds no
queries or titles, only identifiers, so the 90-day cleanup of raw events does
not touch it: reactions are the material for quality checks.
"""
from __future__ import annotations

import os
import re
import time
from collections import defaultdict, deque

# event name -> verdict in the table
EVENTS: dict[str, str] = {"verdict_hit": "hit", "verdict_miss": "miss"}

_SEARCH_ID = re.compile(r"^[0-9a-f]{32}$")          # uuid4().hex, as in web/app.py
_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")      # YouTube video id
_INTENT = re.compile(r"^[a-z_]{1,24}$")
_CACHE_KEY = re.compile(r"^[0-9a-f]{64}$")          # sha256 from web/search_cache.py


def parse(event: str, props) -> dict | None:
    """Reaction fields from a front-end event; None = garbage or an incomplete set.

    search_id and video_id are required and validated as a whole. intent and
    chain_pos are optional; a wrong type or shape becomes NULL. Never raises.
    """
    verdict = EVENTS.get(event) if isinstance(event, str) else None
    if verdict is None or not isinstance(props, dict):
        return None
    search_id = props.get("search_id")
    video_id = props.get("video_id")
    if not isinstance(search_id, str) or not _SEARCH_ID.match(search_id):
        return None
    if not isinstance(video_id, str) or not _VIDEO_ID.match(video_id):
        return None
    intent = props.get("intent")
    if not (isinstance(intent, str) and _INTENT.match(intent)):
        intent = None
    chain = props.get("chain_pos")
    if isinstance(chain, bool) or not isinstance(chain, int) or not 0 <= chain <= 99:
        chain = None
    return {"search_id": search_id, "video_id": video_id, "verdict": verdict,
            "intent": intent, "chain_pos": chain}


EVICTS_PER_HOUR_IP = max(1, int(os.getenv("WEB_CACHE_MISS_EVICTS_PER_HOUR_IP", "20")))
_EVICT_WINDOW_SEC = 3600.0
_EVICT_MAX_KEYS = 100_000
_evicts: dict[str, deque] = defaultdict(deque)


MISS_EVICTS = max(1, int(os.getenv("WEB_CACHE_MISS_EVICTS", "3")))
_MISS_TTL_SEC = 1800.0
_MISS_MAX_KEYS = 4096
_miss_votes: dict[str, tuple[set[str], float]] = {}


def _miss_voted(key: str, ip_hash: str | None) -> bool:
    """True when the cache entry is due for a reset: MISS_EVICTS distinct
    addresses have voted for it within half an hour.

    Without an address (a direct call with no ip_hash) it is True at once.
    """
    if ip_hash is None or MISS_EVICTS <= 1:
        return True
    now = time.time()
    if len(_miss_votes) > _MISS_MAX_KEYS:
        for k in [k for k, (_, ts) in _miss_votes.items() if ts < now - _MISS_TTL_SEC]:
            _miss_votes.pop(k, None)
    voters, ts = _miss_votes.get(key, (set(), now))
    if now - ts > _MISS_TTL_SEC:
        voters, ts = set(), now
    voters.add(ip_hash)
    _miss_votes[key] = (voters, ts)
    return len(voters) >= MISS_EVICTS


def _evict_allowed(ip_hash: str | None) -> bool:
    """True while the address may still reset a cache entry within the window.

    Without an address (a direct call with no ip_hash) it is always True.
    """
    if ip_hash is None:
        return True
    now = time.time()
    dq = _evicts[ip_hash]
    cutoff = now - _EVICT_WINDOW_SEC
    while dq and dq[0] <= cutoff:
        dq.popleft()
    if len(dq) >= EVICTS_PER_HOUR_IP:
        return False
    dq.append(now)
    while len(_evicts) > _EVICT_MAX_KEYS:
        _evicts.pop(next(iter(_evicts)))
    return True


def _reset_votes() -> None:
    """Tests only: forget the votes and the reset counters."""
    _evicts.clear()
    _miss_votes.clear()


async def record(events_db, search_cache, sid: str, fb: dict,
                 lang: str, ip_hash: str | None = None) -> dict:
    """Accept a reaction: match it with the search twin, record it, reset the cache.

    Returns {'bound': False} when the search is not found or was made by
    another session; otherwise {'bound': True, 'trace_id': str|None,
    'invalidated': bool}. Must not raise: a feedback failure stays invisible
    to the visitor.
    """
    try:
        twin = await events_db.search_twin(fb["search_id"])
        if twin is None or twin[0] != sid:
            return {"bound": False}
        props = twin[1]
        trace_id = props.get("trace_id")
        if not (isinstance(trace_id, str) and _SEARCH_ID.match(trace_id)):
            trace_id = None
        invalidated = False
        if fb["verdict"] == "miss" and search_cache is not None:
            key = props.get("cache_key")
            if isinstance(key, str) and _CACHE_KEY.match(key) \
                    and _evict_allowed(ip_hash) and _miss_voted(key, ip_hash):
                try:
                    invalidated = bool(await search_cache.delete(key))
                except Exception:
                    invalidated = False
                if invalidated:
                    _miss_votes.pop(key, None)
        # the reaction language is the language of the search itself (a card
        # opened from history has none: it is taken from the events request)
        q_lang = props.get("q_lang")
        await events_db.record_feedback(
            ts=time.time(), search_id=fb["search_id"], session_id=sid,
            video_id=fb["video_id"], verdict=fb["verdict"], intent=fb["intent"],
            chain_pos=fb["chain_pos"], lang=q_lang if q_lang in ("ru", "en") else lang,
            trace_id=trace_id)
        return {"bound": True, "trace_id": trace_id, "invalidated": invalidated}
    except Exception:
        return {"bound": False}
