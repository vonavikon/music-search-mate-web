"""Audio, video and thumbnail downloads via a yt-dlp subprocess.

Data flow steps 6-7. A semaphore caps concurrent downloads; a TTL cleanup
keeps the temp directory from filling the disk (a lesson from an earlier
project where temp files did exactly that). URL fast path: extract_url_meta
plus download_audio(url) handles links without touching the LLM.
"""
import asyncio
import contextlib
import json
import logging
import math
import os
import re
import shutil
import signal
import sys
import tempfile
import time
from collections.abc import AsyncIterator
from pathlib import Path
from config import TEMP_DIR
from services.observability import CircuitBreaker, emit_external, emit_gauge

_log = logging.getLogger("bot.media")


# yt-dlp counters: share of successful downloads in production. Process-local
# (single-process bot), reset on restart. Error % is visible from the ok/fail pair in logs.
_YTDLP_OK = 0
_YTDLP_FAIL = 0

# Deterministic binary: the interpreter's own environment (venv) ships the
# pinned yt-dlp. A stale yt-dlp earlier in PATH silently broke the EJS
# challenge solver -> storyboards-only formats.
_YTDLP_BIN = str(Path(sys.executable).parent / "yt-dlp")
if not Path(_YTDLP_BIN).is_file():
    _YTDLP_BIN = "yt-dlp"


# Video quality: the handler's quality picker always passes the user's explicit
# height (240-1440); this default only backs a malformed callback payload.
# Kept as a module constant rather than a config field: it is a safety
# net for a malformed callback, not a user-facing setting.
_DEFAULT_VIDEO_QUALITY = "360"

# Heights with the compact height-capped selectors (the picker's 240-480
# buttons). Higher picks ("best", 720/1080/1440) keep the legacy cascade.
_VIDEO_COMPACT_MAX_HEIGHT = 480

# Step-down chain when a merged file still exceeds the size guard (~96% of the
# --max-filesize limit, 48MB of the 50MB Bot API cap): re-fetching one step
# lower is cheaper than an upload Telegram will reject.
_VIDEO_FALLBACK_CHAIN = ("best", "480", "360", "240")

# Audio profiles of the downloader: (yt-dlp format selector, container, encode
# quality, nominal kbps for the size estimate).
#
# Every profile takes a ready AAC first (YouTube serves it as itag 140): for
# "m4a", what every track gets, that is the whole job, the stream is copied
# and no encoder runs. Measured on the prod host for a 51-minute mix: 17 s
# and 50 MB, against 305 s and 146 MB for the old top-audio re-encode to AAC
# at max VBR (a 376 kbps file out of a 130 kbps stream). The MP3 profiles
# encode that same AAC: decoding it costs 2.5 times less than the Opus stream
# (192 s against 240 s for the mix). When the source has no ready AAC the
# selector falls back to the top audio.
# "mp3-<kbps>": re-encoded to MP3 at a fixed bitrate (libmp3lame; libshine is
# only about a quarter faster and clearly worse below 192k).
AUDIO_PROFILES: dict[str, tuple[str, str, str, int]] = {
    "m4a":     ("bestaudio[ext=m4a]/bestaudio", "m4a", "", 129),
    "mp3-320": ("bestaudio[ext=m4a]/bestaudio", "mp3", "320K", 320),
    "mp3-192": ("bestaudio[ext=m4a]/bestaudio", "mp3", "192K", 192),
    "mp3-128": ("bestaudio[ext=m4a]/bestaudio", "mp3", "128K", 128),
    "mp3-64":  ("bestaudio[ext=m4a]/bestaudio", "mp3", "64K",   64),
    "mp3-32":  ("bestaudio[ext=m4a]/bestaudio", "mp3", "32K",   32),
}
# A failed convert is retried once with this profile: the old pair (m4a fails
# -> mp3 320K) and, for an mp3 profile, the m4a path.
_AUDIO_PROFILE_FALLBACK = {"m4a": "mp3-320", **{p: "m4a" for p in AUDIO_PROFILES if p != "m4a"}}
# Containers yt-dlp may leave behind for a "bestaudio" pick
_AUDIO_EXTS = (".m4a", ".mp3", ".webm", ".opus", ".ogg", ".aac", ".flac", ".wav")
_MP3_ENCODER = "libmp3lame"
_FFMPEG_OUT_TIME_RE = re.compile(rb"out_time=(\d+):(\d+):(\d+(?:\.\d+)?)")


# The splitter (a long file cut into its tracks on the pauses). A gap between
# two tracks has a core of true silence, and around the core it reaches out
# through the quiet tail of the fade. The loudness of the sound is read as
# the RMS level of every 100 ms. One absolute threshold does not do (measured
# on real recordings, 14.12): the gaps of a studio album of 1959 hold from
# half a second to 1.6 s of digital silence after a fade, while the quiet
# passages of a continuous mix are music at -30..-40 dB without a core, and
# its hard edits hold under half a second of silence. A mix has no gaps then,
# and the splitter says so instead of inventing a boundary.
_GAP_CORE_DB = -70.0    # under this a frame is true silence
_GAP_CORE_SEC = 0.5     # a core lasts at least this long
_GAP_TAIL_DB = -50.0    # the gap reaches out from its core through frames this quiet
_GAP_BLIP_SEC = 0.3     # a click inside a gap is stepped over
_ENV_RATE = 8000        # the envelope: the sound at 8 kHz...
_ENV_FRAME = 800        # ...in frames of 800 samples, 100 ms each
_ENV_DT = _ENV_FRAME / _ENV_RATE
_ENV_KEY = "lavfi.astats.Overall.RMS_level"
_ENV_LEVEL_RE = re.compile(r"=\s*(-?\d+(?:\.\d+)?|-inf|nan)")
# A piece shorter than this is glued to its neighbour (a count-in, a stray
# knock between tracks); the leading pause is cut off whole, so is the
# trailing one.
_SPLIT_MIN_PART_SEC = 20.0
_LEAD_SILENCE_SEC = 1.0   # a pause starting within this of 0: the head of the file
_TAIL_SILENCE_SEC = 0.5   # a pause ending within this of the end: the tail
_CUT_TIMEOUT = 120  # a copy of one piece: seconds even for hours of sound


def parse_envelope(text: str) -> list[float]:
    """The loudness envelope from what ffmpeg logged: ametadata prints every
    frame at the info level, one line per 100 ms of the kind
    [Parsed_ametadata_2 @ 0x5...] lavfi.astats.Overall.RMS_level=-23.4
    Digital silence (-inf) is -120, so is nan; a value that cannot be read is
    0, loud: a line dropped here would move every later frame, and a loud
    frame can never make a gap."""
    out = []
    for line in (text or "").splitlines():
        at = line.find(_ENV_KEY + "=")
        if at < 0:
            continue
        m = _ENV_LEVEL_RE.match(line, at + len(_ENV_KEY))
        try:
            out.append(-120.0 if m and m.group(1) in ("-inf", "nan") else float(m.group(1)) if m else 0.0)
        except ValueError:
            out.append(0.0)
    return out


def _reach(quiet: list, i: int, step: int, max_blip: int) -> int:
    """From the edge of a core outwards through the quiet frames. An
    excursion of more than max_blip loud frames ends the gap at the last
    quiet one. Returns the first frame of the gap going left (step -1) and
    the frame after the last one going right (step 1)."""
    last = i
    excursion = 0
    pos = i
    while 0 <= pos + step < len(quiet):
        pos += step
        if quiet[pos]:
            last, excursion = pos, 0
            continue
        excursion += 1
        if excursion > max_blip:
            break
    return last if step < 0 else last + 1


def gaps_from_envelope(levels, dt: float = _ENV_DT) -> list[tuple[float, float]]:
    """The gaps between the tracks of a file from its loudness envelope:
    [(start, end)] in seconds. A gap is a core of true silence (frames under
    _GAP_CORE_DB for _GAP_CORE_SEC or longer) with the quiet tail around it
    (frames under _GAP_TAIL_DB; an excursion shorter than _GAP_BLIP_SEC, a
    click, is stepped over). Two cores inside one quiet stretch are one gap."""
    n = len(levels)
    min_core = max(1, math.ceil(_GAP_CORE_SEC / dt - 1e-6))
    max_blip = int(_GAP_BLIP_SEC / dt + 1e-6)
    quiet = [x <= _GAP_TAIL_DB for x in levels]
    spans = []
    i = 0
    while i < n:
        if levels[i] > _GAP_CORE_DB:
            i += 1
            continue
        j = i
        while j < n and levels[j] <= _GAP_CORE_DB:
            j += 1
        if j - i >= min_core:
            spans.append((_reach(quiet, i, -1, max_blip), _reach(quiet, j - 1, 1, max_blip)))
        i = j
    # The reach of a core runs into the next core when a click separates
    # them: that second span lies inside the first one already, so it is one
    # gap. Two cores farther apart than a click stay two gaps.
    merged: list[tuple[int, int]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            continue
        merged.append((a, b))
    return [(round(a * dt, 3), round(b * dt, 3)) for a, b in merged]      # to a millisecond


def split_parts(silences, total, *, min_part: float = _SPLIT_MIN_PART_SEC) -> list[tuple[float, float]]:
    """Where the tracks of a file are, from its pauses: [(start, end)].
    A cut goes into the middle of each pause, the leading pause is cut off
    whole, so is the trailing one; a piece shorter than min_part is glued to
    the piece before it (the first one, to the piece after it). Fewer than
    two pieces means there was nothing to split: [] is returned."""
    try:
        total = float(total or 0)
    except (TypeError, ValueError):
        return []
    if not silences or total <= 0:
        return []
    start0, end0, cuts = 0.0, total, []
    for s, e in silences:
        try:
            s = max(0.0, float(s))
            e = total if e is None else float(e)
        except (TypeError, ValueError):
            continue
        if e <= s:
            continue
        if s <= _LEAD_SILENCE_SEC:
            start0 = e               # the head: the first track starts here
        elif e >= total - _TAIL_SILENCE_SEC:
            end0 = s                 # the tail: the last track ends here
        else:
            cuts.append((s + e) / 2)
    bounds = [start0] + sorted(c for c in cuts if start0 < c < end0) + [end0]
    pieces = [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]
    merged: list[tuple[float, float]] = []
    short_head = None
    for a, b in pieces:
        if b - a <= 0:
            continue
        if b - a < min_part:
            if merged:
                merged[-1] = (merged[-1][0], b)
            else:
                short_head = (a if short_head is None else short_head[0], b)
            continue
        if short_head:
            a = short_head[0]
            short_head = None
        merged.append((a, b))
    return merged if len(merged) >= 2 else []


# ---- the tracks of a file from its chapters or its track list ----
# Measured on 15.12: a vinyl rip has no silence between its tracks (the
# needle sits at -45..-57 dB) and a continuous album upload has none either,
# so the pauses cannot name the tracks; but such videos carry them as
# YouTube chapters or as a list in the description, in the shapes seen on
# real uploads: "0:00 Black Dog", "1. Highway Star 00:00", "3. Wild World
# (7:39)", "00:00 - 3:45 Title", "01 - Cat Stevens - Wild World 7:39". These
# name a track exactly, title included.
_TRACK_MIN_SEC = 10.0      # a shorter named piece joins the one before it (the first: after)
_TRACK_LEAD_SEC = 30.0     # a list that starts this late leaves a piece before it
_TRACK_MIN_LINES = 3       # fewer timestamped lines in a description is no track list
_TRACK_TITLE_MAX = 80
_TS_RE = r"(?:[0-9]{1,2}:)?[0-9]{1,3}:[0-5][0-9]"      # 1:05, 01:05, 75:30, 1:02:05
_TS_FULL_RE = re.compile(_TS_RE)
# a line that opens with the time: an optional bullet or number, the time,
# optional brackets and dashes, then the title
_TRACK_LEAD_RE = re.compile(
    r"^\s*(?:[-*>•·]|\d{1,3}[.)]|[\[({])?\s*(?P<ts>" + _TS_RE
    + r")\s*[)\]}\-–—•:,]*\s*(?P<title>.*?)\s*$")
# a line that ends with the time: "1. Highway Star 00:00", "3. Wild World (7:39)";
# the time may be a range, its start is the track's ("Wild World (0:00-5:10)")
_TRACK_TAIL_RE = re.compile(
    r"^\s*(?:(?P<num>\d{1,3})[.)]\s+)?(?P<title>.*?)\s*[({\[]?\s*(?P<ts>" + _TS_RE
    + r")(?:\s*[-–—~]\s*" + _TS_RE + r")?\s*[)}\]]?\s*$")
# "00:00 - 3:45 Title": a range with a dash, the title after it; the start is the track's
_TRACK_RANGE_RE = re.compile(
    r"^\s*(?:[-*>•·]|\d{1,3}[.)]|[\[({])?\s*(?P<ts>" + _TS_RE
    + r")\s*[-–—~]\s*" + _TS_RE + r"[\s:•,]*?(?P<title>.+?)\s*$")
# a sentence that leaves off with its time is no track ("Interview at 0:10")
_TRACK_HANG_RE = re.compile(r"\s(?:at|on|from|by|in|since|until|till|starting|beginning)\s*$|\s@\s*$",
                            re.IGNORECASE)
# a time put on a call to action is no track, wherever it stands in the list
# ("0:00 Subscribe for more" opening it, "42:00 Thanks for watching" closing it)
_TRACK_CTA_RE = re.compile(
    r"subscri|подпис|спасибо за просмотр"
    r"|thanks?\s+(?:you\s+)?for\s+(?:watching|listening)"
    r"|\b(?:on|на)\s+(?:instagram|facebook|twitter|tiktok|telegram|spotify|apple\s+music|deezer|tidal"
    r"|amazon\s+music|bandcamp|soundcloud|patreon|youtube|яндекс\s+музык|vk)"
    r"|^(?:link|links|listen|stream|download|buy|order|pre\s?-?\s?save|pre\s?-?\s?order|out\s+now"
    r"|new\s+(?:album|single|ep|track|video|song)|like|follow)\b.{0,60}"
    r"\b(?:here|now|below|description|link|free|itunes|spotify|apple|deezer|tidal|amazon|bandcamp"
    r"|youtube|comment|share|subscrib|more|next)"
    r"|^notifications?\b|click\s+here|next\s+video",
    re.IGNORECASE)


def _ts_sec(ts: str) -> float:
    """Seconds of a time as a track list writes it: 1:05, 01:05, 1:02:05."""
    parts = [int(x) for x in str(ts).split(":")]
    sec = 0.0
    for p in parts:
        sec = sec * 60 + p
    return sec


def _clean_track(title) -> str:
    """A track title for a list, a file name and a tag: one line, no links,
    no number in front (the chapters YouTube makes of a list carry it:
    "1. Highway Star"; so does a numbered list: "01 - Cat Stevens"), at most
    _TRACK_TITLE_MAX characters."""
    t = re.sub(r"https?://\S+", " ", str(title or ""))
    t = re.sub(r"[\x00-\x1f\x7f]+", " ", t)
    t = re.sub(r"^\d{1,3}(?:[.)]\s+|\s*[-–—]\s+)", "", t.strip())
    return re.sub(r"\s+", " ", t).strip(" .-–—:")[:_TRACK_TITLE_MAX].rstrip(" .-–—:")


def _track_mark(line: str):
    """(time in seconds, title) of a line of a track list, or None when the
    line is no track: no time, no title, a link, a call to action, a sentence
    that leaves off with its time, a title that is a time itself."""
    if "://" in line:
        return None
    m = _TRACK_RANGE_RE.match(line) or _TRACK_LEAD_RE.match(line)
    if m:
        title = m.group("title")
    else:
        m = _TRACK_TAIL_RE.match(line)
        if not m or _TRACK_HANG_RE.search(m.group("title")):
            return None
        title = m.group("title")
    title = _clean_track(title)
    if not title or _TS_FULL_RE.fullmatch(title) or _TRACK_CTA_RE.search(title):
        return None
    return _ts_sec(m.group("ts")), title


def _tracks(marks, total, minimum: int, into: float = 0.0) -> list[tuple[float, float, str]]:
    """The pieces of a list of (start, title) marks over a file of `total`
    seconds: [(start, end, title)]. A mark that does not start later than the
    one before it, or lies at or past the end of the file, is passed over: a
    line after the list, a list written out twice, a description of a longer
    cut. What stays must be `minimum` or more marks, and (into) the last of
    them must reach that share of the file: a few times scattered over a
    description are no track list. A list that starts _TRACK_LEAD_SEC or
    later leaves an untitled piece before it (a shorter lead-in belongs to
    the first track); a piece under _TRACK_MIN_SEC joins the one before it
    (the first one: the one after)."""
    try:
        total = float(total or 0)
    except (TypeError, ValueError):
        return []
    inside: list[tuple] = []
    prev = -1.0
    for start, title in marks:
        try:
            start = float(start)
        except (TypeError, ValueError):
            continue
        if start != start or start <= prev or start < 0 or start >= total:
            continue
        prev = start
        inside.append((start, title))
    if not total > 0 or len(inside) < minimum or inside[-1][0] < total * into:
        return []
    pieces: list[list] = [[start, total, title] for start, title in inside]
    for i in range(len(pieces) - 1):
        pieces[i][1] = pieces[i + 1][0]
    if pieces[0][0] > _TRACK_LEAD_SEC:
        pieces.insert(0, [0.0, pieces[0][0], ""])     # before the first track
    else:
        pieces[0][0] = 0.0                             # a short lead-in belongs to the first track
    kept: list[list] = []
    for p in pieces:
        if kept and p[1] - p[0] < _TRACK_MIN_SEC:
            kept[-1][1] = p[1]
            continue
        kept.append(p)
    while len(kept) > 1 and kept[0][1] - kept[0][0] < _TRACK_MIN_SEC:
        kept[1][0] = kept[0][0]
        kept.pop(0)
    return [(a, b, t) for a, b, t in kept]


def tracks_from_chapters(chapters, total) -> list[tuple[float, float, str]]:
    """The tracks of a file from the chapters of its video, as yt-dlp
    returns them (start_time, end_time, title): [(start, end, title)]. Two
    chapters or more that lie inside the file; anything less is no list: []."""
    marks = []
    for c in chapters or []:
        if isinstance(c, dict):
            marks.append((c.get("start_time"), _clean_track(c.get("title"))))
    return _tracks(marks, total, minimum=2)


def tracks_from_description(text, total) -> list[tuple[float, float, str]]:
    """The tracks of a file from the track list in the description of its
    video: [(start, end, title)], [] when there is none. A track list is
    _TRACK_MIN_LINES or more lines that carry a time and a title, their
    times growing, the last one a quarter into the file or later (a last
    track may be a long one)."""
    marks = []
    for line in str(text or "").splitlines():
        got = _track_mark(line)
        if got:
            marks.append(got)
    if len(marks) < _TRACK_MIN_LINES:
        return []
    return _tracks(marks, total, minimum=_TRACK_MIN_LINES, into=0.25)


# what follows the dash in "Song - Remastered 2011": a note on the version, so
# the part before the dash is the song, not its performer
_TRACK_VERSION_RE = re.compile(
    r"^(?:remaster(?:ed)?|live|acoustic|instrumental|a(?:ca)?pella|demo|karaoke|remix|alternate"
    r"|extended|orchestral|reprise|outtake|(?:radio|single|album|mono|stereo|studio)\s+"
    r"(?:edit|version|mix|recording))\b", re.IGNORECASE)


def split_artist(title: str) -> tuple[str, str]:
    """("Artist - Track") of a track title as ("Artist", "Track"); a title
    without a dash keeps ("", title): the tags of the piece take the
    channel as the performer then. So does "Song - Remastered": the part
    before the dash is the song there."""
    t = str(title or "")
    for sep in (" - ", " – "):
        if sep in t:
            artist, _, track = t.partition(sep)
            artist, track = artist.strip(), track.strip()
            if artist and track and not _TRACK_VERSION_RE.match(track):
                return artist, track
    return "", t


class _AudioConvertError(RuntimeError):
    """The engine's own ffmpeg step failed or timed out (see MediaService._convert_audio)."""


def _source_kbps(info: dict) -> float:
    """Bitrate of the downloaded stream as yt-dlp recorded it (0 = unknown)."""
    try:
        fid = info.get("format_id")
        for f in info.get("formats") or []:
            if f.get("format_id") == fid and (f.get("abr") or f.get("tbr")):
                return float(f.get("abr") or f.get("tbr"))
        return float(info.get("abr") or info.get("tbr") or 0)
    except (AttributeError, TypeError, ValueError):
        return 0.0


# Ceiling of one audio download. The old flat 180 s was enough for a song and
# never for a mix or an audiobook: a 51-minute mix died exactly at 180 s (14
# refusals in the logs of 7-14 December 2026). The ceiling now grows with the
# length of the video. The download takes seconds; the cost is the encode:
# libmp3lame needs about 2.3 s of CPU per minute of sound at the prod cap
# (0.4 CPU; 192 s for the 51-minute mix at 0.25). 0.2 s per second of sound
# covers two encodes sharing the cap (0.077) almost three times over; the
# floor keeps the old ceiling for a track.
_AUDIO_TIMEOUT_FLOOR = 180
_AUDIO_TIMEOUT_PER_SEC = 0.2
_AUDIO_TIMEOUT_CAP = 2700  # 45 min: a stalled job must not hold a slot forever


def audio_profile(profile: str) -> str:
    """A known profile key; anything else (old callbacks, garbage) is 'm4a'."""
    p = (profile or "").strip().lower()
    return p if p in AUDIO_PROFILES else "m4a"


def audio_timeout(duration: int | None) -> int:
    """Seconds one audio download may take. Without a known length: the old
    flat 180 s (a track found by a search; the ready-AAC copy fits easily)."""
    try:
        d = int(duration or 0)
    except (TypeError, ValueError):
        d = 0
    if d <= 0:
        return _AUDIO_TIMEOUT_FLOOR
    return min(_AUDIO_TIMEOUT_CAP, _AUDIO_TIMEOUT_FLOOR + int(d * _AUDIO_TIMEOUT_PER_SEC))


def estimate_audio_size(profile: str, duration: int | None) -> int | None:
    """Expected file size in bytes for the picker's labels; None when the
    length is unknown."""
    try:
        d = int(duration or 0)
    except (TypeError, ValueError):
        d = 0
    if d <= 0:
        return None
    return AUDIO_PROFILES[audio_profile(profile)][3] * 1000 // 8 * d


def _norm_video_quality(quality: str) -> str:
    """'360p'/'360' -> '360'; 'best'/''/anything non-numeric -> 'best'."""
    q = (quality or "").strip().lower()
    if q.endswith("p") and q[:-1].isdigit():
        q = q[:-1]
    return q if q.isdigit() else "best"


def video_format(quality: str) -> str:
    """yt-dlp -f selector for a quality label (unit-tested per quality).

    240-480 (the picker's compact buttons): height-capped selectors - separate
    mp4+m4a with a native merge, then any containers via an ffmpeg merge, then
    a progressive stream. "best" and higher explicit heights (720/1080/1440):
    today's codec cascade unchanged."""
    q = _norm_video_quality(quality)
    if q.isdigit() and int(q) <= _VIDEO_COMPACT_MAX_HEIGHT:
        h = int(q)
        return (f"bv*[height<={h}][ext=mp4]+ba[ext=m4a]"
                f"/bv*[height<={h}]+ba"
                f"/b[height<={h}]")
    h = int(q) if q.isdigit() else 720
    return (f"best[height<={h}][ext=mp4]"
            f"/bestvideo[height<={h}]+bestaudio"
            f"/best[height<={h}]"
            f"/best[ext=mp4]/best")


def _filesize_bytes(spec: str) -> int:
    """'50M' -> bytes ('2G' with a local Bot API server). Unparsable -> 50MB."""
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*([KMGT]?)B?\s*$", (spec or "").upper())
    if not m:
        return 50 * 1024 ** 2
    mult = {"": 1, "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3, "T": 1024 ** 4}[m.group(2)]
    return int(float(m.group(1)) * mult)


def ytdlp_stats() -> dict:
    """Download counters: {ok, fail, error_rate}. For logs/healthcheck."""
    total = _YTDLP_OK + _YTDLP_FAIL
    return {"ok": _YTDLP_OK, "fail": _YTDLP_FAIL,
            "error_rate": (_YTDLP_FAIL / total) if total else 0.0}


@contextlib.asynccontextmanager
async def _slot(sem: asyncio.Semaphore) -> AsyncIterator[None]:
    """A slot of the download semaphore with technical metric hooks: the wait
    for the slot and the work in it are visible to the gauges
    msm_ytdlp_waiting/msm_ytdlp_active (the subscriber is web/metrics.py; in
    a process without the web layer the hooks are empty, and it is a
    transparent async with). The hooks do not raise and do not change the
    order of acquire/release; a cancelled wait (CancelledError in acquire)
    correctly removes the wait through the outer finally."""
    emit_gauge("ytdlp_waiting", 1)
    acquired = False
    try:
        async with sem:
            acquired = True
            emit_gauge("ytdlp_waiting", -1)
            emit_gauge("ytdlp_active", 1)
            try:
                yield
            finally:
                emit_gauge("ytdlp_active", -1)
    finally:
        if not acquired:
            emit_gauge("ytdlp_waiting", -1)


def _kill_tree(proc) -> None:
    """Kill yt-dlp together with its children. A killed yt-dlp leaves its ffmpeg
    alive: the encode runs on for minutes into a directory that is already
    deleted, under the same CPU cap as the bot. yt-dlp is started in a session
    of its own, so the process group is exactly this run's processes.

    Only a real child may name a group: an int pid above 1 that leads the
    group it is in. Anything else (a stub whose pid is a mock: the old int()
    of a MagicMock is 1, and group 1 in a container is the bot itself) gets
    the plain kill of the process, as before."""
    pid = getattr(proc, "pid", None)
    if type(pid) is int and pid > 1:
        try:
            if os.getpgid(pid) == pid:
                os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass
    try:
        proc.kill()
    except OSError:
        pass


async def _finish(proc, t_err, timeout: float) -> None:
    """Wait for a subprocess under a deadline; on a timeout its whole process
    group is killed first and asyncio.TimeoutError is raised. On a normal
    exit the stderr drain (t_err) is read out to its EOF: the pipe may still
    hold the last words of a failed run when wait() returns. A stray holder
    of the pipe cannot hang this: the drain has five seconds."""
    try:
        await asyncio.wait_for(proc.wait(), timeout=timeout)
    except asyncio.TimeoutError:
        _kill_tree(proc)
        await proc.wait()
        raise
    with contextlib.suppress(asyncio.TimeoutError):
        await asyncio.wait_for(asyncio.shield(t_err), 5)


async def _run_ytdlp(args, timeout: int, on_progress=None):
    """Run yt-dlp with live progress. on_progress(pct) fires no more often than
    once per 2s and no less than once every 5%. Without a callback - the previous
    quiet path (test compatibility). Returns (returncode, stderr_tail)."""
    if on_progress is None:
        proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
            start_new_session=True)
        try:
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            _kill_tree(proc)
            await proc.wait()
            raise
        return proc.returncode, stderr

    import re as _re
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        start_new_session=True)
    err_buf: list = []

    async def _drain_err():
        while True:
            chunk = await proc.stderr.read(4096)
            if not chunk:
                break
            err_buf.append(chunk)
            if sum(len(c) for c in err_buf) > 100_000:
                del err_buf[:1]

    async def _drain_out():
        last_t, last_p = 0.0, -5.0
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            m = _re.search(rb"\[download\]\s+(\d{1,3}(?:\.\d+)?)%",
                           line)
            if not m:
                continue
            pct = float(m.group(1))
            now = time.time()
            if (pct >= last_p + 3 and now - last_t >= 1.2) or pct >= 100:
                last_p, last_t = pct, now
                try:
                    await on_progress(pct)
                except Exception:
                    pass

    t_err = asyncio.create_task(_drain_err())
    t_out = asyncio.create_task(_drain_out())
    try:
        await asyncio.wait_for(proc.wait(), timeout=timeout)
    except asyncio.TimeoutError:
        _kill_tree(proc)
        await proc.wait()
        raise
    finally:
        t_err.cancel()
        t_out.cancel()
        await asyncio.gather(t_err, t_out, return_exceptions=True)
    return proc.returncode, b"".join(err_buf)[-400:]


class MediaService:
    def __init__(self, max_concurrent: int):
        self._sem = asyncio.Semaphore(max_concurrent)
        # Video gets a dedicated slot: video downloads take minutes and must not
        # stall the audio queue (audio ~20s per slot). Plus a busy-guard in the handler.
        self._vsem = asyncio.Semaphore(1)
        self._breaker = CircuitBreaker("yt-dlp", threshold=3, cooldown=60.0)

    @staticmethod
    def _ytdlp_net_args() -> list[str]:
        """Shared network flags for every yt-dlp call.

        EJS challenge solver: YouTube returns storyboards-only
        ("Requested format is not available") unless the n-challenge is solved;
        the solver script is fetched from GitHub once and cached by yt-dlp.
        Cookies: logged-in session passes the datacenter-IP bot-check;
        without the file the flag is not added."""
        args = ["--remote-components", "ejs:github"]
        cookies = os.getenv('YTDLP_COOKIEFILE')
        if cookies and Path(cookies).exists():
            args += ['--cookies', cookies]
        return args

    async def download_video(self, url: str, quality: str = _DEFAULT_VIDEO_QUALITY,
                             on_progress=None) -> tuple[str, dict]:
        """Download a VIDEO by URL at the given quality.

        quality: the height picked in the handler's picker ("240"-"1440") or
        "best"; a trailing "p" from old dl:q buttons is tolerated. Size guard:
        when the merged file exceeds ~96% of the --max-filesize limit (48MB of
        the 50MB Bot API cap), the download steps one quality lower and
        retries - unlikely at 240/360, the chain is best -> 480 -> 360 -> 240.
        Returns (mp4_path, info_dict) where info gains "chosen_quality", the
        label that actually produced the file."""
        global _YTDLP_OK
        if self._breaker.is_open:
            raise RuntimeError("yt-dlp circuit open — download skipped")
        q = _norm_video_quality(quality)
        if q in _VIDEO_FALLBACK_CHAIN:
            chain = _VIDEO_FALLBACK_CHAIN[_VIDEO_FALLBACK_CHAIN.index(q):]
        else:
            # an explicit height above the chain (720/1080/1440 from old buttons):
            # try it first, then step into the chain; 720 IS today's best selector,
            # so don't run the same selector twice
            tail = _VIDEO_FALLBACK_CHAIN
            if video_format(q) == video_format("best"):
                tail = tail[1:]
            chain = (q,) + tail
        # With a local Bot API server the limit is 2 GB, without it 50 MB.
        # Env, not cfg: media.py doesn't know the bot config (single source - .env).
        max_fs = os.getenv("VIDEO_MAX_FILESIZE", "50M")
        guard = int(_filesize_bytes(max_fs) * 0.96)  # ~48MB of the 50MB limit
        path, info = "", {}
        for step, ql in enumerate(chain):
            path, info = await self._download_video_once(url, ql, max_fs, on_progress)
            try:
                size = Path(path).stat().st_size
            except OSError:
                size = 0
            if size <= guard:
                break
            # over the guard even after the merge: drop the file and retry one
            # step lower (the Bot API would reject the upload anyway)
            shutil.rmtree(Path(path).parent, ignore_errors=True)
            if step == len(chain) - 1:
                raise RuntimeError(f"yt-dlp video: over {max_fs} even at {ql}p "
                                   f"({size / 1_048_576:.0f} MB)")
            _log.info("video %sp merged to %.0f MB (guard %.0f MB) — retrying one step lower",
                      ql, size / 1_048_576, guard / 1_048_576)
        _YTDLP_OK += 1
        self._breaker.record_success()
        info["chosen_quality"] = chain[step]
        return path, info

    async def _download_video_once(self, url: str, quality: str, max_fs: str,
                                   on_progress=None) -> tuple[str, dict]:
        """One yt-dlp video run at a fixed quality token. Raises RuntimeError on
        any yt-dlp failure (FAIL counter + breaker, same as before); the
        size-guard step-down lives in download_video."""
        global _YTDLP_FAIL
        dl_dir = Path(tempfile.mkdtemp(dir=TEMP_DIR, prefix="dl_v_"))
        outtmpl = str(dl_dir / "%(id)s.%(ext)s")

        # format: video+audio in mp4 (native merge if available, otherwise an ffmpeg merge)
        fmt = video_format(quality)
        args = [
            _YTDLP_BIN, "--socket-timeout", "30",
            "-f", fmt,
            "--no-playlist", "--no-warnings", "--no-progress",
            "--write-info-json", "--merge-output-format", "mp4",
            "--max-filesize", max_fs,
            "-o", outtmpl, url,
        ]
        args[1:1] = self._ytdlp_net_args()

        # 2 GB at a slow transfer speed takes > 300s: the timeout must cover the limit's volume.
        # Live progress via _run_ytdlp ([download] X% into the status).
        # --no-progress silences [download] entirely (live run in the container:
        # 0 events) - with a callback switch to --progress, without a callback
        # keep the previous quiet mode.
        if on_progress:
            args = [a for a in args if a != "--no-progress"] + ["--progress"]
        args[1:1] = ["--newline"]
        async with self._vsem:
            try:
                rc, stderr = await _run_ytdlp(args, 600, on_progress)
            except asyncio.TimeoutError:
                _YTDLP_FAIL += 1
                self._breaker.record_failure()
                shutil.rmtree(dl_dir, ignore_errors=True)  # GB-scale garbage doesn't wait for TTL
                raise RuntimeError(f"yt-dlp video timeout for {url}")

        if rc != 0:
            _YTDLP_FAIL += 1
            self._breaker.record_failure()
            err = stderr.decode(errors="ignore")[-200:] if stderr else "?"
            shutil.rmtree(dl_dir, ignore_errors=True)  # garbage doesn't wait for TTL
            raise RuntimeError(f"yt-dlp video failed: {err}")

        mp4_path = None
        info = {}
        for f in dl_dir.iterdir():
            if f.name.endswith(".info.json"):
                try:
                    info = json.loads(f.read_text())  # a corrupt json must not kill the download
                except (OSError, json.JSONDecodeError):
                    info = {}
                # video info.json used to live until TTL (the audio path deletes
                # its own) - clean up right after reading
                try:
                    f.unlink()
                except OSError:
                    pass
            elif f.suffix == ".mp4":
                mp4_path = str(f)
        if not mp4_path:
            shutil.rmtree(dl_dir, ignore_errors=True)  # a .part file without an mp4
            raise RuntimeError("yt-dlp video: no mp4 output")
        _log.info("yt-dlp video ok: %s (%d bytes)", Path(mp4_path).name,
                  Path(mp4_path).stat().st_size)
        return mp4_path, info

    async def download_audio(self, url: str, on_progress=None,
                             net_args: list | None = None, *,
                             profile: str = "m4a", duration: int | None = None,
                             on_convert=None) -> tuple[str, str | None, dict]:
        """Returns (audio_path, thumb_path | None, info_dict).
        url is the full video/track URL (YouTube, SoundCloud, etc.).
        net_args: the yt-dlp network flags to run with. None (default) is the
        shared YouTube set (_ytdlp_net_args: the cookie file and the EJS
        solver). [] is a track opened by a link to another platform (the
        site): the YouTube flags never travel there.
        profile: a key of AUDIO_PROFILES. "m4a" (the default, every track) is
        a ready AAC taken as it is; only a source without one is re-encoded.
        "mp3-<kbps>" re-encodes the top audio to MP3 at that bitrate.
        duration: the length of the video in seconds when it is known. The
        ceiling of the download and of the encode grows with it
        (audio_timeout); without it the old flat 180 s holds.
        on_progress(pct) is the download percent. on_convert(sec) is the
        length of sound already encoded, for a status that would otherwise
        stand still for minutes on a long file.
        A piece of a long video (a cut by time, a split by pauses) is not a
        range download: the file is taken whole and cut locally (cut_file).
        yt-dlp --download-sections does work, but its ffmpeg downloader brought
        three minutes of the mix in 103 s where the whole 51 minutes land on
        disk in 15 s (a probe on the prod image, 14 December 2026).
        info_dict comes from {id}.info.json (yt-dlp --write-info-json): artist/track/
        album/release_date/thumbnails. Note: --dump-json won't do - it implies
        simulate and no audio is created. --write-info-json writes the file on a real download."""
        global _YTDLP_OK, _YTDLP_FAIL
        # the time and outcome of the download go to the technical metrics (a
        # neutral hook; the duration with the wait for the slot: the queue is
        # visible by separate gauges)
        _t0 = time.perf_counter()
        prof = audio_profile(profile)
        # circuit breaker: when yt-dlp is dead (rate-limit/403 wave) fail fast
        # instead of waiting out the 180s timeout on each of 3+ candidates in a row.
        if self._breaker.is_open:
            emit_external("ytdlp_download", "circuit_open", time.perf_counter() - _t0)
            raise RuntimeError("yt-dlp circuit open — download skipped (degraded)")
        # unique subfolder per download: with max_concurrent=2 two parallel downloads
        # from different chats don't pick up each other's files (TEMP_DIR.iterdir race)
        dl_dir = Path(tempfile.mkdtemp(dir=TEMP_DIR, prefix="dl_"))
        outtmpl = str(dl_dir / "%(id)s.%(ext)s")
        # No yt-dlp postprocessor (-x): it hid the encode behind a wait with no
        # progress line, and a killed yt-dlp left its ffmpeg running. The stream
        # is downloaded as it is and the convert below is the engine's own
        # ffmpeg call; for the common case (a ready AAC for the m4a profile)
        # there is nothing to convert at all.
        args = [
            _YTDLP_BIN, "--socket-timeout", "30",
            "-f", AUDIO_PROFILES[prof][0],
            "--no-playlist", "--no-warnings",
            "--no-progress", "--write-thumbnail", "--convert-thumbnails", "jpg",
            "--write-info-json",
            "-o", outtmpl, url,
        ]
        # Cookies + EJS solver via the shared helper (see _ytdlp_net_args),
        # or the caller's own set: [] for a link to another platform.
        args[1:1] = self._ytdlp_net_args() if net_args is None else list(net_args)

        # Same fix as for video: swap --no-progress for --progress when a live
        # callback is set (otherwise [download] X% is not printed at all).
        if on_progress:
            args = [a for a in args if a != "--no-progress"] + ["--progress"]
        args[1:1] = ["--newline"]  # line-by-line [download] X%
        async with _slot(self._sem):
            try:
                rc, stderr = await _run_ytdlp(args, audio_timeout(duration), on_progress)
            except asyncio.TimeoutError:
                _YTDLP_FAIL += 1
                self._breaker.record_failure()
                shutil.rmtree(dl_dir, ignore_errors=True)  # garbage doesn't wait for TTL
                emit_external("ytdlp_download", "timeout", time.perf_counter() - _t0)
                raise RuntimeError(f"yt-dlp timeout for {url}")

        # The file is named after the id in the URL (for YouTube:
        # https://www.youtube.com/watch?v=VIDEO_ID -> id=VIDEO_ID; for SoundCloud
        # the id comes from the yt-dlp extractor). The exact id is unknown until
        # the run - scan dl_dir for finished files instead of constructing the path.
        # dl_dir is not removed: _send_track reads the files after return; TTL
        # cleanup is cleanup_temp's job.
        # f.suffix of "x.info.json" is ".json", so match info on the full name
        info_json_path = None
        audio_path = None
        thumb_path = None

        def _scan():
            nonlocal info_json_path, audio_path, thumb_path
            for f in dl_dir.iterdir():
                if f.name.endswith(".info.json"):
                    info_json_path = f
                elif f.suffix in _AUDIO_EXTS:
                    audio_path = str(f)
                elif f.suffix == ".jpg":
                    thumb_path = str(f)

        _scan()
        if rc != 0 or not audio_path:
            tail = (stderr or b"").decode(errors="ignore")[-400:]
            _YTDLP_FAIL += 1
            self._breaker.record_failure()
            shutil.rmtree(dl_dir, ignore_errors=True)  # garbage doesn't wait for TTL
            emit_external("ytdlp_download", "error", time.perf_counter() - _t0)
            raise RuntimeError(f"yt-dlp failed for {url}: {tail}")

        info: dict = {}
        if info_json_path:
            try:
                info = json.loads(Path(info_json_path).read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                info = {}
            try:
                Path(info_json_path).unlink(missing_ok=True)
            except OSError:
                pass
        if not info:
            info = {"id": url.rsplit("=", 1)[-1] if "=" in url else url}

        # The convert (nothing to do for a ready file). A failed encode is
        # retried once with the fallback profile: the old pair (m4a fails ->
        # mp3 320K) and, for an mp3 profile, the m4a path. Both steps share
        # the download slot: an encode is the CPU-heavy part of the job.
        try:
            async with _slot(self._sem):
                try:
                    audio_path = str(await self._convert_audio(
                        Path(audio_path), prof, info, duration, on_convert))
                except _AudioConvertError as e:
                    fb = _AUDIO_PROFILE_FALLBACK[prof]
                    _log.warning("audio convert to %s failed (%s), retrying as %s",
                                 prof, str(e)[:160], fb)
                    audio_path = str(await self._convert_audio(
                        Path(audio_path), fb, info, duration, on_convert))
        except _AudioConvertError as e:
            _YTDLP_FAIL += 1
            self._breaker.record_failure()
            shutil.rmtree(dl_dir, ignore_errors=True)  # garbage doesn't wait for TTL
            emit_external("ytdlp_download", "error", time.perf_counter() - _t0)
            raise RuntimeError(f"yt-dlp failed for {url}: {e}") from None

        _YTDLP_OK += 1
        self._breaker.record_success()
        emit_external("ytdlp_download", "ok", time.perf_counter() - _t0)
        # temp size is a metric: TTL-cleanup keeps temp from growing unbounded.
        try:
            size_kb = Path(audio_path).stat().st_size / 1024
            _log.info("yt-dlp ok: %s (%.0f KB, ok=%d fail=%d)",
                      Path(audio_path).name, size_kb, _YTDLP_OK, _YTDLP_FAIL)
        except OSError:
            pass
        return audio_path, (thumb_path if thumb_path and Path(thumb_path).exists() else None), info

    async def _convert_audio(self, src: Path, prof: str, info: dict,
                             duration: int | None = None, on_convert=None) -> Path:
        """The engine's own ffmpeg step after the download (see download_audio).
        Returns the finished file in the asked container and removes the source.
        A file that already is what the profile asks for is returned as it is.
        Raises _AudioConvertError; a timed-out ffmpeg is killed with its whole
        process group."""
        _, container, quality, kbps = AUDIO_PROFILES[prof]
        ext = src.suffix.lower().lstrip(".")
        if ext == container and (container == "m4a" or _source_kbps(info) <= kbps * 1.1):
            # already the asked container; for mp3 it is also no fatter than asked,
            # so a re-encode would only add loss
            return src
        if container == "m4a":
            # ADTS -> m4a is a remux; anything else is encoded to AAC at the max
            # VBR of the native encoder (what the old yt-dlp quality 0 did)
            codec = (["-c:a", "copy"] if ext == "aac"
                     else ["-c:a", "aac", "-q:a", "4"]) + ["-movflags", "+faststart"]
        else:
            codec = ["-c:a", _MP3_ENCODER, "-b:a", quality]
        out = src.with_suffix("." + container)
        tmp = src.with_name(f"{src.stem}.conv.{container}")
        args = ["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", str(src), "-vn",
                *codec, "-progress", "pipe:1", str(tmp)]
        deadline = time.monotonic() + audio_timeout(duration)
        proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            start_new_session=True)
        err_buf: list = []

        async def _drain_err():
            while True:
                chunk = await proc.stderr.read(4096)
                if not chunk:
                    break
                err_buf.append(chunk)

        t_err = asyncio.create_task(_drain_err())
        last_t = 0.0
        try:
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise asyncio.TimeoutError
                line = await asyncio.wait_for(proc.stdout.readline(), timeout=left)
                if not line:
                    break
                m = _FFMPEG_OUT_TIME_RE.search(line)
                if m and on_convert:
                    sec = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
                    # the first real progress at once, then at most one report in 2 s
                    if sec > 0 and (last_t == 0.0 or time.monotonic() - last_t >= 2.0):
                        last_t = time.monotonic()
                        try:
                            await on_convert(sec)
                        except Exception:
                            pass
            left = deadline - time.monotonic()
            if left <= 0:
                raise asyncio.TimeoutError
            await asyncio.wait_for(proc.wait(), timeout=left)
            # the pipe may still hold the last words of a failed run
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(asyncio.shield(t_err), 5)
        except asyncio.TimeoutError:
            _kill_tree(proc)
            await proc.wait()
            raise _AudioConvertError(f"ffmpeg timeout for {prof}") from None
        finally:
            t_err.cancel()
            await asyncio.gather(t_err, return_exceptions=True)
        ok = proc.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0
        if not ok:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            tail = b"".join(err_buf).decode(errors="ignore")[-200:]
            raise _AudioConvertError(f"ffmpeg {prof} rc={proc.returncode}: {tail}")
        os.replace(tmp, out)
        if out != src:
            try:
                src.unlink(missing_ok=True)
            except OSError:
                pass
        return out

    async def detect_silences(self, src, duration: int | None = None) -> list[tuple[float, float]]:
        """The gaps between the tracks of a local audio file, [(start, end)]
        in seconds (gaps_from_envelope over the loudness envelope of the
        file). ffmpeg decodes the whole file and logs the envelope on its
        stderr, which is read back: nothing is written next to the source, on
        any path, and the name of the source never reaches the filter line.
        Raises _AudioConvertError."""
        src = Path(src)
        args = ["ffmpeg", "-hide_banner", "-nostdin", "-i", str(src), "-vn", "-af",
                f"aresample={_ENV_RATE},asetnsamples={_ENV_FRAME},"
                f"astats=metadata=1:reset=1,ametadata=mode=print:key={_ENV_KEY}",
                "-f", "null", "-"]
        # the decode is the CPU-heavy part: it runs in a download slot
        async with _slot(self._sem):
            proc = await asyncio.create_subprocess_exec(
                *args, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
                start_new_session=True)
            err_buf: list = []

            async def _drain_err():
                while True:
                    chunk = await proc.stderr.read(65536)
                    if not chunk:
                        break
                    err_buf.append(chunk)

            t_err = asyncio.create_task(_drain_err())
            try:
                await _finish(proc, t_err, audio_timeout(duration))
            except asyncio.TimeoutError:
                raise _AudioConvertError(f"silence detect timeout for {src.name}") from None
            finally:
                t_err.cancel()
                await asyncio.gather(t_err, return_exceptions=True)
        stderr = b"".join(err_buf)
        if proc.returncode != 0:
            tail = stderr.decode(errors="ignore")[-200:]
            raise _AudioConvertError(f"silence detect rc={proc.returncode}: {tail}")
        return gaps_from_envelope(parse_envelope(stderr.decode(errors="ignore")))

    async def cut_file(self, src, start: float, end: float, *,
                       out_dir=None, name: str = "part") -> Path:
        """A piece of a local audio file, from start to end seconds, by stream
        copy: no re-encode, the codec and the container of the source, the cut
        landing on a frame (21 ms for AAC, 26 ms for MP3). The piece is
        written to out_dir (a fresh dl_ folder by default) as `name` + the
        source extension; the source stays where it is and is touched, so
        that the TTL cleanup sees it in use while more pieces are cut from it.
        Raises _AudioConvertError; ValueError for an empty range."""
        start, end = float(start), float(end)
        if not (0 <= start < end):
            raise ValueError(f"bad cut {start!r}-{end!r}")
        src = Path(src)
        if out_dir:
            folder = Path(out_dir)
        else:
            TEMP_DIR.mkdir(parents=True, exist_ok=True)
            folder = Path(tempfile.mkdtemp(dir=TEMP_DIR, prefix="dl_"))
        folder.mkdir(parents=True, exist_ok=True)
        ext = src.suffix.lower()
        stem = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "", name).strip(" .")[:80] or "part"
        out = folder / f"{stem}{ext}"
        # a temp of the same container (the mp4 muxer refuses a ".part" name)
        tmp = folder / f"{stem}.cut{ext}"
        args = ["ffmpeg", "-y", "-loglevel", "error", "-nostdin",
                "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{end - start:.3f}",
                "-vn", "-c:a", "copy"]
        if ext in (".m4a", ".mp4", ".mov"):
            args += ["-movflags", "+faststart"]
        args += [str(tmp)]
        proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
            start_new_session=True)
        err_buf: list = []

        async def _drain_err():
            while True:
                chunk = await proc.stderr.read(65536)
                if not chunk:
                    break
                err_buf.append(chunk)

        t_err = asyncio.create_task(_drain_err())
        try:
            await _finish(proc, t_err, _CUT_TIMEOUT)
        except asyncio.TimeoutError:
            raise _AudioConvertError(f"cut timeout for {src.name} {start:.0f}-{end:.0f}") from None
        finally:
            t_err.cancel()
            await asyncio.gather(t_err, return_exceptions=True)
        ok = proc.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0
        if not ok:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            tail = b"".join(err_buf).decode(errors="ignore")[-200:]
            raise _AudioConvertError(f"cut {src.name} {start:.0f}-{end:.0f} rc={proc.returncode}: {tail}")
        os.replace(tmp, out)
        try:
            os.utime(src, None)
        except OSError:
            pass
        return out

    async def convert_audio(self, src, profile: str = "m4a", duration: int | None = None,
                            on_convert=None) -> Path:
        """A local audio file brought to the profile: a piece after cut_file.
        A file that already is what the profile asks for (the m4a source and
        the m4a profile) comes back as it is; an mp3 profile is an encode of
        that piece alone, so only the sound that is kept is ever encoded.
        Raises _AudioConvertError; there is no fallback profile here (the
        finished source is still there to cut from)."""
        prof = audio_profile(profile)
        async with _slot(self._sem):
            return await self._convert_audio(Path(src), prof, {}, duration, on_convert)

    async def extract_url_meta(self, url: str,
                               net_args: list | None = None) -> dict | None:
        """Video metadata by direct URL (no download). For the URL fast-path.

        Returns {video_id, title, channel, duration, extractor, artist,
        track} or None on failure. artist and track are what the extractors
        of other platforms fill (the site's track links);
        for a YouTube video both are empty strings.
        The existing download_audio then works from video_id - minimal new code.
        net_args: see download_audio ([] = a link to another platform, no
        YouTube cookie file and no EJS solver)."""
        net = self._ytdlp_net_args() if net_args is None else list(net_args)
        args = [_YTDLP_BIN, "--socket-timeout", "30", "--dump-json", "--no-playlist",
                "--no-warnings", *net, url]
        # the time and outcome of the extract probe go to the technical metrics (a neutral hook)
        _t0 = time.perf_counter()
        async with _slot(self._sem):
            proc = await asyncio.create_subprocess_exec(
                *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                out, _ = await asyncio.wait_for(proc.communicate(), timeout=90)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
                emit_external("ytdlp_extract", "timeout", time.perf_counter() - _t0)
                return None
            except asyncio.CancelledError:
                # the caller gave up on its own shorter timeout: the subprocess
                # must not outlive the call holding no semaphore slot
                with contextlib.suppress(Exception):
                    proc.kill()
                    await proc.wait()
                raise
        if proc.returncode != 0 or not out:
            emit_external("ytdlp_extract", "error", time.perf_counter() - _t0)
            return None
        first = out.decode(errors="ignore").strip().splitlines()[0]
        try:
            info = json.loads(first)
        except json.JSONDecodeError:
            emit_external("ytdlp_extract", "error", time.perf_counter() - _t0)
            return None
        # yt-dlp names it "id"; "video_id" is accepted for a stub or a replay
        vid = (info.get("id") or info.get("video_id") or "") if isinstance(info, dict) else ""
        if not vid:
            emit_external("ytdlp_extract", "error", time.perf_counter() - _t0)
            return None
        emit_external("ytdlp_extract", "ok", time.perf_counter() - _t0)
        return {
            "video_id": vid,
            "title": (info.get("title") or "").strip(),
            "channel": (info.get("uploader") or info.get("channel") or "").strip(),
            "duration": info.get("duration") or 0,
            "extractor": (info.get("extractor") or "").strip(),
            "artist": (info.get("artist") or "").strip(),
            "track": (info.get("track") or "").strip(),
        }


def cleanup_temp(ttl_minutes: int = 0) -> int:
    """Delete files and empty dl_* subfolders in TEMP older than ttl_minutes.
    Returns the number of removed items."""
    cutoff = time.time() - ttl_minutes * 60
    n = 0
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    # Recursive: files inside dl_* older than TTL were never deleted (rmdir
    # only took empty dirs).
    # Fresh files (download in progress) are untouched: the cut is by mtime.
    for root, dirs, files in os.walk(TEMP_DIR, topdown=False):
        for name in files:
            f = os.path.join(root, name)
            try:
                if os.path.getmtime(f) < cutoff:
                    os.unlink(f)
                    n += 1
            except OSError:
                pass
        # an empty dl_* goes without an mtime gate: deleting the last file updates
        # the dir's mtime itself, so an "old empty" dir would never be removed
        if root != str(TEMP_DIR) and os.path.basename(root).startswith("dl_"):
            try:
                if not os.listdir(root):
                    os.rmdir(root)
                    n += 1
            except OSError:
                pass
    # size-guard: if the TTL mechanism ever breaks, hard-delete everything
    # older than 60 seconds once the threshold is exceeded.
    try:
        _size = sum(
            os.path.getsize(os.path.join(r, f))
            for r, _, fs in os.walk(TEMP_DIR) for f in fs)
        if _size > 10 * 1024 ** 3:
            _hard = time.time() - 60
            for root, dirs, files in os.walk(TEMP_DIR, topdown=False):
                for name in files:
                    f = os.path.join(root, name)
                    try:
                        if os.path.getmtime(f) < _hard:
                            os.unlink(f)
                            n += 1
                    except OSError:
                        pass
            _log.warning("temp size-guard: %.1f GB, removed %d files",
                         _size / 1024 ** 3, n)
    except OSError:
        pass
    return n
