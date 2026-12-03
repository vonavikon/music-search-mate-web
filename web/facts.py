"""Fact layer of the site: a "fun fact about the track".

The web counterpart of the Telegram bot's fact button. The order follows the
bot:
  - track context comes from file_cache (services/store.get_cached_file),
    then from the 30-day fact cache (services/store.get_fact/save_fact, key
    artist+track+lang); a cache hit is free and checks no limits; only after
    that come the limits and the sonar call;
  - the sonar request itself is sonar_track_fact below.

The bot module imports the telegram package at module level and would pull
the whole Telegram layer into the web process, so the prompt logic is copied
here verbatim and must stay identical to the bot's _sonar_track_fact. The
cache and the context reuse the public functions of services/store.py and
services/metadata.py without changing them: the same database file as the
bot's means one shared fact cache for the bot and the site.
"""
import logging
import re

from config import Config
from services.llm_search import injection_hit
from services.media import MediaService
from services.metadata import MetadataService
from services.store import get_cached_file, get_fact, save_fact

log = logging.getLogger("web.facts")

# Copy of the bot's _strip_md: sonar and Last.fm return markdown noise (**) and
# citation footnotes like [1] or [note 2], which only clutter the web answer as
# they do in Telegram. The cache stores the fact raw (as for the bot); it is
# cleaned on output.
_STRIP_MD_RE_1 = re.compile(r'\*{1,2}|_{1,2}|`{1,3}')
_STRIP_MD_RE_2 = re.compile(r'\[\d{1,2}\]|\[note \d+\]|\[citation needed\]')


def strip_md(text: str) -> str:
    """Strip markdown noise and footnotes from a sonar answer; copy of the bot's _strip_md."""
    t = _STRIP_MD_RE_1.sub("", str(text or ""))
    t = _STRIP_MD_RE_2.sub("", t)
    return t.strip()

# A YouTube video_id is exactly 11 characters of [A-Za-z0-9_-]; for other
# sources (SoundCloud/Bandcamp ids are numeric) yt-dlp URL extraction does not
# apply.
_YT_VID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

# Verbatim copy of the bot's _sonar_track_fact prompt: never change it alone
# (the texts of the two channels move together).
_SONAR_TRACK_FACT_SYSTEM = (
    "Ты музыкальный справочник. Найди в интернете ОДИН интересный факт "
    "о создании, записи, истории или культурном влиянии ИМЕННО ЭТОГО трека "
    "или альбома (не биографию исполнителя). Ответь на {lang_name} "
    "двумя-тремя предложениями. Без вступлений. "
    "Если факт найти нельзя - верни пустую строку."
)

# Track context by video_id must not take longer than the fact itself: the
# yt-dlp extraction plus the Last.fm cascade mostly takes 2-5 s, the tail is
# cut off.
FACT_CONTEXT_TIMEOUT_SEC = 15.0

_media_svc: MediaService | None = None  # one per process (it holds the download semaphore)


def _get_media_svc(cfg: Config) -> MediaService:
    """The engine's MediaService (yt-dlp without downloads): lazy module singleton."""
    global _media_svc
    if _media_svc is None:
        _media_svc = MediaService(cfg.max_concurrent_downloads)
    return _media_svc


async def cached_track_context(video_id: str) -> dict | None:
    """Cheap layer of the fact context: the bot's file_cache (the same shared
    database, no network and no subprocesses).

    None means the video is not there and the cascade is needed.
    """
    vid = (video_id or "").strip()
    if not vid:
        return None
    try:
        row = await get_cached_file(vid)
    except Exception:
        # no table or database (web without the bot) is no reason to drop the fact
        row = None
    if row and (row.get("artist") or "").strip() and (row.get("track") or "").strip():
        return {"artist": row["artist"].strip(),
                "track": row["track"].strip(),
                "album": (row.get("album") or "").strip(),
                "year": (row.get("year") or "").strip()}
    return None


async def resolve_track_context(cfg: Config, metadata: MetadataService | None,
                                video_id: str) -> dict | None:
    """artist/track/album/year by video_id: the context of the fact layer.

    Same order as the bot's fact button: first the engine's file_cache
    (get_cached_file: the bot downloaded the video, the canonical fields are
    already there); on a miss, the same cascade as the site card:
    extract_url_meta (yt-dlp without downloading) -> MetadataService.resolve
    (yt-dlp info -> Last.fm -> iTunes). None means no context (the fact is
    then requested by q itself).
    """
    cheap = await cached_track_context(video_id)
    if cheap:
        return cheap
    vid = (video_id or "").strip()
    if not vid:
        return None
    # 2) the card cascade: YouTube ids only (see _YT_VID_RE).
    if metadata is None or not _YT_VID_RE.match(vid):
        return None
    try:
        url = f"https://www.youtube.com/watch?v={vid}"
        info = await _get_media_svc(cfg).extract_url_meta(url)
        if not info:
            return None
        meta = await metadata.resolve(
            {"channel": info.get("channel") or "",
             "title": info.get("title") or ""}, vid)
    except Exception as e:
        log.warning("fact context cascade failed %s: %s", vid, str(e)[:80])
        return None
    artist = (getattr(meta, "artist", "") or "").strip()
    track = (getattr(meta, "track", "") or "").strip()
    if not artist or artist == "Unknown Artist" or not track:
        return None
    return {"artist": artist, "track": track,
            "album": (getattr(meta, "album", "") or "").strip(),
            "year": (getattr(meta, "year", "") or "").strip()}


async def get_cached_fact(artist: str, track: str, lang: str) -> str | None:
    """The bot's fact cache (30 days, services/store.get_fact), keyed by
    (artist, track, lang). A thin wrapper kept as the test replacement point.
    """
    return await get_fact(artist, track, lang)


async def save_cached_fact(artist: str, track: str, lang: str, fact: str) -> None:
    """Write into the fact cache shared with the bot (services/store.save_fact)."""
    await save_fact(artist, track, lang, fact)


async def sonar_track_fact(bothub, artist: str, track: str, album: str = "",
                           year: str = "", lang: str = "ru", trace=None) -> str:
    """Track fact via Perplexity sonar (bothub): a copy of the bot's
    _sonar_track_fact that differs only in where the parameters come from: the
    client is passed directly instead of the Telegram context, and the lang
    parameter replaces get_user_lang. The original's 24-hour in-memory cache is
    not needed (the shared 30-day store.facts cache covers both the bot and
    the site).

    An empty artist means no context by video_id: then track is the user's
    query (q) itself, and sonar gets it as is (without "artist - "). An empty
    answer means there is no fact (an honest degradation, nothing is blocked).
    """
    if not bothub or not bothub.sonar_enabled:
        return ""
    artist = (artist or "").strip()
    track = (track or "").strip()
    if not (artist or track):
        return ""
    # An empty artist means track is the query itself. An injection attempt (a
    # reaction stub) does not go to sonar: the provider would answer it with its
    # own refusal, and the site would show that refusal as a fact. No fact, no
    # model call.
    if not artist and injection_hit(track):
        return ""
    # verbatim from the original (except where lang comes from)
    lang_name = {"ru": "русском", "en": "English"}.get(lang, "русском")
    ctx = f" (альбом: {album})" if album else ""
    y = f", {year}" if year else ""
    subject = f"{artist} - {track}{y}{ctx}" if artist else track
    # Langfuse: the sonar span inside the passed trace (app.py sets name="fact")
    sp = trace.span("sonar", input={"subject": subject, "lang": lang}) if trace else None
    try:
        out = await bothub.chat_text(
            _SONAR_TRACK_FACT_SYSTEM.format(lang_name=lang_name),
            subject, max_tokens=300, model=bothub._sonar_model)
    finally:
        if sp:
            sp.finish(output={"len": len(out or "")})
    # the bot accepts only a meaningful answer (over 10 characters), otherwise there is no fact
    return out if out and len(out) > 10 else ""
