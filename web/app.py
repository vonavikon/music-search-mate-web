"""FastAPI application: /api/search, /api/search/stream (SSE), /api/resolve
(card for a pick from pick_list, served without a new LLM search), /api/stream,
/api/download, /api/fact (track fact, the web counterpart of the bot's fact
button), /api/events (analytics), /api/health, and the web/static files.

The engine (services/) is used as is. Secrets are neither logged nor returned.
Search limits form a ladder (3 requests per hour at most for everyone):
session (cookie msm_sid) 3/h -> IP 3/h -> subnet /24 (IPv4) or /48 (IPv6)
15/h; remaining is the minimum over the levels. /api/resolve has its own
looser limit WEB_RESOLVE_RATE_LIMIT_PER_HOUR (30/h, session + IP) and does
not consume the search ladder: resolve spends no LLM calls (yt-dlp extract
plus a metadata cascade), so opening a card from Recent does not hit 429
from an exhausted hourly search quota.
/api/stream: the hourly limit WEB_STREAM_PER_HOUR per IP (x5 per subnet)
counts only audio preparations (cache misses; an existing file is detected
before a slot is taken). Preparations go through the global semaphore
WEB_STREAM_PREP_CONCURRENCY, with a queue and a wait cap of
WEB_STREAM_PREP_WAIT_SEC (timed out -> 503 "audio is being prepared").
Cache of exact repeats (web/search_cache.py): plain searches without
context/exclude; a hit is free and takes no ladder slot. Resolve card cache
(web/resolve_cache.py): a shared /?v=&q= link is served from the cache at
once and for free (probed before the resolve limit).
Run: .venv/bin/uvicorn web.app:create_app --factory --host 127.0.0.1 --port 8780
"""
import asyncio
import functools
import inspect
import hashlib
import html
import ipaddress
import json
from urllib.parse import urlsplit
import logging
import os
import re
import traceback
import time
import unicodedata
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, time as dt_time, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from config import DATA_DIR
from services import url_policy
from web import facts as web_facts
from web import links as web_links
from services.tracing import SearchTrace, score_feedback
from services.llm_search import injection_hit
from uuid import uuid4
from web.analytics import (EVENT_NAMES, MAX_BATCH, MAX_BODY_BYTES, WebEventsDB,
                           insights_data, load_or_create_salt)
from web.bots import classify_ua, ua_digest
from web import behavior
from web import feedback as web_feedback
from web import netutil
from web import ga4
from web import honeypot
from web import pow
from web.insights import behavior_sweep
from web import metrics
from web.media import WebMedia, audio_response, valid_video_id
from web.meta_cache import MetaCache
from web.ogimage import og_card
from web.pipeline import WebPipeline, base_track
from web.resolve_cache import ResolveCache
from web.search_cache import STAGE_CACHE_HIT, SearchCache, cache_key, is_cacheable_response
from web.sessions import SessionCookieMiddleware, asks_not_to_track, parse_puid

log = logging.getLogger("web.app")

SEARCH_TIMEOUT_SEC = 75.0  # covers bothub 5xx waves plus the fallback to raw search; on timeout SSE sends an error event
# Live candidate queue: cap on entries per search; duplicates by video_id
# are dropped and the tail is cut. The queue is for the frontend; 16 covers
# leaves a margin.
CAND_QUEUE_MAX = 16
MAX_Q_LEN = 150  # real track descriptions are about 60 characters
# context of /api/search(-stream) is the previous query of the session
# (a refinement such as "more"): the frontend puts the validated previous q
# there (app.js buildApiUrl), so it gets the same cap as q. Without the cap
# context would be a window for huge garbage and log spam.
MAX_CONTEXT_LEN = MAX_Q_LEN
# exclude of /api/search(-stream) is the comma-separated chain of video_id
# values rejected with Nope: a cap of 20 rejected tracks leaves a margin
# for a live session (the frontend sends a handful).
MAX_EXCLUDE_IDS = 20
# Facts: the frontend also builds q from the "artist + track" card
# (legitimately longer than 150), so this cap is higher; huge garbage still
# never reaches sonar.
MAX_Q_FACT_LEN = 300

# Unprintable characters in q never reach the engine, the LLM or the logs:
# the endpoint answers 400 before any cache or limit is touched.
_Q_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _has_bad_text_chars(text: str) -> bool:
    """True for C0/DEL control characters or Unicode format characters of category Cf.

    Covered are ZWSP, ZWJ, LRM, RLM, RLO, LRO, BOM and the like: invisible
    inserts and bidi spoofing that hide garbage or change how text looks (q
    and context go to the LLM, the logs and the traces). Cf covers format
    characters only: emoji (So) and diacritics (Mn) pass."""
    return bool(_Q_CTRL_RE.search(text)) or any(
        unicodedata.category(ch) == "Cf" for ch in text)


_RATE_WINDOW_SEC = 3600.0
# sonar fact: internal bothub timeout is 45 s plus a margin (chat_text swallows errors itself)
FACT_SONAR_TIMEOUT_SEC = 50.0
# /api/resolve: yt-dlp extract (90 s inside the engine, cut earlier here) plus a 12 s cascade
RESOLVE_TIMEOUT_SEC = 60.0

# YouTube video_id of a /api/resolve request: exactly 11 characters [A-Za-z0-9_-].
# Stricter than valid_video_id in web/media.py (1-64 there, to fit numeric
# SoundCloud ids): resolve always takes a YouTube link, anything else
# (slashes, dots, unicode, path traversal) gets 400 without a network call.
_YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

# RU/EN error strings (lang is passed in here; the engine is multilingual on its own).
_MSG = {
    "q_empty": {
        "ru": "Пустой запрос. Опишите, что искать.",
        "en": "Empty query. Describe what to search for.",
    },
    "q_too_long": {
        "ru": "Запрос слишком длинный.",
        "en": "Query is too long.",
    },
    "q_bad_chars": {
        "ru": "В запросе недопустимые символы.",
        "en": "The query has unsupported characters.",
    },
    # garbage in exclude of /api/search(-stream) (not an 11-character
    # video_id, list overflow); same neutral wording
    "params_bad": {
        "ru": "Некорректные параметры запроса.",
        "en": "Invalid request parameters.",
    },
    "rate_limited": {
        "ru": "Слишком много запросов, подождите немного и попробуйте снова.",
        "en": "Too many searches, please wait and try again.",
    },
    # process-wide cap on searches per hour; unrelated to the per-address ladder
    "search_busy": {
        "ru": "Сервис перегружен, попробуйте через час.",
        "en": "The service is busy, please try again in an hour.",
    },
    "timeout": {
        "ru": "Поиск не успел за отведённое время, попробуйте ещё раз.",
        "en": "Search timed out, please try again.",
    },
    "internal": {
        "ru": "Внутренняя ошибка сервера.",
        "en": "Internal server error.",
    },
    "media_not_found": {
        "ru": "Не удалось получить аудио.",
        "en": "Couldn't fetch the audio.",
    },
    "dl_rate_limited": {
        "ru": "Дневной лимит скачиваний исчерпан, попробуйте завтра.",
        "en": "Daily download limit reached, try again tomorrow.",
    },
    # /api/stream: hourly cap on preparations (cache misses) and the
    # preparation queue; replaying an existing file is free
    "stream_limited": {
        "ru": "Слишком много треков за час, подождите немного и попробуйте снова.",
        "en": "Too many tracks this hour, please wait and try again.",
    },
    "stream_busy": {
        "ru": "Аудио готовится, попробуйте через минуту.",
        "en": "Audio is being prepared, try again in a minute.",
    },
    # fact strings mirror the Telegram bot (bot/handler.py: fact_cap_user,
    # fact_none) so the site and the bot do not diverge. The RU text differs
    # from the bot in the formal "you" and in having no em dash.
    "fact_limited": {
        "ru": "Факты на сегодня закончились, попробуйте завтра.",
        "en": "No more facts today, come back tomorrow.",
    },
    # process-wide daily sonar cap; unlike fact_limited, it does not depend
    # on the visitor's address limit
    "fact_busy": {
        "ru": "Факты временно недоступны, попробуйте позже.",
        "en": "Facts are temporarily unavailable, please try again later.",
    },
    "fact_none": {
        "ru": "Про этот трек факта не нашлось.",
        "en": "Couldn't find a fact about this track.",
    },
    # /api/resolve: malformed video_id, and a track yt-dlp could not open
    "resolve_bad_id": {
        "ru": "Некорректный идентификатор трека.",
        "en": "Invalid track id.",
    },
    "resolve_failed": {
        "ru": "Не удалось открыть этот трек.",
        "en": "Couldn't open this track.",
    },
}


def _t(key: str, lang: str) -> str:
    return _MSG[key][lang if lang in ("ru", "en") else "ru"]


def _check_search_params(q: str, context: str, exclude: str) -> str | None:
    """Validate q, context and exclude of /api/search and /api/search/stream.

    Returns an _MSG key, or None when everything is valid. q arrives already
    stripped; the check runs before the cache and the ladder, so garbage
    never reaches the engine, the LLM or the logs.

    What a valid frontend request looks like (app.js buildApiUrl):
    - context is the previous query of the session and has the same bounds
      as q (length MAX_CONTEXT_LEN, no ctrl/Cf characters, hence the
      q_too_long and q_bad_chars strings: the context is an earlier q);
    - exclude is a comma-separated chain of video_id values, each exactly 11
      characters [A-Za-z0-9_-] (_YT_ID_RE, as in /api/resolve), at most
      MAX_EXCLUDE_IDS in total; empty items (repeated commas) are skipped,
      the same way the engine parser skips them (web/pipeline.py::search).
    """
    if not q:
        return "q_empty"
    if len(q) > MAX_Q_LEN:
        return "q_too_long"
    if _has_bad_text_chars(q):
        return "q_bad_chars"
    ctx = (context or "").strip()
    if len(ctx) > MAX_CONTEXT_LEN:
        return "q_too_long"
    if _has_bad_text_chars(ctx):
        return "q_bad_chars"
    ids = [v.strip() for v in (exclude or "").split(",") if v.strip()]
    if len(ids) > MAX_EXCLUDE_IDS or any(
            not _YT_ID_RE.fullmatch(v) for v in ids):
        return "params_bad"
    return None


# ---------- parsing the /api/events v2 client envelope ----------

# cap on envelope string fields (puid/session_key/event_uid/search_id):
# uuid4.hex is 32 characters, so 64 leaves a margin; longer garbage is not
# stored (NULL instead)
_ENVELOPE_STR_MAX = 64
# client ts is at most a day ahead: wrong clocks or an attacker would
# otherwise write "immortal" rows that the 90-day retention never collects
_ENVELOPE_TS_FUTURE_SEC = 86400
_ENVELOPE_TS_PAST_SEC = 86400


def _env_str(value) -> str | None:
    """Envelope string field: a non-empty string of at most 64 characters, else None."""
    if isinstance(value, str):
        value = value.strip()
        if value and len(value) <= _ENVELOPE_STR_MAX:
            return value
    return None


def _env_ts(value, fallback: float) -> float:
    """Envelope ts (epoch seconds or ms) -> seconds; garbage or a missing value gives the server time."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return fallback
    value = float(value)
    if value <= 0:
        return fallback
    if value > 1e12:  # milliseconds -> seconds
        value /= 1000.0
    if value > fallback + _ENVELOPE_TS_FUTURE_SEC:
        return fallback
    if value < fallback - _ENVELOPE_TS_PAST_SEC:
        return fallback  # a wrong device clock does not move first_seen into the past
    return value


def _limit_from_env(name: str, default: int) -> int:
    """Read a cap from env: empty -> default; garbage -> default plus a warning.
    A bad value must not break app assembly.
    """
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        log.warning("%s=%r is not a number, using default %s", name, raw, default)
        return default


def _env_int(value) -> int | None:
    """Envelope session_start_ts (epoch seconds) -> int or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = int(value)
    return value if value > 0 else None


# Links to tracks on other platforms are not written to the log: they live
# only in the link store. The engine quotes the full URL in its error
# messages, so it is cut out of log records.
_LINK_URL_RE = re.compile(
    r"https?://(?:[\w-]+\.)*(?:soundcloud\.com|bandcamp\.com|vk\.com"
    r"|vk\.ru|vk\.video|music\.vk\.com)[^\s'\"]*", re.I)


def redact_link_urls(text: str) -> str:
    def _sub(match: "re.Match[str]") -> str:
        url = match.group(0)
        body = url.rstrip(":,;)")   # punctuation right after the URL is not part of it
        return "<link>" + url[len(body):]
    return _LINK_URL_RE.sub(_sub, text or "")


class _LinkUrlRedactor(logging.Filter):
    """Cut platform link URLs out of the web app's log records.

    This includes exception text (the engine quotes the URL in its message).
    """

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        fixed = redact_link_urls(message)
        if fixed != message:
            record.msg, record.args = fixed, None
        if record.exc_info and not record.exc_text:
            record.exc_text = redact_link_urls(
                "".join(traceback.format_exception(*record.exc_info)))
        return True


# Once per process: the filter sits on the loggers themselves, while tests
# assemble the app thousands of times. aiosqlite logs SQL with parameters at
# debug level, so the link URLs are cut out there too.
for _logger_name in ("web.app", "web.media", "web.links", "aiosqlite"):
    logging.getLogger(_logger_name).addFilter(_LinkUrlRedactor())


def _content_length(request: Request) -> int:
    """Request Content-Length; 0 when missing or garbage (then the read itself enforces the cap)."""
    try:
        return max(0, int(request.headers.get("content-length", "") or 0))
    except ValueError:
        return 0


def _family_open(ip_limiter: "SlidingWindowLimiter",
                 net_limiter: "SlidingWindowLimiter", ip: str, subnet: str) -> bool:
    """True when both levels (address and subnet) have room.

    Reads without taking a slot: a request that either level would reject is
    not worth processing.
    """
    return (ip_limiter.probe(f"ip:{ip}")[0]
            and net_limiter.probe(f"net:{subnet}")[0])


# Fact context memory per video_id: the cascade with yt-dlp runs at most once
# an hour per track per process. None is remembered too, for a shorter time:
# a context that failed to build stays unavailable for this id.
_FACT_CTX_TTL_SEC = 3600.0
_FACT_CTX_NEG_TTL_SEC = 600.0
_FACT_CTX_UNKNOWN = object()


def _fact_ctx_remember(app, vid: str, ctx) -> None:
    cache = app.state.fact_ctx_cache
    if len(cache) > 1000:
        cache.clear()
    cache[vid] = (time.monotonic(), ctx)


def _fact_ctx_recall(app, vid: str):
    hit = app.state.fact_ctx_cache.get(vid)
    if not hit:
        return _FACT_CTX_UNKNOWN
    ts, ctx = hit
    if time.monotonic() - ts > (_FACT_CTX_TTL_SEC if ctx else _FACT_CTX_NEG_TTL_SEC):
        app.state.fact_ctx_cache.pop(vid, None)
        return _FACT_CTX_UNKNOWN
    return ctx


_CROSS_SITE_DENIED = "cross-site request rejected"


def _cross_site(request: Request) -> bool:
    """True when another site sent the request: Sec-Fetch-Site cross-site or an Origin with a foreign host.

    A request from this site carries same-origin or none, or an Origin with this site's
    host, or neither (older clients, curl).
    """
    if request.headers.get("sec-fetch-site", "").strip().lower() == "cross-site":
        return True
    origin = request.headers.get("origin")
    if origin:
        host = request.headers.get("host", "").strip().lower()
        try:
            origin_host = urlsplit(origin).netloc.lower()
        except ValueError:
            origin_host = ""
        if origin_host != host:
            return True
    return False


def _cross_site_post(request: Request, json_only: bool = False):
    """JSONResponse on a write request that another site made the visitor's
    browser send (a text/plain form, sendBeacon, a cross-origin fetch), else
    None. Own requests carry Sec-Fetch-Site same-origin/none, or an Origin
    naming this host, or neither (older clients, curl); a JSON body endpoint
    also insists on the JSON content type, which no HTML form produces."""
    if _cross_site(request):
        return JSONResponse(status_code=403, content={"detail": _CROSS_SITE_DENIED})
    if json_only:
        ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return JSONResponse(status_code=415, content={"detail": "application/json required"})
    return None


def _cross_site_get(request: Request):
    """Same check for reads: a foreign page must not make the visitor's browser send a heavy GET.

    Heavy GETs are search, audio, download, fact, lyrics and card requests; a
    forced request would spend the visitor's limit and our budget. None means
    a request from this site.
    """
    if _cross_site(request):
        return JSONResponse(status_code=403, content={"detail": _CROSS_SITE_DENIED})
    return None


def _same_site_only(fn):
    """Decorator for heavy GETs: rejects a foreign site before the endpoint does any work."""
    @functools.wraps(fn)
    async def wrapper(request: Request, *args, **kwargs):
        denied = _cross_site_get(request)
        return denied if denied is not None else await fn(*args, request=request, **kwargs)
    return wrapper


async def _body_up_to(request: Request, limit: int) -> bytes | None:
    """Read the request body up to limit bytes inclusive; None when it is longer (reading stops).

    Content-Length may be missing (chunked) or wrong, so the read itself
    enforces the cap. A dropped client gives an empty body: no JSON parses,
    the answer is the same 400.
    """
    chunks: list[bytes] = []
    size = 0
    try:
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                return None
            chunks.append(chunk)
    except Exception:
        return b""
    return b"".join(chunks)


# ---------- /api/lyrics (LRCLIB + long-lived lyrics cache) ----------

# LRCLIB asks for a meaningful User-Agent (public API etiquette: a contact
# in case of abuse); with an 8 s timeout there is one retry per timeout/5xx.
LRCLIB_GET_URL = "https://lrclib.net/api/get"
LRCLIB_USER_AGENT = "MusicSearchMate/1.0 (+https://musicsearchmate.pro)"
LYRICS_TIMEOUT_SEC = 8.0
# artist/track have the same bounds as the search q: non-empty, <=150, no ctrl/Cf
LYRICS_MAX_NAME_LEN = MAX_Q_LEN
LYRICS_MAX_DURATION_SEC = 3600


def _check_lyrics_params(artist: str, track: str,
                         duration: int | None) -> str | None:
    """Validate /api/lyrics (same pattern as _check_search_params).

    Returns an _MSG key or None. artist/track arrive already stripped; duration
    is optional, 0..3600 seconds. Garbage never reaches the cache, LRCLIB or
    the logs.
    """
    for name in (artist, track):
        if not name or len(name) > LYRICS_MAX_NAME_LEN:
            return "params_bad"
        if _has_bad_text_chars(name):
            return "params_bad"
    if duration is not None and not (0 <= duration <= LYRICS_MAX_DURATION_SEC):
        return "params_bad"
    return None


# Trailing bracketed group in a title, as in "Song [Official Video]" or
# "All I Want [13 Reasons Why]": LRCLIB does not know such a title and answers 404.
_LYRICS_TITLE_SUFFIX_RX = re.compile(r"\s*[(\[{][^()\[\]{}]{1,60}[)\]}]\s*$")


def _lyrics_alt_title(track: str) -> str:
    """Title without trailing bracketed groups (one or several in a row).

    It is the second LRCLIB attempt after a 404 on the original title. Returns
    an empty string when there is no trailing group or nothing is left after
    the cut.
    """
    src = (track or "").strip()
    alt = src
    while True:
        nxt = _LYRICS_TITLE_SUFFIX_RX.sub("", alt).strip()
        if not nxt or nxt == alt:
            break
        alt = nxt
    if alt == src or len(alt) < 2:
        return ""
    return alt


async def _lrclib_get(http, artist: str, track: str,
                      duration: int | None) -> dict | None:
    """LRCLIB /api/get with exactly one retry per timeout/5xx.

    Returns:
      {"status": 200, "synced": str|None, "plain": str|None}: lyrics found;
      {"status": 404}: LRCLIB says there is no such track (a true miss);
      None: network error or 5xx after the retry (a failure is not a miss: no
      negative entry is written, the next request goes to the network again).
    http is the process-wide httpx client (MetadataService._http); the 8 s
    timeout here overrides the client's one for this request.
    """
    params = {"artist_name": artist, "track_name": track}
    if duration:
        params["duration"] = str(int(duration))
    headers = {"User-Agent": LRCLIB_USER_AGENT}
    for attempt in (1, 2):
        try:
            r = await http.get(LRCLIB_GET_URL, params=params, headers=headers,
                               timeout=LYRICS_TIMEOUT_SEC)
        except Exception as e:
            log.warning("lrclib request failed (attempt %d/2): %s",
                        attempt, str(e)[:80])
            continue  # timeout/network error: one retry
        if r.status_code in (200, 404):
            if r.status_code == 404:
                return {"status": 404}
            try:
                data = r.json()
            except Exception:
                return None  # a broken body is a failure, not a miss
            return {"status": 200,
                    "synced": data.get("syncedLyrics") or None,
                    "plain": data.get("plainLyrics") or None}
        # 5xx or anything else: one retry
        log.warning("lrclib status %d (attempt %d/2)", r.status_code, attempt)
    return None


# ---------- SSE stage localization (RU -> EN) ----------
# The engine sends fixed Russian stage texts (services/llm_search.py and the
# _START_PHRASES pool there, services/search.py). Arbitrary texts (the LLM
# intro, clarify questions, the budget stage below) have no dictionary entry
# and pass as is: translation never replaces unknown text.
_STAGE_RU_EN = {
    "Понял, копаю…": "Got it, digging…",
    "Ищу на YouTube…": "Searching YouTube…",
    "Ищу по запасному пути…": "Searching the fallback path…",
    "Уточняю данные треков…": "Refining track details…",
    "Сравниваю кандидатов…": "Comparing candidates…",
    "К сожалению, дневной лимит закончился":
        "Sorry, the daily limit is used up",
    # engine start status pool (llm_search._START_PHRASES); the EN texts match
    # the bot pool _START_PHRASES_EN, one tone on both fronts
    "Изучаю запрос…": "Studying the request…",
    "Проверяю каталог…": "Checking the catalog…",
    "Сверяю источники…": "Cross-checking sources…",
    "Ищу по описанию…": "Searching by description…",
    "Собираю варианты…": "Collecting options…",
    "Смотрю дискографии…": "Looking through discographies…",
    "Фильтрую находки…": "Filtering finds…",
    "Уточняю детали…": "Nailing down details…",
    "Проверяю релизы…": "Checking releases…",
    "Ищу совпадения…": "Looking for matches…",
    "Сопоставляю описания…": "Matching descriptions…",
    "Открываю справочник…": "Opening the reference…",
}
# search cache hit stage (web/search_cache.STAGE_CACHE_HIT) goes through the same dictionary
_STAGE_RU_EN[STAGE_CACHE_HIT] = "From cache"
_STAGE_PATTERNS = (
    (re.compile(r"^Ищу… нашёл (\d+)$"), "Searching… found {0}"),
    (re.compile(r"^Отобрано (\d+) вариант(?:а|ов)?$"), "Shortlisted {0} options"),
    # the engine intro starts with a fixed "Searching: " prefix (SYSTEM_EXTRACT
    # format); the rest is arbitrary LLM text in the query language, so only
    # the prefix is translated
    (re.compile(r"^Ищу: (.+)$"), "Searching: {0}"),
)


def _loc_stage(text: str, lang: str) -> str:
    """Engine stage text in the response language; texts without an entry pass as is."""
    if lang != "en" or not text:
        return text
    if text in _STAGE_RU_EN:
        return _STAGE_RU_EN[text]
    for rx, tpl in _STAGE_PATTERNS:
        m = rx.match(text)
        if m:
            return tpl.format(m.group(1))
    return text


# Cap on the number of keys in the in-memory limiters: anyone can churn
# addresses and sessions, so old keys go even before their window ends
_MAX_LIMITER_KEYS = 100_000


def _cap_keys(store: dict) -> None:
    while len(store) > _MAX_LIMITER_KEYS:
        store.pop(next(iter(store)))


class SlidingWindowLimiter:
    """In-memory sliding window per key: limit requests per window_sec.

    Synchronous (no await between read and write), so it is atomic in the
    event loop. probe() reads without side effects (the limit ladder needs it:
    all levels are checked first and registered after, so a rejection on one
    level does not burn slots on the others), register() takes a slot, allow()
    is probe + register.
    """

    def __init__(self, limit: int, window_sec: float = _RATE_WINDOW_SEC):
        self.limit = max(1, limit)
        self.window_sec = window_sec
        self._hits: dict[str, deque] = defaultdict(deque)

    def _fresh(self, key: str) -> deque:
        """Drop hits outside the window and return the deque of the key."""
        now = time.monotonic()
        dq = self._hits[key]
        cutoff = now - self.window_sec
        while dq and dq[0] <= cutoff:
            dq.popleft()
        # rough cleanup: keys are not kept forever
        if len(self._hits) > 4096:
            for k in [k for k, v in self._hits.items() if not v]:
                self._hits.pop(k, None)
        _cap_keys(self._hits)
        return dq

    def probe(self, key: str) -> tuple[bool, int, int]:
        """(allowed, remaining after the request, retry_after seconds until a slot frees)."""
        dq = self._fresh(key)
        allowed = len(dq) < self.limit
        remaining = max(0, self.limit - len(dq) - 1) if allowed else 0
        retry_after = 0
        if dq:
            retry_after = max(0, int(dq[0] + self.window_sec - time.monotonic()) + 1)
        return allowed, remaining, retry_after

    def register(self, key: str) -> None:
        self._fresh(key).append(time.monotonic())

    def remaining(self, key: str) -> int:
        """Slots free right now, without taking one.

        Used for free search cache hits (mirrors DailyLimiter.remaining of the
        fact layer: a hit burns no slot, and remaining is not understated as if
        it had).
        """
        return max(0, self.limit - len(self._fresh(key)))

    def allow(self, key: str) -> bool:
        allowed, _, _ = self.probe(key)
        if allowed:
            self.register(key)
        return allowed


def _parse_trusted_proxies(raw: str | None) -> "netutil.TrustedProxies":
    """env WEB_TRUSTED_PROXIES -> trusted peers: exact IPs and CIDR subnets.

    The logic is shared with the honeypot in web/netutil.py.
    """
    return netutil.TrustedProxies(raw)


def _client_ip(request: Request, trusted: frozenset[str] = frozenset()) -> str:
    """Client IP for the limit ladder, without trusting a spoofed XFF.

    When the direct peer is not in trusted, XFF is ignored (the client talks
    to us directly, so the header is a spoof). When the peer is in trusted
    (our proxy), the rightmost XFF element not in trusted is taken: the proxy
    appends the real client on the right, the left part can be forged by the
    sender. The algorithm itself is netutil.client_ip (shared logic with the
    honeypot).
    """
    peer = request.client.host if request.client else "unknown"
    fwd = request.headers.get("x-forwarded-for", "")
    return netutil.client_ip(peer, fwd, trusted)


def _subnet_key(ip: str) -> str:
    """Key of the network level of the limit ladder: /24 for IPv4, /48 for IPv6 (NAT clusters).

    A non-IP string (for example the host of a test client) is returned as is.
    """
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return f"host:{ip}"
    prefix = 24 if addr.version == 4 else 48
    return str(ipaddress.ip_network(f"{addr}/{prefix}", strict=False))


class DailyLimiter:
    """Daily limit per key (IP): limit events per UTC calendar day.

    The UTC day matches the usage counters of the engine (incr_usage).
    Synchronous (no await between read and write), so it is atomic in the
    event loop.
    """

    def __init__(self, limit: int):
        self.limit = max(0, limit)
        self._days: dict[str, tuple[str, int]] = {}

    def allow(self, key: str) -> bool:
        today = datetime.now(timezone.utc).date().isoformat()
        day, n = self._days.get(key, ("", 0))
        n = n + 1 if day == today else 1
        self._days[key] = (today, n)
        if len(self._days) > 4096:  # rough cleanup of other days
            for k in [k for k, (d, _) in self._days.items() if d != today]:
                self._days.pop(k, None)
        _cap_keys(self._days)
        return n <= self.limit

    def remaining(self, key: str) -> int:
        """Slots left today, without an increment.

        Used for free cache hits of the fact layer (remaining is shown, no
        slot is burned).
        """
        today = datetime.now(timezone.utc).date().isoformat()
        day, n = self._days.get(key, ("", 0))
        return max(0, self.limit - n) if day == today else self.limit


class ByteWindowLimiter:
    """Sliding window in BYTES per key: limit bytes per window_sec.

    Slots count volume, not batches: otherwise a reaction batch passes five
    times as often for the same body, and one subnet fills the disk in a week.
    """

    def __init__(self, limit: int, window_sec: float = _RATE_WINDOW_SEC):
        self.limit = max(0, int(limit))
        self.window_sec = window_sec
        self._hits: dict[str, deque] = defaultdict(deque)

    def allow(self, key: str, n: int) -> bool:
        now = time.monotonic()
        dq = self._hits[key]
        cutoff = now - self.window_sec
        while dq and dq[0][0] <= cutoff:
            dq.popleft()
        opened = sum(size for _, size in dq) + n <= self.limit
        if opened:
            dq.append((now, n))
        _cap_keys(self._hits)
        return opened


def _sweep_og_cards(cache_dir, max_age_days: int = 30) -> int:
    """Delete rendered messenger cards older than max_age_days and return the number removed.

    Placeholder images are swept by web/ogimage.py during generation.
    """
    cutoff = time.time() - max_age_days * 86400
    removed = 0
    try:
        for p in Path(cache_dir).glob("*.jpg"):
            try:
                if p.stat().st_mtime < cutoff:
                    p.unlink()
                    removed += 1
            except OSError:
                continue
    except OSError:
        pass
    return removed


def _utc_day_retry_after() -> int:
    """Seconds until the next UTC midnight, when the daily limit resets."""
    now = datetime.now(timezone.utc)
    midnight = datetime.combine(now.date() + timedelta(days=1), dt_time.min,
                                tzinfo=timezone.utc)
    return max(1, int((midnight - now).total_seconds()) + 1)


# Key for process-wide caps: one counter per process, addresses are not told apart
_GLOBAL_KEY = "global"


# ---------- Protective HTTP headers ----------

# Cover image domains follow the real sources: the YouTube ytimg fallback
# (web/pipeline.py YTIMG_FALLBACK -> i.ytimg.com; cf.ytimg.com is the same
# CDN) and iTunes artwork from the metadata cascade (services/metadata.py
# _itunes_resolve -> is1..is5-ssl.mzstatic.com, covered by
# https://*.mzstatic.com). Last.fm sends no images to the frontend from the
# cascade; *.last.fm stays as a margin. The frontend loads nothing from
# third parties (app.js talks to 'self' only; index.html has one external
# link, t.me, and it is an <a>, not a resource). 'unsafe-inline' is used in
# style-src only: inline styles of index.html and the CSS variables of
# animations; script-src has no inline code. HSTS is off on purpose: the
# staging stands run on plain http; it is enabled together with TLS.
SECURITY_HEADERS: list[tuple[bytes, bytes]] = [
    (b"content-security-policy",
     b"default-src 'self'; img-src 'self' https://i.ytimg.com "
     b"https://is1-ssl.mzstatic.com https://*.mzstatic.com https://*.last.fm "
     b"https://cf.ytimg.com data:; media-src 'self' https://i.ytimg.com; "
     b"style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src "
     b"'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
]


class SecurityHeadersMiddleware:
    """Pure ASGI middleware (same pattern as SessionCookieMiddleware).

    It appends the protective headers to http.response.start in one place for
    all routes: API, static files, SSE (StreamingResponse) and Range responses
    all go through the shared response.start, and the response body is not
    wrapped. The project deliberately has no CORS middleware (the application
    is same-origin): Access-Control-Allow-* appears on no response, OPTIONS
    included (test_abuse.py).

    It also sets the CACHE POLICY. index.html and other text/html responses
    without Cache-Control live in the browser by heuristics (a fraction of the
    time since Last-Modified), so a plain tab reload may show an OLD version
    while the server is fresh. HTML and SSE always get an explicit
    Cache-Control: HTML is always fetched anew, SSE uses no-cache. Assets with
    ?v=N and other static files are untouched, ETag is enough for them.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                headers.extend(SECURITY_HEADERS)
                has_cache = any(
                    name.lower() == b"cache-control" for name, _ in headers
                )
                if not has_cache:
                    content_type = b""
                    for name, value in headers:
                        if name.lower() == b"content-type":
                            content_type = value.lower()
                            break
                    if content_type.startswith(b"text/html"):
                        # no-cache did not get through the aggressive cache of an in-app browser.
                        # no-store is more reliable: the document is always fetched anew,
                        # and 10 KB is cheap; assets with ?v=N live by ETag.
                        headers.append((b"cache-control", b"no-store"))
                    elif content_type.startswith(b"text/event-stream"):
                        headers.append((b"cache-control", b"no-cache"))
            await send(message)

        await self.app(scope, receive, send_wrapper)


# ---------- Markdown content negotiation + agent-friendly 404 ----------
# Agent readiness: a client that identifies itself with the header
# Accept: text/markdown gets the .md twin of the page from web/static
# instead of HTML, and a markdown 404 with links to llms.txt and the sitemap
# for unknown paths. Browser and API responses do not change by a bit.

# Paths outside the negotiation: API (JSON contract of the frontend, SSE
# included), og cards, the insights dashboard, the Prometheus exporter and
# /t/ permalinks (JS redirect).
_MD_SKIP_PREFIXES = ("/api/", "/og/", "/insights", "/metrics", "/t/")
# /t/ is not excluded for the 404 handler: the /t/<garbage> route and the
# honeypot decoys answer with an empty Response(404) right in the endpoints
# and never reach the handler.
_MD_404_SKIP_PREFIXES = ("/api/", "/og/", "/insights", "/metrics")

# Body of the agent-friendly markdown 404: where the agent goes next; EN
# matches the llms.txt it links to.
_MD_NOT_FOUND = (
    "# Page not found\n"
    "\n"
    "This page does not exist. Music Search Mate finds a song from a vague\n"
    "memory of it: describe what you remember on the start page.\n"
    "\n"
    "- [Start page](https://musicsearchmate.pro/)\n"
    "- [Agent guide, llms.txt](https://musicsearchmate.pro/llms.txt)\n"
    "- [Sitemap](https://musicsearchmate.pro/sitemap.xml)\n")


def _md_static_dir() -> Path:
    """Static files directory (the same one that create_app mounts and _read_index_html reads)."""
    return Path(__file__).resolve().parent / "static"


def _md_twin(path: str) -> Path | None:
    """Candidate .md twin of a page in web/static, or None when the path takes no part in the negotiation.

    Excluded: API and technical prefixes, a dot in the last segment (assets),
    empty segments and ".." (path traversal). Rule: "/" -> index.md,
    /about -> about.md, /docs/help -> docs/help.md.
    """
    if path == "/":
        return _md_static_dir() / "index.md"
    if path.startswith(_MD_SKIP_PREFIXES):
        return None
    parts = path.lstrip("/").split("/")
    last = parts[-1]
    if not last or "." in last or any(p in ("", "..") for p in parts):
        return None
    parts[-1] += ".md"
    return _md_static_dir().joinpath(*parts)


def _md_accept(scope) -> bool:
    """True when the client asks for markdown: Accept contains text/markdown.

    Case does not matter; header names in ASGI are already lowercase.
    """
    for name, raw in scope.get("headers", []):
        if name == b"accept":
            return b"text/markdown" in raw.lower()
    return False


def _vary_append_accept(headers: list) -> None:
    """Append Accept to the Vary header of the response.

    The existing value is kept ("Accept-Encoding" -> "Accept-Encoding, Accept"),
    no duplicate is added.
    """
    for i, (name, value) in enumerate(headers):
        if name.lower() == b"vary":
            tokens = {t.strip().lower() for t in value.split(b",")}
            if b"accept" not in tokens:
                headers[i] = (name, value.rstrip(b" ") + b", Accept")
            return
    headers.append((b"vary", b"Accept"))


class MarkdownNegotiationMiddleware:
    """Pure ASGI (same pattern as SecurityHeadersMiddleware).

    A GET of a page path with Accept: text/markdown is short-circuited to the
    .md twin from web/static (200, text/markdown, Vary: Accept) and downstream
    is not called, so SSE /api/search/stream, Range responses and assets are
    not affected (/api/* paths and paths with an extension never get here).
    HTML responses of the same paths get Vary: Accept: a cache must tell the
    representations apart by the request header.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        twin = _md_twin(scope.get("path") or "")
        twin_exists = twin is not None and twin.is_file()
        if twin_exists and scope.get("method") == "GET" and _md_accept(scope):
            try:
                body = twin.read_bytes()
            except OSError:
                body = None  # the file changed between stat and read (deploy)
            if body is not None:
                await send({
                    "type": "http.response.start", "status": 200,
                    "headers": [
                        (b"content-type", b"text/markdown; charset=utf-8"),
                        (b"vary", b"Accept"),
                    ]})
                await send({"type": "http.response.body", "body": body})
                return

        async def send_wrapper(message):
            if twin_exists and message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                ctype = next((v for k, v in headers
                              if k.lower() == b"content-type"), b"")
                if ctype.lower().startswith(b"text/html"):
                    _vary_append_accept(headers)
            await send(message)

        await self.app(scope, receive, send_wrapper)


async def _agent_http_exception(request: Request,
                                exc: StarletteHTTPException) -> Response:
    """Handler for StarletteHTTPException.

    A 404 on a non-API path with Accept: text/markdown gives a markdown 404
    with links to llms.txt and the sitemap. Everything else is the FastAPI
    default, bit for bit (JSONResponse with the detail and the headers of the
    exception), so a 429 with Retry-After and any other status stays the same.
    """
    path = request.url.path
    accept = request.headers.get("accept", "").lower()
    if (exc.status_code == 404 and not path.startswith(_MD_404_SKIP_PREFIXES)
            and "text/markdown" in accept):
        return Response(_MD_NOT_FOUND, status_code=404,
                        media_type="text/markdown; charset=utf-8",
                        headers={"Vary": "Accept"})
    # A browser gets the start page with status 404: search is at hand, and
    # the crawler sees that the page is missing. API paths, assets and
    # clients without text/html get JSON.
    if (exc.status_code == 404 and "text/html" in accept
            and not path.startswith(_MD_404_SKIP_PREFIXES + ("/assets/", "/styles/"))
            and "." not in path.rsplit("/", 1)[-1]):
        html_text = _read_index_html()
        if html_text is not None:
            html_text = html_text.replace(
                "<head>", '<head>\n  <meta name="robots" content="noindex">\n  <base href="/">', 1)
            return HTMLResponse(html_text, status_code=404)
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code,
                        headers=getattr(exc, "headers", None))


# ---------- OG preview of shared /?v=&q= links ----------
# A messenger crawler (Telegram, WhatsApp, Viber) opens a link of the form
# /?v=<videoId>&q=<artist - track>: it gets index.html with the og tags
# filled in, so a preview is drawn: track title plus an https ytimg cover.
# Plain visits without v get index.html unchanged.

# og:title is q; real "artist - track" strings are shorter, so 120 is a generous cap
_OG_TITLE_MAX_LEN = 120
_OG_TITLE_FALLBACK = "Find any song by typing what you remember"
# No track fact here: og:description stays short
_OG_DESCRIPTION = ("Listen to this track I found from a vague memory. "
                   "Type what you remember to find yours.")
# Static og/twitter block of the start page (EN). Before the dynamic og tags
# of a track are injected (/?v= and /t/<id>), this regex removes it: crawlers
# read the FIRST og:title/og:image, and a duplicate would replace the track
# card with the site cover. og:locale is not touched in the dynamic block: it
# exists only there.
_STATIC_OG_RE = re.compile(
    r'[ \t]*<meta (?:property="og:[a-z:]+"|name="twitter:[a-z:]+") '
    r'content="[^"]*">\n?')
# Canonical https origin for og:url of /t/<id> permalinks and og:image of
# /og/<id>.jpg. Crawlers arrive at musicsearchmate.pro, so absolute links are
# built from it and not from request.url: behind a proxy on a staging stand
# the host may be internal, and Telegram caches the image by its absolute URL.
_OG_CANONICAL_ORIGIN = "https://musicsearchmate.pro"

# index.html cache: key is the path, value is (mtime_ns, size, text). Each
# request costs one os.stat; the disk is read only when the file has changed
# (a deploy). mtime and size go together: on file systems with second
# precision, mtime alone could miss a quick edit.
_INDEX_HTML_CACHE: dict[str, tuple[int, int, str]] = {}


def _read_index_html() -> str | None:
    """index.html from the cache after an mtime/size check; None when the file is missing.

    Then the static files are not mounted, and the "/" route has nothing to
    serve either.
    """
    path = Path(__file__).resolve().parent / "static" / "index.html"
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = str(path)
    cached = _INDEX_HTML_CACHE.get(key)
    if (cached is not None and cached[0] == st.st_mtime_ns
            and cached[1] == st.st_size):
        return cached[2]
    text = path.read_text(encoding="utf-8")
    _INDEX_HTML_CACHE[key] = (st.st_mtime_ns, st.st_size, text)
    return text


def _og_meta_block(title: str, image: str, width: str, height: str,
                   url: str) -> str:
    """Shared block of og meta tags to insert before </head>.

    One line per tag with a two-space indent, like the neighbouring meta tags
    of index.html. Every value goes through html.escape(quote=True): title may
    carry user input (q), and url carries the whole query string (the &
    separators included).
    """
    tags = [
        ("og:title", title),
        ("og:site_name", "Music Search Mate"),
        ("og:description", _OG_DESCRIPTION),
        ("og:image", image),
        ("og:image:width", width),
        ("og:image:height", height),
        ("og:type", "music.song"),
        ("og:url", url),
        ("twitter:card", "summary_large_image"),
        ("og:locale", "ru_RU"),
    ]
    lines = [
        # twitter:* tags use name= as the Twitter standard says; OpenGraph uses property=
        f'  <meta {"name" if name.startswith("twitter:") else "property"}'
        f'="{name}" content="{html.escape(value, quote=True)}">'
        for name, value in tags
    ]
    return "\n".join(lines) + "\n"


# ---------- Russian page for search engines: /ru ----------
# The site has one address and two languages; the script in the visitor's
# browser picks the language, so a crawler would see the English variant only.
# /ru serves the same page with Russian title, description, og and twitter
# tags plus an hreflang hint; the script starts in Russian on this address
# (detectLang in app.js looks at the path). The values here are literals
# only, no user input.
_RU_TITLE = "Найти песню по словам или описанию | Music Search Mate"
_RU_DESCRIPTION = ("Напишите строчку текста, сцену из фильма или настроение "
                   "и получите трек: название, исполнителя, плеер и слова. "
                   "Бесплатно, без регистрации.")
_RU_OG_TITLE = "Найдите песню, которая застряла в голове"
_RU_OG_DESCRIPTION = ("Напишите строчку текста, сцену из фильма или настроение. "
                      "Music Search Mate назовёт трек и включит его.")
_RU_CANONICAL = f"{_OG_CANONICAL_ORIGIN}/ru"
_TITLE_RE = re.compile(r"<title>[^<]*</title>")
_DESCRIPTION_RE = re.compile(r'<meta name="description" content="[^"]*">')
_CANONICAL_RE = re.compile(r'<link rel="canonical" href="[^"]*">')


def _ru_index_html(html_text: str) -> str:
    """index.html for the /ru address.

    Russian title, description, og and twitter tags, the canonical link to /ru
    and an hreflang hint for the language pair. The static og block of the
    start page is removed (crawlers read the FIRST og:title). <base href="/">
    goes first in <head>: the resources of index.html are linked by relative
    paths.
    """
    html_text = _TITLE_RE.sub(f"<title>{_RU_TITLE}</title>", html_text, count=1)
    html_text = _DESCRIPTION_RE.sub(
        f'<meta name="description" content="{_RU_DESCRIPTION}">', html_text, count=1)
    # the static hreflang lines in index.html follow the canonical link and stay
    html_text = _CANONICAL_RE.sub(
        f'  <link rel="canonical" href="{_RU_CANONICAL}">', html_text, count=1)
    html_text = _STATIC_OG_RE.sub("", html_text)
    og_html = "\n".join(
        f'  <meta {"name" if name.startswith("twitter:") else "property"}'
        f'="{name}" content="{html.escape(value, quote=True)}">'
        for name, value in (
            ("og:type", "website"),
            ("og:site_name", "Music Search Mate"),
            ("og:title", _RU_OG_TITLE),
            ("og:description", _RU_OG_DESCRIPTION),
            ("og:image", f"{_OG_CANONICAL_ORIGIN}/assets/og-site.jpg"),
            ("og:image:width", "1200"),
            ("og:image:height", "630"),
            ("og:url", _RU_CANONICAL),
            ("og:locale", "ru_RU"),
            ("twitter:card", "summary_large_image"),
            ("twitter:title", _RU_TITLE),
            ("twitter:description", _RU_DESCRIPTION),
            ("twitter:image", f"{_OG_CANONICAL_ORIGIN}/assets/og-site.jpg"),
        )) + "\n"
    html_text = html_text.replace("<head>", '<head>\n  <base href="/">', 1)
    return html_text.replace("</head>", og_html + "</head>", 1)


def _og_block(v: str, q: str, url: str) -> str:
    """og block for a /?v=<videoId>&q=<artist - track> link.

    title comes from q, the cover is the hqdefault image of the YouTube CDN by
    videoId, with no network check (nearly every video has it; a HEAD request
    would slow down the crawler opening the link).
    """
    title = q.strip()[:_OG_TITLE_MAX_LEN] or _OG_TITLE_FALLBACK
    image = f"https://i.ytimg.com/vi/{v}/hqdefault.jpg"
    return _og_meta_block(title, image, "480", "360", url)


async def _track_meta_parts(meta: MetaCache, resolve_cache: ResolveCache,
                            vid: str) -> tuple[str, str, str]:
    """Return (artist, title, artwork_url) for a videoId from the server-side metadata caches.

    Shared helper for the og tags of /t/<id> (through _og_track_info) and for
    the public /api/meta/<id> (fallback for broken shared links). The site has
    no video ids of its own and nothing to substitute them with, so both
    sources are metadata caches: they are filled by live search and resolve
    and survive restarts in the data/ volume.
    - meta_track (360 days, web/meta_cache.py): the base of the cascade card,
      canonical artist/track and the artwork_url of the album cover;
    - resolve_cache (30 days): the /api/resolve card with artist/title and
      artwork_url, written by every opening of a shared /?v=&q= link
      (key lang='ru': artist, title and artwork do not depend on the language).
    Cascade semantics: resolve_cache is read only when meta_track gave neither
    artist nor track, or gave no cover; the empty parts are then taken from the
    card (parts filled from meta_track are not overridden). A miss in both
    gives three empty strings (the caller decides what to use instead: og takes
    the fallback title and ytimg, /api/meta takes a 404). No failure breaks the
    route: the caches swallow their own errors.
    """
    artist = ""
    title = ""
    artwork = ""
    try:
        hit = await meta.get_track(vid)
    except Exception:
        hit = None
    if hit:
        base = hit.get("base") or {}
        artist = (base.get("artist") or "").strip()
        title = base_track(base).strip()
        artwork = (base.get("artwork_url") or "").strip()
    if not (artist or title) or not artwork:
        try:
            card = await resolve_cache.get(vid, "ru")
        except Exception:
            card = None
        if isinstance(card, dict):
            if not (artist or title):
                artist = (card.get("artist") or "").strip()
                title = (card.get("title") or "").strip()
            if not artwork:
                artwork = (card.get("artwork_url") or "").strip()
    return artist, title, artwork


async def _og_track_info(meta: MetaCache, resolve_cache: ResolveCache,
                         vid: str) -> tuple[str, str]:
    """Return (title, artwork_url) for the /t/<id> permalink and the /og/<id>.jpg card.

    The parts come from _track_meta_parts; the title is "artist - track" (or
    whatever was found), the cover is the album artwork from the cache, and the
    fallback is the ytimg hqdefault image by videoId (built without a cache).
    """
    artist, title, artwork = await _track_meta_parts(meta, resolve_cache, vid)
    if artist and title:
        full_title = f"{artist} - {title}"
    elif artist or title:
        full_title = artist or title
    else:
        full_title = ""
    if not artwork:
        artwork = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
    return full_title[:_OG_TITLE_MAX_LEN], artwork


def create_app() -> FastAPI:
    """Application factory (tests build their own instance with a different env).

    Ladder defaults are 3 requests per hour at most for everyone: session 3/h,
    IP 3/h. The subnet level is softer (15/h) so that NAT clusters do not
    block unrelated sessions. Every value can be overridden from env (stands
    and tests set 100000).
    """
    # The uvicorn process does not configure the root logger (basicConfig is
    # called only in bot/main.py). Without handlers, INFO messages of the web
    # app are lost and WARNING goes as a bare line through lastResort. A bare
    # root logger gets basicConfig in the bot's format; an already configured
    # one (pytest, uvicorn --log-config) is left alone.
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ip_limit = int(os.getenv("WEB_RATE_LIMIT_PER_HOUR", "3"))
    session_limit = int(os.getenv("WEB_SESSION_RATE_LIMIT_PER_HOUR", "3"))
    subnet_limit = int(os.getenv("WEB_SUBNET_RATE_LIMIT_PER_HOUR", "15"))
    events_limit = int(os.getenv("WEB_EVENTS_BATCHES_PER_HOUR", "60"))
    ip_limiter = SlidingWindowLimiter(ip_limit)
    session_limiter = SlidingWindowLimiter(session_limit)
    subnet_limiter = SlidingWindowLimiter(subnet_limit)
    events_limiter = SlidingWindowLimiter(events_limit)
    # Second level of /api/events, per IP: rotating the cookie must not give
    # unlimited writes to web-events.db (NAT groups do not hit the cap: a
    # batch holds up to 50 events, a real user sends a few batches per hour)
    events_ip_limiter = SlidingWindowLimiter(
        int(os.getenv("WEB_EVENTS_IP_HOURLY", "60")))
    # Third level of /api/events, per subnet (/24 IPv4, /48 IPv6): rotating
    # both the cookie and the IP (a bot farm has a pool of addresses in one
    # /24) must not give unlimited garbage in web_events. The cap is an order
    # of magnitude looser than the IP level (600/h = 60x10): NAT clusters do
    # not hit it, a farm in one subnet is cut. The key is the same _subnet_key
    # as in the search ladder.
    events_subnet_limit = int(os.getenv("WEB_EVENTS_SUBNET_HOURLY", "600"))
    events_subnet_limiter = SlidingWindowLimiter(events_subnet_limit)
    # Own counters for a batch of Yes/Nope reactions only: a reaction is sent
    # at once and one per request, the shared batch counters can be eaten up
    # by behaviour events, and Nope carries a cache reset.
    # The three levels and their order are the same as for the shared counters
    # (IP, subnet, session) with looser numbers: 240/h per IP and per session,
    # 2400/h per subnet. A mixed batch is counted by the shared counters.
    events_verdict_ip_limiter = SlidingWindowLimiter(
        int(os.getenv("WEB_EVENTS_VERDICT_IP_HOURLY", "240")))
    events_verdict_subnet_limiter = SlidingWindowLimiter(
        int(os.getenv("WEB_EVENTS_VERDICT_SUBNET_HOURLY", "2400")))
    events_verdict_limiter = SlidingWindowLimiter(
        int(os.getenv("WEB_EVENTS_VERDICT_SESSION_HOURLY", "240")))
    # Byte budget for events: the counters above count batches, while a
    # reaction batch has the same body size (up to 64 KB). Reactions per
    # address are counted as events, not batches (50 per batch).
    events_bytes_ip = ByteWindowLimiter(
        _limit_from_env("WEB_EVENTS_BYTES_PER_HOUR_IP", 1 << 20), 3600.0)
    events_bytes_net = ByteWindowLimiter(
        _limit_from_env("WEB_EVENTS_BYTES_PER_HOUR_SUBNET", 5 << 20), 3600.0)
    verdict_events_ip = SlidingWindowLimiter(
        _limit_from_env("WEB_VERDICT_EVENTS_PER_HOUR_IP", 600), 3600.0)
    # The cache-hit twin is written at most once a minute per session and 120
    # times an hour per address: the hit is free and outside the ladder
    twin_sid_limiter = SlidingWindowLimiter(1, 60.0)
    twin_ip_limiter = SlidingWindowLimiter(120, 3600.0)
    # Play count and file lifetime extension: once per 10 minutes per address and track
    play_counter = SlidingWindowLimiter(1, 600.0)
    download_limit = int(os.getenv("WEB_DOWNLOAD_DAILY_LIMIT", "30"))
    download_limiter = DailyLimiter(download_limit)
    # Fact button (the web counterpart of the bot's fact feature): a sonar
    # call is an external LLM call, so it has its own daily limit per IP, the
    # same as in the bot (FACT_DAILY_LIMIT=2). Cache hits are free and do not
    # spend the limit; the shared hourly search quota is not consumed.
    fact_limit = int(os.getenv("WEB_FACT_DAILY_LIMIT", "2"))
    fact_limiter = DailyLimiter(fact_limit)
    # Process-wide caps. The ladder above counts per address and session,
    # while a botnet spread over many addresses fits its limits and still
    # burns the reputation of the server address at the platform (yt-dlp goes
    # to YouTube from one address) and the fact budget. The hourly windows are
    # sliding, 0 disables a cap.
    search_global_limit = _limit_from_env("WEB_SEARCH_GLOBAL_PER_HOUR", 300)
    search_global_limiter = SlidingWindowLimiter(search_global_limit, 3600.0)
    prep_global_limit = _limit_from_env("WEB_STREAM_PREP_GLOBAL_PER_HOUR", 600)
    prep_global_limiter = SlidingWindowLimiter(prep_global_limit, 3600.0)
    fact_ctx_global_limit = _limit_from_env("WEB_FACT_CONTEXT_GLOBAL_PER_HOUR", 60)
    fact_ctx_global_limiter = SlidingWindowLimiter(fact_ctx_global_limit, 3600.0)
    # Daily cap on sonar calls per process: in the bot this role belongs to
    # GLOBAL_DAILY_FACT_BUDGET; the two processes keep separate counters
    fact_global_limit = _limit_from_env("WEB_FACT_GLOBAL_DAILY_LIMIT", 100)
    fact_global_limiter = DailyLimiter(fact_global_limit)
    # Opening a card from a link: yt-dlp extract plus the metadata cascade
    resolve_global_limit = _limit_from_env("WEB_RESOLVE_GLOBAL_PER_HOUR", 600)
    resolve_global_limiter = SlidingWindowLimiter(resolve_global_limit, 3600.0)
    # Lyrics: a cache miss goes to LRCLIB and writes an entry to the shared cache
    lyrics_global_limit = _limit_from_env("WEB_LYRICS_GLOBAL_PER_HOUR", 600)
    lyrics_global_limiter = SlidingWindowLimiter(lyrics_global_limit, 3600.0)
    # Ids that the background warm-up after a search is preparing right now:
    # an audio or download request for the same track does not take a second
    # slot of the cap
    prewarming: set[str] = set()
    # fact context cascade (yt-dlp): its own hourly limit per address and subnet
    fact_ctx_limit = int(os.getenv("WEB_FACT_CONTEXT_RATE_LIMIT_PER_HOUR", "20"))
    fact_ctx_subnet_limit = int(os.getenv("WEB_FACT_CONTEXT_SUBNET_RATE_LIMIT_PER_HOUR", "80"))
    # shared cards (/og, /t, /api/meta): guards against id enumeration from
    # one address or subnet
    share_limit = int(os.getenv("WEB_SHARE_RATE_LIMIT_PER_HOUR", "120"))
    share_subnet_limit = int(os.getenv("WEB_SHARE_SUBNET_RATE_LIMIT_PER_HOUR", "480"))
    # /api/resolve has its OWN hourly limit, separate from the search ladder:
    # resolve spends no LLM calls (yt-dlp extract plus the metadata cascade).
    # Its counter is more generous than search but not unlimited: resolve
    # starts a download. The keys are the same as in the ladder (msm_sid
    # session + IP); no subnet level is needed, as there is no reason to spare
    # NAT groups when the limit is already generous. A resolve_cache hit does
    # not spend this limit.
    resolve_limit = int(os.getenv("WEB_RESOLVE_RATE_LIMIT_PER_HOUR", "30"))
    resolve_session_limiter = SlidingWindowLimiter(resolve_limit)
    resolve_ip_limiter = SlidingWindowLimiter(resolve_limit)
    # /api/lyrics: LRCLIB is an external service, so it has a separate hourly
    # limit per IP (cache hits and negative entries are free, no external call
    # is needed); the endpoint spends neither the search ladder nor the
    # resolve limit
    lyrics_limit = int(os.getenv("WEB_LYRICS_RATE_LIMIT_PER_HOUR", "60"))
    lyrics_ip_limiter = SlidingWindowLimiter(lyrics_limit)
    # /api/stream: the first stream of an id PREPARES the file (yt-dlp takes
    # 5-30 s), the most expensive GET of the site. Its own pair of sliding
    # windows, IP and subnet x5 (like the search ladder: /24 IPv4, /48 IPv6),
    # separate from resolve, lyrics and the ladder. The default is generous:
    # listening is cheap, while on a cache miss every slot is a network
    # preparation; the subnet level is softer (x5, up to 600/h, the
    # events_subnet level) so that NAT clusters do not cut each other. Slots
    # are burned by preparations ONLY: an existing file is detected BEFORE a
    # slot is taken (see _stream_ready).
    stream_limit = int(os.getenv("WEB_STREAM_PER_HOUR", "120"))
    stream_subnet_limit = int(
        os.getenv("WEB_STREAM_SUBNET_PER_HOUR") or stream_limit * 5)
    stream_ip_limiter = SlidingWindowLimiter(stream_limit)
    stream_subnet_limiter = SlidingWindowLimiter(stream_subnet_limit)
    # Global semaphore for preparations plus a queue with a wait cap: on a
    # small number of cores three heavy preparations in parallel are still
    # safe (ffmpeg spends part of its time waiting for the network). A request
    # that gets no slot within WEB_STREAM_PREP_WAIT_SEC receives 503 "audio is
    # being prepared" instead of hanging for a minute. The semaphore wraps the
    # expensive part ONLY; serving an existing file goes past it.
    stream_prep_concurrency = max(
        1, int(os.getenv("WEB_STREAM_PREP_CONCURRENCY", "3")))
    stream_prep_wait_sec = float(os.getenv("WEB_STREAM_PREP_WAIT_SEC", "10"))
    stream_prep_sem = asyncio.Semaphore(stream_prep_concurrency)
    # Tight limit for flagged visitors: an IP caught by the honeypot trap
    # (web/honeypot.py) or given the tighten behaviour verdict
    # (web/behavior.py) skips the generous search and stream ladders and gets
    # this small counter. Honest visitors do not get here: both checks are
    # conservative (a failure or empty data means not flagged), and the
    # behaviour threshold is set so that a live person with a fast finger and
    # an autoclicker with jitter does not reach it.
    tight_limit = max(1, int(os.getenv("WEB_TIGHT_PER_HOUR", "1")))
    tight_ip_limiter = SlidingWindowLimiter(tight_limit)
    cleanup_interval = int(os.getenv("WEB_CLEANUP_INTERVAL_SEC", "300"))
    # trusted proxies for X-Forwarded-For (see _client_ip): only they are
    # believed when the IP for the limit ladder is determined; the default is
    # a local stand
    trusted_proxies = _parse_trusted_proxies(
        os.getenv("WEB_TRUSTED_PROXIES", "127.0.0.1,::1"))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Engine DB schema (facts/file_cache/usage): on a stand without the
        # bot (a separate data directory in the msm-web container) nobody
        # creates the tables, and /api/fact would fail with "no such table:
        # facts". CREATE TABLE IF NOT EXISTS is safe next to the bot.
        from services.store import init_db
        await init_db()
        # Analytics and the daily web budget: SQLite in DATA_DIR (WEB_DATA_DIR
        # overrides it; tests point it to tmp). The IP hash salt comes from
        # the WEB_SALT env variable or from the web-events.salt file (see
        # web/analytics.py).
        data_dir = Path(os.getenv("WEB_DATA_DIR") or DATA_DIR)
        events_db = WebEventsDB(data_dir / "web-events.db",
                                load_or_create_salt(data_dir))
        app.state.events = events_db
        # Cache of exact search repeats: a separate file search-cache.db in
        # the same directory; TTL from env (0 = always a miss)
        search_cache = SearchCache(
            data_dir / "search-cache.db",
            ttl_days=float(os.getenv("WEB_SEARCH_CACHE_TTL_DAYS") or 30))
        app.state.search_cache = search_cache
        # Resolve card cache (shared /?v=&q= links): the same directory, a
        # separate file resolve-cache.db; TTL from env (0 = always a miss)
        resolve_cache = ResolveCache(
            data_dir / "resolve-cache.db",
            ttl_days=float(os.getenv("WEB_RESOLVE_CACHE_TTL_DAYS") or 30))
        app.state.fact_ctx_limiter = SlidingWindowLimiter(fact_ctx_limit)
        app.state.fact_ctx_subnet_limiter = SlidingWindowLimiter(fact_ctx_subnet_limit)
        app.state.fact_ctx_cache = {}
        app.state.share_limiter = SlidingWindowLimiter(share_limit)
        app.state.share_subnet_limiter = SlidingWindowLimiter(share_subnet_limit)
        app.state.resolve_cache = resolve_cache
        # Store of links to tracks on other platforms (web/links.py): the same
        # directory, a separate file web-links.db; lazy, the file appears on
        # the first link. The link URL lives only here.
        app.state.links = web_links.LinkStore(data_dir / "web-links.db")
        # Cache of rendered og cards /og/<videoId>.jpg (web/ogimage.py): the
        # same data/ volume, the files survive a restart; rendering itself is
        # lazy, on the first crawler visit (see the /og/{name}.jpg route).
        app.state.og_cache_dir = data_dir / "ogcache"
        # Long-lived metadata cache (web/meta_cache.py): cascade cards, en/ru
        # bios, facts, lyrics plus the plays counter of the audio pool. A
        # separate file meta-cache.db in the same directory; init() runs a
        # TTL/LRU cleanup at start (the neighbouring caches stay lazy until the
        # first get; here the expired part is cleaned up right away).
        meta_cache = MetaCache(data_dir)
        app.state.meta = meta_cache
        await meta_cache.init()
        # Scanner decoy traps (web/honeypot.py): own sqlite file honeypot.db
        # in DATA_DIR, TTL cleanup on init; the routes are wired below with
        # include_router, before the static mount
        await honeypot.init()
        # PoW pardon for flagged visitors (web/pow.py): own sqlite file pow.db
        # in the same directory, init sweeps expired salts and pardons. The 429
        # of the tight limit carries the challenge (see _rate_limited);
        # _tightened verifies the solution in X-Msm-Pow.
        await pow.init()
        pipe = WebPipeline.from_env(usage=events_db, meta=meta_cache)
        app.state.pipeline = pipe
        # the audio cache reuses the metadata cascade of the pipeline (one
        # client per process); meta is for the popular audio pool
        # (bump_plays/top_played)
        app.state.media = WebMedia(pipe.config, pipe.metadata,
                                   cache_dir=os.getenv("WEB_MEDIA_CACHE_DIR") or None,
                                   meta=meta_cache, links=app.state.links)
        # Background TTL cleanup: bot/handler.py runs cleanup_temp only inside
        # the Telegram bot (every 10th request), so nothing runs it under the
        # web app. The same TEMP_DIR and the same TTL from config. The sleep
        # comes FIRST, so nothing is cleaned during the short life of a test
        # app (0 = off). The cleanup goes through WebMedia.cleanup_with_pool:
        # the most played stream copies move to pool/ (the popular audio pool)
        # before deletion.
        cleanup_task: asyncio.Task | None = None
        if cleanup_interval > 0:
            og_swept_at = [0.0]

            async def _cleaner():
                while True:
                    await asyncio.sleep(cleanup_interval)
                    try:
                        removed = await app.state.media.cleanup_with_pool(
                            pipe.config.temp_ttl_minutes)
                        if removed:
                            log.info("temp cleanup removed %d item(s)", removed)
                    except Exception:
                        log.exception("temp cleanup failed")
                    # web_events retention: the loop ticks often, while the
                    # real cleanup runs at most once a day (gated by the meta
                    # table inside maybe_retention)
                    try:
                        swept = await app.state.events.maybe_retention()
                        if swept:
                            log.info("web_events retention swept %d row(s)",
                                     swept)
                    except Exception:
                        log.exception("web_events retention failed")
                    # behaviour scoring of bots (web/insights.py): the same
                    # daily gate by the meta table. The UA layer in web/bots.py
                    # has already run; here the crawlers that carry a browser
                    # UA are caught too
                    try:
                        marked = await behavior_sweep(app.state.events)
                        if marked:
                            log.info("behavior sweep marked %d visit(s)",
                                     marked)
                    except Exception:
                        log.exception("behavior sweep failed")
                    # link records unused for 30 days
                    try:
                        swept = await app.state.links.sweep()
                        if swept:
                            log.info("link store swept %d record(s)", swept)
                    except Exception:
                        log.exception("link store sweep failed")
                    # trap and PoW salts: expiry cleanup runs here, not only
                    # at process start, so records do not pile up until a
                    # restart
                    try:
                        await asyncio.gather(honeypot.init(), pow.init())
                    except Exception:
                        log.exception("trap stores sweep failed")
                    # messenger cards: once a day
                    if time.time() - og_swept_at[0] > 86400:
                        og_swept_at[0] = time.time()
                        try:
                            removed = await asyncio.to_thread(
                                _sweep_og_cards, app.state.og_cache_dir)
                            if removed:
                                log.info("og cards swept %d card(s)", removed)
                        except Exception:
                            log.exception("og cards sweep failed")
            cleanup_task = asyncio.create_task(_cleaner())
        # GA4 Measurement Protocol bridge (web/ga4.py): server-side delivery
        # of a subset of events to GA4. It turns on only when both keys are
        # set in web.env (WEB_GA4_MEASUREMENT_ID + WEB_GA4_API_SECRET);
        # without them, and with WEB_GA4_ENABLED=0, it is a no-op with no
        # tasks. It is stopped in the shutdown below.
        ga4.start()
        log.info("web app started (session=%d/h, ip=%d/h, subnet=%d/h, "
                 "events=%d batches/h, events_subnet=%d/h, "
                 "events_verdict=%d/h, "
                 "download_limit=%d/day, fact_limit=%d/day, "
                 "resolve=%d/h, lyrics=%d/h, stream=%d/h, "
                 "stream_subnet=%d/h, stream_prep=%d, stream_wait=%.0fs, "
                 "cleanup_every=%ds)",
                 session_limit, ip_limit, subnet_limit, events_limit,
                 events_subnet_limit, events_verdict_limiter.limit,
                 download_limit, fact_limit,
                 resolve_limit, lyrics_limit, stream_limit,
                 stream_subnet_limit, stream_prep_concurrency,
                 stream_prep_wait_sec, cleanup_interval)
        log.info("process ceilings: search=%s/h, resolve=%s/h, lyrics=%s/h, "
                 "prep=%s/h, fact_ctx=%s/h, fact=%s/day (0 = off)",
                 search_global_limit, resolve_global_limit, lyrics_global_limit,
                 prep_global_limit, fact_ctx_global_limit, fact_global_limit)
        yield
        if cleanup_task is not None:
            cleanup_task.cancel()
        # Shutdown runs to the end even when one step fails: an exception in
        # any step must not skip the closings below, otherwise aiosqlite
        # connections stay alive and the process cannot exit (aiosqlite
        # threads are not daemon threads). Each step is guarded on its own, an
        # error in one does not stop the others from closing.
        # GA4 bridge: the flusher task stops before the neighbouring resources
        # are closed (the bridge itself holds no network resources: the client
        # is per batch).
        async def _close_pipeline():
            if pipe is not None:
                await pipe.aclose()

        shutdown_steps = [
            ("ga4", lambda: ga4.shutdown()),
            ("pipeline", _close_pipeline),
            ("events_db", lambda: events_db.aclose()),
            ("search_cache", lambda: search_cache.aclose()),
            ("resolve_cache", lambda: resolve_cache.aclose()),
            ("links", lambda: app.state.links.aclose()),
            ("meta_cache", lambda: meta_cache.close()),
            ("honeypot", lambda: honeypot.close()),
            ("pow", lambda: pow.close()),
        ]
        for step_name, closer in shutdown_steps:
            try:
                await closer()
            except Exception:
                log.exception("shutdown step failed, continuing: %s", step_name)
        log.info("web app stopped")

    app = FastAPI(title="Music Search Mate web",
                  docs_url=None, redoc_url=None, openapi_url=None,
                  lifespan=lifespan)
    # technical metrics: subscription to engine hooks plus set_function
    # gauges (idempotent), see web/metrics.py
    metrics.install()
    # markdown content negotiation as the innermost layer: the short circuit
    # to the .md twin passes through cookies, protective headers and metrics
    # like any page response
    app.add_middleware(MarkdownNegotiationMiddleware)
    # server cookie msm_sid (HttpOnly, SameSite=Lax, 30 days): pure ASGI, it
    # does not touch the response body, safe for SSE and Range responses
    app.add_middleware(SessionCookieMiddleware)
    # protective headers as the second layer: pure ASGI too, one place for ALL
    # routes (API, static files, SSE, Range); see SECURITY_HEADERS above
    app.add_middleware(SecurityHeadersMiddleware)
    # technical metrics as the outermost layer: requests and duration of all
    # routes (route labels are patterns only), see web/metrics.py
    app.add_middleware(metrics.MetricsMiddleware)

    def _sid(request: Request) -> str:
        return getattr(request.state, "msm_sid", "")

    # ---------- bot classification (web/bots.py) ----------
    # One sid = one visit = one classification: an in-process cache; when it
    # overflows, the oldest half is swept out (dict keeps insertion order).
    _BOT_CACHE_MAX = 4096
    bot_cache: dict[str, tuple[str, bool, str | None, str]] = {}

    def _visit_info(request: Request, sid: str):
        """Return (ua_class, is_bot, bot_reason, ua_digest) by sid.

        The first contact runs classify_ua on the request UA, later ones use
        the cache (and move the entry to the end, LRU).
        """
        info = bot_cache.pop(sid, None)
        if info is None:
            ua = request.headers.get("user-agent")
            info = (*classify_ua(ua), ua_digest(ua))
            if len(bot_cache) >= _BOT_CACHE_MAX:
                for stale in list(bot_cache)[:len(bot_cache) // 2]:
                    bot_cache.pop(stale, None)
        bot_cache[sid] = info
        return info

    def _dnt_off(request: Request) -> int:
        """Return 1 when the browser asked not to be tracked (Sec-GPC or DNT).

        These are the same signals as msmDntOff in the frontend and the same
        rule by which web/sessions.py issues no visitor cookie. Such a visit
        stores only the server twins and Yes/Nope reactions: the site's frontend
        sends no behaviour events, and a foreign client does not save them
        (api_events). The flag is stored in web_visits.dnt: with it, the
        nightly labelling does not count a visit without client events as a
        script.
        """
        headers = request.headers
        return 1 if asks_not_to_track(headers.get("sec-gpc"),
                                      headers.get("dnt")) else 0

    def _visitor_uid(request: Request) -> str:
        """Return the uid of the server twin: the msm_puid cookie when the browser sent it, else sid.

        This is the same priority as in the behaviour gate (web/behavior.py).
        With it, the twin and the client events of one visitor merge into one
        person and one session (insights_data).
        """
        return parse_puid(request.headers.get("cookie", "")) or _sid(request)

    def _visit_row(request: Request, sid: str, ip_hash: str) -> dict:
        """Return a web_visits row for insert_events: classification plus hashes."""
        ua_class, is_bot, bot_reason, digest = _visit_info(request, sid)
        return {"sid": sid, "ip_day_hash": ip_hash, "ua_digest": digest,
                "ua_class": ua_class, "is_bot": is_bot,
                "bot_reason": bot_reason, "dnt": _dnt_off(request)}

    async def _log_server_event(request: Request, name: str, props: dict,
                                search_id: str | None = None) -> None:
        """Write a server twin of a funnel event (search_done, resolve_open, download_click).

        It is a web_events row with src='server' and uid set to the visitor
        cookie from the request or to sid (_visitor_uid). The server does not
        know the session_key (it lives in the tab), so the twin is attached to
        a session at read time (insights_data). The visit is updated by the
        same batch. An analytics failure must not break the main response.
        """
        try:
            db = app.state.events
            sid = _sid(request)
            ip_hash = db.ip_hash(_client_ip(request, trusted_proxies))
            ua_class, is_bot, bot_reason, digest = _visit_info(request, sid)
            now = time.time()
            await db.insert_events([(
                now, sid, ip_hash, name,
                json.dumps(props, ensure_ascii=False),
                _visitor_uid(request), None, None, search_id, None, "server",
                is_bot, bot_reason, now)],
                visit=_visit_row(request, sid, ip_hash))
            # GA4 bridge: a second copy AFTER the successful insert; the client_id
            # of the twin is the sid.
            # A browser with "do not track" does not reach the external system
            # through the server twin either: the session sid goes to GA4
            if _dnt_off(request) != 1:
                ga4.enqueue({"name": name, "props": props, "uid": sid,
                             "session_key": None, "session_start_ts": None,
                             "search_id": search_id, "is_bot": is_bot})
        except Exception:
            log.exception("server event insert failed (%s)", name)

    def _meta_shared():
        """Cache of shareable entities for facts, lyrics and the meta of a shared
        link (/api/meta, the title of /t/<id>, the card /og/<id>.jpg): the shared
        site+bot layer when it is on (it lives in the pipeline), else the local one."""
        pipe = getattr(app.state, "pipeline", None)
        shared = getattr(pipe, "shared_meta", None) if pipe is not None else None
        return shared if shared is not None else app.state.meta

    async def _log_search_done(request: Request, result: dict, *, q_len: int,
                               lang: str, search_id: str, cache_hit: bool,
                               took_ms: int, q_norm: str = "",
                               cache_key: str | None = None,
                               trace_id: str | None = None) -> None:
        """Server twin of search_done: the funnel KPI does not depend on
        blockers and bots. Written at the finale, both for a live search and a
        cache hit. q_norm is the cut normalization of the query (the top
        queries of the digest and of "Numbers"; the full q lives only in the
        trace).

        cache_key: the cache key under which the answer of this search lies
        (a hit or the entry written after a live search); "Nope" deletes the entry.
        trace_id: the trace of the search in Langfuse: the "Yes / Nope" verdict
        lands there. Both are needed by web/feedback.py, this is the only
        place where a reaction finds its search."""
        await _log_server_event(request, "search_done", {
            "status": result.get("status") or "unknown",
            "took_ms": took_ms,
            "cache_hit": cache_hit,
            "q_len": q_len,
            "intent": result.get("intent"),
            "q_lang": lang,
            "q_norm": q_norm or None,
            "search_id": search_id,
            "cache_key": cache_key,
            "trace_id": trace_id,
            "injection": result.get("injection"),
        }, search_id=search_id)

    def _takes_on_trace() -> bool:
        """Whether the pipeline search accepts the on_trace callback. Search
        stubs in tests may have the old signature: the callback is not passed
        to them, like the other optional parameters (a flag travels only when on)."""
        try:
            return "on_trace" in inspect.signature(app.state.pipeline.search).parameters
        except (TypeError, ValueError):
            return True

    def _trace_id_of(trace) -> str | None:
        """Trace id of the search from the SearchTrace object (32 hex); else None."""
        value = getattr(trace, "trace_id", None)
        return value if isinstance(value, str) and len(value) == 32 else None

    async def _tightened(request: Request) -> bool:
        """Is the subject marked as a machine? The honeypot trap OR the
        behaviour verdict tighten (web/behavior.py, a 45 s cache inside).
        Both checks are conservative: any exception or missing data
        = not marked (the gate must not cut honest visitors).

        The PoW pardon comes BEFORE both markers: (a) an IP already
        pardoned leaves right here (False = the ordinary ladder, however
        much the honeypot remembers); (b) the current request may carry a
        solution X-Msm-Pow: "<salt>:<nonce>". A valid proof of work
        records the pardon and releases the request the same way. A pow
        failure is silent: without a pardon the path is the same (honeypot/behavior)."""
        ip = _client_ip(request, trusted_proxies)
        try:
            if await pow.pardoned(ip):
                return False
            header = request.headers.get("x-msm-pow")
            if header and await pow.verify(ip, header):
                return False
        except Exception:
            pass
        try:
            if await honeypot.is_trapped(ip):
                return True
        except Exception:
            pass
        try:
            sid = _sid(request)
            v = await behavior.verdict(
                app.state.events, uid=sid or None,
                ip_hash=app.state.events.ip_hash(ip))
            if v.get("action") == "tighten":
                log.info("behavior tighten (sid=%s): %s",
                         sid[:12], v.get("reasons"))
                return True
        except Exception:
            pass
        return False

    def _ladder_probe(request: Request, sid: str) -> tuple[bool, int, int]:
        """Ladder of the search limits: session -> IP -> subnet (/24, /48).
        ALL levels are checked without taking slots (a refusal of one level
        does not burn the slots of the others); remaining = the minimum over
        the levels.

        probe/register are split for cache hits: a hit is free (the cache
        encourages repeats), the slot is NOT burned, but the exhaustion check
        and remaining are computed honestly."""
        ip = _client_ip(request, trusted_proxies)
        subnet = _subnet_key(ip)
        probes = [session_limiter.probe(f"sid:{sid}"),
                  ip_limiter.probe(ip),
                  subnet_limiter.probe(subnet)]
        if any(not ok for ok, _, _ in probes):
            # the wait is for the longest of the exhausted levels
            retry_after = max(ra for ok, _, ra in probes if not ok)
            return False, 0, retry_after
        remaining = min(rem for _, rem, _ in probes)
        return True, remaining, 0

    def _ladder_register(request: Request, sid: str) -> None:
        """Take a slot on all levels (only when the search really goes to the
        engine: a cache hit does not do it)."""
        ip = _client_ip(request, trusted_proxies)
        for lim, key in ((session_limiter, f"sid:{sid}"),
                         (ip_limiter, ip),
                         (subnet_limiter, _subnet_key(ip))):
            lim.register(key)

    def _ladder_remaining(request: Request, sid: str) -> int:
        """The remainder of the ladder WITHOUT taking a slot, for free cache hits:
        probe would understate remaining "as if this request was counted"."""
        ip = _client_ip(request, trusted_proxies)
        return min(session_limiter.remaining(f"sid:{sid}"),
                   ip_limiter.remaining(ip),
                   subnet_limiter.remaining(_subnet_key(ip)))

    # ---------- /api/resolve limit ----------
    # The same probe/register scheme as the search ladder, but with its own
    # counters and only two levels (session + IP): resolve does not spend the search ladder.

    def _resolve_probe(request: Request, sid: str) -> tuple[bool, int, int]:
        """The resolve limit: session -> IP -> the whole process. The levels are
        checked without taking slots (a refusal of one does not burn the slot of
        another); remaining = the minimum over the addresses (the process
        ceiling is common, a visitor does not see it)."""
        ip = _client_ip(request, trusted_proxies)
        probes = [resolve_session_limiter.probe(f"sid:{sid}"),
                  resolve_ip_limiter.probe(ip)]
        if resolve_global_limit > 0:
            probes.append(resolve_global_limiter.probe(_GLOBAL_KEY))
        if any(not ok for ok, _, _ in probes):
            retry_after = max(ra for ok, _, ra in probes if not ok)
            return False, 0, retry_after
        remaining = min(rem for _, rem, _ in probes)
        return True, remaining, 0

    def _resolve_register(request: Request, sid: str) -> None:
        """Take a slot of the resolve limit (only on a cache miss: a hit is free)."""
        ip = _client_ip(request, trusted_proxies)
        resolve_session_limiter.register(f"sid:{sid}")
        resolve_ip_limiter.register(ip)
        if resolve_global_limit > 0:
            resolve_global_limiter.register(_GLOBAL_KEY)

    def _resolve_remaining(request: Request, sid: str) -> int:
        """The remainder of the resolve limit WITHOUT taking a slot: for cache hits."""
        ip = _client_ip(request, trusted_proxies)
        return min(resolve_session_limiter.remaining(f"sid:{sid}"),
                   resolve_ip_limiter.remaining(ip))

    # ---------- limit / queue of /api/stream preparations ----------

    def _stream_ready(video_id: str) -> bool | None:
        """A cheap probe "is the file ready?" BEFORE taking a slot of the limit
        and of the preparation queue: a repeat listen and Range seeks of a ready
        file are free.

        WebMedia.prepare decides exactly this by the same method
        (self._audio_path, a pair of stat calls), but media.py has no public
        has_ready, so the method is taken with getattr and only called.
        True = ready (the limit is not burned, the semaphore is not taken),
        False = a miss (an expensive preparation), None = cannot check (the
        method is missing / a stub in state) -> counted as expensive:
        one limit slot too many is better than a free pass of a preparation."""
        try:
            probe = getattr(app.state.media, "_audio_path", None)
            if probe is None:
                return None
            return probe(video_id) is not None
        except Exception:
            return None

    def _stream_probe(request: Request) -> tuple[bool, int, int]:
        """The stream limit: IP -> subnet. Both levels are checked without taking
        slots (the _resolve_probe pattern); remaining = the minimum."""
        ip = _client_ip(request, trusted_proxies)
        probes = [stream_ip_limiter.probe(ip),
                  stream_subnet_limiter.probe(_subnet_key(ip))]
        if any(not ok for ok, _, _ in probes):
            retry_after = max(ra for ok, _, ra in probes if not ok)
            return False, 0, retry_after
        return True, min(rem for _, rem, _ in probes), 0

    def _stream_register(request: Request) -> None:
        """Take a slot of the stream limit (only on a preparation: a hit is free)."""
        ip = _client_ip(request, trusted_proxies)
        stream_ip_limiter.register(ip)
        stream_subnet_limiter.register(_subnet_key(ip))

    def _stream_remaining(request: Request) -> int:
        """The remainder of the stream limit WITHOUT taking a slot: for serves (hits)."""
        ip = _client_ip(request, trusted_proxies)
        return min(stream_ip_limiter.remaining(ip),
                   stream_subnet_limiter.remaining(_subnet_key(ip)))

    def _dice_prompt(raw) -> int:
        """Number of the "Surprise me" die phrase: an integer >= 1 or 0.
        Garbage silently gives 0 = an ordinary search; whether the phrase has
        tracks is decided by the list on the server (web/dice_pool.py), not by
        the client parameter."""
        try:
            n = int(str(raw or "").strip() or "0")
        except (TypeError, ValueError):
            return 0
        return n if 1 <= n <= 999 else 0

    def _cache_lookup_key(q: str, lang: str, context: str, exclude: str,
                          excluded_artist: str = "", excluded_title: str = "",
                          restart_streak: str = "0",
                          refine: bool = False,
                          sim_ref_artist: str = "",
                          dice: bool = False) -> str | None:
        """Cache key or None. ONLY clean first searches are cached: context
        (a refinement) and the "Nope" miss chain (exclude, excluded_artist/
        excluded_title, a non-zero restart_streak), refine (a refinement over
        the pool, the answer depends on the exclusions of the session) are
        always live. refine arrives already normalized (garbage -> False).
        sim_ref_artist (the instant "Find similar" from the pool) also leaves
        the cache: the answer depends on the exclusions and the pool of the
        session, a repeat must live a wave and not serve the first card; it
        arrives already cleaned (an empty string = no parameter).
        dice (the die from the ready list): the answer is random and depends
        on the show history, it is neither written to nor read from the cache."""
        if ((context or "").strip() or (exclude or "").strip()
                or (excluded_artist or "").strip()
                or (excluded_title or "").strip()
                or (restart_streak or "").strip() not in ("", "0")
                or refine
                or (sim_ref_artist or "").strip()
                or dice):
            return None
        return cache_key(q, lang)

    async def _rate_limited(lang: str, retry_after: int,
                            key: str = "rate_limited",
                            pow_ip: str | None = None) -> JSONResponse:
        """429 of an exhausted limit. pow_ip: the IP refused by the TIGHT limit
        for a flagged visitor; a one-time PoW task {"salt","bits","max_age"}
        (web/pow.py) is added to the body: an honest browser solves it with
        Web Crypto in a fraction of a second, repeats the request with
        X-Msm-Pow and gets a pardon for a day; calls without pow_ip get a
        body without the pow field. A failure of the task issue does not break
        the 429: the answer goes without the pow field (the pardon is just
        unavailable, the limit works)."""
        content = {"detail": _t(key, lang),
                   "retry_after": retry_after, "remaining": 0}
        if pow_ip is not None:
            try:
                content["pow"] = await pow.issue(pow_ip)
            except Exception:
                log.exception("pow issue failed")
        return JSONResponse(
            status_code=429,
            content=content,
            headers={"Retry-After": str(retry_after),
                     "X-RateLimit-Remaining": "0"})

    def _twin_wanted(request: Request) -> bool:
        """Whether to write the twin of a cache hit: without it any address, even
        with an exhausted ladder, writes rows to the events database without limits."""
        ip = _client_ip(request, trusted_proxies)
        return twin_ip_limiter.allow(ip) and twin_sid_limiter.allow(_sid(request))

    def _global_open(limiter: "SlidingWindowLimiter",
                     limit: int) -> tuple[bool, int]:
        """(whether the process ceiling is open, seconds before the release).
        limit <= 0 means there is no ceiling."""
        if limit <= 0:
            return True, 0
        allowed, _, retry_after = limiter.probe(_GLOBAL_KEY)
        return allowed, retry_after

    def _global_take(limiter: "SlidingWindowLimiter",
                     limit: int) -> tuple[bool, int]:
        """Take a slot of the process ceiling, if it is still open."""
        opened, retry_after = _global_open(limiter, limit)
        if opened and limit > 0:
            limiter.register(_GLOBAL_KEY)
        return opened, retry_after

    @app.get("/api/health")
    async def api_health():
        return app.state.pipeline.health()

    @app.get("/api/search")
    @_same_site_only
    async def api_search(
        request: Request,
        q: str = Query("", description="описание трека"),
        lang: str = Query("ru", description="ru|en — строки ошибок и био карточки"),
        context: str = Query("", description="прошлый запрос сессии"),
        exclude: str = Query("", description="video_id через запятую"),
        excluded_artist: str = Query("", description="artists of rejected cards, separated by |"),
        excluded_title: str = Query("", description="titles of rejected cards, separated by |"),
        restart_streak: str = Query("0", description="подряд идущие «Не то», 0-5; мусор тихо даёт 0"),
        refine: str = Query("0", description="1 = refine on the candidate pool of the session's previous search; garbage silently reads as 0"),
        sim_ref_artist: str = Query("", description="артист референса «Похожее» (reference.artist прошлого ответа): пул с тем же референсом отдаёт следующего кандидата без поиска"),
        dice: str = Query("0", description="номер фразы кубика «Удиви меня» (1..N): готовый трек этой фразы без движка и модели; мусор тихо даёт обычный поиск"),
    ):
        lang = lang if lang in ("ru", "en") else "ru"
        q = (q or "").strip()
        # a string, not int (garbage in the query gives no 422, silently 0)
        refine_on = (refine or "").strip() == "1"
        dice_on = _dice_prompt(dice)
        # "Find similar" from the pool: cleaned like excluded_* (C0/Cf garbage does
        # not reach the pipeline), the cap is 120; an empty cleaning = no parameter, the path is off
        sim_ref_artist = netutil.sanitize_text_item(sim_ref_artist, 120)
        # q + context + exclude in one check (see _check_search_params)
        err = _check_search_params(q, context, exclude)
        if err is not None:
            return JSONResponse(status_code=400, content={"detail": _t(err, lang)})

        key = _cache_lookup_key(q, lang, context, exclude, excluded_artist,
                                excluded_title, restart_streak,
                                refine=refine_on,
                                sim_ref_artist=sim_ref_artist,
                                dice=bool(dice_on))
        t0 = time.perf_counter()
        # search_id: joins the client and the server events of one search; a
        # cache hit carries a fresh id: a repeat is a "search" in the analytics too
        search_id = uuid4().hex

        # Cache of exact repeats: a hit is free COMPLETELY: the probe BEFORE
        # the ladder (serving the cache costs nothing). The slot is not burned, and
        # with an exhausted ladder the repeat is served too; took_ms is real
        # (~ms per SQLite read).
        if key is not None:
            hit = await app.state.search_cache.get(key)
            metrics.observe_cache("search", "hit" if hit is not None else "miss")
            if hit is not None:
                hit["cache"] = True
                hit["took_ms"] = int((time.perf_counter() - t0) * 1000)
                hit["remaining"] = _ladder_remaining(request, _sid(request))
                hit["search_id"] = search_id
                metrics.observe_search(hit.get("status") or "unknown", True)
                # latency by intents: the cache carries intent in the entry
                metrics.observe_search_latency(hit.get("intent"),
                                               hit["took_ms"])
                if _twin_wanted(request):
                    await _log_search_done(request, hit, q_len=len(q), lang=lang,
                                           q_norm=q[:120].lower(), search_id=search_id,
                                           cache_hit=True, took_ms=hit["took_ms"],
                                           cache_key=key)
                return JSONResponse(
                    content=hit,
                    headers={"X-RateLimit-Remaining": str(hit["remaining"])})

        # The ceiling on the whole process: many separate addresses each fit
        # the ladder, and the platform sees one address of the server. The
        # check is before the ladder, the slot after
        search_open, search_wait = _global_open(search_global_limiter, search_global_limit)
        if not search_open:
            return await _rate_limited(lang, search_wait, "search_busy")

        # Flagged (honeypot/behavior): the tight limit instead of the ladder; the
        # cache hits above are free for them too.
        # The 429 carries a PoW task: a solution in X-Msm-Pow is checked by
        # _tightened before probe and releases the request to the ordinary ladder
        if await _tightened(request):
            tight_ip = _client_ip(request, trusted_proxies)
            ok, _, tra = tight_ip_limiter.probe(tight_ip)
            if not ok:
                return await _rate_limited(lang, tra, pow_ip=tight_ip)
            tight_ip_limiter.register(tight_ip)
            remaining = 0
        else:
            allowed, remaining, retry_after = _ladder_probe(request, _sid(request))
            if not allowed:
                return await _rate_limited(lang, retry_after)

            _ladder_register(request, _sid(request))
        # the slot is taken after the await: a batch of simultaneous requests
        # could close the ceiling between the probe and this place
        if not _global_take(search_global_limiter, search_global_limit)[0]:
            return await _rate_limited(lang, search_wait, "search_busy")
        # id of the search trace: for the "Yes / Nope" verdict in Langfuse; the
        # callback is synchronous, it only remembers the id (see web/feedback.py)
        trace_seen: dict = {}
        trace_kw = ({"on_trace": lambda t: trace_seen.setdefault("id", _trace_id_of(t))}
                    if _takes_on_trace() else {})
        try:
            result = await asyncio.wait_for(
                app.state.pipeline.search(q, context=context, exclude=exclude,
                    excluded_artist=excluded_artist,
                    excluded_title=excluded_title,
                    restart_streak=restart_streak,
                    session_id=getattr(request.state, "msm_sid", ""),
                    lang=lang,  # the bio of the card in the language of the site
                    **trace_kw,
                    # Re-rank of the pool instead of a full search; the flag
                    # travels ONLY when on: do not break search stubs with the old
                    # signature (like the engine parameters above). The sim reference
                    # by the same pattern: only with a non-empty artist (empty = the
                    # path is off, nothing to call); the number of the die phrase only
                    # when on (garbage -> 0)
                    **({"refine": True} if refine_on else {}),
                    **({"sim_ref_artist": sim_ref_artist}
                       if sim_ref_artist else {}),
                    **({"dice_prompt": dice_on} if dice_on else {})),
                timeout=SEARCH_TIMEOUT_SEC,
            )
        except TimeoutError:
            log.warning("search timeout >%.0fs (search_id=%s)",
                        SEARCH_TIMEOUT_SEC, search_id)
            metrics.observe_search("timeout", False)
            return JSONResponse(status_code=503, content={"detail": _t("timeout", lang)})
        except Exception:
            # the full trace goes to the server log; outside only a localized string
            log.exception("search failed (search_id=%s)", search_id)
            metrics.observe_search("error", False)
            return JSONResponse(status_code=500, content={"detail": _t("internal", lang)})
        result["took_ms"] = int((time.perf_counter() - t0) * 1000)
        # the remainder of the limit is the minimum over all levels of the ladder
        result["remaining"] = remaining
        result["search_id"] = search_id
        metrics.observe_search(result.get("status") or "unknown", False)
        # latency by intents: intent comes from the pipeline response
        metrics.observe_search_latency(result.get("intent"),
                                       result["took_ms"])
        # the cache key for the twin is exactly the one under which the answer goes to the cache below
        cached_key = key if (key is not None and is_cacheable_response(result)) else None
        await _log_search_done(request, result, q_len=len(q), lang=lang, q_norm=q[:120].lower(),
                               search_id=search_id, cache_hit=False,
                               took_ms=result["took_ms"], cache_key=cached_key,
                               trace_id=trace_seen.get("id") or None)
        # a miss: a successful answer (ok/clarify/pick_list; NOT degraded/blocked/
        # empty/budget_exhausted) goes to the cache: the next clean repeat takes ~50 ms
        if key is not None and is_cacheable_response(result):
            await app.state.search_cache.put(key, lang, result)
        return JSONResponse(
            content=result, headers={"X-RateLimit-Remaining": str(remaining)})

    # ---------- SSE: search with stages ----------

    @app.get("/api/search/stream")
    @_same_site_only
    async def api_search_stream(
        request: Request,
        q: str = Query("", description="описание трека"),
        lang: str = Query("ru", description="ru|en — строки ошибок и био карточки"),
        context: str = Query("", description="прошлый запрос сессии"),
        exclude: str = Query("", description="video_id через запятую"),
        excluded_artist: str = Query("", description="artists of rejected cards, separated by |"),
        excluded_title: str = Query("", description="titles of rejected cards, separated by |"),
        restart_streak: str = Query("0", description="подряд идущие «Не то», 0-5; мусор тихо даёт 0"),
        refine: str = Query("0", description="1 = refine on the candidate pool of the session's previous search; garbage silently reads as 0"),
        sim_ref_artist: str = Query("", description="артист референса «Похожее» (reference.artist прошлого ответа): пул с тем же референсом отдаёт следующего кандидата без поиска"),
        dice: str = Query("0", description="номер фразы кубика «Удиви меня» (1..N): готовый трек этой фразы без движка и модели; мусор тихо даёт обычный поиск"),
    ):
        """The same search as /api/search, but as a text/event-stream:

        {"type":"stage","text":...}   engine stages (on_progress), the text is
                                        localized by the RU/EN dictionary by lang;
                                        a cache hit is one event "From cache";
        event: cand                   the live queue of candidates:
                                        data {"cands":[{v,t,a,art},...]} in batches
                                        as they arrive (every finished YouTube
                                        request + the ranked top, the winner
                                        first); dedup by v, at most CAND_QUEUE_MAX
                                        per search, only until result. No front
                                        module reads it today: the cover queue was
                                        taken out of the page and the events are
                                        kept for a later design. A named event:
                                        the old front does not receive it
                                        through onmessage at all;
        {"type":"track","video_id":...,"title":...} the best is chosen:
                                        goes BEFORE the card is built, the front
                                        warms /api/stream/{id} by it at once: the
                                        track starts sounding while the card is
                                        loading (a cache hit: not sent);
        {"type":"result", ...}        the full JSON as from /api/search (+remaining,
                                        +cache:true on a cache hit);
        {"type":"error","detail":...} a 45 s timeout / a failure, the stream closes.

        Server-side cancellation: a client leaving is noticed by polling
        request.is_disconnected() in the loop that yields the events (and by
        GeneratorExit when the generator closes): the search is cancelled by
        task.cancel(), the trace closes with the decision "cancelled". The
        ladder slot is NOT returned then: a cancelled search = spent limits
        (the LLM part may have already run).

        The limit and the validation are common with /api/search (the ladder
        session/IP/subnet; 400/429 errors are ordinary JSON before the stream
        starts; a cache hit does not burn a slot). Headers against proxy buffering.
        """
        lang = lang if lang in ("ru", "en") else "ru"
        q = (q or "").strip()
        # a string, not int (garbage in the query gives no 422, silently 0)
        refine_on = (refine or "").strip() == "1"
        dice_on = _dice_prompt(dice)
        # "Find similar" from the pool: cleaned like excluded_* (C0/Cf garbage does
        # not reach the pipeline), the cap is 120; an empty cleaning = no parameter, the path is off
        sim_ref_artist = netutil.sanitize_text_item(sim_ref_artist, 120)
        # The validation is common with /api/search (q + context + exclude);
        # the validator does not look at excluded_artist/excluded_title/restart_streak:
        # their garbage is cut silently by the pipeline parser, without a 400
        err = _check_search_params(q, context, exclude)
        if err is not None:
            return JSONResponse(status_code=400, content={"detail": _t(err, lang)})
        key = _cache_lookup_key(q, lang, context, exclude, excluded_artist,
                                excluded_title, restart_streak,
                                refine=refine_on,
                                sim_ref_artist=sim_ref_artist,
                                dice=bool(dice_on))
        t0 = time.perf_counter()
        # search_id: the front reads it from the result message and joins
        # its own search events with the server twin
        search_id = uuid4().hex
        # the cache BEFORE the ladder (as in /api/search): a repeat of one's
        # own query is served even with an exhausted limit, serving is free
        cached = None
        if key is not None:
            cached = await app.state.search_cache.get(key)
            metrics.observe_cache("search", "hit" if cached is not None else "miss")
        if cached is None:
            # The ceiling on the whole process: as in /api/search
            search_open, search_wait = _global_open(search_global_limiter, search_global_limit)
            if not search_open:
                return await _rate_limited(lang, search_wait, "search_busy")
            # Flagged: the tight limit instead of the ladder.
            # The tight 429 carries a PoW task: the X-Msm-Pow solution is
            # checked by _tightened before probe and releases the request to the ladder
            if await _tightened(request):
                tight_ip = _client_ip(request, trusted_proxies)
                ok, _, tra = tight_ip_limiter.probe(tight_ip)
                if not ok:
                    return await _rate_limited(lang, tra, pow_ip=tight_ip)
                tight_ip_limiter.register(tight_ip)
                remaining = 0
            else:
                allowed, remaining, retry_after = _ladder_probe(request, _sid(request))
                if not allowed:
                    return await _rate_limited(lang, retry_after)
                _ladder_register(request, _sid(request))
            if not _global_take(search_global_limiter, search_global_limit)[0]:
                return await _rate_limited(lang, search_wait, "search_busy")
        else:
            remaining = _ladder_remaining(request, _sid(request))

        def _sse(payload: dict) -> str:
            return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

        # references to the background prewarm tasks (per the asyncio docs)
        prewarm_tasks: set = set()

        async def gen():
            if cached is not None:
                # a cache hit (the "from cache" status is not needed by the
                # user): the stage is NOT sent, only the ready result: a
                # repeat looks like an instant answer without service lines;
                # the ladder slot is not spent, took_ms is real (~milliseconds)
                cached["cache"] = True
                cached["took_ms"] = int((time.perf_counter() - t0) * 1000)
                cached["remaining"] = _ladder_remaining(request, _sid(request))
                cached["search_id"] = search_id
                metrics.observe_search(cached.get("status") or "unknown", True)
                # latency by intents: the cache carries intent in the entry
                metrics.observe_search_latency(cached.get("intent"),
                                               cached["took_ms"])
                metrics.observe_sse("result")
                if _twin_wanted(request):
                    await _log_search_done(request, cached, q_len=len(q), lang=lang,
                                           q_norm=q[:120].lower(), search_id=search_id,
                                           cache_hit=True, took_ms=cached["took_ms"],
                                           cache_key=key)
                yield _sse({"type": "result", **cached})
                return

            queue: asyncio.Queue = asyncio.Queue()
            # the search trace: taken by the callback, so that on a cancellation
            # it can be closed with the decision "cancelled" BEFORE task.cancel()
            trace_ref: dict = {}

            async def on_progress(stage: str, text: str) -> None:
                await queue.put(("stage", _loc_stage(text, lang)))

            # "the best is chosen": the track event leaves for the front BEFORE
            # the card is built: the front warms /api/stream/{id} at once, and
            # the track sounds with a rising volume while the card is loading.
            # Plus a server prewarm: the file is downloaded in the
            # background at once: by the GET of the browser yt-dlp has already
            # run (a cold start of 5-30 s is cut from the path of the first
            # sound). The background task is NOT cancelled by a client
            # leaving: the media store with its cache/semaphore brings the
            # download to the end, a repeat visit takes the file at once
            async def on_track(video_id: str, title: str) -> None:
                async def _prewarm() -> None:
                    try:
                        await app.state.media.prepare(video_id)
                    except Exception:
                        pass  # the warm-up is not critical: GET /api/stream repeats the attempt

                # WEB_AUDIO_PREWARM=0 turns the warm-up off (the tests of the
                # stand environment go to the network only through explicit mocks);
                # under the same process ceiling of preparations as GET /api/stream;
                # a ready file is not warmed: the ceiling slot would be spent for nothing
                if (os.getenv("WEB_AUDIO_PREWARM", "1") != "0"
                        and _stream_ready(video_id) is not True
                        and _global_take(prep_global_limiter, prep_global_limit)[0]):
                    # hold the reference per the asyncio docs (create_task without
                    # a reference relies only on the strong anchors of the loop)
                    prewarming.add(video_id)
                    t = asyncio.create_task(_prewarm())
                    prewarm_tasks.add(t)

                    def _prewarm_done(task: asyncio.Task, vid: str = video_id) -> None:
                        prewarming.discard(vid)
                        prewarm_tasks.discard(task)

                    t.add_done_callback(_prewarm_done)
                await queue.put(("track", {"video_id": video_id, "title": title}))

            # The live queue of candidates: the engine batches fly to
            # the front AS THEY ARRIVE as a separate named SSE event
            # event: cand. Dedup by v for the whole search + the common limit
            # CAND_QUEUE_MAX: repeats (the ranking batch repeats the pool)
            # are not sent, the surplus tail is cut. Only until result:
            # the generator no longer serves events after the finale.
            cand_seen: set = set()

            async def on_candidates(cands: list) -> None:
                fresh = []
                for c in cands or []:
                    if len(cand_seen) >= CAND_QUEUE_MAX:
                        break  # the limit is exhausted: the tail is cut silently
                    v = (c.get("v") or "").strip()
                    if not v or v in cand_seen:
                        continue
                    cand_seen.add(v)
                    fresh.append({"v": v, "t": c.get("t") or "",
                                  "a": c.get("a") or "", "art": c.get("art")})
                if fresh:
                    await queue.put(("cand", fresh))

            async def _run():
                t0 = time.perf_counter()
                try:
                    result = await app.state.pipeline.search(
                        q, context=context, exclude=exclude, on_progress=on_progress,
                        excluded_artist=excluded_artist,
                        excluded_title=excluded_title,
                        restart_streak=restart_streak,
                        session_id=getattr(request.state, "msm_sid", ""),
                        on_track=on_track, lang=lang,  # the bio in the language of the site
                        on_candidates=on_candidates,  # the queue of covers
                        on_trace=lambda t: trace_ref.setdefault("trace", t),
                        # Re-rank of the pool; the flag travels ONLY
                        # when on: do not break the old search stubs;
                        # the sim reference by the same pattern (a non-empty artist);
                        # the number of the die phrase only when on (garbage -> 0)
                        **({"refine": True} if refine_on else {}),
                        **({"sim_ref_artist": sim_ref_artist}
                           if sim_ref_artist else {}),
                        **({"dice_prompt": dice_on} if dice_on else {}))
                    result["took_ms"] = int((time.perf_counter() - t0) * 1000)
                    result["search_id"] = search_id
                    metrics.observe_search(result.get("status") or "unknown", False)
                    # latency by intents: intent comes from the response
                    metrics.observe_search_latency(result.get("intent"),
                                                   result["took_ms"])
                    # the server twin search_done is written BEFORE the publication:
                    # even with a broken connection the finale is counted in the analytics;
                    # the cache key is the one under which the answer goes to the cache below
                    await _log_search_done(
                        request, result, q_len=len(q), lang=lang,
                        search_id=search_id, cache_hit=False,
                        took_ms=result["took_ms"],
                        cache_key=key if (key is not None and is_cacheable_response(result)) else None,
                        trace_id=_trace_id_of(trace_ref.get("trace")))
                    # the entry goes to the cache BEFORE the result is published: even
                    # with a broken connection the answer lands in the cache (put swallows its own errors)
                    if key is not None and is_cacheable_response(result):
                        await app.state.search_cache.put(key, lang, result)
                    await queue.put(("result", result))
                except asyncio.CancelledError:
                    raise
                except Exception:
                    # the full trace goes to the log; outside only a localized string
                    log.exception("search stream failed (search_id=%s)",
                                  search_id)
                    metrics.observe_search("error", False)
                    await queue.put(("error", _t("internal", lang)))

            def _finish_trace(decision: str) -> None:
                t = trace_ref.get("trace")
                if t is not None:
                    t.finish(output={"decision": decision})

            task = asyncio.create_task(_run())
            deadline = time.monotonic() + SEARCH_TIMEOUT_SEC
            try:
                while True:
                    # the client left: cancel the search at once, do not finish the
                    # stream: otherwise the pipeline works to the end and pays for the LLM
                    if await request.is_disconnected():
                        # WARNING: visible at the default uvicorn level (INFO is
                        # hidden by it)
                        log.warning("search cancelled q_len=%d", len(q))
                        metrics.observe_sse("cancelled")
                        _finish_trace("cancelled")
                        return
                    left = deadline - time.monotonic()
                    if left <= 0:
                        _finish_trace("timeout")
                        task.cancel()
                        metrics.observe_search("timeout", False)
                        metrics.observe_sse("timeout")
                        yield _sse({"type": "error", "detail": _t("timeout", lang)})
                        return
                    try:
                        kind, payload = await asyncio.wait_for(
                            queue.get(), min(left, 1.0))
                    except TimeoutError:
                        # a silence of events (the engine is silent in ytsearch for
                        # up to 60 s): the wait is cut short, control returns to
                        # the loop: otherwise is_disconnected is not checked and the
                        # client cancellation does not fire until the stream gets an event
                        continue
                    if kind == "stage":
                        yield _sse({"type": "stage", "text": payload})
                    elif kind == "track":
                        # an early signal to the front: the video of the best is already known
                        yield _sse({"type": "track", **payload})
                    elif kind == "cand":
                        # the queue of covers: a named SSE event (the old
                        # front does not receive it through onmessage: the
                        # backward compatibility is free), the format {v,t,a,art}
                        yield (f"event: cand\n"
                               f"data: {json.dumps({'cands': payload}, ensure_ascii=False)}\n\n")
                    elif kind == "result":
                        payload["remaining"] = remaining  # the remainder of the ladder
                        metrics.observe_sse("result")
                        yield _sse({"type": "result", **payload})
                        return
                    else:  # error: the event and close the stream
                        metrics.observe_sse("error")
                        yield _sse({"type": "error", "detail": payload})
                        return
            finally:
                if not task.done():
                    # a cancellation of the generator (GeneratorExit / the response is
                    # closing) or an exit by error: the engine stops instead of working
                    # idle to the end
                    task.cancel()
                try:
                    await task  # wait for the cancellation: the trace and the cache manage to close
                except (asyncio.CancelledError, Exception):
                    pass

        # X-Accel-Buffering: no: nginx does not buffer SSE; no-cache: bypasses the caches
        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache",
                                          "X-Accel-Buffering": "no",
                                          "X-RateLimit-Remaining": str(remaining)})

    # ---------- card by a link to a track of another platform ----------
    # A link to SoundCloud, Bandcamp or VK in the search field opens as a card,
    # like a link to a YouTube video. The identifier of the link (11 characters,
    # as for a video) is given by the store web/links.py; the only copy of the
    # address itself lives there too. The audio (/api/stream, /api/download)
    # is downloaded from the address of the record by the engine, without the
    # YouTube cookie and solver (web/media.py).

    def _link_card(record: dict) -> dict:
        """Card of a link: the same shape as for a video plus the platform and
        the address of the track page on it. There is no cover (the security
        policy does not let foreign images in): the site draws its own placeholder."""
        return {
            "video_id": record["link_id"], "source": record["platform"],
            "page_url": record["url"],
            "title": record.get("title") or "",
            "artist": record.get("artist") or "",
            "channel": record.get("channel") or "",
            "duration": int(record.get("duration") or 0),
            "artwork_url": "", "score": 1.0,
            "year": None, "album": None, "bio": None, "views": 0,
        }

    async def _link_by_id(link_id: str):
        """The link record by the identifier or None: not a link identifier,
        there is no record, or the store refused (the refusal goes to the log,
        without the address; the site goes on as if there were no links)."""
        if not _YT_ID_RE.match(link_id):
            return None
        try:
            return await app.state.links.get(link_id)
        except Exception as e:
            log.warning("link store read failed: %s", redact_link_urls(str(e))[:120])
            return None

    def _resolve_q_norm(card, q: str):
        """q for the analytics: a link card has none, the search field held the
        address of the link itself, and it is not written to the events."""
        if isinstance(card, dict) and card.get("source") in url_policy.LINK_PLATFORMS:
            return None
        return q[:120].lower() or None

    async def _link_hit(request: Request, record: dict, lang: str, entry,
                        search_id, t0: float, remember: bool = False) -> JSONResponse:
        """A card from the store (a repeat of the link or an opening by the
        identifier after a reload): free and before the limit, with the X-Cache: hit label.
        remember: put it into the cache of shared links, so that the next opening
        by the identifier does not go to the store."""
        card = _link_card(record)
        metrics.observe_link_resolve(record["platform"], "ok")
        remaining = _resolve_remaining(request, _sid(request))
        if remember:
            await app.state.resolve_cache.put(record["link_id"], lang, card)
        await _log_server_event(request, "resolve_open", {
            "entry": entry, "cache_hit": True,
            "took_ms": int((time.perf_counter() - t0) * 1000),
            "q_norm": None, "search_id": search_id}, search_id=search_id)
        return JSONResponse(
            content={"card": card, "remaining": remaining},
            headers={"X-Cache": "hit", "X-RateLimit-Remaining": str(remaining)})

    async def _resolve_link(request: Request, raw_url, lang: str, entry,
                            search_id, t0: float) -> JSONResponse:
        """POST /api/resolve with url: the card of a link to another platform.

        The address is checked by the common host policy (services/url_policy.py),
        else 400 unsupported link. A repeat of the link is answered by the store
        without the engine and without a slot of the limit. The first time: a
        probe of the metadata by the engine WITHOUT the YouTube cookie and
        solver (they are for videos only) under the same RESOLVE_TIMEOUT_SEC
        ceiling as for videos; the record is saved, the card goes to the
        cache of shared links. Not opened: 502 of the same shape as for videos;
        the address of the link gets neither into the response nor into the log."""
        parsed = (url_policy.parse_link(raw_url)
                  if isinstance(raw_url, str) and len(raw_url) <= 600 else None)
        if parsed is None:
            return JSONResponse(status_code=400, content={"detail": "unsupported link"})
        platform, url = parsed
        sid = _sid(request)

        def failed() -> JSONResponse:
            metrics.observe_link_resolve(platform, "error")
            return JSONResponse(status_code=502,
                                content={"detail": _t("resolve_failed", lang)})

        try:
            record = await app.state.links.find_by_url(url)
        except Exception as e:
            record = None
            log.warning("link store read failed: %s", redact_link_urls(str(e))[:120])
        if record is not None:
            return await _link_hit(request, record, lang, entry, search_id, t0)

        allowed, remaining, retry_after = _resolve_probe(request, sid)
        if not allowed:
            return await _rate_limited(lang, retry_after)
        _resolve_register(request, sid)
        try:
            info = await asyncio.wait_for(
                web_facts._get_media_svc(app.state.pipeline.config)
                .extract_url_meta(url, net_args=[]),
                timeout=RESOLVE_TIMEOUT_SEC)
        except TimeoutError:
            log.warning("link resolve timeout >%.0fs (%s)", RESOLVE_TIMEOUT_SEC, platform)
            return failed()
        except Exception as e:
            log.warning("link resolve failed (%s): %s", platform,
                        redact_link_urls(str(e))[:200])
            return failed()
        if not info:
            log.info("link resolve: %s gave no metadata", platform)
            return failed()
        try:
            link_id = await app.state.links.save(
                web_links.record_from_meta(platform, url, info))
        except web_links.LinkIdExhausted:
            # all the windows of the digest are taken: an honest internal error,
            # nothing is overwritten
            log.error("link resolve: no free id window (%s)", platform)
            metrics.observe_link_resolve(platform, "error")
            return JSONResponse(status_code=500,
                                content={"detail": _t("internal", lang)})
        except Exception as e:
            log.warning("link store write failed: %s", redact_link_urls(str(e))[:120])
            return failed()
        card = _link_card({**web_links.record_from_meta(platform, url, info),
                           "link_id": link_id})
        metrics.observe_link_resolve(platform, "ok")
        await app.state.resolve_cache.put(link_id, lang, card)
        await _log_server_event(request, "resolve_open", {
            "entry": entry, "cache_hit": False,
            "took_ms": int((time.perf_counter() - t0) * 1000),
            "q_norm": None, "search_id": search_id}, search_id=search_id)
        return JSONResponse(
            content={"card": card, "remaining": remaining},
            headers={"X-RateLimit-Remaining": str(remaining)})

    # ---------- choice of a track from pick_list (a card without a new search) ----------

    @app.post("/api/resolve")
    async def api_resolve(request: Request):
        """A click on a pick from pick_list -> one card at once.

        /api/resolve
        works by video_id: a yt-dlp extract without downloading + the metadata
        cascade (web/pipeline.py::WebPipeline.resolve), the LLM does not take part.
        The answer: {"card": {...}}, the shape of the card is 1-to-1 the card of /api/search.

        The body: {"video_id": "exactly 11 characters [A-Za-z0-9_-]", "q": the original
        query, "lang": "ru"|"en", "entry": "pick"|"history"|"shared",
        "search_id": uuid hex}: q/lang/entry/search_id are optional (q goes only
        to the trace and the analytics; lang selects the language of the card bio;
        entry/search_id are the v2 analytics: where the card was opened from and
        whose pick it was). The limit: resolve is work without the LLM
        (a yt-dlp extract + the metadata cascade). Its own generous limit
        WEB_RESOLVE_RATE_LIMIT_PER_HOUR (the default 30/h) by the same keys as
        the ladder (the session msm_sid + IP, separate counters, without the subnet);
        resolve does not spend the search ladder. Not unlimited on purpose:
        resolve starts a download. A SUCCESSFUL card is cached for 30 days
        (web/resolve_cache.py, the key video_id+lang): a repeat is an instant
        free hit BEFORE the limit (the header X-Cache: hit; the slot is not
        burned even if the limit is exhausted). Failures and timeouts do not get
        into the cache. Errors: 400 a broken id, 429 the resolve limit (the
        same format as the search: detail + retry_after), 502 the track did not
        open (extract None / a failure / a 60 s timeout). search_cache is NOT
        written: this is not a search result.
        """
        denied = _cross_site_post(request, json_only=True)
        if denied:
            return denied
        # the body is read with a ceiling, as for /api/events:
        # request.json() keeps a body of any size in memory
        raw = await _body_up_to(request, MAX_BODY_BYTES)
        if raw is None:
            return JSONResponse(status_code=413, content={"detail": "body too large"})
        try:
            body = json.loads(raw)
        except Exception:
            return JSONResponse(status_code=400, content={"detail": "bad json"})
        if not isinstance(body, dict):
            return JSONResponse(status_code=400, content={"detail": "bad json"})
        lang = body.get("lang") if isinstance(body.get("lang"), str) else "ru"
        lang = lang if lang in ("ru", "en") else "ru"
        vid = body.get("video_id")
        vid = vid.strip() if isinstance(vid, str) else ""
        # a link to a track of another platform: url instead of video_id.
        # An empty or missing one (null included) means "not set";
        # both fields at once is an identifier error
        raw_url = body.get("url")
        url_given = raw_url is not None and raw_url != ""
        if url_given and vid:
            return JSONResponse(status_code=400,
                                content={"detail": _t("resolve_bad_id", lang)})
        if not url_given and not _YT_ID_RE.match(vid):
            return JSONResponse(status_code=400,
                                content={"detail": _t("resolve_bad_id", lang)})
        q = body.get("q")
        q = q.strip() if isinstance(q, str) else ""
        q = q[:MAX_Q_LEN]  # only the trace/analytics: cut silently
        # Control and bidi characters do not go to the trace and the analytics:
        # the same rule as for /api/search
        if _has_bad_text_chars(q):
            q = ""
        # entry (v2): where the card was opened from: a pick of a live search,
        # the history or a shared link; everything else/garbage is None (an event without entry)
        entry = body.get("entry") if body.get("entry") in (
            "pick", "history", "shared") else None
        search_id = _env_str(body.get("search_id"))
        t0 = time.perf_counter()
        if url_given:
            return await _resolve_link(request, raw_url, lang, entry, search_id, t0)

        # The cache of the shared card (web/resolve_cache.py): the probe BEFORE
        # the resolve limit: the link /?v=&q= is opened many times, a repeat is
        # served at once and free (the slot is not burned even if the limit is
        # exhausted; the hit is labelled X-Cache: hit, for tests and watching).
        # remaining is the remainder of the resolve limit (the hit does not
        # touch the search ladder all the more). The server twin resolve_open is
        # written on a hit too (cache_hit=true): the card is really shown to the user.
        hit = await app.state.resolve_cache.get(vid, lang)
        metrics.observe_cache("resolve", "hit" if hit is not None else "miss")
        if hit is not None:
            metrics.observe_resolve("ok", True)
            remaining_now = _resolve_remaining(request, _sid(request))
            took_ms = int((time.perf_counter() - t0) * 1000)
            if _twin_wanted(request):
                await _log_server_event(request, "resolve_open", {
                    "entry": entry, "cache_hit": True, "took_ms": took_ms,
                    "q_norm": _resolve_q_norm(hit, q), "search_id": search_id}, search_id=search_id)
            return JSONResponse(
                content={"card": hit, "remaining": remaining_now},
                headers={"X-Cache": "hit",
                         "X-RateLimit-Remaining": str(remaining_now)})

        # a link identifier (a sharing link, a queue row after a
        # reload): the card from the store, free and before the limit
        record = await _link_by_id(vid)
        if record is not None:
            return await _link_hit(request, record, lang, entry, search_id, t0,
                                   remember=True)

        allowed, remaining, retry_after = _resolve_probe(request, _sid(request))
        if not allowed:
            return await _rate_limited(lang, retry_after)
        _resolve_register(request, _sid(request))
        try:
            card = await asyncio.wait_for(
                app.state.pipeline.resolve(
                    vid, q, session_id=getattr(request.state, "msm_sid", ""),
                    lang=lang),  # the bio in the language of the site
                timeout=RESOLVE_TIMEOUT_SEC)
        except TimeoutError:
            log.warning("resolve timeout >%.0fs %s (search_id=%s)",
                        RESOLVE_TIMEOUT_SEC, vid, search_id)
            metrics.observe_resolve("timeout", False)
            return JSONResponse(status_code=502,
                                content={"detail": _t("resolve_failed", lang)})
        except Exception:
            # the full trace goes to the log; outside only a localized string
            log.exception("resolve failed %s (search_id=%s)", vid, search_id)
            metrics.observe_resolve("error", False)
            return JSONResponse(status_code=502,
                                content={"detail": _t("resolve_failed", lang)})
        # a successful card goes to the cache of shared links (the failures and
        # timeouts above left with a 502 and do not get here); put swallows its own errors and does not break the response
        metrics.observe_resolve("ok", False)
        await app.state.resolve_cache.put(vid, lang, card)
        # the server twin resolve_open (v2):
        # the props are entry/cache_hit/took_ms/search_id; the video_id itself
        # is not written to the analytics. A failure of the insert does not
        # break the card (the analytics must not break the site).
        await _log_server_event(request, "resolve_open", {
            "entry": entry, "cache_hit": False,
            "took_ms": int((time.perf_counter() - t0) * 1000),
            "q_norm": q[:120].lower() or None, "search_id": search_id}, search_id=search_id)
        return JSONResponse(
            content={"card": card, "remaining": remaining},
            headers={"X-RateLimit-Remaining": str(remaining)})

    # ---------- track meta for the fallback of broken shared links ----------

    @app.get("/api/meta/{video_id}")
    @_same_site_only
    async def api_meta(video_id: str, request: Request):
        """GET /api/meta/<videoId>: public parts of the meta cache: {"artist",
        "title", "artwork_url"}. Needed by the front in the error branch of
        resolve when a shared link /?v=<id> is opened (the video is deleted
        from YouTube): instead of a bare error the block "Video no longer
        available" is shown and, if the cache remembers the track, "It was:
        <artist - track>" with the "Search again" button. Public on purpose:
        this is the same data that the messenger crawler already sees in the
        og tags of /t/<id>; reading the meta caches spends no limits. A
        garbage id or empty caches (the track is not remembered) -> 404: the
        front shows the block without the "It was" line. The cover is the
        album artwork_url from the cache, the ytimg hqdefault fallback by
        videoId (as in the og block of /?v=)."""
        if not _YT_ID_RE.match(video_id):
            return JSONResponse(status_code=404,
                                content={"detail": "not found"})
        if _share_rate_limited(request):
            return JSONResponse(status_code=429, content={"detail": "rate limited"},
                                headers={"Retry-After": "3600"})
        # a link to another platform: the artist and the title from the link
        # store, without a YouTube cover
        record = await _link_by_id(video_id)
        if record is not None:
            return JSONResponse(content={
                "artist": record.get("artist") or "",
                "title": record.get("title") or "", "artwork_url": ""})
        artist, title, artwork = await _track_meta_parts(
            _meta_shared(), app.state.resolve_cache, video_id)
        if not (artist or title):
            return JSONResponse(status_code=404,
                                content={"detail": "not found"})
        if not artwork:
            artwork = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
        return JSONResponse(
            content={"artist": artist, "title": title,
                     "artwork_url": artwork})

    # ---------- audio streaming ----------

    @app.get("/api/stream/{video_id}")
    @_same_site_only
    async def api_stream(video_id: str, request: Request,
                         lang: str = Query("ru")):
        """Audio for the player card with seeking (Range/206).

        The first request by id prepares the file through the engine (yt-dlp,
        5-30 s: the front shows "preparing audio"); repeats take it from the
        cache. Parallel requests for the same id do not download twice (an
        asyncio.Lock in web/media.py).
        404 = a garbage id or the engine could not get the track.

        A preparation is the most expensive GET of the site,
        hence two locks. (a) The hourly limit WEB_STREAM_PER_HOUR by
        IP (+ the subnet x5 WEB_STREAM_SUBNET_PER_HOUR) burns ONLY preparations:
        a ready file is detected cheaply BEFORE taking a slot (_stream_ready),
        a repeat listen and Range seeks of a ready file are free; a refusal is
        a 429 with retry_after and X-RateLimit-Remaining. (b) The preparations
        themselves are a global semaphore WEB_STREAM_PREP_CONCURRENCY (the
        default 3: safe with a small number of cores, ffmpeg waits for the
        network part of the time) with a queue and a wait ceiling of
        WEB_STREAM_PREP_WAIT_SEC (the default 10 s): no slot in time -> 503
        "audio is being prepared", not a hanging request. Serving a ready
        file goes past the semaphore. The SSE prewarm drives media.prepare
        directly, past this queue (in the background, without a user; its own
        parallelism is cut by the engine semaphore in web/media.py)."""
        lang = lang if lang in ("ru", "en") else "ru"
        if not valid_video_id(video_id):
            return JSONResponse(status_code=404, content={"detail": _t("media_not_found", lang)})
        ready = _stream_ready(video_id)  # True = a cache hit; None/False = a preparation
        if ready is not True:
            # The ceiling of preparations on the whole process: before the address limits.
            # The track is already warmed by the post-search warm-up: it holds the slot, a second one is not needed
            warming = video_id in prewarming
            prep_open, prep_wait = _global_open(prep_global_limiter, prep_global_limit)
            if not prep_open and not warming:
                metrics.observe_stream_rejected("rate")
                return await _rate_limited(lang, prep_wait, "stream_limited")
            # Flagged (honeypot/behavior): the tight limit instead of the
            # generous stream one; the ready file below goes past everything.
            # The tight 429 carries a PoW task: the X-Msm-Pow solution is
            # checked by _tightened before probe and releases the request
            if await _tightened(request):
                tight_ip = _client_ip(request, trusted_proxies)
                ok, _, tra = tight_ip_limiter.probe(tight_ip)
                if not ok:
                    metrics.observe_stream_rejected("rate")
                    return await _rate_limited(lang, tra, "stream_limited",
                                               pow_ip=tight_ip)
                tight_ip_limiter.register(tight_ip)
                remaining = 0
            else:
                allowed, remaining, retry_after = _stream_probe(request)
                if not allowed:
                    metrics.observe_stream_rejected("rate")
                    return await _rate_limited(lang, retry_after,
                                               "stream_limited")
                _stream_register(request)
            if not warming and not _global_take(
                    prep_global_limiter, prep_global_limit)[0]:
                metrics.observe_stream_rejected("rate")
                return await _rate_limited(lang, prep_wait, "stream_limited")
        try:
            if ready is not True:
                # the queue -> the semaphore around ONLY the expensive part (the preparation)
                metrics.stream_prep_waiting_inc()
                try:
                    await asyncio.wait_for(stream_prep_sem.acquire(),
                                           timeout=stream_prep_wait_sec)
                except TimeoutError:
                    # no slot within the wait cap: the limit slot is already
                    # burned (the preparation was scheduled), the waiter is told "in a minute"
                    metrics.stream_prep_waiting_dec()
                    metrics.observe_stream_rejected("busy")
                    return JSONResponse(
                        status_code=503,
                        content={"detail": _t("stream_busy", lang)})
                metrics.stream_prep_waiting_dec()
                metrics.stream_prep_inflight_inc()
                try:
                    path = await app.state.media.prepare(video_id)
                finally:
                    metrics.stream_prep_inflight_dec()
                    stream_prep_sem.release()
            else:
                path = await app.state.media.prepare(video_id)
        except Exception:
            log.exception("stream prepare failed %s", video_id)
            return JSONResponse(status_code=404, content={"detail": _t("media_not_found", lang)})
        # the extension of the file and the play counter: once per 10 minutes
        # per address and track, otherwise short requests to a ready file
        # inflate the play count (the pool of popular tracks) and keep the
        # file past its TTL
        listened = play_counter.allow(f"{_client_ip(request, trusted_proxies)}:{video_id}")
        if listened:
            app.state.media.touch(video_id)  # it is being served actively: mtime forward
        # The audio pool of popular tracks: the stream is really served, plays++
        # (by the counter the cleanup decides whom to move to pool/; without a
        # card in meta_track the counter silently starts from the first put of the cascade)
        try:
            if listened:
                await app.state.meta.bump_plays(video_id)
        except Exception:
            pass  # the counter must not break the stream
        response = audio_response(path, request.headers.get("range"))
        # the remainder of the stream limit without taking a slot: hits do not
        # change it, as for resolve (a mirror of SlidingWindowLimiter.remaining for watching)
        response.headers["X-RateLimit-Remaining"] = str(
            _stream_remaining(request))
        return response

    # ---------- play counter from the browser cache ----------
    # Cache-Control sends repeat listens to the browser cache: the server
    # stops seeing hits, and the audio pool is evicted by plays. The front
    # sends this light beacon ONLY when the resource arrived with transferSize===0.
    stream_hit_limiter = SlidingWindowLimiter(
        max(1, int(os.getenv("WEB_STREAM_HIT_PER_HOUR", "240"))))

    @app.post("/api/stream/{video_id}/hit")
    async def api_stream_hit(video_id: str, request: Request):
        """204 always (except a garbage id): the beacon must not make noise."""
        if not valid_video_id(video_id):
            return Response(status_code=204)
        if _cross_site_post(request):
            return Response(status_code=204)
        ip = _client_ip(request, trusted_proxies)
        if not stream_hit_limiter.allow(ip):
            return Response(status_code=204)
        try:
            await app.state.meta.bump_plays(video_id)
        except Exception:
            pass
        try:
            await _log_server_event(request, "stream_hit", {
                "vid_hash": hashlib.sha1(video_id.encode()).hexdigest()[:16],
            })
        except Exception:
            pass
        return Response(status_code=204)

    # ---------- download ----------

    @app.get("/api/download/{video_id}")
    @_same_site_only
    async def api_download(video_id: str, request: Request,
                           lang: str = Query("ru")):
        """The full file with tags and a cover (as the bot sends): canonical
        artist/title/album + the iTunes artwork. The name: "{artist} - {title}.m4a",
        Content-Disposition: attachment. A separate daily limit per IP
        (WEB_DOWNLOAD_DAILY_LIMIT, 30 by default), 429 with a JSON detail.
        There is no file yet: first the process ceiling of preparations and
        the tight limit for the flagged, as for the audio.
        """
        lang = lang if lang in ("ru", "en") else "ru"
        if not valid_video_id(video_id):
            return JSONResponse(status_code=404, content={"detail": _t("media_not_found", lang)})
        # There is no file yet: a download is the same preparation by the engine
        # (a full download), so the same ceiling of preparations and the same
        # tight limit for the flagged as for the audio. A ready file only gets tagged
        if _stream_ready(video_id) is not True:
            warming = video_id in prewarming
            prep_open, prep_wait = _global_open(prep_global_limiter, prep_global_limit)
            if not prep_open and not warming:
                metrics.observe_download("limited")
                return JSONResponse(
                    status_code=429, content={"detail": _t("stream_limited", lang)},
                    headers={"Retry-After": str(prep_wait)})
            if await _tightened(request):
                tight_ip = _client_ip(request, trusted_proxies)
                ok, _, tra = tight_ip_limiter.probe(tight_ip)
                if not ok:
                    metrics.observe_download("limited")
                    return await _rate_limited(lang, tra, "dl_rate_limited",
                                               pow_ip=tight_ip)
                tight_ip_limiter.register(tight_ip)
            if not warming and not _global_take(
                    prep_global_limiter, prep_global_limit)[0]:
                metrics.observe_download("limited")
                return JSONResponse(
                    status_code=429, content={"detail": _t("stream_limited", lang)},
                    headers={"Retry-After": str(prep_wait)})
        if not download_limiter.allow(_client_ip(request, trusted_proxies)):
            metrics.observe_download("limited")
            return JSONResponse(status_code=429, content={"detail": _t("dl_rate_limited", lang)})
        try:
            path, filename = await app.state.media.prepare_download(video_id)
        except Exception:
            log.exception("download prepare failed %s", video_id)
            metrics.observe_download("error")
            return JSONResponse(status_code=404, content={"detail": _t("media_not_found", lang)})
        metrics.observe_download("ok")
        # the server twin download_click (v2): the start took place; the full
        # video_id is not written to the analytics: only sha1[:16]
        await _log_server_event(request, "download_click", {
            "video_id_hash": hashlib.sha1(
                video_id.encode("utf-8")).hexdigest()[:16]})
        media_type = "audio/mpeg" if path.suffix == ".mp3" else "audio/mp4"
        return FileResponse(path, media_type=media_type, filename=filename,
                            headers={"Accept-Ranges": "bytes"})

    # ---------- a fact about the track (the web twin of the 💡 button of the bot) ----------

    @app.get("/api/fact")
    @_same_site_only
    async def api_fact(
        request: Request,
        q: str = Query("", description="оригинальный поисковый запрос"),
        video_id: str = Query("", description="video_id найденного трека"),
        lang: str = Query("ru", description="ru|en — язык факта и строк ошибок"),
    ):
        """An "Interesting fact" about the found track: sonar on demand.

        The order is the same as for the 💡 button of the bot (bot/handler.py):
        the context by video_id (the file_cache of the bot -> the cascade
        yt-dlp/Last.fm, web/facts.py) -> the 30 day cache of facts (shared
        with the bot; a hit is free, the limits are not checked) -> the daily
        limit per IP (WEB_FACT_DAILY_LIMIT, the default 2) -> the sonar call.
        No context collected: the fact is searched by the q itself. An empty
        answer of the model = 502 (an honest degradation). The hourly ladder
        of the search limits is NOT spent by this endpoint.
        On top two ceilings on the whole process: launches of the context
        cascade per rolling hour (WEB_FACT_CONTEXT_GLOBAL_PER_HOUR; closed:
        the context is not collected, the fact is searched by the request
        itself) and sonar calls per day (WEB_FACT_GLOBAL_DAILY_LIMIT).
        """
        lang = lang if lang in ("ru", "en") else "ru"
        q = (q or "").strip()
        if not q:
            return JSONResponse(status_code=400, content={"detail": _t("q_empty", lang)})
        # A giant q must not reach sonar.
        # The fact has its own ceiling (MAX_Q_FACT_LEN): the front puts the
        # "artist + track" of the card here, which is legitimately longer than the search limit
        if len(q) > MAX_Q_FACT_LEN:
            return JSONResponse(status_code=400, content={"detail": _t("q_too_long", lang)})
        # ctrl/Cf characters: the fact text goes to sonar and is drawn on
        # the page: bidi spoofing is cut by the same filter as the search
        if _has_bad_text_chars(q):
            return JSONResponse(status_code=400, content={"detail": _t("q_bad_chars", lang)})
        vid = (video_id or "").strip()
        if vid and not valid_video_id(vid):
            vid = ""  # a garbage id does not break the fact: work by q
        ip = _client_ip(request, trusted_proxies)

        # the context of the track: the file_cache of the bot -> the cascade of the card (web/facts.py)
        artist = track = album = year = ""
        link_record = await _link_by_id(vid) if vid else None
        if link_record is not None:
            # a card by a link to another platform: the context comes from the
            # store, YouTube is not visited with its identifier
            artist, track = link_record.get("artist") or "", link_record.get("title") or ""
        elif vid:
            # The cheap layer (the file_cache of the bot) and the process
            # memory always; the cascade with yt-dlp under its own hourly
            # limit (the address and the subnet). The result of the cascade is
            # remembered for an hour by id, so a repeat call for the same
            # track (a cache hit of the fact after the daily limit is
            # exhausted included) goes without yt-dlp.
            ctx = await web_facts.cached_track_context(vid)
            if not ctx:
                recalled = _fact_ctx_recall(app, vid)
                if recalled is not _FACT_CTX_UNKNOWN:
                    ctx = recalled
                elif (_global_open(fact_ctx_global_limiter,
                                   fact_ctx_global_limit)[0]
                      and _family_open(app.state.fact_ctx_limiter,
                                       app.state.fact_ctx_subnet_limiter, ip,
                                       _subnet_key(ip))
                      and _global_take(fact_ctx_global_limiter,
                                       fact_ctx_global_limit)[0]):
                    # The ceiling of cascade launches on the whole process per
                    # hour: yt-dlp goes to YouTube from the address of the
                    # server, the address limits do not restrict it. Closed:
                    # the cascade is skipped, below the fact is searched by the
                    # request itself; nothing is remembered, the window will
                    # open, the address slots do not burn
                    app.state.fact_ctx_limiter.allow(f"ip:{ip}")
                    app.state.fact_ctx_subnet_limiter.allow(f"net:{_subnet_key(ip)}")
                    try:
                        ctx = await asyncio.wait_for(
                            web_facts.resolve_track_context(
                                app.state.pipeline.config, app.state.pipeline.metadata, vid),
                            timeout=web_facts.FACT_CONTEXT_TIMEOUT_SEC)
                    except Exception:
                        ctx = None
                    _fact_ctx_remember(app, vid, ctx)
            if ctx:
                artist, track = ctx["artist"], ctx["track"]
                album, year = ctx["album"], ctx["year"]

        # the cache of facts (30 days) BEFORE the limits: a hit is free, as for the bot
        if artist and track:
            try:
                hit = await web_facts.get_cached_fact(artist, track, lang)
            except Exception:
                hit = None
            metrics.observe_cache("fact", "hit" if hit else "miss")
            if hit:
                metrics.observe_fact("ok", True)
                return JSONResponse(content={
                    "fact": web_facts.strip_md(hit), "cached": True,
                    "remaining": fact_limiter.remaining(ip)})
            # The long-lived meta_fact cache (360 days) is the second layer
            # BEFORE sonar; the facts table of the bot is untouched, this is a separate store
            try:
                mhit = await _meta_shared().get_fact(artist, track, lang)
            except Exception:
                mhit = None
            metrics.observe_cache("meta_fact", "hit" if mhit else "miss")
            if mhit:
                metrics.observe_fact("ok", True)
                return JSONResponse(content={
                    "fact": web_facts.strip_md(mhit), "cached": True,
                    "remaining": fact_limiter.remaining(ip)})

        # The context of the track is not collected, and the request itself
        # would go to sonar. If it is an attack (a reaction stub): there is no
        # fact: before the limit and before the model.
        if not artist and injection_hit(track or q):
            return JSONResponse(status_code=404,
                                content={"detail": _t("fact_none", lang)})

        # the daily limit per IP; the increment is BEFORE the call: a negative
        # sonar result is paid for too (the same rule as for the button of the bot)
        if not fact_limiter.allow(ip):
            retry_after = _utc_day_retry_after()
            metrics.observe_fact("limited", False)
            return JSONResponse(
                status_code=429,
                content={"detail": _t("fact_limited", lang),
                         "retry_after": retry_after, "remaining": 0},
                headers={"Retry-After": str(retry_after),
                         "X-RateLimit-Remaining": "0"})

        # The daily ceiling of sonar calls on the whole process; the slot is
        # taken only when the address limit is passed
        if fact_global_limit > 0 and not fact_global_limiter.allow(_GLOBAL_KEY):
            retry_after = _utc_day_retry_after()
            metrics.observe_fact("limited", False)
            return JSONResponse(
                status_code=429,
                content={"detail": _t("fact_busy", lang),
                         "retry_after": retry_after, "remaining": 0},
                headers={"Retry-After": str(retry_after),
                         "X-RateLimit-Remaining": "0"})

        # Langfuse: the trace of the fact (name="fact", the tags web+fact), user = the session
        ftrace = SearchTrace(uuid4().hex,
                             f"web-{getattr(request.state, 'msm_sid', '')[:12]}",
                             None, q or (artist + ' ' + (track or '')), name="fact")
        ftrace.tag(["web", "fact"])
        # the time and outcome of the sonar fact go to the technical metrics
        # (around the existing timeout wrapper)
        _t_sonar = time.perf_counter()
        try:
            fact = await asyncio.wait_for(
                web_facts.sonar_track_fact(
                    app.state.pipeline.bothub, artist, track or q,
                    album=album, year=year, lang=lang, trace=ftrace),
                timeout=FACT_SONAR_TIMEOUT_SEC)
        except TimeoutError:
            metrics.observe_external("sonar_fact", "timeout",
                                     time.perf_counter() - _t_sonar)
            fact = ""
        except Exception:
            metrics.observe_external("sonar_fact", "error",
                                     time.perf_counter() - _t_sonar)
            log.exception("fact sonar call failed")
            fact = ""
        else:
            metrics.observe_external("sonar_fact", "ok" if fact else "empty",
                                     time.perf_counter() - _t_sonar)
        finally:
            ftrace.finish(output={"len": len(fact or "")})
        if not fact:
            # the model returned nothing / nonsense shorter than 10 characters / a failure / a timeout
            metrics.observe_fact("error", False)
            return JSONResponse(status_code=502,
                                content={"detail": _t("fact_none", lang)})
        # only the canonical context (not the raw q) is written to the cache shared with the bot
        if artist and track:
            try:
                await web_facts.save_cached_fact(artist, track, lang, fact)
            except Exception:
                log.exception("save_fact failed")
            # The same fact goes to the long-lived meta_fact (put swallows
            # its own errors; the fact layer of the bot above stays the first)
            try:
                await _meta_shared().put_fact(artist, track, lang, fact)
            except Exception:
                log.exception("meta put_fact failed")
        metrics.observe_fact("ok", False)
        return JSONResponse(content={
            "fact": web_facts.strip_md(fact), "cached": False,
            "remaining": fact_limiter.remaining(ip)})

    # ---------- lyrics of the track (LRCLIB + a negative cache) ----------

    @app.get("/api/lyrics")
    @_same_site_only
    async def api_lyrics(
        request: Request,
        artist: str = Query("", description="исполнитель трека"),
        track: str = Query("", description="название трека"),
        duration: int | None = Query(None, description="длительность сек (0..3600)"),
        lang: str = Query("ru", description="ru|en — строки ошибок"),
    ):
        """Lyrics of the track: LRCLIB /api/get + a long-lived cache.

        FRONT CONTRACT (verbatim):
          200 {"found": true, "synced": str|null, "plain": str|null,
               "provider": "lrclib"}
          200 {"found": false}   no lyrics (a negative record of 45 days,
                                  LRCLIB is not called)
          200 {"found": false}   a network failure (WITHOUT a record: the
                                  next request goes to the network again)
          422 invalid parameters; 429 the limit of 60/hour per IP (the env
              WEB_LYRICS_RATE_LIMIT_PER_HOUR) or the ceiling of requests on
              the whole process per hour (WEB_LYRICS_GLOBAL_PER_HOUR).
        The header Cache-Control: public, max-age=86400 on cache hits and
        honest answers of LRCLIB (a network failure without a cache: the
        browser may repeat at once). A cache hit (a negative one included) is
        free and spends no limit: no external call is needed.
        """
        lang = lang if lang in ("ru", "en") else "ru"
        artist = (artist or "").strip()
        track = (track or "").strip()
        err = _check_lyrics_params(artist, track, duration)
        if err is not None:
            return JSONResponse(status_code=422,
                                content={"detail": _t(err, lang)})

        # the long-lived cache BEFORE the limit (as resolve/facts): a hit is free
        hit = None
        try:
            hit = await _meta_shared().get_lyrics(artist, track)
        except Exception:
            hit = None  # the cache must not break the lyrics
        # negative = an honest negative record of LRCLIB (content without
        # an external call, counted as a hit)
        if hit is None:
            metrics.observe_cache("meta_lyrics", "miss")
        else:
            metrics.observe_cache("meta_lyrics",
                                  "negative" if hit.get("provider") == "none"
                                  else "hit")
        if hit is not None:
            if hit.get("provider") != "none":
                metrics.observe_lyrics(True, True)
                payload = {"found": True, "synced": hit.get("synced"),
                           "plain": hit.get("plain"), "provider": "lrclib"}
            else:
                metrics.observe_lyrics(False, True)
                payload = {"found": False}  # a negative record: LRCLIB is not needed
            return JSONResponse(
                content=payload,
                headers={"Cache-Control": "public, max-age=86400"})

        ip = _client_ip(request, trusted_proxies)
        allowed, remaining, retry_after = lyrics_ip_limiter.probe(ip)
        if not allowed:
            return await _rate_limited(lang, retry_after)
        # The ceiling on the whole process: LRCLIB and the shared cache see one address of the server
        lyrics_open, lyrics_wait = _global_open(lyrics_global_limiter,
                                                lyrics_global_limit)
        if not lyrics_open:
            return await _rate_limited(lang, lyrics_wait)
        lyrics_ip_limiter.register(ip)
        if not _global_take(lyrics_global_limiter, lyrics_global_limit)[0]:
            return await _rate_limited(lang, lyrics_wait)

        # the time and outcome of LRCLIB go to the technical metrics (around
        # the wrapper that holds all the retry logic; any answer = ok, a failure = error)
        async def _lrclib_timed(artist_name: str, track_name: str):
            out = None
            _t0 = time.perf_counter()
            try:
                out = await _lrclib_get(app.state.pipeline.metadata._http,
                                        artist_name, track_name, duration)
            except Exception:
                log.exception("lrclib call failed")
            finally:
                metrics.observe_external("lrclib", "ok" if out is not None
                                         else "error", time.perf_counter() - _t0)
            return out

        res = await _lrclib_timed(artist, track)
        if res is not None and res["status"] == 404:
            # a trailing group in brackets in the title: a second attempt without it.
            # A failure of the second attempt stays a failure (no negative record);
            # a hit is cached under the original title, as if it had matched it.
            alt = _lyrics_alt_title(track)
            if alt:
                res_alt = await _lrclib_timed(artist, alt)
                if res_alt is None:
                    res = None
                elif res_alt["status"] == 200:
                    res = res_alt
        if res is None:
            # a failure is not the absence of lyrics: without a record and
            # without Cache-Control: the client may repeat at once
            metrics.observe_lyrics(False, False)
            return JSONResponse(content={"found": False})
        if res["status"] == 404:
            try:
                # only to the local cache: in the shared cache a negative record
                # was not evicted and took the cache ceiling of the bot
                await app.state.meta.put_lyrics(
                    artist, track, None, None, provider="none")
            except Exception:
                pass
            metrics.observe_lyrics(False, False)
            return JSONResponse(
                content={"found": False},
                headers={"Cache-Control": "public, max-age=86400"})
        try:
            await _meta_shared().put_lyrics(
                artist, track, res["synced"], res["plain"],
                provider="lrclib", duration_sec=duration or None)
        except Exception:
            pass
        metrics.observe_lyrics(True, False)
        return JSONResponse(
            content={"found": True, "synced": res["synced"],
                     "plain": res["plain"], "provider": "lrclib"},
            headers={"Cache-Control": "public, max-age=86400"})

    # ---------- analytics ----------

    @app.post("/api/events")
    async def api_events(request: Request, lang: str = Query("ru")):
        """Batch of front-end events v2: the body [{event, ts, puid, session_key,
        session_start_ts, event_uid, props}, ...] (or the wrapper {"events":
        [...]}), at most 50 events and MAX_BODY_BYTES bytes.

        Names are validated by the allowlist; unknown fields of the envelope
        are ignored silently, an empty puid -> uid=NULL. The server adds the
        sid (the msm_sid cookie), ip_hash (a daily sha256, the IP itself is not
        stored), src='client' and ts_recv. The UA is classified ONCE per sid
        (web/bots.py, a cache in the process): is_bot/bot_reason are
        denormalized on all events of the batch, the first visit creates a
        web_visits row. Cheap: one batch insert.

        Order: a body above the ceiling -> 413 before parsing; parsing; the
        batch counters (IP, subnet, session: all levels 429); and only then
        the writes. A batch of "Yes / Nope" reactions only is counted by its
        own counters (WEB_EVENTS_VERDICT_*_HOURLY): a reaction goes one per
        request and must not be lost when the common limit (60 batches/hour
        per session, the same per IP and 600/h per subnet) has been eaten by
        behaviour events. Any other batch, mixed ones included, is counted by
        the common counters. The type of the batch is known only after
        parsing, so the counters stand after it but before the first write.
        A refusal of a batch of reactions is one WARNING with the level and
        the name of the reaction.

        A browser with "do not track" (Sec-GPC/DNT): a behaviour event is
        neither stored nor sent to GA4, whatever the client sends (the page
        does not always see the signal of the browser: the header is there,
        the flag in JS is not). A reaction is stored, tied to its search and
        resets the cache like for everybody, but its puid / session_key /
        session_start_ts / event_uid are wiped. Not a single event of such a
        request gets into the GA4 bridge (an external service)."""
        if lang not in ("ru", "en"):
            lang = "ru"
        # A stream from a client burned in both families of counters (the common
        # one and the reactions one) is refused without reading the body: the
        # batch type is known only after parsing, and without this the requests
        # above the limits would be parsed all the same, 64 KB each. probe()
        # takes no slot.
        ip = _client_ip(request, trusted_proxies)
        subnet = _subnet_key(ip)
        if not (_family_open(events_ip_limiter, events_subnet_limiter, ip, subnet)
                or _family_open(events_verdict_ip_limiter,
                                events_verdict_subnet_limiter, ip, subnet)):
            return JSONResponse(status_code=429,
                                content={"detail": _t("rate_limited", lang)})
        # an oversized body: before parsing, by Content-Length; without it
        # (chunked) the ceiling is held by the reading of the body
        if _content_length(request) > MAX_BODY_BYTES:
            return JSONResponse(status_code=413, content={"detail": "body too large"})
        denied = _cross_site_post(request, json_only=True)
        if denied:
            return denied
        raw = await _body_up_to(request, MAX_BODY_BYTES)
        if raw is None:
            return JSONResponse(status_code=413, content={"detail": "body too large"})
        # the byte budget: the batch counters do not see the size of the body
        if not events_bytes_ip.allow(f"ip:{ip}", len(raw)):
            return JSONResponse(status_code=429,
                                content={"detail": _t("rate_limited", lang)})
        if not events_bytes_net.allow(f"net:{_subnet_key(ip)}", len(raw)):
            return JSONResponse(status_code=429,
                                content={"detail": _t("rate_limited", lang)})
        try:
            body = json.loads(raw)
        except Exception:
            return JSONResponse(status_code=400, content={"detail": "bad json"})
        if isinstance(body, dict):
            body = body.get("events")
        if not isinstance(body, list) or not body:
            return JSONResponse(
                status_code=400, content={"detail": "events list required"})
        if len(body) > MAX_BATCH:
            return JSONResponse(
                status_code=400,
                content={"detail": f"max {MAX_BATCH} events per batch"})
        sid = _sid(request)
        ip_hash = app.state.events.ip_hash(ip)
        now = time.time()
        rows = []
        verdicts = []                 # (index in rows, reaction)
        ga4_batch = []  # envelopes for the GA4 bridge, sent after the insert
        # "Do not track": a reaction arrives so that the search works; behaviour
        # is not stored, nothing gets into GA4 (an external service)
        dnt_off = _dnt_off(request) == 1
        for item in body:
            if not isinstance(item, dict):
                continue
            name = item.get("event")
            if not isinstance(name, str) or name not in EVENT_NAMES:
                continue  # unknown name: skipped silently
            props = item.get("props") or {}
            if not isinstance(props, dict):
                continue
            try:
                blob = json.dumps(props, ensure_ascii=False)
            except (TypeError, ValueError):
                continue
            if len(blob.encode("utf-8")) > 8192:
                continue  # giant props are not stored
            is_verdict = name in web_feedback.EVENTS
            if dnt_off and not is_verdict:
                continue  # the behaviour of a browser with "do not track" is not stored
            rows.append((
                _env_ts(item.get("ts"), now),  # client time, ms -> sec
                sid, ip_hash, name, blob,
                # identifiers of the envelope; empty under "do not track"
                None if dnt_off else _env_str(item.get("puid")),
                None if dnt_off else _env_str(item.get("session_key")),
                None if dnt_off else _env_int(item.get("session_start_ts")),
                None,                          # search_id: for server events and reactions
                None if dnt_off else _env_str(item.get("event_uid")),
                "client",
                *_visit_info(request, sid)[1:3],  # is_bot, bot_reason
                now,                            # ts_recv
            ))
            if is_verdict:
                if not verdict_events_ip.allow(f"ip:{ip}"):
                    rows.pop()  # reactions above the budget are neither stored nor tied
                    continue
                fb = web_feedback.parse(name, props)
                if fb is not None:
                    verdicts.append((len(rows) - 1, fb))
            if not dnt_off and name in ga4.GA4_EVENT_NAMES:  # the bridge filters once more itself
                ga4_batch.append({
                    "name": name, "props": props,
                    "uid": _env_str(item.get("puid")),
                    "session_key": _env_str(item.get("session_key")),
                    "session_start_ts": _env_int(item.get("session_start_ts")),
                    "is_bot": _visit_info(request, sid)[1],
                })
        # The batch type is known only now: everything that will be stored is reactions
        verdict_batch = bool(rows) and all(
            row[3] in web_feedback.EVENTS for row in rows)
        if verdict_batch:
            lim_ip, lim_net, lim_sid = (events_verdict_ip_limiter,
                                        events_verdict_subnet_limiter,
                                        events_verdict_limiter)
        else:
            lim_ip, lim_net, lim_sid = (events_ip_limiter,
                                        events_subnet_limiter, events_limiter)
        level = None
        if not lim_ip.allow(f"ip:{ip}"):
            level = "ip"
        elif not lim_net.allow(f"net:{_subnet_key(ip)}"):
            level = "subnet"
        elif not lim_sid.allow(f"sid:{sid}"):
            level = "session"
        if level is not None:
            if verdict_batch:
                names = ",".join(sorted({row[3] for row in rows}))
                log.warning("events verdict batch rate limited (level=%s, event=%s)",
                            level, names)
            elif level == "subnet":
                # the level fires rarely (an order of magnitude more generous than
                # the IP one): a log line on every hit: docker logs show which network is noisy
                log.warning("events subnet rate limit hit (%s)", _subnet_key(ip))
            return JSONResponse(status_code=429,
                                content={"detail": _t("rate_limited", lang)})
        # "Yes / Nope" reactions (web/feedback.py): tie them to their search
        # BEFORE the insert. An accepted reaction carries search_id in the
        # column, lands in web_feedback, resets the cache on "Nope" and scores
        # the trace in Langfuse. A failure of any step is invisible to the visitor.
        scored = []
        for idx, fb in verdicts:
            res = await web_feedback.record(
                app.state.events, getattr(app.state, "search_cache", None),
                sid, fb, lang, ip_hash=ip_hash)
            if not res.get("bound"):
                continue
            row = rows[idx]
            rows[idx] = row[:8] + (fb["search_id"],) + row[9:]
            metrics.observe_feedback(fb["verdict"], fb["intent"])
            if res.get("invalidated"):
                metrics.observe_cache_invalidation("search", "feedback")
            if res.get("trace_id"):
                scored.append((res["trace_id"], fb))
        accepted = await app.state.events.insert_events(
            rows, visit=_visit_row(request, sid, ip_hash))
        # GA4 bridge: the client events of the subset as a second copy
        # after the successful insert (is_bot of the visit is computed above)
        for ga4_event in ga4_batch:
            ga4.enqueue(ga4_event)
        # The score on the search trace in Langfuse, like score_feedback of the bot.
        # The client is synchronous: it goes to a thread pool, the /api/events response does not wait for it.
        loop = asyncio.get_running_loop()
        for trace_id, fb in scored:
            loop.run_in_executor(None, score_feedback, trace_id,
                                 fb["verdict"] == "hit", fb["chain_pos"] or 0,
                                 fb["video_id"])
        return {"accepted": accepted}

    def _owner_allowed(request: Request) -> bool:
        """The operator gate: localhost OR the networks of WEB_METRICS_ALLOW. Behind
        a forwarded port of the container the peer is the gateway of the container
        network, not 127.0.0.1: a pure localhost check is not enough."""
        host = request.client.host if request.client else None
        if host in ("127.0.0.1", "::1", "localhost"):
            return True
        # Behind a reverse proxy X-Forwarded-For is always present: such requests
        # are refused for the operator. Otherwise the address of the proxy from
        # the trusted network would open the operator pages to the whole internet.
        # Local clients go without XFF and pass by their own address.
        if request.headers.get("x-forwarded-for"):
            return False
        return metrics.ip_allowed(host, metrics.parse_allowlist(
            os.getenv("WEB_METRICS_ALLOW", "127.0.0.1,::1")))

    # The "Numbers" dashboard: the page of the operator and its data. The
    # localhost gate (_owner_allowed): the peer is 127.0.0.1/::1, X-Forwarded-For
    # is not counted: from outside only 403, the access is local only. Both
    # routes are declared BEFORE the static mount (the mount "/" would
    # intercept /insights as a file with the no-html gate).
    @app.get("/insights")
    async def insights_page(request: Request):
        """The "Numbers" page: insights.html; the numbers are pulled by /api/insights,
        the assets by /insights/{file}, all three behind one gate."""
        if not _owner_allowed(request):
            return JSONResponse(status_code=403, content={"detail": "localhost only"})
        path = Path(__file__).resolve().parent / "private" / "insights.html"
        if not path.is_file():
            return Response(status_code=404)
        return FileResponse(path, media_type="text/html")

    @app.get("/insights/{asset}")
    async def insights_asset(asset: str, request: Request):
        """The js/css of the dashboard: behind the same gate as the dashboard itself."""
        if not _owner_allowed(request):
            return JSONResponse(status_code=403, content={"detail": "localhost only"})
        if asset not in ("insights.js", "insights.css"):
            return Response(status_code=404)
        path = Path(__file__).resolve().parent / "private" / asset
        if not path.is_file():
            return Response(status_code=404)
        media = "text/javascript" if asset.endswith(".js") else "text/css"
        return FileResponse(path, media_type=media)

    @app.get("/api/insights")
    async def api_insights(request: Request):
        """The data of the "Numbers" dashboard (web.analytics.insights_data): people/
        retention/sessions/funnel/queries/languages-devices/clicks/scroll/bots."""
        if not _owner_allowed(request):
            return JSONResponse(status_code=403, content={"detail": "localhost only"})
        return await insights_data(app.state.events)

    # The root with an OG preview for shared links /?v=<videoId>&q=<artist - track>.
    # It MUST be declared BEFORE app.mount("/", StaticFiles): FastAPI matches
    # the routes in order, the mount "/" would intercept everything. A valid v
    # (the strict YouTube id _YT_ID_RE): the og block is substituted; otherwise
    # index.html without changes (as for StaticFiles(html=True): a file,
    # text/html; charset=utf-8).
    # No partial substitution: with an invalid v there is no block at all.
    @app.get("/ru")
    @app.get("/ru/")
    async def index_ru():
        """GET /ru: the Russian page for search engines (see _ru_index_html).
        Both spellings, with and without the slash: a crawler must not get a redirect."""
        html_text = _read_index_html()
        if html_text is None:
            return Response(status_code=404)
        return HTMLResponse(_ru_index_html(html_text))

    @app.get("/")
    async def index_og(v: str = Query(""), q: str = Query("")):
        """GET /: the page for the browser and for the messenger crawler. The slow
        path turns on only by a valid v; any garbage in v/q (length, dots,
        slashes) does not pass the check/cut: the answer is the same index.html,
        no 4xx for strange links."""
        html_text = _read_index_html()
        if html_text is None:
            # no static files: 404
            return Response(status_code=404)
        if not v or not _YT_ID_RE.match(v):
            return HTMLResponse(html_text)
        # the static og block of the root is removed: the dynamic og of the track is the only one
        html_text = _STATIC_OG_RE.sub("", html_text)
        # og:url from the canonical origin: request.url behind a
        # proxy gives http and the whole q without a ceiling
        og_url = f"{_OG_CANONICAL_ORIGIN}/?v={v}&q={q.strip()[:_OG_TITLE_MAX_LEN]}"
        og_html = html_text.replace(
            "</head>", _og_block(v, q, og_url) + "</head>", 1)
        return HTMLResponse(og_html)

    # ---------- Permalink /t/<videoId> + a dedicated og card ----------
    # Both routes go BEFORE the static mount (the mount "/" would
    # intercept them). They spend no limits: this is a reading of the meta
    # caches, not a search; the messenger crawler comes to /t/<id> without
    # cookies and without a session.
    # /t/<id> serves index.html with an og block (the title from the meta
    # cache, the picture /og/<id>.jpg, the canonical og:url without a query):
    # the crawlers of messengers do not run JS and read the meta as is. To a
    # browser the page is served with <base href="/">, so the styles and
    # app.js load, and app.js itself redirects the browser to the familiar
    # link /?v=<id> (a block at the start of the address handling), where the
    # front can already open a track by v= (deepLinkResolve). No separate
    # track page is created; the path /?v=&q= does not change.
    def _share_rate_limited(request: Request) -> bool:
        """/og, /t, /api/meta: True when the address or the subnet has exhausted
        the hourly limit (an enumeration of ids pulls the cache, the CDN and the disk)."""
        ip = _client_ip(request, trusted_proxies)
        subnet = _subnet_key(ip)
        if not _family_open(app.state.share_limiter,
                            app.state.share_subnet_limiter, ip, subnet):
            return True
        app.state.share_limiter.allow(f"ip:{ip}")
        app.state.share_subnet_limiter.allow(f"net:{subnet}")
        return False

    @app.get("/t/{video_id}")
    async def track_permalink(video_id: str, request: Request):
        """GET /t/<videoId>: the permalink of a track for sharing: the og preview for
        the crawler + a page with <base href="/"> for the browser (the move to
        /?v=<videoId> is done by app.js). A garbage id is an honest 404: this
        is a clean permalink, the semantics of the root ("any garbage gets
        index.html") is not carried over here."""
        if not _YT_ID_RE.match(video_id):
            return Response(status_code=404)
        if _share_rate_limited(request):
            return JSONResponse(status_code=429, content={"detail": "rate limited"},
                                headers={"Retry-After": "3600"})
        html_text = _read_index_html()
        if html_text is None:
            return Response(status_code=404)
        record = await _link_by_id(video_id)
        if record is not None:
            # a link to another platform: the title from the link store,
            # without the album cover; the reading counts as a use
            artist, track = (record.get("artist") or "").strip(), (record.get("title") or "").strip()
            title = " - ".join(part for part in (artist, track) if part)[:_OG_TITLE_MAX_LEN]
        else:
            title, _ = await _og_track_info(
                _meta_shared(), app.state.resolve_cache, video_id)
        og_html = _og_meta_block(
            title or _OG_TITLE_FALLBACK,
            f"{_OG_CANONICAL_ORIGIN}/og/{video_id}.jpg", "1200", "630",
            f"{_OG_CANONICAL_ORIGIN}/t/{video_id}")
        # videoId is checked by _YT_ID_RE: an injection into the redirect string
        # is impossible. The static og block of the root is REMOVED before the
        # track is injected: the crawlers read the FIRST og:title/og:image, a
        # duplicate would replace the card of the track with the cover of the site.
        html_text = _STATIC_OG_RE.sub("", html_text)
        # The resources of index.html are included by relative paths: from the
        # page /t/<id> they would give 404. The root is set here. app.js
        # itself redirects the browser to the familiar address /?v=<id>: an
        # inline <script> with location.replace does not work here, the
        # security policy allows own script files only (script-src 'self').
        # <base> must be the FIRST in <head>: it acts on the addresses of the
        # elements after it, a stylesheet before it would stay with a 404.
        html_text = html_text.replace("<head>", '<head>\n  <base href="/">', 1)
        return HTMLResponse(html_text.replace("</head>", og_html + "</head>", 1))

    # ---------- Trust pages for crawlers ----------
    # /about /author /contact /privacy are ordinary static pages (the
    # directories web/static/<name>/index.html). Explicit routes BEFORE the
    # static mount: without them StaticFiles(html=True) answers with a 307
    # redirect /about -> /about/, and the crawlers come to /about without
    # the slash and some of them do not follow the redirect. The markdown
    # negotiation of these paths lives in MarkdownNegotiationMiddleware (the
    # twins <name>.md next to the static files).
    def _trust_page(page: str):
        path = _md_static_dir() / page / "index.html"
        if not path.is_file():
            return Response(status_code=404)
        return FileResponse(path, media_type="text/html")

    # HEAD too: otherwise a HEAD /about request reaches the static files and
    # gets a 307 redirect to /about/ (this is what link checkers see).
    def _trust_route(path: str):
        def deco(fn):
            return app.api_route(path, methods=["GET", "HEAD"],
                                 include_in_schema=False)(fn)
        return deco

    @_trust_route("/about")
    async def trust_about():
        return _trust_page("about")

    @_trust_route("/author")
    async def trust_author():
        return _trust_page("author")

    @_trust_route("/contact")
    async def trust_contact():
        return _trust_page("contact")

    @_trust_route("/privacy")
    async def trust_privacy():
        return _trust_page("privacy")

    @app.get("/og/{name}")
    @_same_site_only
    async def og_card_image(name: str, request: Request):
        """GET /og/<videoId>.jpg: a dedicated og card 1200x630 (web/ogimage.py): the
        dark background of the theme, the album cover from the meta cache in the
        centre. Generated on the first request, the ready file lives in
        data/ogcache/. The placeholder (no cover / the network is silent) is
        cached for an hour: the meta cache may fill up meanwhile. No Pillow:
        404, the application stays alive."""
        if not (name.endswith(".jpg") and _YT_ID_RE.match(name[:-4])):
            return Response(status_code=404)
        video_id = name[:-4]
        if _share_rate_limited(request):
            return JSONResponse(status_code=429, content={"detail": "rate limited"},
                                headers={"Retry-After": "3600"})
        if await _link_by_id(video_id) is not None:
            artwork = ""      # a link to another platform: the card is drawn with a placeholder
        else:
            artist, title, artwork = await _track_meta_parts(
                _meta_shared(), app.state.resolve_cache, video_id)
            if not (artist or title):
                # an unknown id: the placeholder without a call to the CDN,
                # otherwise an enumeration of ids hits i.ytimg.com from the server address
                artwork = ""
            elif not artwork:
                artwork = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
        made = await og_card(video_id, artwork, app.state.og_cache_dir)
        if made is None:
            return Response(status_code=404)
        path, max_age = made
        return FileResponse(path, media_type="image/jpeg",
                            headers={"Cache-Control": f"public, max-age={max_age}"})

    # ---------- /metrics: the technical exporter (web/metrics.py) ----------
    # An EXPLICIT route BEFORE the static mount (the mount "/" would intercept
    # it as a file). The IP gate WEB_METRICS_ALLOW (the default
    # '127.0.0.1,::1', local only; CIDR is supported through ipaddress):
    # the value 'off' or empty (or garbage without valid entries): the route
    # is NOT mounted at all (the Langfuse pattern: switched off by the env =
    # nonexistent from outside, 404 instead of a closed door). The gate is by
    # the direct address of the connection scope['client'][0]
    # (request.client.host), XFF is not counted.
    _metrics_raw_allow = os.getenv("WEB_METRICS_ALLOW")
    if _metrics_raw_allow is None:
        _metrics_raw_allow = "127.0.0.1,::1"
    _metrics_allow = []
    if _metrics_raw_allow.strip() and _metrics_raw_allow.strip().lower() != "off":
        _metrics_allow = metrics.parse_allowlist(_metrics_raw_allow)
    if _metrics_allow:
        @app.get("/metrics")
        async def prometheus_metrics(request: Request):
            """Prometheus/VictoriaMetrics export (text format 0.0.4):
            msm_* from web/metrics.py + process_*/python_* out of the box. Only
            for the addresses of WEB_METRICS_ALLOW."""
            host = request.client.host if request.client else ""
            # XFF = the request came through a proxy (the domain): the metrics are
            # closed from outside, the scraper and localhost go directly
            if (request.headers.get("x-forwarded-for")
                    or not metrics.ip_allowed(host, _metrics_allow)):
                return JSONResponse(status_code=403,
                                    content={"detail": "forbidden"})
            return Response(metrics.exposition(),
                            media_type=metrics.CONTENT_TYPE)

    # Scanner traps (web/honeypot.py) BEFORE the static mount,
    # otherwise StaticFiles would intercept /wp-admin and the traps as
    # 404 files without recording the hit
    app.include_router(honeypot.router)

    # the static files of the front end; the mount is AFTER the api routes, so as not to intercept /api
    static_dir = Path(__file__).resolve().parent / "static"
    if static_dir.is_dir():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")

    # agent-friendly 404: markdown for
    # non-API paths with Accept: text/markdown, the default JSON is unchanged bit for bit
    app.add_exception_handler(StarletteHTTPException, _agent_http_exception)

    @app.exception_handler(Exception)
    async def _unhandled_exception(request: Request, exc: Exception) -> Response:
        """A 500 without a traceback outside, but with the security headers: Starlette
        builds such an answer outside the middleware stack, and the headers
        bypass it."""
        log.exception("unhandled error on %s", request.url.path)
        headers = {name.decode(): value.decode() for name, value in SECURITY_HEADERS}
        headers["cache-control"] = "no-store"
        return JSONResponse(status_code=500, content={"detail": "internal error"},
                            headers=headers)

    return app


app = create_app()
