"""Shared metadata cache for the site and the bot.

The site and the Telegram bot share metadata: track cards, bios (the en
original plus the ru translation), facts, cover art, lyrics. There is one
store, next to the bot; the site reads it through the msm-cache HTTP
service (services/cache_api.py). The service address comes from the
MSM_CACHE_URL variable; an empty value means DEFAULT_BASE_URL.
Authorization: the Authorization: Bearer {token} header; the token is the
MSM_CACHE_TOKEN variable OR the file named by MSM_CACHE_TOKEN_FILE (read
ONCE when the client is created). Without a token the feature is off: the
remote_meta_cache factory returns None and the site lives on its local
cache alone.

Not shared: the play counters bump_plays / top_played, behaviour data,
the honeypot, PoW and the search cache all stay in web/meta_cache.py.
plays live in the LOCAL meta_track rows: put_track of this layer writes
the local copy write-through and never touches plays, so the audio pool
(web/media.py::top_played) and the stream counter (web/app.py::bump_plays)
keep working on the local instance unchanged. plays are product metrics:
local-only, never the shared cache.

The interface of the shared entities is the one of web.meta_cache.MetaCache
(the constructor receives the LOCAL instance, which is its copy):

  get_track/put_track, get_bio/put_bio, get_fact/put_fact,
  get_lyrics/put_lyrics (plus get_art for cover art).

  read (READ-THROUGH, remote first): remote GET with a 0.5 s timeout -> hit:
  return it AND write it through to the local copy; miss/failure: the local
  copy -> hit: return it AND push it to remote (push-on-read: a valuable
  local row travels into the shared cache, a one-off, fail-tolerant send);
  both miss -> None (the caller goes to the live source). Bios: the service
  stores ONE STRING PER LANGUAGE, the local contract is a dict {'en','ru'}:
  the client assembles it from two GETs (lang=en, lang=ru) and writes per
  language.

  write (WRITE-THROUGH on both sides): put_* writes to remote (waits up to
  0.5 s) AND to the local copy; a remote timeout does not break the local
  write.

All network errors and timeouts are swallowed: a dead service is the worst
case of a miss, the site works on the local copy. The "meta remote
unreachable" log line appears at most once per 30 s (a memo timestamp);
the full failure counter is unreachable_count. One httpx.AsyncClient per
instance (connection reuse; base_url from the environment).

Cover art (GET /art) is a LAZY MIRROR: a hit is saved as a file in the
local static directory web/static/artcache/mirror/ and served by the local
path /artcache/mirror/<file>, so the site keeps serving static files at
once. The artcache root is untouched: a test checks the manifest one to
one (tests/web/test_art_cache.py::test_files_unique_and_no_orphans), and
the mirror in a subdirectory stays invisible to its glob("*.jpg").

The msm-cache service contract (frozen):
  GET  /track/{video_id}          -> {"base": dict|null}
  PUT  /track/{video_id}          {"base": dict}
  GET  /bio/{artist}?lang=ru|en   -> {"bio": str|null}
  PUT  /bio/{artist}              {"lang","bio"}
  GET  /fact/{artist}/{track}?lang= -> {"fact": str|null}
  PUT  /fact/{artist}/{track}     {"lang","fact"}
  GET  /lyrics/{artist}/{track}   -> {"lyrics": dict|null}
  PUT  /lyrics/{artist}/{track}   {"data": dict}
  GET  /art/{artist}?album=...    -> cover image bytes
Artist and track in the path travel percent-encoded (quote), so "AC/DC"
does not break the path routing.
"""
import asyncio
import logging
import os
import re
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from web import metrics as web_metrics
from web.meta_cache import MetaCache, normalize_key

log = logging.getLogger("web.remote_meta_cache")

# Timeout of one request to the service: the cache must not slow down the answer.
REQUEST_TIMEOUT_SEC = 0.5
# "meta remote unreachable" at most once per 30 s (a memo timestamp).
UNREACHABLE_LOG_EVERY_SEC = 30.0
# The "service rejected the token" warning at most once per 10 minutes: this is
# not a miss but a wrong setup, and the next request does not cure it.
AUTH_LOG_EVERY_SEC = 600.0

URL_ENV = "MSM_CACHE_URL"
TOKEN_ENV = "MSM_CACHE_TOKEN"
TOKEN_FILE_ENV = "MSM_CACHE_TOKEN_FILE"
# Default with a token set and an empty MSM_CACHE_URL: the address where the
# service listens by default; in another network set MSM_CACHE_URL.
DEFAULT_BASE_URL = "http://127.0.0.1:8090"

# Local cover art directory (web/static/artcache): the mirror of the shared
# cache lives in the subdirectory mirror/.
_DEFAULT_ART_DIR = Path(__file__).resolve().parent / "static" / "artcache" / "mirror"
_ART_URL_PREFIX = "/artcache/mirror"
_IMG_EXT_BY_CT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
# Length cap of the mirror file slug (protects the FS from exotic names).
_SLUG_MAX = 120


def _read_token() -> str:
    """The service token: MSM_CACHE_TOKEN directly, else the MSM_CACHE_TOKEN_FILE file.

    The file (a secrets mount, root-only 600) is read ONCE, here, when the
    client is created; requests to the service do not read the token from
    disk. Empty, unset or unreadable = "" = the feature is off.
    """
    tok = (os.getenv(TOKEN_ENV) or "").strip()
    if tok:
        return tok
    path = (os.getenv(TOKEN_FILE_ENV) or "").strip()
    if not path:
        return ""
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError as e:
        log.warning("cannot read %s (%s): %s — shared meta cache stays off",
                    TOKEN_FILE_ENV, path, e)
        return ""


def remote_meta_cache(cfg=None, local: MetaCache | None = None,
                      transport: httpx.AsyncBaseTransport | None = None,
                      art_dir: str | Path | None = None) -> "RemoteMetaCache | None":
    """Shared cache factory from the environment: RemoteMetaCache | None.

    None = the feature is off (the caller lives on the local cache):
      - no token (neither MSM_CACHE_TOKEN nor a readable MSM_CACHE_TOKEN_FILE);
      - no local MetaCache passed (the shared layer needs a local copy for
        write-through and the mirror).
    cfg is the application Config (reserved; the address and the token are
    read from the environment directly, as in the neighbouring web
    modules). transport/art_dir are for tests only (httpx.MockTransport and
    a temporary mirror directory).
    """
    token = _read_token()
    if not token:
        return None
    if local is None:
        log.warning("remote_meta_cache: no local MetaCache — shared cache off")
        return None
    base_url = (os.getenv(URL_ENV) or "").strip() or DEFAULT_BASE_URL
    return RemoteMetaCache(local, base_url=base_url, token=token,
                           transport=transport, art_dir=art_dir)


class RemoteMetaCache:
    """Client of the shared msm-cache on top of a local MetaCache copy.

    One instance per process (the httpx.AsyncClient is reused); the local
    MetaCache is passed to the constructor and stays the owner of the
    product metrics (plays). All methods swallow network errors: the shared
    cache must not break the site's answers.
    """

    def __init__(self, local: MetaCache, base_url: str,
                 token: str = "", timeout: float = REQUEST_TIMEOUT_SEC,
                 transport: httpx.AsyncBaseTransport | None = None,
                 art_dir: str | Path | None = None) -> None:
        self.local = local
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._http = httpx.AsyncClient(
            base_url=(base_url or DEFAULT_BASE_URL).rstrip("/"),
            headers=headers, timeout=timeout, transport=transport)
        self._art_dir = Path(art_dir) if art_dir else _DEFAULT_ART_DIR
        self.unreachable_count = 0    # full counter of network failures
        # time of the last log line (time.monotonic()) or None until the first one.
        self._last_unreach_log: float | None = None
        self.auth_failures = 0        # the service rejected the token (401/403): full counter
        self._last_auth_log: float | None = None

    async def aclose(self) -> None:
        """Close the httpx client (web-app lifespan / WebPipeline.aclose)."""
        try:
            await self._http.aclose()
        except Exception:
            pass

    close = aclose  # symmetry with MetaCache

    # ---------- transport ----------

    def _note_unreachable(self) -> None:
        """Network failure: count it and log "meta remote unreachable" at most
        once per 30 s (a memo timestamp: no spam under load)."""
        self.unreachable_count += 1
        web_metrics.observe_cache("meta_remote", "unreachable")
        now = time.monotonic()
        if (self._last_unreach_log is None
                or now - self._last_unreach_log >= UNREACHABLE_LOG_EVERY_SEC):
            log.info("meta remote unreachable")
            self._last_unreach_log = now

    def _note_auth_rejected(self, status: int) -> None:
        """The service rejected the token (401/403). This is not "no such row"
        but a wrong setup: the shared cache is neither read nor written, the
        site lives on the local copy."""
        self.auth_failures += 1
        web_metrics.observe_cache("meta_remote", "unauthorized")
        now = time.monotonic()
        if (self._last_auth_log is None
                or now - self._last_auth_log >= AUTH_LOG_EVERY_SEC):
            log.warning("meta remote rejected the token (HTTP %s): shared cache "
                        "is neither read nor written, the site lives on the local cache",
                        status)
            self._last_auth_log = now

    @staticmethod
    def _path(*parts, normalize: tuple = ()) -> str:
        """Request path: every segment is percent-encoded as a whole (the
        slashes of names like "AC/DC" do not break the /{kind}/{artist}/{track}
        routing). Segments whose indexes are listed in `normalize` are first
        passed through normalize_key: the service expects a NORMALIZED key
        ("AC/DC" -> "ac dc"), a raw %2F slash in a path parameter does not
        match the FastAPI route; the normalization is idempotent and the
        same on both sides (one function, byte for byte)."""
        out = []
        for i, p in enumerate(parts):
            if p is None:
                continue
            if i in normalize:
                p = normalize_key(str(p))
            out.append(quote(str(p), safe=""))
        return "/" + "/".join(out)

    async def _get(self, path: str, params: dict | None = None) -> httpx.Response | None:
        """GET with a timeout; None = miss/failure (a failure counts as unreachable)."""
        try:
            r = await self._http.get(path, params=params)
        except Exception:
            self._note_unreachable()
            return None
        if r.status_code >= 500:
            self._note_unreachable()  # the service is down: that is "unreachable"
            return None
        if r.status_code in (401, 403):
            self._note_auth_rejected(r.status_code)
            return None
        return r  # 404 and other 4xx = an honest miss, no noise

    async def _put(self, path: str, params: dict | None, body: dict) -> bool:
        """PUT with a timeout; False = did not arrive (a failure counts as
        unreachable). The keys travel as query parameters, as in GET."""
        try:
            r = await self._http.put(path, params=params, json=body)
        except Exception:
            self._note_unreachable()
            return False
        if r.status_code >= 500:
            self._note_unreachable()
        elif r.status_code in (401, 403):
            self._note_auth_rejected(r.status_code)
        return 200 <= r.status_code < 300

    @staticmethod
    def _text_field(r: httpx.Response | None, key: str) -> str | None:
        """A string JSON field of the answer: None = miss/garbage/failure."""
        if r is None or r.status_code != 200:
            return None
        try:
            j = r.json()
        except ValueError:
            return None
        if not isinstance(j, dict):
            return None
        v = j.get(key)
        return v if isinstance(v, str) and v else None

    # ---------- meta_track (cards) ----------

    async def get_track(self, video_id: str) -> dict | None:
        """Card by video_id in the local cache contract:
        {'base': dict, 'tracks': list|None, 'plays': int} or None.

        Remote hit: the base of the service + write-through to the local
        copy (tracks/plays come from the local row: the service stores no
        track list, and plays is a local product metric). Remote miss: the
        local row as is + push-on-read of its base to the service. Both
        miss: None.
        """
        vid = (video_id or "").strip()
        if not vid:
            return None
        r = await self._get(self._path("track", vid))
        base = None
        if r is not None and r.status_code == 200:
            try:
                j = r.json()
                if isinstance(j, dict) and isinstance(j.get("base"), dict) \
                        and j["base"]:
                    base = j["base"]
            except ValueError:
                base = None
        if base is not None:
            # the site's record carries the title under track only, while the
            # bot reads title. Patched in place (created_ts/hits of the row are
            # stored by the service), otherwise the bot reads old records with
            # an empty title
            if base.get("track") and not base.get("title"):
                base = {**base, "title": base["track"]}
                await self._put(self._path("track", vid), None, {"base": base})
            # write-through of the read: the local copy must appear (put does
            # not touch the local tracks/plays of an existing row)
            await self.local.put_track(vid, base, None)
            loc = await self.local.get_track(vid)
            if loc is not None:
                return {"base": base, "tracks": loc.get("tracks"),
                        "plays": int(loc.get("plays") or 0)}
            return {"base": base, "tracks": None, "plays": 0}
        # remote miss/failure: the local copy; a hit is valuable data,
        # return it AND push it to remote (a one-off, fail-tolerant send)
        loc = await self.local.get_track(vid)
        if loc is not None and loc.get("base"):
            await self._put(self._path("track", vid), None,
                            {"base": loc["base"]})
            return loc
        return None

    async def put_track(self, video_id: str, base: dict,
                        tracks: list | None = None) -> None:
        """Write the card to remote (base) AND to the local copy (base+tracks).

        plays are product metrics: local-only, never the shared cache:
        only base travels to the service; the counter lives in the local
        meta_track row (a local put does not touch the plays of an existing
        row).
        """
        await self._put(self._path("track", video_id), None,
                        {"base": dict(base or {})})
        await self.local.put_track(video_id, base, tracks)

    # ---------- meta_artist (bios) ----------

    async def get_bio(self, artist: str) -> dict | None:
        """Bio {'en': str|None, 'ru': str|None} or None.

        The service stores one string per language: the client assembles
        the dict from two GETs (in parallel). Remote hit: write-through of
        the languages to the local copy; a language the service does not
        know is taken from the local copy and pushed (push-on-read per
        language). Both remote miss: the local row + a push of the
        languages present. A partial bio is allowed (the ru translation is
        bought separately from the en original).
        """
        if not (artist or "").strip():
            return None
        bio_q = {"artist": artist}
        r_en, r_ru = await asyncio.gather(
            self._get("/bio", {**bio_q, "lang": "en"}),
            self._get("/bio", {**bio_q, "lang": "ru"}),
        )
        en = self._text_field(r_en, "bio")
        ru = self._text_field(r_ru, "bio")
        if en is not None or ru is not None:
            if en is not None:
                await self.local.put_bio(artist, "en", en)
            if ru is not None:
                await self.local.put_bio(artist, "ru", ru)
            if en is None or ru is None:
                # the missing language: from the local copy and into the service (valuable data)
                loc = await self.local.get_bio(artist)
                if loc:
                    if en is None and loc.get("en"):
                        en = loc["en"]
                        await self._put("/bio", bio_q, {"lang": "en", "bio": en})
                    if ru is None and loc.get("ru"):
                        ru = loc["ru"]
                        await self._put("/bio", bio_q, {"lang": "ru", "bio": ru})
            return {"en": en, "ru": ru}
        loc = await self.local.get_bio(artist)
        if loc is not None and (loc.get("en") or loc.get("ru")):
            if loc.get("en"):
                await self._put("/bio", bio_q, {"lang": "en", "bio": loc["en"]})
            if loc.get("ru"):
                await self._put("/bio", bio_q, {"lang": "ru", "bio": loc["ru"]})
            return loc
        return None

    async def put_bio(self, artist: str, lang: str, bio: str) -> None:
        """Write the bio of ONE language ('en'|'ru') to remote AND to the local
        copy (the other language is untouched: the translation is bought separately)."""
        lang = (lang or "").strip().lower()
        await self._put("/bio", {"artist": artist}, {"lang": lang, "bio": bio})
        await self.local.put_bio(artist, lang, bio)

    # ---------- meta_fact (facts) ----------

    async def get_fact(self, artist: str, track: str, lang: str) -> str | None:
        """Fact by (artist, track, lang): remote -> local (push-on-read)."""
        lang = (lang or "").strip().lower()
        if not (artist or "").strip() or not (track or "").strip() or not lang:
            return None
        fact_q = {"artist": artist, "track": track}
        r = await self._get("/fact", {**fact_q, "lang": lang})
        fact = self._text_field(r, "fact")
        if r is not None:
            # the remote answer arrived: the row exists or not (a failure is counted in _get)
            web_metrics.observe_cache("remote_fact", "hit" if fact else "miss")
        if fact:
            await self.local.put_fact(artist, track, lang, fact)
            return fact
        loc = await self.local.get_fact(artist, track, lang)
        if loc:
            await self._put("/fact", fact_q, {"lang": lang, "fact": loc})
            return loc
        return None

    async def put_fact(self, artist: str, track: str, lang: str,
                       fact: str) -> None:
        """Write the fact to remote AND to the local copy."""
        lang = (lang or "").strip().lower()
        await self._put("/fact", {"artist": artist, "track": track},
                        {"lang": lang, "fact": fact})
        await self.local.put_fact(artist, track, lang, fact)

    # ---------- meta_lyrics (lyrics) ----------

    async def get_lyrics(self, artist: str, track: str) -> dict | None:
        """Lyrics in the local cache contract: {'synced','plain','provider',
        'created_ts'} or None (a negative row with provider='none' is a hit
        too, as locally). Remote hit: write-through to the local copy; miss:
        the local row + push-on-read."""
        if not (artist or "").strip() or not (track or "").strip():
            return None
        lyr_q = {"artist": artist, "track": track}
        r = await self._get("/lyrics", lyr_q)
        data = None
        if r is not None:
            web_metrics.observe_cache("remote_lyrics", "hit" if r.status_code == 200 else "miss")
        if r is not None and r.status_code == 200:
            try:
                j = r.json()
                if isinstance(j, dict) and isinstance(j.get("lyrics"), dict):
                    data = j["lyrics"]
            except ValueError:
                data = None
        if data is not None:
            synced = data.get("synced") if isinstance(data.get("synced"), str) else None
            plain = data.get("plain") if isinstance(data.get("plain"), str) else None
            provider = (data.get("provider") or "").strip() or "lrclib"
            try:
                dur = int(data["duration_sec"]) if data.get("duration_sec") else None
            except (TypeError, ValueError):
                dur = None
            await self.local.put_lyrics(artist, track, synced, plain,
                                        provider=provider, duration_sec=dur)
            try:
                created = float(data.get("created_ts") or 0.0) or time.time()
            except (TypeError, ValueError):
                created = time.time()
            return {"synced": synced, "plain": plain, "provider": provider,
                    "created_ts": created}
        loc = await self.local.get_lyrics(artist, track)
        if loc is not None:
            await self._put("/lyrics", lyr_q, {"data": {
                "synced": loc.get("synced"), "plain": loc.get("plain"),
                "provider": loc.get("provider") or "lrclib"}})
            return loc
        return None

    async def put_lyrics(self, artist: str, track: str,
                         synced: str | None, plain: str | None,
                         provider: str = "lrclib",
                         duration_sec: int | None = None) -> None:
        """Write the lyrics to remote ({"data": {...}}) AND to the local copy."""
        await self._put("/lyrics", {"artist": artist, "track": track}, {"data": {
            "synced": synced, "plain": plain,
            "provider": provider or "lrclib",
            "duration_sec": duration_sec}})
        await self.local.put_lyrics(artist, track, synced, plain,
                                    provider=provider, duration_sec=duration_sec)

    # ---------- cover art (a lazy mirror into the local static files) ----------

    async def get_art(self, artist: str, album: str | None = None) -> str | None:
        """Artist (album) cover: GET /art -> a file in the local static
        directory -> the web path /artcache/mirror/<slug>.<ext>, or None.

        An already downloaded mirror file is served WITHOUT the network.
        A network failure, a miss or a non-image answer = None: the caller
        goes to the default or the live source. The mirror file survives
        restarts and is not managed by the cleanups (the directory can be
        wiped whole: it downloads again).
        """
        artist = (artist or "").strip()
        if not artist:
            return None
        album = (album or "").strip() or None
        slug = normalize_key(artist) + (f"-{normalize_key(album)}" if album else "")
        slug = re.sub(r"[^\w\-]+", "-", slug)[:_SLUG_MAX].strip("-") or "art"
        for ext in _IMG_EXT_BY_CT.values():
            if (self._art_dir / (slug + ext)).is_file():
                return f"{_ART_URL_PREFIX}/{slug}{ext}"
        art_q = {"artist": artist}
        if album:
            art_q["album"] = album
        r = await self._get("/art", art_q)
        if r is None or r.status_code != 200 or not r.content:
            return None
        ct = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
        if not ct.startswith("image/"):
            return None  # the service answered with a non-image body (an error text)
        ext = _IMG_EXT_BY_CT.get(ct, ".jpg")
        try:
            self._art_dir.mkdir(parents=True, exist_ok=True)
            (self._art_dir / (slug + ext)).write_bytes(r.content)
        except OSError as e:
            log.warning("art mirror write failed (%s): %s", self._art_dir, e)
            return None
        return f"{_ART_URL_PREFIX}/{slug}{ext}"
