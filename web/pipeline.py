"""Adapter between FastAPI and the search engine (services/llm_search.py).

Builds Config, BothubClient and MetadataService once per process, calls
search_candidates and maps SearchOut to the JSON contract of /api/search.
The engine source is not modified, only imported.
"""
import asyncio
import contextvars
import logging
import os
import re
import threading
import time

import httpx

from config import Config, load_config
import services.llm_search as _llm_ns
import services.search as _search_ns
from services.llm_search import BothubClient, Candidate, SearchOut, _ref_key, search_candidates
from services.llm_search import rerank_pool
from services.search import search_metadata as _engine_search_metadata
from services.tracing import SearchTrace
from uuid import uuid4
import os as _os
from services import tracing as _tracing
from services.artist_canon import canonize_artist
from services.metadata import MetaOut, MetadataService, _clean_channel
from services.name_clean import clean_channel_name
from web import facts as web_facts
from web import __version__, metrics
from web.meta_cache import MetaCache
from web.remote_meta_cache import RemoteMetaCache, remote_meta_cache

log = logging.getLogger("web.pipeline")

# Fallback artwork for YouTube candidates without enrichment.
YTIMG_FALLBACK = "https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"

_CARD_META_TIMEOUT = 12.0  # Last.fm/iTunes cascade for the card; must not eat the search budget
_BIO_MAX_CHARS = 900       # the full bio is translated; the cut happens on output
_MAX_PICKS = 8
_MAX_FINALISTS = 3         # winner + 2 strongest: material for the cover flip animation
_TRACKS_TIMEOUT_SEC = 3.0  # album tracklist (Last.fm album.getInfo); failure or silence means no field
_TRACKS_MAX = 15           # the panel is small (back side of the cover); longer lists are cut silently
# Album label and total track count. The album.getInfo parser
# (services/metadata.py::_album_tracks_uncached) reads only tracks, so the
# label comes from MusicBrainz ws/2 release-search (open, no key, User-Agent
# required). 3s budget, silent failure: no response means no field, the
# card neither waits nor fails.
_MB_RELEASE_TIMEOUT = 3.0
_MB_RELEASE_URL = "https://musicbrainz.org/ws/2/release"
_MB_HEADERS = {"User-Agent": "MusicSearchMate/1.0 (+https://musicsearchmate.pro)"}


class ResolveTrackError(RuntimeError):
    """The track did not open by video_id (yt-dlp extract is None or fails);
    /api/resolve answers 502 with a localized message."""


def _build_config() -> Config:
    """Config from env with relaxations for web mode.

    .env is loaded first, then stubs are set for missing variables: BOT_TOKEN
    is only needed by the Telegram bot; an empty BOTHUB_API_KEY is allowed
    and the engine degrades to raw search. Key values are never logged or
    returned.
    """
    from dotenv import load_dotenv
    load_dotenv()  # .env from the repo root; variables already set are kept
    os.environ.setdefault("BOT_TOKEN", "web-no-telegram")
    os.environ.setdefault("BOTHUB_API_KEY", "")
    return load_config()


def _context_item(text: str) -> dict:
    """Context string -> engine context item.

    Same shape as store.recent_context(), which bot/handler.py passes to
    search_candidates: {description, intent, best_title, ts, outcome}.
    """
    return {
        "description": text,
        "intent": None,
        "best_title": "",
        "ts": time.time(),
        "outcome": "none",
    }


# ---------- Nope chain by artist/title ----------
# The Nope button excludes not only the video_id (exclude) but also the
# artist and title of the rejected card, so the engine drops the whole area
# of the wrong direction and rotates the restart neighbour window. The
# frontend accumulates rejected items in the session and sends them
# separated by '|', not by comma, because commas are legal in titles.
# Limits are conservative (6 items, 120 characters); junk is cut silently,
# without a 400, and a well-behaved frontend never hits them.
_EXCL_MAX_ITEMS = 6
_EXCL_MAX_LEN = 120
_RESTART_STREAK_MAX = 5


# _ref_key is the engine's artist normalization (services/llm_search). The
# engine compares excluded_artists in this form (services/pipelines/legacy.py),
# so the web side must normalize the same way: raw strings never match.
# It is imported, not copied: one function for the engine, the bot and the web.


def _parse_excluded(raw: str) -> list[str] | None:
    """excluded_artist/excluded_title -> list, or None when the parameter was
    absent or nothing survived the cleanup.

    Items are split by '|' and passed through netutil.sanitize_text_item,
    which strips C0/DEL controls and Unicode Cf: these strings reach the
    prompts of the from_source sonar ladder, where invisible insertions are
    not allowed. Empty items and duplicates are dropped, the tail is cut at
    _EXCL_MAX_ITEMS, and each item is clipped to _EXCL_MAX_LEN."""
    from web import netutil
    items: list[str] = []
    for part in (raw or "").split("|"):
        v = netutil.sanitize_text_item(part, _EXCL_MAX_LEN)
        if v and v not in items:
            items.append(v)
        if len(items) >= _EXCL_MAX_ITEMS:
            break
    return items or None


def _parse_restart_streak(raw) -> int:
    """restart_streak -> int in 0.._RESTART_STREAK_MAX; junk and an empty
    string give 0. It counts consecutive Nope clicks without a Yes or a new
    manual query: at >=2 the engine rotates the neighbour window of the
    similar pipeline and asks a clarifying question instead of the same
    pool."""
    try:
        n = int(str(raw).strip())
    except (TypeError, ValueError):
        return 0
    return max(0, min(_RESTART_STREAK_MAX, n))


# ---------- Nope refine pool ----------
# Web refinement is built on exclusions (video_id/artist/title of the
# rejected card), not on free text, so one LLM#2 call (the engine's
# rerank_pool) over the pool of the previous successful search is enough,
# with no LLM#1 and no ytsearch. The pool lives in-process (a process
# restart degrades to a full search) and is keyed by the msm_sid session.
# Any mismatch (no pool, TTL expired, fewer than three left after
# exclusions, silent rank, error) falls back to a full search.
_REFINE_POOL_MAX = 20        # candidates per session (rerank reads no more)
_REFINE_POOL_SID_CAP = 4096  # cap on sessions held in-process
_REFINE_POOL_TTL_DEFAULT = 900.0  # 15 minutes

# {sid: (pool, ts, intent, ref_key, reference)}. pool holds serializable
# dicts of Candidate fields (video_id/title/channel/duration/views/score/
# source/canonical_year/canonical_album/rationale); intent is the intent of
# the search that built the pool (rerank uses the same engine prompt); ref_key
# is _ref_key of that search's reference.artist; reference is {artist, track},
# returned to the frontend by _sim_from_pool so the Find similar wave can
# continue. Readers use indices: older 3-element entries without a reference
# skip the instant path. Accessed only from the process event loop, so no lock.
_refine_pools: dict = {}


def _refine_pool_ttl() -> float:
    """Pool TTL from env WEB_REFINE_POOL_TTL_SEC; junk or a non-positive value
    gives the 900s default. Read on every call, not at import, so a test
    stand can change it at runtime."""
    raw = (os.getenv("WEB_REFINE_POOL_TTL_SEC") or "").strip()
    if raw:
        try:
            v = float(raw)
            if v > 0:
                return v
        except ValueError:
            pass
    return _REFINE_POOL_TTL_DEFAULT


def _pool_dict(c: Candidate) -> dict | None:
    """Candidate -> serializable pool dict, or None for junk without a
    video_id.

    The demotion marks of the engine's ranking tail (ref_banned,
    live_demoted) are kept: the instant Find similar path reads them so the
    reference track itself is never served next (a mirror of the bot's
    repeat guard, services/search_cache.py). Old entries without the marks
    read as not demoted: d.get gives False."""
    vid = (c.video_id or "").strip()
    if not vid:
        return None
    return {
        "video_id": vid,
        "title": c.title or "",
        "channel": c.channel or "",
        "duration": int(c.duration or 0),
        "views": int(c.views or 0),
        "score": float(c.score or 0.0),
        "source": c.source or "youtube",
        "canonical_year": c.canonical_year or "",
        "canonical_album": c.canonical_album or "",
        "rationale": c.rationale or "",
        "ref_banned": bool(getattr(c, "ref_banned", False)),
        "live_demoted": bool(getattr(c, "live_demoted", False)),
    }


def _pool_cand(d: dict) -> Candidate:
    """Pool dict -> Candidate for rerank_pool; fields the store lacks keep
    their dataclass defaults."""
    return Candidate(
        video_id=d.get("video_id") or "",
        title=d.get("title") or "",
        channel=d.get("channel") or "",
        duration=int(d.get("duration") or 0),
        views=int(d.get("views") or 0),
        score=float(d.get("score") or 0.0),
        rationale=d.get("rationale") or "",
        source=d.get("source") or "youtube",
        canonical_year=d.get("canonical_year") or "",
        canonical_album=d.get("canonical_album") or "",
        ref_banned=bool(d.get("ref_banned")),
        live_demoted=bool(d.get("live_demoted")),
    )


def _pool_title_keys(title: str) -> set:
    """Local copy of the engine's title gate (llm_search.py::_title_keys).

    Channel-independent keys of a YouTube title: the full clean title and
    the part after the last " - " ("Artist - Track" layout), with trailing
    release notes such as "(2007 Remaster)" removed iteratively. The engine
    cuts fresh results with the same gate (services/pipelines/legacy.py), so
    the refine pool must cut the same way, or a rejected song returns from
    another channel. Unicode dashes are written as escapes; a test checks
    that the copy matches the original on real titles."""
    clean = (title or "").strip()
    while True:
        stripped = re.sub(r"\s*[([|][^()[|]*[)|\]]\s*$", "", clean).strip()
        if stripped == clean:
            break
        clean = stripped
    clean = clean.strip(" -\u2013\u2014|")
    keys = set()
    full = _ref_key(clean)
    if full:
        keys.add(full)
    if " - " in clean:
        part = _ref_key(clean.rsplit(" - ", 1)[1])
        if part:
            keys.add(part)
    return keys


def _refine_pool_save(sid: str, out: SearchOut) -> None:
    """Top candidates of a successful search (ok/pick_list) -> session pool.

    At most _REFINE_POOL_MAX candidates. Cleanup is lazy, on write: expired
    entries are dropped and the session cap evicts the oldest. Never raises:
    the pool must not break the response."""
    if not sid:
        return
    pool = [d for d in (_pool_dict(c) for c in (out.candidates or [])) if d]
    if not pool:
        return
    pool = pool[:_REFINE_POOL_MAX]
    now = time.time()
    ttl = _refine_pool_ttl()
    # v[1] instead of unpacking: the store may hold older short entries
    for stale in [k for k, v in _refine_pools.items() if now - v[1] >= ttl]:
        del _refine_pools[stale]
    if len(_refine_pools) >= _REFINE_POOL_SID_CAP and sid not in _refine_pools:
        oldest = min(_refine_pools, key=lambda k: _refine_pools[k][1])
        del _refine_pools[oldest]
    # Reference of a similar search: the artist key checked by the instant
    # Find similar path (_ref_key normalization, same as the engine and the
    # bot) plus the {artist, track} dict for the frontend. An empty artist
    # gives the key "", which never matches, so such a pool only serves
    # full searches.
    ref = getattr(out, "reference", None) or {}
    ref_artist = (ref.get("artist") or "").strip()
    ref_track = (ref.get("track") or "").strip()
    pool_ref = {"artist": ref_artist, "track": ref_track} if ref_artist else None
    _refine_pools[sid] = (pool, now, out.intent or None,
                          _ref_key(ref_artist), pool_ref)


def _artwork_fallback(cand: Candidate) -> str:
    """Artwork without enrichment: ytimg for YouTube, "" for SoundCloud (it
    has no direct artwork URL)."""
    if (cand.source or "youtube") == "youtube":
        return YTIMG_FALLBACK.format(video_id=cand.video_id)
    return ""


# ---------- Long-lived card cache (web/meta_cache.py) ----------
# base is the stored part of the cascade: the MetaOut fields from which
# _card_json builds artist/album/year/bio/artwork. The bio is stored before
# localization (the English original): the site is bilingual and the ru
# translation is a separate layer (get_bio/put_bio), so an en card must not
# get an already translated text from the cache.
_META_BASE_FIELDS = ("artist", "track", "album", "year", "genre",
                     "bio", "bio_about", "artwork_url")


def _meta_base(meta) -> dict:
    """Cascade MetaOut -> base dict for meta.put_track (bio before
    translation)."""
    base = {}
    for field in _META_BASE_FIELDS:
        val = (getattr(meta, field, "") or "") if meta is not None else ""
        if val:
            base[field] = val
    # the bot reads the title from the title key: the site writes both keys,
    # otherwise the bot gets an empty title from the shared store (audio
    # tags, Find similar link)
    if base.get("track"):
        base["title"] = base["track"]
    return base


def base_track(base: dict | None) -> str:
    """Track title from the card base under either key.

    The site stores the title under track, the bot under title
    (bot/handler.py); the msm-cache service stores the dict as is."""
    if not base:
        return ""
    return base.get("track") or base.get("title") or ""


def _meta_from_base(base: dict) -> MetaOut:
    """base from meta.get_track -> MetaOut, so the regular card path
    (_card_json/_finalists/_localize_bio) works as with a live cascade."""
    return MetaOut(
        artist=base.get("artist") or "",
        track=base_track(base),
        album=base.get("album") or "",
        year=base.get("year") or "",
        genre=base.get("genre") or "",
        bio=base.get("bio") or "",
        bio_about=base.get("bio_about") or "",
        artwork_url=base.get("artwork_url") or "",
    )


def _meta_base_useful(base: dict) -> bool:
    """Whether base holds anything from the cascade: an empty result (Last.fm
    silent) is not stored for 360 days, the next search may retry."""
    return any(base.get(k) for k in
               ("artist", "album", "year", "bio", "artwork_url"))


# ---------- Extra album fields (label and total track count) ----------

def _album_info_from_base(base: dict | None) -> dict | None:
    """album_label/album_tracks_total from a cache-hit base.

    Older entries lack the fields (the meta_track schema is not migrated), so
    they are read with .get() and the card has no such fields.
    Returns {"label": str, "total": int} with non-empty values, or None
    when the sources were silent."""
    base = base if isinstance(base, dict) else {}
    label = (base.get("album_label") or "").strip()
    total = base.get("album_tracks_total")
    try:
        total = int(total) if total else None
    except (TypeError, ValueError):
        total = None
    info: dict = {}
    if label:
        info["label"] = label
    if total and total > 0:
        info["total"] = total
    return info or None


async def _mb_release_info(artist: str,
                           album: str) -> tuple[str | None, int | None]:
    """MusicBrainz ws/2 release-search -> (label, track count) of the first
    release in the result, or (None, None) on a silent failure (3s timeout,
    non-200, empty result, network error).

    A direct request, not a reuse of services/metadata.py: its MB client
    (get_artist_bands) only serves artist memberships and has no release
    search. The httpx client is created per call: without a cache a card asks
    for the label once in 360 days, so there is nothing to keep a connection
    for. No response means no field; the card is not broken."""
    # MusicBrainz time and outcome go to the technical metrics (observe is
    # safe and does not break the silent failure)
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=_MB_RELEASE_TIMEOUT) as client:
            r = await client.get(
                _MB_RELEASE_URL,
                params={"query": f'artist:"{artist}" AND release:"{album}"',
                        "fmt": "json"},
                headers=_MB_HEADERS,
            )
        if r.status_code != 200:
            metrics.observe_external("musicbrainz", "error",
                                     time.perf_counter() - t0)
            return None, None
        releases = (r.json() or {}).get("releases") or []
        rel = releases[0] if releases and isinstance(releases[0], dict) else {}
        label = ""
        for li in rel.get("label-info") or []:
            if isinstance(li, dict) and isinstance(li.get("label"), dict):
                name = (li["label"].get("name") or "").strip()
                if name:
                    label = name
                    break
        total = None
        try:
            tc = int(rel.get("track-count") or 0)
            total = tc if tc > 0 else None
        except (TypeError, ValueError):
            total = None
        metrics.observe_external("musicbrainz", "ok", time.perf_counter() - t0)
        return (label or None), total
    except Exception:
        metrics.observe_external("musicbrainz", "error", time.perf_counter() - t0)
        return None, None


# Marketing tail of a YouTube title at the END of the string: (Official
# Video), (Official Music Video), [Official Audio], (Lyric Video), (Official
# Visualizer), (Visualizer), (HD), (4K), (Official Video/Lyric), (Vertical
# Video) and the like. The FIRST word inside the brackets decides:
# official/lyric/audio/visualizer/hd/4k/vertical are video marks.
# Meaningful notes such as (Remastered), (Live), (Deluxe), (Extended),
# (Bonus...) or years do not match by their first word and stay in the
# title.
_MARKETING_TAIL_RE = re.compile(
    r"\s*[\[\(]\s*(?:official|lyric|audio|visualizer|hd|4k|vertical)\b"
    r"[^()\[\]]*[\)\]]\s*$",
    re.IGNORECASE)


def clean_title(title: str) -> str:
    """Track title for display, without YouTube marketing tails.

    Cuts CHAINS of trailing suffixes ("Y [Official Audio] (HD)" -> "Y"),
    strips the edges and collapses double spaces inside. If nothing is left
    (the title consisted only of suffixes), the original string is returned
    instead of an empty one. Channel and cascade metadata are not touched:
    only what the user sees in card/picks/finalists is cleaned.
    """
    if not title:
        return title
    cleaned = title
    while True:  # chains: cut trailing brackets while they are marketing
        nxt = _MARKETING_TAIL_RE.sub("", cleaned)
        if nxt == cleaned:
            break
        cleaned = nxt
    cleaned = " ".join(cleaned.split())  # strips the edges and double spaces
    return cleaned or title


def _pick_json(cand: Candidate) -> dict:
    """One item of picks (pick_list / degraded)."""
    return {
        "video_id": cand.video_id,
        "title": clean_title(cand.title),
        "channel": cand.channel,
        "duration": int(cand.duration or 0),
        "artwork_url": _artwork_fallback(cand),
    }


def _card_artist_album(cand: Candidate, meta) -> tuple[str, str]:
    """The artist/album pair that goes into the card (_card_json).

    The album tracklist is asked from Last.fm by this same pair: a mismatch
    with the card (a different channel fallback) would miss in
    album.getInfo."""
    artist = (getattr(meta, "artist", "") or "") if meta else ""
    if not artist or artist == "Unknown Artist":
        # channel without the "- Topic" suffix (the same helper as in the engine)
        artist = _clean_channel(cand.channel)
        if artist == "Unknown Artist":
            artist = cand.channel or ""
    album = (cand.canonical_album or "") or ((getattr(meta, "album", "") or "") if meta else "")
    return artist, album


def _card_json(cand: Candidate, meta, tracks: list | None = None,
               album_info: dict | None = None) -> dict:
    """Track card (status=ok).

    meta is a MetaOut from MetadataService.resolve or None. tracks is the
    album tracklist or None (no album, Last.fm silent or a failure: the
    field is omitted entirely and the frontend shows the decorative side of
    the cover). album_info is the label and total track count or None: the
    non-empty keys become card.album_label / card.album_tracks_total, a
    source that stayed silent means no field."""
    artist, album = _card_artist_album(cand, meta)
    bio = (getattr(meta, "bio", "") or "") if meta else ""
    # Character cap: the bio ends with a whole sentence. On overflow the cut
    # falls on the boundary of the LAST sentence within _BIO_MAX_CHARS
    # ('. ', '! ', '? '; an ellipsis is caught by the same markers). The cut
    # keeps its final punctuation and gets no "...", the sentence is
    # complete. A boundary found before 55% of the cap (~495 characters) is
    # the pathological case of one giant sentence: word fallback by the last
    # space + "..."
    if len(bio) > _BIO_MAX_CHARS:
        head = bio[:_BIO_MAX_CHARS]
        cut = max(head.rfind(m) for m in (". ", "! ", "? ", "… ")) + 1
        if cut >= _BIO_MAX_CHARS * 0.55:  # the sentence ended late enough
            bio = head[:cut]  # the final ., ? or ! stays
        else:
            sp = head.rfind(" ")
            if sp > _BIO_MAX_CHARS * 0.6:  # cut at the space only late enough, so no word is chopped
                head = head[:sp]
            bio = head.rstrip(" ,;:.-") + "…"
    artwork = ((getattr(meta, "artwork_url", "") or "") if meta else "") or _artwork_fallback(cand)
    year = (cand.canonical_year or "") or ((getattr(meta, "year", "") or "") if meta else "")
    card = {
        "video_id": cand.video_id,
        "title": clean_title(cand.title),
        "channel": cand.channel,
        "artist": artist,
        "duration": int(cand.duration or 0),
        "views": int(cand.views or 0),
        "year": year or "",
        "album": album or "",
        "artwork_url": artwork,
        "bio": bio,
        "score": float(cand.score or 0.0),
        "source": cand.source or "youtube",
    }
    if tracks:  # album songs, shown on the back side of the cover
        card["tracks"] = tracks[:_TRACKS_MAX]
    if album_info:  # label and total track count are optional fields:
        # only non-empty values are sent (a silent source means no field)
        if album_info.get("label"):
            card["album_label"] = album_info["label"]
        if album_info.get("total"):
            card["album_tracks_total"] = int(album_info["total"])
    return card


def _finalist_json(cand: Candidate, meta=None) -> dict:
    """One item of finalists (material for the cover flip animation).

    artwork_url follows the same cascade as card: the enriched artwork when
    there is one (only the winner card is enriched through Last.fm/iTunes),
    otherwise the same https://i.ytimg.com/vi/{video_id}/hqdefault.jpg
    fallback ("" for SoundCloud).
    """
    artwork = ((getattr(meta, "artwork_url", "") or "") if meta else "") or _artwork_fallback(cand)
    return {
        "video_id": cand.video_id,
        "title": clean_title(cand.title),
        "channel": cand.channel,
        "artwork_url": artwork,
    }


def _finalists(out: SearchOut, card_meta=None) -> list:
    """Up to _MAX_FINALISTS candidates for the flip: the winner FIRST, then
    the strongest of the rest by descending quality. With fewer than three
    candidates, as many as there are (one gives an array of length 1, the
    frontend skips the flip).

    Strength is Candidate.score (the LLM ranking estimate): the engine sorts
    candidates by it and picks best_index by it, and it is filled on every
    path. match_score is not used: it is a rule-based calibration for the
    auto-download decision in the Telegram bot (it penalizes covers, remixes
    and the like) and not the "strength of a candidate for display".
    """
    winner = out.candidates[out.best_index]
    rest = sorted((c for i, c in enumerate(out.candidates) if i != out.best_index),
                  key=lambda c: c.score, reverse=True)
    return [_finalist_json(winner, card_meta)] + \
        [_finalist_json(c) for c in rest[: _MAX_FINALISTS - 1]]


def _reasoning(out: SearchOut) -> dict:
    """Material for the "reasoning" animation: queries/intent/verdict.

    verdict is the human-readable "why the winner": a non-empty out.verdict
    (the caption of the LLM ranking), else the winner's rationale
    (Candidate.rationale, up to 5 words), else an empty string (not null:
    the frontend renders it as is). In pick_list there is no winner, so it
    is only the verdict or "".
    """
    verdict = (out.verdict or "").strip()
    if not verdict and 0 <= out.best_index < len(out.candidates):
        verdict = (out.candidates[out.best_index].rationale or "").strip()
    return {
        "queries": list(out.queries or [])[:4],  # the first 4 search queries
        "intent": out.intent or "",
        "verdict": verdict,
    }


def build_response(out: SearchOut, card_meta=None, tracks: list | None = None,
                   album_info: dict | None = None) -> dict:
    """Pure mapping of SearchOut -> JSON contract (no network; handy for
    tests).

    The status order is strict: clarify -> blocked -> degraded -> empty ->
    ok (best_index >= 0) -> pick_list. tracks is the album tracklist of the
    card or None; album_info is the label/total track count or None.
    """
    question = ""
    card = None
    picks: list = []
    if out.need_clarify:
        status = "clarify"
        question = out.clarify_question or ""
    elif out.block:
        status = "blocked"
    elif out.degraded:
        status = "degraded"
        picks = [_pick_json(c) for c in out.candidates[:_MAX_PICKS]]
    elif not out.candidates:
        status = "empty"
    elif 0 <= out.best_index < len(out.candidates):
        status = "ok"
        card = _card_json(out.candidates[out.best_index], card_meta, tracks,
                          album_info)
        # Stub reaction: the string goes into the card bio, where the user
        # reads it (the rest of the track data is real).
        if out.signals.get("injection") and (out.verdict or out.intro):
            card["bio"] = (out.verdict or out.intro).strip()
    else:
        status = "pick_list"
        picks = [_pick_json(c) for c in out.candidates[:_MAX_PICKS]]
    resp = {
        "status": status,
        "confidence": out.confidence or None,
        "intent": out.intent or None,
        "question": question,
        "card": card,
        "picks": picks,
        "took_ms": 0,  # set by app.py from the actual request duration
    }
    # Stub reaction to a prompt injection: the layer that switched it on
    # (gate | list | list-extended | model). The field exists only on a
    # reaction.
    if out.signals.get("injection"):
        resp["injection"] = out.signals["injection"]
    # Frontend animation material: ok gets finalists + reasoning, pick_list
    # only reasoning (there is no winner, so no finalists). The existing
    # card/picks fields are not touched: the contract grows, it does not
    # change.
    if status == "ok":
        resp["finalists"] = _finalists(out, card_meta)
        resp["reasoning"] = _reasoning(out)
        # Reference of a similar search (the artist/track whose sound was
        # described; it is NOT a candidate to serve). The bot keeps
        # out.reference in its store for the Find similar cache, the web
        # returns the same dict to the frontend. The next Find similar
        # request carries it in sim_ref_artist, and a pool with the same
        # reference serves the next candidate instantly (_sim_from_pool).
        # When empty or absent, the response has no reference key.
        ref = getattr(out, "reference", None) or {}
        ref_artist = (ref.get("artist") or "").strip()
        ref_track = (ref.get("track") or "").strip()
        if ref_artist or ref_track:
            resp["reference"] = {"artist": ref_artist, "track": ref_track}
    elif status == "pick_list":
        resp["reasoning"] = _reasoning(out)
    return resp


class _NoBudgetLLM:
    """Stand-in for BothubClient when the daily budget is exhausted: every
    call returns None at once, the engine sees the LLM as unavailable and
    degrades to raw search (SearchOut.degraded, the same path as an LLM#1
    failure: extract None -> _fallback_raw_search in services/llm_search.py).
    Makes no network calls and spends nothing."""

    sonar_enabled = False

    async def chat_json(self, *args, **kwargs) -> None:
        return None

    async def chat_text(self, *args, **kwargs) -> None:
        return None

    async def aclose(self) -> None:
        pass


# ---------- Bio in the site language ----------
# The Last.fm wiki (the only bio source in the services/metadata.py cascade)
# returns English text whatever the query language is, so a site with lang=ru
# showed an English bio. The bot solves this with a translation through the
# engine LLM (bot/handler.py::_translate_bio). This is a web copy of that
# mechanism: bot/handler.py is not imported in the web process (it imports
# telegram at module level; same approach as in web/facts.py). The prompt is
# verbatim from the original; do not change them apart.

_BIO_TR_SYSTEM = (
    "Ты переводчик музыкальных справок. Переведи текст на русский язык. "
    "Имена, названия треков и альбомов оставь в оригинале. "
    "Верни только перевод, без комментариев."
)
_BIO_TR_MAX_TOKENS = 550    # fits the 900-character bio cap (Cyrillic is ~2-3 characters per token); the bot uses 400
_BIO_TR_TTL_SEC = 86400.0   # 24h, the same horizon as the bot's _TR_CACHE
_BIO_TR_TIMEOUT_SEC = 18.0  # deepseek is slower under load; 18s covers the tail and fits the 45s frontend budget
_BIO_TR_CACHE_MAX = 256     # on overflow the whole cache is reset (naive cleanup, same as the bot)

# hash(bio) -> (ts, translation): the same English artist bio arrives from
# different tracks (search/resolve), so the translation is paid once a day.
_bio_tr_cache: dict = {}


def bio_needs_ru(bio: str) -> bool:
    """Whether the bio looks English: there is Latin script and more of it
    than Cyrillic. Text that is already Russian (Runet artists, rare
    localized wikis) and empty text are not translated. The bot's check is
    weaker (any Latin letter in the first 80 characters); this one is
    stricter: a Russian text with a Latin band name must not warm up the
    LLM."""
    lat = sum(1 for ch in bio if ch.isascii() and ch.isalpha())
    cyr = sum(1 for ch in bio if "\u0400" <= ch <= "\u04ff")
    return lat > 0 and lat > cyr


async def translate_bio_ru(bothub, bio: str, artist: str = "",
                           meta: MetaCache | None = None) -> str:
    """English bio -> Russian through the engine LLM (a copy of the mechanism
    in bot/handler.py::_translate_bio). Never raises: a failure, timeout or
    empty model answer returns the source text, since a card without a
    translation is better than a failed one. The FULL bio is translated (the
    cut by _BIO_MAX_CHARS happens later, in _card_json), so a fully
    translated text survives a change of the cut limit.

    Two cache layers sit above the LLM. L1 is the in-memory _bio_tr_cache
    (24h, hash(bio)); L2 is the long-lived meta_artist (360 days, the key is
    the normalized artist name; the translation is bought once and survives
    restarts). artist is the name as is, MetaCache normalizes it."""
    if not bothub or not bio_needs_ru(bio):
        return bio
    key = hash(bio)
    hit = _bio_tr_cache.get(key)
    if hit and time.time() - hit[0] < _BIO_TR_TTL_SEC:
        return hit[1]
    if meta is not None and artist:
        try:
            stored = await meta.get_bio(artist)
        except Exception:
            stored = None  # the cache must not break the translation
        # the L2 bio cache lookup goes to the technical metrics (the
        # in-memory L1 above is cheap and not counted)
        metrics.observe_cache("meta_bio", "hit" if stored and stored.get("ru")
                              else "miss")
        if stored and stored.get("ru"):
            if len(_bio_tr_cache) >= _BIO_TR_CACHE_MAX:
                _bio_tr_cache.clear()
            _bio_tr_cache[key] = (time.time(), stored["ru"])
            return stored["ru"]
    # LLM bio translation time and outcome go to the technical metrics
    _t0 = time.perf_counter()
    try:
        out = await asyncio.wait_for(
            bothub.chat_text(_BIO_TR_SYSTEM, bio, max_tokens=_BIO_TR_MAX_TOKENS),
            timeout=_BIO_TR_TIMEOUT_SEC)
    except TimeoutError:
        metrics.observe_external("translate_bio", "timeout",
                                 time.perf_counter() - _t0)
        return bio
    except Exception as e:
        # timeout or network failure: the original is returned and not
        # cached (the next search retries)
        metrics.observe_external("translate_bio", "error",
                                 time.perf_counter() - _t0)
        log.warning("bio translate failed (fallback to original): %s", str(e)[:80])
        return bio
    if not out:
        metrics.observe_external("translate_bio", "empty",
                                 time.perf_counter() - _t0)
        return bio  # the model returned nothing: an honest degradation to the original
    metrics.observe_external("translate_bio", "ok", time.perf_counter() - _t0)
    if len(_bio_tr_cache) >= _BIO_TR_CACHE_MAX:
        _bio_tr_cache.clear()
    _bio_tr_cache[key] = (time.time(), out)
    if meta is not None and artist:
        try:
            await meta.put_bio(artist, "ru", out)
        except Exception:
            pass  # a cache write is not critical (put swallows errors, this is a second guard)
    return out


# Stage text for the paused AI part when the daily budget is exhausted
# (localized in web/app.py).
BUDGET_PAUSED_TEXT = "К сожалению, дневной лимит закончился"


# ---------- Live candidate queue ----------
# While a search runs, the frontend shows a queue of flipping covers and at
# the end brings the winner's cover to the centre. The material is the
# candidates the engine goes through: YouTube search batches (as each query
# from queries finishes) and the ranked top after LLM#2.
#
# The engine (services/**) is NOT modified: the batches are taken by two
# observers installed from this adapter layer into the seam that the engine
# itself documents as the official one. services/pipelines/legacy.py
# _search_youtube makes a LAZY "from services.llm_search import
# search_metadata" import on purpose for monkeypatching. Both observers are
# purely passive: the engine result passes through unchanged, and any queue
# failure is swallowed, since the covers must not break the search.

_CAND_BATCH_MAX = 16  # batch cap: 16 entries are enough for the frontend queue


def _cand_json_raw(r: dict) -> dict | None:
    """Raw engine candidate (a dict from services.search._normalize/_coerce,
    possibly enriched with canonical_*) -> queue item {v, t, a, art}.

    v/t/a/art is the short frontend contract: v is video_id, t is the title
    (clean_title, as in picks/finalists), a is the best artist available
    (canonical_artist/artist/channel without "- Topic"), art is the artwork:
    a real ytimg URL by video_id for YouTube, none for SoundCloud (null).
    An empty v is junk and is skipped (None).
    """
    if not r:
        return None
    v = (r.get("video_id") or r.get("id") or "").strip()
    if not v:
        return None
    ch = (r.get("channel") or r.get("uploader") or "").strip()
    artist = (r.get("canonical_artist") or r.get("artist") or "").strip()
    if not artist and ch:
        cleaned = _clean_channel(ch)
        artist = ch if cleaned == "Unknown Artist" else cleaned
    art = (YTIMG_FALLBACK.format(video_id=v)
           if (r.get("source") or "youtube") == "youtube" else None)
    return {
        "v": v,
        "t": clean_title((r.get("title") or "").strip()),
        "a": artist,
        "art": art,
    }


def _cand_json(c: Candidate) -> dict | None:
    """Candidate (ranked top) -> queue item with the same contract."""
    v = (c.video_id or "").strip()
    if not v:
        return None
    ch = (c.channel or "").strip()
    artist = (getattr(c, "canonical_artist", "") or "").strip()
    if not artist and ch:
        cleaned = _clean_channel(ch)
        artist = ch if cleaned == "Unknown Artist" else cleaned
    return {
        "v": v,
        "t": clean_title(c.title or ""),
        "a": artist,
        "art": _artwork_fallback(c) or None,  # SoundCloud ("") -> null
    }


def _ranked_cands(out: SearchOut) -> list:
    """Ranked top -> the final queue batch: the winner FIRST, then the
    strongest by score (the same metric as in _finalists). Without a
    best_index, plain descending score (degraded/pick_list)."""
    if not out.candidates:
        return []
    if 0 <= out.best_index < len(out.candidates):
        winner = out.candidates[out.best_index]
        rest = sorted((c for i, c in enumerate(out.candidates) if i != out.best_index),
                      key=lambda c: c.score, reverse=True)
        ordered = [winner] + rest
    else:
        ordered = sorted(out.candidates, key=lambda c: c.score, reverse=True)
    return [c for c in (_cand_json(x) for x in ordered) if c][:_CAND_BATCH_MAX]


# Sink of the current search: (asyncio.Task, async emit). The ContextVar
# isolates concurrent searches from each other, and the task check cuts off
# engine side-searches (the yt-dlp probe in _resolve_reference lives in a
# create_task; its batches do not belong to the queue).
_CAND_SINK: contextvars.ContextVar = contextvars.ContextVar("msm_cand_sink")

_tap_lock = threading.Lock()
_tap_listeners: list = []          # active _CandListener instances of current searches
_cand_tap_installed = False
_CAND_EXTRACT_ONE_ORIG = None      # original services.search._extract_one (for the tap)


class _CandListener:
    """One search's subscription to the batches of its own queries (attached
    and removed by the search_metadata wrapper for the duration of the engine
    call)."""

    __slots__ = ("queries", "loop", "emit", "batches")

    def __init__(self, queries: frozenset, loop, emit):
        self.queries = queries   # normalized query strings of this search
        self.loop = loop         # the loop where emit lives (delivery from a thread)
        self.emit = emit         # async sink of WebPipeline.search (never raises)
        self.batches = 0         # how many batches the tap has already delivered


def _tapped_extract_one(query: str, per_query: int) -> list:
    """Observer over services.search._extract_one: the batch of ONE YouTube
    query goes to the queue subscribers, the engine call itself is unchanged.

    Runs in a ThreadPoolExecutor thread (that is how the engine's one_yt
    calls it): only the thread-safe run_coroutine_threadsafe delivery, and
    any failure is swallowed, since the queue must not break ytsearch.
    """
    # the original _extract_one: a web-layer global (mocked by tests) with a
    # copy on the engine module; NOT _extract_one itself (that is the tap,
    # recursion)
    extract = _CAND_EXTRACT_ONE_ORIG or getattr(_search_ns, "_msm_cand_orig", None)
    if extract is None:
        return []  # unlikely state (the original is lost): no recursion
    batch = extract(query, per_query)
    try:
        _cand_tap_deliver(query, batch)
    except Exception:
        pass
    return batch


def _cand_tap_deliver(query: str, batch: list) -> None:
    """The batch of one query -> every search that owns this query.

    Concurrent searches with different queries do not intersect; the same
    query string in two searches gives both the same batch (the content is
    correct, dedup by v is done by the SSE endpoint)."""
    if not batch:
        return
    q = (query or "").strip()
    with _tap_lock:
        targets = [lst for lst in _tap_listeners if q in lst.queries]
    if not targets:
        return
    cands = [c for c in (_cand_json_raw(r) for r in batch if r) if c][:_CAND_BATCH_MAX]
    if not cands:
        return
    # tap liveness: every batch that really passed through the tap is
    # counted (the msm_cand_batches_total metric). The fallback batch from
    # _streaming_search_metadata below is NOT counted: a flat zero with live
    # searches must mean a dead tap, never "queue via fallback"
    metrics.observe_cand_batch()

    def _consume(fut) -> None:  # emit exceptions are already swallowed; this is a safety net
        try:
            fut.exception()
        except Exception:
            pass

    for lst in targets:
        lst.batches += 1
        try:
            fut = asyncio.run_coroutine_threadsafe(lst.emit(cands), lst.loop)
            fut.add_done_callback(_consume)
        except Exception:
            pass  # the loop is closed or the search is gone: delivery is not critical


async def _streaming_search_metadata(*args, **kwargs):
    """Wrapper in the services.llm_search.search_metadata seam (imported
    lazily by services/pipelines/legacy.py, see the seam comment above). A
    live search with an on_candidates subscription gets a listener for the
    duration of the engine search_metadata call; everything else, including
    engine side-tasks, is a transparent pass-through with the original
    signature (*args/**kwargs)."""
    sink = _CAND_SINK.get(None)
    if sink is None or sink[0] is not asyncio.current_task():
        return await _engine_search_metadata(*args, **kwargs)
    emit = sink[1]
    queries = list(args[0] or []) if args else list(kwargs.get("queries") or [])
    listener = _CandListener(
        frozenset((q or "").strip() for q in queries if (q or "").strip()),
        asyncio.get_running_loop(), emit)
    with _tap_lock:
        _tap_listeners.append(listener)
    try:
        raw = await _engine_search_metadata(*args, **kwargs)
    finally:
        with _tap_lock:
            try:
                _tap_listeners.remove(listener)
            except ValueError:
                pass
    if listener.batches == 0 and raw:
        # the tap did not fire (_extract_one not calling the tap, or the engine
        # mocked): emit one merged batch from the final pool, the queue is
        # alive here too
        batch = [c for c in (_cand_json_raw(r) for r in raw if r) if c][:_CAND_BATCH_MAX]
        if batch:
            try:
                await emit(batch)
            except Exception:
                pass
    return raw


def _install_cand_tap() -> None:
    """Install the queue observers (idempotent; called from
    WebPipeline.__init__). Without the _extract_one tap the queue is left
    without batches: the SSE endpoint and the search work as before."""
    global _cand_tap_installed, _CAND_EXTRACT_ONE_ORIG
    with _tap_lock:
        if _cand_tap_installed:
            return
        extract = getattr(_search_ns, "_extract_one", None)
        if extract is None:
            return
        _CAND_EXTRACT_ONE_ORIG = extract
        _search_ns._msm_cand_orig = extract  # copy of the original for the tap
        _search_ns._extract_one = _tapped_extract_one
        _llm_ns.search_metadata = _streaming_search_metadata
        _cand_tap_installed = True


class WebPipeline:
    """Owns the engine clients; one instance per application process.

    usage is an optional object with searches_today()/incr_searches()
    (web/analytics.WebEventsDB), the daily web search counter. Web searches
    do NOT go through the engine's shared usage counter (store.usage is
    incremented only by bot/handler.py), so they are counted here with the
    same cfg.global_daily_search_budget cap.

    meta is an optional MetaCache (web/meta_cache.py), the long-lived cache
    of cards and bios, passed from the web/app.py lifespan like usage; None
    disables the layer (pipeline unit tests without a DB).

    shared_meta is an optional RemoteMetaCache (web/remote_meta_cache.py),
    the SHARED site+bot metadata cache (remote-first read-through over the
    same local meta). None disables the feature and the code follows the
    local cache calls bit for bit. plays are product metrics: local-only,
    never the shared cache, so bump_plays/top_played stay on the LOCAL
    MetaCache (web/app.py, web/media.py)."""

    def __init__(self, cfg: Config, usage=None, meta: MetaCache | None = None,
                 shared_meta: RemoteMetaCache | None = None):
        self._cfg = cfg
        # Same call as in bot/main.py: BothubClient(base, key, model, sonar_model)
        self._bothub = BothubClient(cfg.bothub_base, cfg.bothub_api_key, cfg.llm_model,
                                    sonar_model=cfg.llm_model_sonar)
        self._metadata = MetadataService(cfg.lastfm_api_key)
        self._usage = usage
        self._meta = meta
        self._shared = shared_meta
        self._budget = cfg.global_daily_search_budget
        self._no_llm = _NoBudgetLLM()
        # live candidate queue observers: the engine seam is patched
        # once per process, see the "Live candidate queue" block above
        _install_cand_tap()

    @property
    def config(self) -> Config:
        """Application Config (web/media.py takes the temp TTL and the
        download limit from it)."""
        return self._cfg

    @property
    def metadata(self) -> MetadataService:
        """Last.fm/iTunes cascade, reused for tags when downloading."""
        return self._metadata

    @property
    def bothub(self):
        """Engine LLM client (with the sonar model); the web/facts.py layer
        calls chat_text the same way as the bot's Fact button
        (bot/handler.py)."""
        return self._bothub

    @property
    def shared_meta(self) -> RemoteMetaCache | None:
        """The shared site+bot cache, or None when it is disabled. Every
        shareable entity goes through it: cards, bios and artwork from the
        pipeline, facts and lyrics from the web/app.py routes."""
        return self._shared

    @classmethod
    def from_env(cls, usage=None, meta: MetaCache | None = None,
                 shared_meta: RemoteMetaCache | None = None) -> "WebPipeline":
        cfg = _build_config()
        # Shared cache autowiring: an explicit shared_meta wins; otherwise
        # the remote_meta_cache factory builds it from env (MSM_CACHE_TOKEN /
        # MSM_CACHE_TOKEN_FILE, MSM_CACHE_URL; no token gives None). The env
        # variables and the local meta are enough (the only injection point
        # is the web/app.py lifespan).
        if shared_meta is None:
            shared_meta = remote_meta_cache(cfg, local=meta)
        return cls(cfg, usage=usage, meta=meta, shared_meta=shared_meta)

    async def aclose(self) -> None:
        for client in (self._bothub, self._metadata):
            try:
                await client.aclose()
            except Exception:
                pass
        # the shared cache httpx client lives with the pipeline and is
        # closed with it (a double aclose is harmless)
        if self._shared is not None:
            try:
                await self._shared.aclose()
            except Exception:
                pass

    def health(self) -> dict:
        """Only boolean flags for key presence; the key values never leave."""
        return {
            "ok": True,
            "version": __version__,
            "llm": bool(self._cfg.bothub_api_key),
            "lastfm": bool(self._cfg.lastfm_api_key),
        }

    async def _card_meta(self, cand: Candidate):
        """yt-dlp/Last.fm/iTunes cascade for the best candidate
        (artist/bio/artwork).

        The same MetadataService.resolve that bot/handler.py uses to build
        cards. Never raises: a cascade failure gives empty fields and the
        ytimg fallback.
        """
        if self._metadata is None:
            return None
        try:
            # The channel is cleaned with the engine's name_clean BEFORE the
            # cascade, as the bot does in its early card (bot/handler.py:
            # clean_channel_name(channel) goes to both channel and uploader):
            # "Deep Purple Official" -> "Deep Purple", otherwise the Last.fm
            # cascade misses the noisy channel and the card is left without
            # bio/album/year.
            ch = clean_channel_name(cand.channel or "")
            info = {"title": cand.title, "channel": ch, "uploader": ch,
                    "id": cand.video_id}
            return await asyncio.wait_for(
                self._metadata.resolve(info, cand.video_id),
                timeout=_CARD_META_TIMEOUT,
            )
        except Exception as e:
            log.warning("card meta cascade failed: %s", str(e)[:80])
            return None

    async def _canon_card_artist(self, meta, cand: Candidate) -> None:
        """Soundtrack artist canonicalization with the engine's
        services/artist_canon.canonize_artist, the same call the bot makes
        for cards (bot/handler.py: fresh resolve, early card, cache hits):
        the split may put the film title into the artist slot ("Various
        Artists", "Fight Club (1999)" instead of the real performer). A
        confident answer replaces the artist; an empty one (a regular artist
        takes a fast path without network) changes nothing. None is handled
        as in the engine: None fields and a None card are skipped.
        Never raises, except for task cancellation (CancelledError passes
        through)."""
        if meta is None or cand is None:
            return
        try:
            canon = await canonize_artist(meta.artist, meta.track,
                                          self._metadata)
            if canon:
                meta.artist = canon
        except Exception:
            log.debug("canonize_artist failed %s", cand.video_id)

    async def _card_meta_cached(self, cand: Candidate):
        """Card cascade with the long-lived cache: meta.get_track BEFORE
        Last.fm/iTunes. A hit saves up to 4-5 external calls: MetaOut is
        restored from base and the tracklist is returned with it. A miss
        runs the live cascade; on success (a non-empty base) the result is
        written to the cache, and the EN bio also goes to meta_artist (the
        ru translation is bought separately).

        Returns (MetaOut|None, tracks|None, base|None). tracks is not None
        ONLY on a cache hit, and then the caller skips Last.fm
        album.getInfo. base is the cache-hit dict (it carries
        album_label/album_tracks_total for the card and for the rewrite
        into the same base when the tracklist is collected again) or None on
        the live path.

        Both paths (cache hit and live cascade) run the artist through the
        engine's soundtrack canonicalization (_canon_card_artist); on the
        live path BEFORE the base snapshot, so meta_track stores the already
        canonicalized artist.

        Shareable entities go through the shared cache BEFORE the local one:
        cache is the shared layer (RemoteMetaCache, remote-first
        read-through) or, when the feature is disabled, the local MetaCache.
        plays are product metrics: local-only, never the shared cache. The
        play counter lives in the LOCAL meta_track row (shared.put_track
        writes the local row write-through and does not touch plays;
        bump_plays/top_played stay on the local instance:
        web/app.py::api_stream, web/media.py::cleanup_with_pool).
        """
        cache = self._shared or self._meta
        if cache is None or cand is None:
            meta = await self._card_meta(cand)
            # canonicalization also without the long-lived cache (a test
            # stand): the bot always canonicalizes cards, the cache is just
            # a layer above
            await self._canon_card_artist(meta, cand)
            return meta, None, None
        vid = cand.video_id
        hit = None
        try:
            hit = await cache.get_track(vid)
        except Exception:
            hit = None  # the cache must not break the card
        # the card cache lookup goes to the technical metrics; an entry
        # without base behaves as a miss (live cascade) and counts as one
        metrics.observe_cache("meta_track",
                              "hit" if hit is not None and hit.get("base")
                              else "miss")
        if hit is not None and hit.get("base"):
            meta = _meta_from_base(hit["base"])
            # cache hits are canonicalized too (as the bot does for cached
            # cards): old rows may hold a film title in the artist slot. A
            # regular artist takes a fast path without network, so the cache
            # is not warmed for nothing
            await self._canon_card_artist(meta, cand)
            return meta, hit.get("tracks"), hit["base"]
        meta = await self._card_meta(cand)
        if meta is None:
            return None, None, None  # cascade failure: not cached, the next search retries
        # BEFORE the base snapshot (the canonicalized artist goes to the
        # meta_track cache and to the L2 bio keys; the resolve cache stores
        # the finished card, canonicalized all the more)
        await self._canon_card_artist(meta, cand)
        base = _meta_base(meta)  # before bio localization: this is still the original
        # the card year lives in the candidate (yt-dlp canonical_year), not
        # only in the Last.fm cascade; without this a cache hit loses the
        # card year
        if not base.get("year") and (getattr(cand, "canonical_year", "") or ""):
            base["year"] = cand.canonical_year
        if _meta_base_useful(base):
            try:
                # put through the shared layer: remote + local write-through
                # (base goes to the service, plays do not)
                await cache.put_track(vid, base, None)
            except Exception:
                pass
            artist = base.get("artist") or ""
            bio = base.get("bio") or ""
            if artist and bio and bio_needs_ru(bio):
                try:
                    await cache.put_bio(artist, "en", bio)
                except Exception:
                    pass
        return meta, None, None

    async def _localize_bio(self, meta, lang: str, llm_on: bool = True) -> None:
        """Bio of the card in the site language: ru -> LLM translation of the
        English bio (translate_bio_ru above), en -> as is (the Last.fm wiki
        is English anyway). Changes meta.bio in place BEFORE _card_json,
        which cuts the already translated text by _BIO_MAX_CHARS. Cost
        guards: without an LLM key (a test stand) and on an exhausted daily
        budget the translation is not paid, the card keeps the original bio.
        Client cancellation (CancelledError) passes through: the search is
        cancelled, there is nothing to pay for."""
        bio = (getattr(meta, "bio", "") or "") if meta else ""
        if not bio or lang != "ru" or not llm_on or not self._cfg.bothub_api_key:
            return
        # The artist name and the cache go to the translation as its second
        # cache layer (get_bio 'ru' BEFORE the LLM, put_bio 'ru' after a
        # successful translation). The bio is a shareable entity: with the
        # shared cache enabled the L2 layer is the RemoteMetaCache (get_bio
        # collects {'en','ru'} from two service GETs, put_bio writes per
        # language); None means the local one
        meta.bio = await translate_bio_ru(
            self._bothub, bio,
            artist=(getattr(meta, "artist", "") or "") if meta else "",
            meta=(self._shared or self._meta))

    async def _album_data(self, meta, cand: Candidate,
                          cached: list | None = None,
                          base: dict | None = None) -> tuple[list | None,
                                                             dict | None]:
        """Album tracklist (Last.fm album.getInfo, MetadataService.album_tracks,
        24h cache by artist|album) for the back side of the cover, together
        with the album LABEL and TOTAL TRACK COUNT.

        Sources: the total is len() of the raw album.getInfo response (free,
        the FULL list before the frontend cut to 15); without a tracklist it
        is the track-count from MusicBrainz (_mb_release_info). The label
        comes only from MusicBrainz (Last.fm album.getInfo carries no
        label). Both requests run in parallel, each with its own 3s budget,
        so together they add to the search no more than one album.getInfo.

        Returns (tracks|None, album_info|None). album_info is {"label": str,
        "total": int} with non-empty values (a silent source gives no key,
        two silent sources give None). A cache hit (cached is not None)
        returns album_info from base WITHOUT network: a repeat visit does
        not ask MusicBrainz again when the label is already cached. Never
        raises and never breaks the card: no album, both silent, failure or
        timeout give None, the fields are absent. The list is cut to
        _TRACKS_MAX silently: the panel is small. Client cancellation
        (CancelledError) passes through: the search is cancelled, the
        network is not needed.

        base is the cascade snapshot BEFORE bio localization (on a cache hit,
        the cache dict itself: older album fields survive the rewrite).
        Hygiene: the new fields are written to the cache with ONE put_track
        together with base (in base_json, no schema migration) and only when
        there is something to write."""
        if cached is not None:
            return cached, _album_info_from_base(base or {})
        if self._metadata is None or cand is None:
            return None, None
        artist, album = _card_artist_album(cand, meta)
        if not artist or not album or artist == "Unknown Artist":
            return None, None

        async def _lfm() -> list | None:
            try:
                return await asyncio.wait_for(
                    self._metadata.album_tracks(artist, album),
                    timeout=_TRACKS_TIMEOUT_SEC,
                )
            except Exception as e:
                # silent failures are visible as a warning in the log;
                # outwardly the only sign is the missing field
                log.warning("album tracklist failed (no tracks field): %s",
                            str(e)[:80])
                return None

        raw, (mb_label, mb_total) = await asyncio.gather(
            _lfm(), _mb_release_info(artist, album))
        tracks = None
        if raw:
            # frontend contract: n is the number, t is the title, d is the
            # duration in seconds (may be absent -> null)
            tracks = [{"n": t.get("rank"), "t": t.get("name") or "",
                       "d": t.get("duration")} for t in raw[:_TRACKS_MAX]]
        # total is the full len of the Last.fm response; without a
        # tracklist it is the MusicBrainz track-count, if it knows one
        total = len(raw) if raw else mb_total
        album_info: dict = {}
        if mb_label:
            album_info["label"] = mb_label
        if total:
            album_info["total"] = int(total)
        if tracks is not None or album_info:
            # put through the shared layer (remote base + the local row
            # with the tracklist); shared=None gives a local put
            cache = self._shared or self._meta
            if cache is not None:
                try:
                    b = dict(base) if base else (_meta_base(meta) or
                                                 {"artist": artist,
                                                  "album": album,
                                                  "title": cand.title})
                    # the extra fields travel in base_json WITHOUT a schema
                    # migration (old rows without them are read with
                    # .get()); ONE put for everything (base + label + total)
                    if mb_label:
                        b["album_label"] = mb_label
                    if total:
                        b["album_tracks_total"] = int(total)
                    await cache.put_track(cand.video_id, b, tracks)
                except Exception:
                    pass  # the cache must not break the card
        return tracks, (album_info or None)

    async def _enrich_winner(self, cand: Candidate, lang: str,
                             llm_on: bool = True):
        """Winner card enrichment in one place (search + resolve).

        Metadata cascade (meta.get_track first; a hit means no
        Last.fm/iTunes) -> base snapshot BEFORE localization (the English
        original of the bio is written to the cache) -> bio translation and
        album data (tracklist + label/total track count; from the card cache
        it comes without album.getInfo/MusicBrainz) in parallel. Returns
        (MetaOut|None, tracks|None, album_info|None); never raises (client
        cancellation passes through)."""
        meta, cached_tracks, cached_base = await self._card_meta_cached(cand)
        # Artwork is shareable: when the cascade gave no artwork_url, the
        # shared cache /art is asked before the ytimg default (_card_json /
        # _finalist_json below). A hit saves the file into local static
        # files (a lazy mirror, served instantly) and puts the local path
        # into the card; a service failure or miss gives the ytimg fallback.
        # The artwork must not break the card.
        if self._shared is not None and meta is not None \
                and not ((getattr(meta, "artwork_url", "") or "").strip()):
            try:
                art_artist, art_album = _card_artist_album(cand, meta)
                if art_artist and art_artist != "Unknown Artist":
                    art = await self._shared.get_art(art_artist,
                                                     art_album or None)
                    if art:
                        meta.artwork_url = art
            except Exception:
                pass
        # On a cache hit base is the cache dict itself (it carries
        # album_label/album_tracks_total and keeps them when the tracklist
        # is rewritten), on the live path it is a fresh cascade snapshot
        base = cached_base if cached_base is not None else \
            (_meta_base(meta) if meta is not None else None)
        _, (tracks, album_info) = await asyncio.gather(
            self._localize_bio(meta, lang, llm_on=llm_on),
            self._album_data(meta, cand, cached=cached_tracks, base=base),
        )
        return meta, tracks, album_info

    async def _rerank_from_pool(self, q: str, sid: str, excluded_ids,
                                excl_artists, raw_titles,
                                trace, exhausted: bool):
        """Refine seam: the session's live pool minus the exclusions goes to the
        engine's rerank_pool (one LLM#2 call, no LLM#1 and no yt search). None
        means a fallback to the full search: no pool stored, TTL expired, fewer
        than three candidates left after the exclusions, or a silent ranker.

        Exclusions are subtracted by the same gates that cut a fresh engine
        harvest: video_id, artist by _ref_key (channel minus " - Topic"),
        title by channel-independent keys (_pool_title_keys). reference is
        None: a web refinement has no reference track. The bot (handler.py)
        builds a combined description from the free text of the refinement;
        on the web the refinement is only the exclusions, and the rank prompt
        sees the pool anyway. The budget is passed as in the full search:
        bothub, or NoBudget when exhausted."""
        entry = _refine_pools.get(sid)
        if entry is None:
            return None
        # by index, not by unpacking: the store also carries older short records
        pool_dicts, ts, intent = entry[0], entry[1], entry[2]
        if time.time() - ts >= _refine_pool_ttl():
            del _refine_pools[sid]  # lazy: a read cleans up too
            return None
        banned_titles = set()
        for t in (raw_titles or []):
            banned_titles |= _pool_title_keys(t)
        banned_titles.discard("")
        kept = []
        for d in pool_dicts:
            if excluded_ids and d.get("video_id") in excluded_ids:
                continue
            if excl_artists and _ref_key(
                    (d.get("channel") or "").removesuffix(" - Topic")) in excl_artists:
                continue
            if banned_titles and (_pool_title_keys(d.get("title") or "")
                                  & banned_titles):
                continue
            kept.append(_pool_cand(d))
        if len(kept) < 3:
            log.info("refine pool: %d candidate(s) after exclusions, "
                     "full search", len(kept))
            return None
        out = await rerank_pool(
            q, self._no_llm if exhausted else self._bothub, kept,
            excluded_ids=excluded_ids, reference=None, intent=intent,
            trace=trace)
        if out is None or not out.candidates:
            return None
        log.info("refine pool: reranked %d candidate(s), no discovery",
                 len(out.candidates))
        return out

    async def _sim_from_pool(self, sid: str, sim_ref_artist: str,
                             excluded, lang: str) -> dict | None:
        """Instant "Find similar" path (mirror of bot/handler.py::
        _try_sim_from_pool): the same reference inside the pool window plus
        candidates not shown yet -> the FIRST unshown candidate of the pool,
        without LLM#1, yt search or ranker (2-3 s of card enrichment instead
        of a 25-38 s full search). Window = WEB_REFINE_POOL_TTL_SEC (default
        900 s, the bot's _SIM_REUSE_WINDOW). The reference is compared by
        _ref_key of the artist, as in the bot: prev_ref is normalized too.
        None = miss (no pool stored, TTL expired, another reference, an old
        record without a reference, empty after the exclusions) = an honest
        full search by the caller; not an error and not logged.

        The card is built by the regular winner enrichment
        _enrich_winner/_card_json (cache cascade); finalists and reasoning
        are not invented: only a real search has that material. Confidence
        is not stored in the pool (the bot keeps it in its store) -> an
        honest 'medium'. intent and reference come from the pool: the front
        end continues the "Find similar" run with the same reference. No
        Langfuse trace, as in the bot: without LLM stages there is nothing
        to trace."""
        entry = _refine_pools.get(sid)
        if entry is None or len(entry) < 4:
            return None  # no pool, or an old record without a reference
        if time.time() - entry[1] >= _refine_pool_ttl():
            del _refine_pools[sid]  # lazy: a read cleans up too, like the refine seam
            return None
        key = _ref_key(sim_ref_artist)
        if not key or entry[3] != key:
            return None  # "Find similar" for another reference: a real search is needed
        shown = set(excluded or ())
        # The ranker's tail moved these to the end by POSITION, not by score
        # (the reference and the live version keep a high score), so they are
        # never served as "next": the reference never, a live version only
        # when no studio records are left. Store records without the marks
        # read as ordinary ones.
        left = [d for d in entry[0]
                if (d.get("video_id") or "").strip()
                and d["video_id"] not in shown
                and not d.get("ref_banned")]
        studio = [d for d in left if not d.get("live_demoted")]
        nxt = studio[0] if studio else (left[0] if left else None)
        if nxt is None:
            return None  # pool exhausted: the next neighbour needs a full search
        cand = _pool_cand(nxt)
        # Daily budget: the answer is free (this path runs before the incr
        # in search and burns no slot), but the counter is read for the bio
        # translation guard: on an exhausted budget the LLM translation is
        # not paid for (llm_on = not exhausted, as in the full path). A
        # counter failure does not break the path.
        llm_on = True
        if self._usage is not None and self._budget > 0:
            try:
                llm_on = await self._usage.searches_today() < self._budget
            except Exception:
                llm_on = True
        t0 = time.perf_counter()
        card_meta, tracks, album_info = await self._enrich_winner(
            cand, lang, llm_on=llm_on)
        resp = {
            "status": "ok",
            "confidence": "medium",
            "intent": entry[2] or "similar",
            "question": "",
            "card": _card_json(cand, card_meta, tracks, album_info),
            "picks": [],
            "took_ms": 0,  # set by app.py from the measured request time
            "sim_pool": True,
        }
        if len(entry) > 4 and entry[4]:
            resp["reference"] = dict(entry[4])  # the front end continues the run
        # The latency of the instant path must reach the similar histogram
        # next to the full similar searches, otherwise the saving stays invisible
        metrics.observe_search_latency(
            "similar", (time.perf_counter() - t0) * 1000.0)
        metrics.observe_sim_pool_hit()
        log.info("sim pool hit: ref=%r -> next %r (exclude=%d)",
                 sim_ref_artist[:40], (cand.title or "")[:40], len(shown))
        return resp

    async def _dice_from_pool(self, prompt: int, excluded, lang: str,
                              on_track=None) -> dict | None:
        """The "Surprise me" die from the ready list (web/dice_pool.py): a
        random unshown track of the same phrase -> a card built by the
        regular winner enrichment. No LLM#1, YouTube search, top-5 enrichment
        or LLM#2: the card takes as long as the metadata cache.

        There is no personal history: what was shown arrives in the excluded
        parameter from the browser. None = the phrase or the language has no
        tracks, then the caller runs a regular full search of the phrase.

        Like the instant "Find similar": finalists and reasoning are not
        invented, confidence is an honest 'medium', the daily budget slot is
        not burnt (the path runs before the incr in search), there is no
        trace. on_track reaches the front end BEFORE the card, so the audio
        loads while the card is being built."""
        from web import dice_pool
        track = dice_pool.dice_pick(prompt, lang, excluded or ())
        if track is None:
            return None
        cand = _pool_cand(track)
        # names from the release: the card does not depend on how the video is titled
        cand.canonical_artist = track.get("artist") or ""
        cand.canonical_track = track.get("track") or ""
        llm_on = True
        if self._usage is not None and self._budget > 0:
            try:
                llm_on = await self._usage.searches_today() < self._budget
            except Exception:
                llm_on = True
        t0 = time.perf_counter()
        if on_track is not None:
            try:
                await on_track(cand.video_id, cand.title)
            except Exception:
                pass  # a subscriber must not break the answer
        card_meta, tracks, album_info = await self._enrich_winner(
            cand, lang, llm_on=llm_on)
        resp = {
            "status": "ok",
            "confidence": "medium",
            "intent": "surprise",
            "question": "",
            "card": _card_json(cand, card_meta, tracks, album_info),
            "picks": [],
            "took_ms": 0,  # set by app.py from the measured request time
            "dice_pool": True,
            "dice_prompt": int(prompt),
        }
        metrics.observe_search_latency(
            "surprise", (time.perf_counter() - t0) * 1000.0)
        metrics.observe_dice_pool_hit()
        log.info("dice pool: prompt=%d lang=%s -> %r (exclude=%d)",
                 int(prompt), lang, (cand.title or "")[:40],
                 len(excluded or ()))
        return resp

    async def search(self, q: str, context: str = "", exclude: str = "",
                     excluded_artist: str = "", excluded_title: str = "",
                     restart_streak=0, on_progress=None, session_id: str = "",
                     on_trace=None, on_track=None, lang: str = "ru",
                     on_candidates=None, refine: bool = False,
                     sim_ref_artist: str = "",
                     dice_prompt: int = 0) -> dict:
        """q -> the JSON contract (took_ms is set by the caller).

        dice_prompt: number of the "Surprise me" die phrase (1..N as listed
        on the front end; garbage -> 0 = off). A phrase that has tracks in
        web/dice_pool.py is served from the ready list without the engine; a
        phrase without tracks = a regular full search of the text q.

        lang: card language (ru -> the bio is translated); error strings are
        localized by web/app.py, the engine itself is multilingual.
        context: the previous request text -> engine context.
        exclude: "vid1,vid2" -> the set for excluded_ids (do not return what
        was rejected).
        excluded_artist / excluded_title: the "Nope" chain by artist and
        title of the rejected cards, strings of the form "name|name";
        parsing and limits live in _parse_excluded. Artists are normalized
        by _ref_key (the form the engine compares, as the bot does in
        handler.py: channel minus " - Topic", then the key); titles go to
        the engine raw: it builds channel-independent keys itself
        (_title_keys) and catches the same song from other channels.
        Garbage is ignored silently (empty items are dropped, the excess is
        cut), there is no 400 here.
        restart_streak: the number of consecutive "Nope" answers (int 0..5,
        garbage -> 0; _parse_restart_streak): the engine's restart ladder,
        a double "Nope" changes the neighbour window instead of rerunning
        the same pool.
        refine: a "Nope" refinement runs one LLM#2 (rerank_pool) over the
        pool saved by the previous successful search of this session
        instead of a full search. The exclusions are subtracted from the
        pool BEFORE the ranking; no pool stored / TTL expired / fewer than
        three left / a silent ranker / a failure = a silent fallback to the
        full search. The extra answer is regular too: _enrich_winner and
        build_response are shared by both paths.
        sim_ref_artist (reference.artist of the previous ok answer): the
        instant "Find similar" path from the pool, _sim_from_pool, at the
        top of the method, before the repeat cache and before the engine
        call. The reference is compared by artist (the bot compares the
        artist in _try_sim_from_pool); any mismatch = a regular full
        search, not an error.
        on_progress(stage, text): async callback of engine stages (SSE
        endpoint); stage text leaves only through it.
        on_track(video_id, title): async callback of the "best picked"
        moment: fires BEFORE the card enrichment (the seconds while
        Last.fm/iTunes collect the metadata), so that the SSE endpoint
        sends the track event and the audio starts loading without waiting
        for the finished card. Only for an answer with a winner card.
        on_candidates(cands): async callback of the live candidate queue:
        batches [{v, t, a, art}, ...] as they appear, one per finished
        YouTube query and one ranked top after LLM#2 (the winner first).
        Set only for a live search (SSE endpoint); cache hits and the
        resolve path get no queue. The callback must not break the search:
        any of its failures are swallowed.
        on_trace(trace): sync callback with the Langfuse trace right after
        it is created: the SSE endpoint keeps the reference and, when the
        client cancels the search, closes the trace with the "cancelled"
        decision BEFORE task.cancel().

        Daily budget: when it is exhausted the answer status does NOT
        change: the LLM is replaced by a stub (the engine degrades to
        degraded by itself), "budget_exhausted": true is added to the JSON,
        and the stage subscriber gets the text about the pause of the AI
        part.
        """
        excluded = {v.strip() for v in (exclude or "").split(",") if v.strip()} or None
        ctx = [_context_item(context.strip())] if (context or "").strip() else None
        # Artists of the rejected cards -> a set of _ref_key keys
        # (empty keys like "!!!" are dropped); None/empty = parameter absent
        excl_artists = None
        raw_artists = _parse_excluded(excluded_artist)
        if raw_artists:
            keys = {_ref_key(a.removesuffix(" - Topic")) for a in raw_artists}
            excl_artists = {k for k in keys if k} or None
        # titles go raw (normalized by the engine, _title_keys), but as a
        # set: the search_candidates signature contract is set[str]|None
        raw_titles = _parse_excluded(excluded_title)
        excl_titles = set(raw_titles) if raw_titles else None
        streak = _parse_restart_streak(restart_streak)

        # Instant "Find similar" from the pool (mirror of the bot's
        # _try_sim_from_pool): the same reference inside the
        # WEB_REFINE_POOL_TTL_SEC window + unshown candidates in the pool
        # -> the next candidate WITHOUT an engine call (2-3 s of enrichment
        # instead of a 25-38 s search). Placed at the very top: the repeat
        # cache skips such requests (app.py routes around it when
        # sim_ref_artist is not empty), the daily budget slot is not burnt
        # (the answer is free), and the refine seam and the engine below do
        # not run. Any mismatch inside _sim_from_pool silently gives None,
        # then a regular full search follows; not an error and not logged.
        sim_artist = (sim_ref_artist or "").strip()
        if sim_artist and session_id:
            resp = await self._sim_from_pool(session_id, sim_artist,
                                             excluded, lang)
            if resp is not None:
                return resp

        # The "Surprise me" die: the ready list by phrase, without the
        # engine and without the model. Same place as the instant "Find
        # similar": before the daily budget slot and before the engine. A
        # phrase without tracks -> a regular full search below.
        try:
            dice_prompt = int(dice_prompt or 0)
        except (TypeError, ValueError):
            dice_prompt = 0
        if dice_prompt > 0:
            resp = await self._dice_from_pool(dice_prompt, excluded, lang,
                                              on_track)
            if resp is not None:
                return resp

        # Daily web budget (UTC day, like usage in the engine). incr comes
        # first, so concurrent searches cannot overspend the ceiling. A
        # counter failure does not block the search (analytics must not
        # bring the site down).
        exhausted = False
        if self._usage is not None and self._budget > 0:
            try:
                if await self._usage.searches_today() >= self._budget:
                    exhausted = True
                else:
                    await self._usage.incr_searches()
            except Exception:
                log.warning("web budget check failed — search runs uncapped",
                            exc_info=True)

        async def _on_progress(stage: str, text: str) -> None:
            # Stages go to the log; the text is not exposed (query privacy)
            # except through an explicit on_progress subscription (SSE).
            log.debug("web search stage=%s", stage)
            if on_progress is not None:
                try:
                    await on_progress(stage, text)
                except Exception:
                    pass  # a subscriber failure must not break the search

        if exhausted and on_progress is not None:
            # the pause stage goes before the search starts, so the front end shows it first
            try:
                await on_progress("budget", BUDGET_PAUSED_TEXT)
            except Exception:
                pass

        # tracing is switched on once: the web keys (dev project) win,
        # otherwise the base ones; the site environment is always development
        _tracing.init(
            _os.getenv("WEB_LANGFUSE_PUBLIC_KEY") or self._cfg.langfuse_public_key,
            _os.getenv("WEB_LANGFUSE_SECRET_KEY") or self._cfg.langfuse_secret_key,
            self._cfg.langfuse_host, environment=os.getenv("WEB_ENV", "development"))

        # Langfuse: one web search = one trace (as in the bot), the web tag
        # tells it from bot traces; user = the web session id (msm_sid)
        trace = SearchTrace(uuid4().hex,
                            f"web-{session_id[:12]}" if session_id else "web-anon",
                            None, q)
        trace.tag(["web"])
        if on_trace is not None:
            try:
                on_trace(trace)
            except Exception:
                pass  # a trace subscriber failure must not break the search
        # Live candidate queue: the sink is visible only to the chain of THIS
        # search; the search_metadata wrapper matches tasks, engine side
        # searches (probe in create_task) get no queue. emit never raises.
        sink_token = None
        if on_candidates is not None:
            async def _cand_sink(cands: list) -> None:
                try:
                    await on_candidates(cands)
                except asyncio.CancelledError:
                    raise  # search cancellation passes through
                except Exception:
                    pass  # a queue subscriber failure does not break the search
            sink_token = _CAND_SINK.set((asyncio.current_task(), _cand_sink))
        # New engine fields are passed ONLY when set: None/0 are the defaults
        # of the search_candidates signature, and test mocks with the old
        # signature keep working. The name is engine_kwargs, not refine:
        # refine here is already the boolean refinement flag.
        engine_kwargs: dict = {}
        if excl_artists:
            engine_kwargs["excluded_artists"] = excl_artists
        if excl_titles:
            engine_kwargs["excluded_titles"] = excl_titles
        if streak:
            engine_kwargs["restart_streak"] = streak
        # refine=True with a live session pool goes to rerank_pool (one
        # LLM#2, no LLM#1/yt search). A refusal of any kind = None and an
        # honest full search below; CancelledError is not swallowed: the
        # client's cancellation must reach the caller, as in the full path.
        out = None
        if refine and session_id:
            try:
                out = await self._rerank_from_pool(
                    q, session_id, excluded, excl_artists, raw_titles,
                    trace, exhausted)
            except asyncio.CancelledError:
                trace.finish(output={"decision": "cancelled"})
                raise
            except Exception as e:
                log.warning("refine rerank failed, full search: %s",
                            str(e)[:80])
                out = None
        if out is None:
            try:
                out = await search_candidates(
                    q, self._no_llm if exhausted else self._bothub,
                    context=ctx,
                    excluded_ids=excluded,
                    on_progress=_on_progress,
                    metadata_svc=self._metadata,
                    trace=trace,
                    **engine_kwargs,
                )
            except asyncio.CancelledError:
                # the search was cancelled by the caller (the client left the
                # SSE stream): the ladder slot is already spent; the honest
                # trace decision is cancelled
                trace.finish(output={"decision": "cancelled"})
                raise
            except Exception:
                trace.finish(output={"decision": "error"})
                raise
            finally:
                if sink_token is not None:
                    _CAND_SINK.reset(sink_token)
            # The refine pool is written ONLY by a full search (rerank
            # reorders the same pool and loses the canonical fields);
            # unsuccessful outcomes (clarify/blocked/degraded, empty list)
            # leave no pool. The store cleans itself (lazy cleanup in save).
            if session_id and out.candidates and not out.need_clarify \
                    and not out.block and not out.degraded:
                _refine_pool_save(session_id, out)

        # final queue batch: the ranked top right after LLM#2, BEFORE the
        # card enrichment (the winner first; the front end puts its cover
        # in the centre when result arrives). A subscriber failure does not
        # break the search.
        if on_candidates is not None:
            ranked = _ranked_cands(out)
            if ranked:
                try:
                    await on_candidates(ranked)
                except Exception:
                    pass
        card_meta = None
        tracks = None
        album_info = None  # label / total tracks (no card -> None)
        if not out.need_clarify and not out.block and not out.degraded \
                and 0 <= out.best_index < len(out.candidates):
            # "best picked": reported BEFORE the enrichment: on the track
            # event the front end warms the /api/stream buffer and the track
            # starts playing while the card is still being built. A
            # subscriber failure does not break the search.
            best = out.candidates[out.best_index]
            if on_track is not None:
                try:
                    await on_track(best.video_id, best.title)
                except Exception:
                    pass
            # the winner's bio goes to the site language; on an exhausted
            # budget the translation is not paid for (usually there is no
            # card then either: degraded; the guard covers a change of the
            # engine behaviour). The album track list is collected IN
            # PARALLEL with the bio translation (its own timeout
            # _TRACKS_TIMEOUT_SEC), so the search budget does not grow; the
            # cascade and the track list try the long-lived cache first;
            # the enrichment also brings the album label and track count.
            # the bio needs no translation when the card carries the stub line
            reaction = bool(out.signals.get("injection"))
            card_meta, tracks, album_info = await self._enrich_winner(
                best, lang, llm_on=not exhausted and not reaction)
        resp = build_response(out, card_meta, tracks=tracks,
                              album_info=album_info)
        if exhausted:
            resp["budget_exhausted"] = True
        trace.finish(output={"decision": resp.get("status"),
                             "intent": resp.get("intent"),
                             "confidence": resp.get("confidence")})
        return resp

    async def resolve(self, video_id: str, q: str = "", session_id: str = "",
                      lang: str = "ru") -> dict:
        """video_id -> track card: a click on a pick from the pick list.

        No LLM at all: a yt-dlp extract without downloading (the same
        MediaService as in web/facts.py::resolve_track_context) plus the
        metadata cascade for artist/album/year/bio/artwork. The card shape
        is 1-to-1 the card of the /api/search answer: the same _card_json
        builds it.

        q is the user's original request (trace and analytics only, the
        search by it is not restarted). Raises ResolveTrackError when the
        track cannot be opened: the /api/resolve endpoint answers 502.
        """
        # tracing is switched on once, as in search()
        _tracing.init(
            _os.getenv("WEB_LANGFUSE_PUBLIC_KEY") or self._cfg.langfuse_public_key,
            _os.getenv("WEB_LANGFUSE_SECRET_KEY") or self._cfg.langfuse_secret_key,
            self._cfg.langfuse_host, environment=os.getenv("WEB_ENV", "development"))
        # Langfuse: the trace of the pick from the list; user = web session, description = q
        trace = SearchTrace(uuid4().hex,
                            f"web-{session_id[:12]}" if session_id else "web-anon",
                            None, q, name="resolve")
        trace.tag(["web", "resolve"])
        try:
            url = f"https://www.youtube.com/watch?v={video_id}"
            info = await web_facts._get_media_svc(self._cfg).extract_url_meta(url)
            if not info:
                raise ResolveTrackError(f"extract empty for {video_id}")
            # extract_url_meta gives no views/score, and the card honestly has
            # none: 0 (the score makes no sense for a pick from a list, it is
            # not a ranking)
            cand = Candidate(
                video_id=info.get("video_id") or video_id,
                title=(info.get("title") or "").strip(),
                channel=(info.get("channel") or "").strip(),
                duration=int(info.get("duration") or 0),
                views=0,
                score=0.0,
                source=(info.get("extractor") or "youtube"),
            )
            # the same cascade with the _CARD_META_TIMEOUT as for the search
            # winner card: artist/album/year/bio/artwork; the bio goes to the
            # site language, the translation happens before the resolve_cache
            # (web/app.py), so the cache holds the localized card. The album
            # track list is collected in parallel with the bio translation,
            # also before the cache. All enrichment is one _enrich_winner call
            # (first a probe of the long-lived meta.get_track, then the live
            # cascade); it also brings the album label and track count into
            # the card.
            # the bio needs no translation when the daily search budget is
            # exhausted (the same rule as for the search); opening a card does
            # not count against the budget
            llm_on = True
            if self._usage is not None and self._budget > 0:
                try:
                    llm_on = await self._usage.searches_today() < self._budget
                except Exception:
                    llm_on = True
            meta, tracks, album_info = await self._enrich_winner(cand, lang,
                                                                 llm_on=llm_on)
            card = _card_json(cand, meta, tracks, album_info)
        except asyncio.CancelledError:
            trace.finish(output={"decision": "error"})
            raise
        except Exception:
            trace.finish(output={"decision": "error"})
            raise
        trace.finish(output={"decision": "ok"})
        return card
