"""Own Open Graph cards, 1200x630, for /og/<videoId>.jpg.

The card is generated: the dark background of the site theme and the album
cover as a rounded square in the center, with no text (fonts are not pulled
into the image: artist and track are already in og:title, and the image
lives in messenger caches longer than any text fix).

The cover comes from an external URL (artwork_url from the meta cache:
iTunes/Last.fm, fallback ytimg). It is downloaded once, on the first
generation of a card (httpx, short timeout); the composite is stored as
data/ogcache/<videoId>.jpg and survives restarts. The placeholder (no
network, broken bytes, or no artwork_url at all) is not cached for long: it
is the file <videoId>.placeholder.jpg with max-age of an hour. In an hour the
crawler gets the ready cover, if the meta cache has been filled by then.

Colors are the dark theme tokens of web/static/styles/tokens.css: background
--msm-surface #1c1c1e (the plain --msm-bg #000000 would blend with the dark
UI of messengers), placeholder rim --msm-accent #0a84ff, center fill
--msm-surface-2 #2c2c2e.

Pillow is installed by web/requirements.txt (wheel, no apt packages). The
import is softly optional: without Pillow the application starts and
/og/<id>.jpg answers 404.
"""
import asyncio
import io
import logging
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

try:
    from PIL import Image, ImageDraw, ImageOps
except ImportError:  # no Pillow: see the module docstring
    Image = None
    ImageDraw = None
    ImageOps = None

log = logging.getLogger("web.ogimage")

# Open Graph canvas (the 1200x630 standard) and the layout grid.
CANVAS_W, CANVAS_H = 1200, 630
COVER_SIZE = 560                  # cover square in the center (560 of the 560-630 range)
COVER_RADIUS = 48                 # corner radius: --msm-radius-lg 26px at 2x scale
# Dark theme tokens (web/static/styles/tokens.css).
BG_RGB = (0x1c, 0x1c, 0x1e)       # --msm-surface
STUB_FILL_RGB = (0x2c, 0x2c, 0x2e)  # --msm-surface-2
STUB_RIM_RGB = (0x0a, 0x84, 0xff)   # --msm-accent
STUB_SIZE = 320                   # the small center square of the placeholder
STUB_RIM_WIDTH = 4
JPEG_QUALITY = 88

# The placeholder is kept short in crawler caches: the meta cache may fill up.
GOOD_MAX_AGE = 604800
PLACEHOLDER_MAX_AGE = 3600
_PLACEHOLDER_SUFFIX = ".placeholder"

# Cover download: timeout and size cap (covers come up to about 250 KB; the
# 8 MB cap guards against an "image" that turns out to be a random file).
_FETCH_TIMEOUT = 5.0
_FETCH_MAX_BYTES = 8 * 1024 * 1024

# One generation per card: parallel first requests for the same id do not
# download the cover twice and do not race on writing the file.
_gen_locks: dict = {}
_gen_locks_guard = asyncio.Lock()
_STUB_TTL_SEC = 3600          # a placeholder lives an hour: the meta cache may fill up
_STUB_SWEEP_SEC = 86400       # placeholders older than a day are swept (id enumeration)
_last_sweep = 0.0

# The cover is downloaded only from the hosts of the site's own CSP: the URL
# comes from the meta caches, but if they are poisoned or the platform has an
# open redirect, a blind GET could reach an internal network.
_ART_HOSTS = ("i.ytimg.com", "lastfm.freetls.fastly.net")
_ART_HOST_SUFFIXES = (".mzstatic.com", ".last.fm")


def _allowed_art_url(url) -> bool:
    if not isinstance(url, str):
        return False
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return False
    return parts.scheme == "https" and bool(host) and (
        host in _ART_HOSTS or host.endswith(_ART_HOST_SUFFIXES))


async def _lock_for(video_id: str) -> asyncio.Lock:
    lock = _gen_locks.get(video_id)
    if lock is None:
        async with _gen_locks_guard:
            lock = _gen_locks.get(video_id)
            if lock is None:
                if len(_gen_locks) > 1024:
                    _gen_locks.clear()
                lock = asyncio.Lock()
                _gen_locks[video_id] = lock
    return lock


def _stub_fresh(stub: Path) -> bool:
    try:
        return (time.time() - stub.stat().st_mtime) < _STUB_TTL_SEC
    except OSError:
        return False


def _sweep_stale_stubs(cache_dir: Path) -> int:
    """Once an hour, sweep placeholders older than a day; return the number
    removed.

    Without the sweep, one file per requested id would pile up forever.
    """
    global _last_sweep
    now = time.time()
    if now - _last_sweep < _STUB_TTL_SEC:
        return 0
    _last_sweep = now
    removed = 0
    try:
        entries = list(cache_dir.glob(f"*{_PLACEHOLDER_SUFFIX}.jpg"))
    except OSError:
        return 0
    for path in entries:
        try:
            if now - path.stat().st_mtime > _STUB_SWEEP_SEC:
                path.unlink()
                removed += 1
        except OSError:
            continue
    return removed

_missing_logged = False


def _placeholder() -> "Image.Image":
    """Placeholder without a cover: dark fill plus a centered square with a rim."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), BG_RGB)
    draw = ImageDraw.Draw(img)
    x0 = (CANVAS_W - STUB_SIZE) // 2
    y0 = (CANVAS_H - STUB_SIZE) // 2
    draw.rounded_rectangle(
        (x0, y0, x0 + STUB_SIZE, y0 + STUB_SIZE),
        radius=COVER_RADIUS // 2, fill=STUB_FILL_RGB,
        outline=STUB_RIM_RGB, width=STUB_RIM_WIDTH)
    return img


def _art_usable(art_bytes: bytes | None) -> bool:
    """The downloaded bytes open as an image (otherwise it is not a cover)."""
    if not art_bytes:
        return False
    try:
        with Image.open(io.BytesIO(art_bytes)) as opened:
            opened.verify()
        return True
    except Exception:
        return False


def _render(art_bytes: bytes | None) -> "Image.Image":
    """Card: background plus the cover as a rounded square in the center.

    Broken or unreadable cover bytes give the placeholder (delivery is not
    broken).
    """
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), BG_RGB)
    art = None
    if art_bytes:
        try:
            with Image.open(io.BytesIO(art_bytes)) as opened:
                art = ImageOps.fit(opened.convert("RGB"), (COVER_SIZE, COVER_SIZE))
        except Exception:
            art = None
    if art is None:
        return _placeholder()
    mask = Image.new("L", (COVER_SIZE, COVER_SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, COVER_SIZE, COVER_SIZE), radius=COVER_RADIUS, fill=255)
    img.paste(art, ((CANVAS_W - COVER_SIZE) // 2,
                    (CANVAS_H - COVER_SIZE) // 2), mask)
    return img


def _encode(img: "Image.Image") -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=JPEG_QUALITY)
    return buf.getvalue()


async def _fetch_artwork(url: str) -> bytes | None:
    """Download the cover from an http(s) URL; any failure gives None (placeholder).

    Tests replace this function: tests/web run without network access.
    """
    if not _allowed_art_url(url):
        return None
    try:
        async with httpx.AsyncClient(timeout=_FETCH_TIMEOUT,
                                     follow_redirects=True) as client:
            r = await client.get(url)
        if r.status_code != 200 or not r.content:
            return None
        if len(r.content) > _FETCH_MAX_BYTES:
            return None
        return r.content
    except Exception:
        return None


async def og_card(video_id: str, artwork_url: str,
                  cache_dir: Path) -> tuple[Path, int] | None:
    """JPEG card for a videoId: (file path, max-age for Cache-Control).

    The disk is checked first (generation happens once, the file survives a
    restart in the data/ogcache/ volume, a placeholder is at most an hour
    old). On a miss the card is generated under its own lock: artwork_url is
    downloaded, composed and saved; an expired placeholder is redrawn and old
    ones are swept. None means Pillow is unavailable and the route answers 404.
    """
    if Image is None:
        global _missing_logged
        if not _missing_logged:
            log.warning("Pillow is not installed, /og cards disabled")
            _missing_logged = True
        return None
    cache_dir = Path(cache_dir)
    good = cache_dir / f"{video_id}.jpg"
    stub = cache_dir / f"{video_id}{_PLACEHOLDER_SUFFIX}.jpg"
    if good.is_file():
        return good, GOOD_MAX_AGE
    if _stub_fresh(stub):
        return stub, PLACEHOLDER_MAX_AGE
    async with await _lock_for(video_id):
        if good.is_file():
            return good, GOOD_MAX_AGE
        if _stub_fresh(stub):
            return stub, PLACEHOLDER_MAX_AGE
        # without a cover URL (a card for a link to another platform) the
        # placeholder is used at once: no outbound request at all
        art = await _fetch_artwork(artwork_url) if artwork_url else None
        # a card with a cover only when the downloaded bytes are really an image.
        has_art = _art_usable(art)
        data = _encode(_render(art if has_art else None))
        target = good if has_art else stub
        if target == stub:
            _sweep_stale_stubs(cache_dir)
        max_age = GOOD_MAX_AGE if has_art else PLACEHOLDER_MAX_AGE
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".tmp")
            tmp.write_bytes(data)
            tmp.replace(target)
        except OSError:
            log.warning("og cache write failed %s", target, exc_info=True)
        return target, max_age
