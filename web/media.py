"""Audio cache of the web card: streaming with Range + a file to download with tags.

Two layers of the cache in temp/web-media/:
  {video_id}.m4a        the stream copy (the remux of the engine without tags:
                        faster to prepare, tags and cover are optional for
                        the player);
  {video_id}.tagged.m4a the copy for /api/download: canonical artist/title/album
                        + the iTunes cover by the same cascade as the card in
                        web/pipeline.py (MetadataService.resolve +
                        tag_enrichment.enrich).
Next to them live the service files {video_id}.info.json (the info_dict of
yt-dlp, the input of the cascade), {video_id}.thumb.jpg (the yt-dlp
thumbnail, the fallback cover) and {video_id}.name.json (the ready file
name for Content-Disposition).

The engine (services/) is not changed, only imported. download_audio of the
engine is asynchronous (it drives yt-dlp itself through a subprocess), the
heavy synchronous operations (files, ffmpeg tags) go to the threadpool
through asyncio.to_thread.

Fast path of the stream (start delay of a track): a dedicated yt-dlp call
without --extract-audio/--audio-quality. The engine's own flag pair pulls a full ffmpeg
VBR re-encode (5-15 s of CPU per track). The format bestaudio[ext=m4a]/...
prefers a ready AAC/m4a (YouTube itag 140): the file is playable right after
the download. A non-m4a container (webm/opus/...) is remuxed by copying the
codec (ffmpeg -acodec copy: seconds, without a re-encode); a failed remux or
yt-dlp is a fallback to the engine download_audio. The network flags
(cookies / EJS solver) and the binary are shared with the engine:
MediaService._ytdlp_net_args + _YTDLP_BIN. The common prepare ceiling is
_PREPARE_TIMEOUT (~150 s) for the fast path plus the fallback.

TTL cleanup: bot/handler.py starts cleanup_temp only inside the Telegram
bot (every 10th request), under the web app nobody calls it, so a dedicated
background job in web/app.py (lifespan) cleans the same TEMP_DIR with the
same TTL from config. cleanup_temp walks by mtime, so fresh (downloading)
files are not touched; web-media files older than the TTL are deleted as an
ordinary cache.

Audio pool of popular tracks (500 MB, stream copies only):
before the TTL deletion the top played {vid}.m4a (top_played by the plays
counter of web/meta_cache.py, which /api/stream increments) move to
cache_dir/pool/: the second source of the stream, not expiring by TTL (it
lives by eviction by plays when the WEB_AUDIO_POOL_MB ceiling overflows).
The tagged copies and the service files keep the TTL behaviour.

Concurrent access: an asyncio.Lock per video_id + a double-check: parallel
requests for one track do not download it twice (the second one waits for
the lock and finds the file).
"""
import asyncio
import json
import logging
import os
import re
import shutil
import time
from pathlib import Path

from fastapi import Response
from fastapi.responses import StreamingResponse

import config
from config import Config, TEMP_DIR
from services import tag_enrichment
from services.media import MediaService, _YTDLP_BIN, _slot, cleanup_temp
from services.metadata import MetadataService, _clean_channel, pretty_title
from services.url_policy import allowed_link_host
from web import metrics
from web.links import LinkStore
from web.meta_cache import MetaCache

log = logging.getLogger("web.media")

# A valid video_id: YouTube is [A-Za-z0-9_-]{11}, SoundCloud is digits,
# Bandcamp/VK is digits and underscores. Everything else (dots, slashes,
# unicode) is garbage: 404 without touching the disk (a guard against path
# traversal through a cache file name).
_VID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

_CHUNK = 256 * 1024            # size of a served chunk
_META_TIMEOUT = 15.0           # Last.fm/iTunes cascade for the download tags
_PREPARE_TIMEOUT = 150.0       # prepare ceiling of one track (fast path + fallback)
_REMUX_TIMEOUT = 30.0          # remux by copying takes seconds; 30 s with a margin
# fast format: a ready m4a (AAC) without a re-encode; aac is the ADTS container,
# which is remuxed to m4a by copying; the last fallback is any best audio
_FAST_FMT = "bestaudio[ext=m4a]/bestaudio[ext=aac]/bestaudio"
_MEDIA_EXTS = (".m4a", ".mp3", ".webm", ".opus", ".aac", ".ogg")

# ---------- audio pool of popular tracks ----------
# 500 MB (env WEB_AUDIO_POOL_MB), stream copies only: the tagged copies of
# visitor downloads are not protected. The cleanup (lifespan) moves the top
# played files to cache_dir/pool/ before deleting {vid}.m4a; pool/ is the
# second source of /api/stream, its content lives by eviction by plays, not
# by TTL. The temp cleanup does not touch the pool: the mtime of the pool
# files is refreshed on every cleanup pass and on every serve (cleanup_temp
# walks by mtime).
DEFAULT_POOL_MB = 500.0
_POOL_TOP = 200                # size of the top_played list, the core of the pool
# stream copy in the cache root: {vid}.m4a / {vid}.mp3 (tagged/info/thumb are not pool)
_STREAM_NAME_RE = re.compile(r"^(?P<vid>[A-Za-z0-9_-]{1,64})\.(?:m4a|mp3)$")


def _pool_limit_bytes() -> int:
    """Pool ceiling from the WEB_AUDIO_POOL_MB env (MB, default 500); empty or
    garbage gives the default (a broken env must not break the cleanup)."""
    raw = os.getenv("WEB_AUDIO_POOL_MB")
    try:
        mb = float(raw) if raw is not None and str(raw).strip() else DEFAULT_POOL_MB
    except ValueError:
        log.warning("WEB_AUDIO_POOL_MB=%r is not a number, using default %s",
                    raw, DEFAULT_POOL_MB)
        mb = DEFAULT_POOL_MB
    return int(max(0.0, mb) * 1024 * 1024)


def valid_video_id(video_id: str) -> bool:
    """video_id is safe as a cache file name (and generally looks like an engine id)."""
    return bool(_VID_RE.match(video_id or ""))


def _sanitize_filename(name: str) -> str:
    """File name without the service characters of the FS and headers; up to 120 characters."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", name or "")
    name = re.sub(r"\s+", " ", name).strip(" .")
    return name[:120].strip()


def content_type_for(path: Path) -> str:
    """mp3 is the only fallback of the engine; everything else is m4a/audio mp4."""
    return "audio/mpeg" if path.suffix == ".mp3" else "audio/mp4"


# ---------- Range serving ----------

def _iter_file(path: Path, start: int, end: int):
    """Synchronous generator of the file slice [start, end]: StreamingResponse
    takes it to the threadpool itself, the event loop is not blocked."""
    with open(path, "rb") as f:
        f.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            chunk = f.read(min(_CHUNK, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def parse_range(header: str, size: int):
    """Parsing of the Range header.

    Returns:
      "ignore": the header is broken or not in bytes; by the RFC the server
                may answer 200 with the whole body;
      []: syntactically correct, but no part falls into the file -> 416;
      [(s, e), ...]: valid parts, e is always <= size-1.
    """
    if size <= 0:
        return []
    if not header or not header.strip().lower().startswith("bytes="):
        return "ignore"
    parts = []
    for spec in header.split("=", 1)[1].split(","):
        spec = spec.strip()
        if not spec:
            continue
        try:
            if spec.startswith("-"):                       # suffix: "-500" = the last 500
                n = int(spec[1:])
                if n <= 0:
                    return "ignore"
                parts.append((max(0, size - n), size - 1))
            else:
                first, _, last = spec.partition("-")
                start = int(first)
                if start < 0:
                    return "ignore"
                if not _:                                   # "500" without a dash is broken
                    return "ignore"
                if last and int(last) < start:              # "500-100": a broken spec,
                    return "ignore"                         # RFC: ignore the whole Range
                end = min(int(last), size - 1) if last else size - 1  # "500-" = up to the end
                if start > end:                             # past the end: the part is unsatisfiable
                    continue                                # -> 416 when no parts are left
                parts.append((start, end))
        except ValueError:
            return "ignore"
    return parts


def audio_response(path: Path, range_header: str | None) -> Response:
    """Response from a cache file: 200 whole / 206 with one part / 206 multipart /
    416 with Content-Range: bytes */size. Accept-Ranges: bytes everywhere."""
    size = path.stat().st_size
    ctype = content_type_for(path)
    base = {"Accept-Ranges": "bytes", "Content-Type": ctype}

    parsed = parse_range(range_header or "", size)
    # browser cache of the repeat: private = the cache of the listener
    # only (limits and privacy are not bypassed through a shared proxy
    # cache), one day: the preview outlives the session, and a track
    # re-uploaded to YouTube is refreshed after it
    cache = {"Cache-Control": "private, max-age=86400"}
    if parsed == "ignore" or (range_header is None):
        return StreamingResponse(_iter_file(path, 0, size - 1), status_code=200,
                                 headers={**base, "Content-Length": str(size),
                                          **cache})
    if not parsed:
        return Response(status_code=416,
                        headers={**base, "Content-Range": f"bytes */{size}"})
    if len(parsed) == 1:
        start, end = parsed[0]
        return StreamingResponse(
            _iter_file(path, start, end), status_code=206,
            headers={**base, "Content-Length": str(end - start + 1),
                     "Content-Range": f"bytes {start}-{end}/{size}",
                     **cache})
    # several parts: multipart/byteranges (RFC 9110)
    boundary = f"msm-{os.urandom(8).hex()}"

    def _multi():
        for start, end in parsed:
            yield (f"\r\n--{boundary}\r\nContent-Type: {ctype}\r\n"
                   f"Content-Range: bytes {start}-{end}/{size}\r\n\r\n").encode()
            yield from _iter_file(path, start, end)
        yield f"\r\n--{boundary}--\r\n".encode()

    return StreamingResponse(_multi(), status_code=206, headers={
        **base, "Content-Type": f"multipart/byteranges; boundary={boundary}"})


# ---------- cache ----------

def _move(src: str | Path, dst: Path) -> None:
    """Move inside the cache: os.replace (atomic), shutil.move across file
    systems. Called from the threadpool."""
    try:
        os.replace(src, dst)
    except OSError:
        shutil.move(str(src), str(dst))


async def _run_cmd(args: list[str], timeout: float) -> tuple[int, bytes]:
    """A quiet subprocess (stdout -> DEVNULL) with a timeout, for the fast path
    (yt-dlp without --extract-audio and the ffmpeg remux). On a timeout AND on
    an external cancellation (the common prepare ceiling) the process is
    killed: a hung yt-dlp/ffmpeg does not outlive the caller. Returns
    (returncode, stderr)."""
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    try:
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise
    except asyncio.CancelledError:
        proc.kill()
        await proc.wait()
        raise
    return proc.returncode, stderr or b""


class WebMedia:
    """Audio cache by video_id; one instance per application process.

    meta is an optional MetaCache: the plays counter (the bump is done by
    web/app.py when a stream is served) and the top_played list for the audio
    pool; None = the pool is off (the cleanup = the plain TTL pass)."""

    def __init__(self, cfg: Config, metadata: MetadataService | None,
                 cache_dir: str | Path | None = None,
                 meta: MetaCache | None = None,
                 links: LinkStore | None = None):
        self._cfg = cfg
        self._metadata = metadata
        self._meta = meta
        # store of links to other platforms: by the identifier of a link the
        # audio is downloaded from its address; None = no links
        self._links = links
        self._svc = MediaService(cfg.max_concurrent_downloads)
        # the fast path does not go through the engine service: a separate semaphore
        # with the same limit, so a pair of parallel cards does not start N
        # yt-dlp at once
        self._fast_sem = asyncio.Semaphore(int(cfg.max_concurrent_downloads))
        self.cache_dir = Path(cache_dir) if cache_dir else TEMP_DIR / "web-media"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._locks: dict[str, asyncio.Lock] = {}

    # -- cache paths --

    @property
    def pool_dir(self) -> Path:
        """Directory of the audio pool of popular tracks; created on access."""
        d = self.cache_dir / "pool"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _audio_path(self, vid: str) -> Path | None:
        """A ready stream file (m4a or the mp3 fallback), if there is one.

        The second source is pool/ (the audio pool of popular tracks): a file
        found there is served as usual and does not count as expired (every
        prepare and cleanup touches its mtime, the TTL pass does not take it)."""
        for ext in (".m4a", ".mp3"):
            p = self.cache_dir / f"{vid}{ext}"
            if p.exists() and p.stat().st_size > 0:
                return p
        for ext in (".m4a", ".mp3"):
            p = self.cache_dir / "pool" / f"{vid}{ext}"
            if p.is_file() and p.stat().st_size > 0:
                return p
        return None

    def _info_path(self, vid: str) -> Path:
        return self.cache_dir / f"{vid}.info.json"

    def _lock(self, vid: str) -> asyncio.Lock:
        # dict operations are atomic in the event loop: no race on the creation of the lock
        lock = self._locks.get(vid)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[vid] = lock
        return lock

    def _release_lock(self, vid: str, lock: asyncio.Lock) -> None:
        """Remove the lock while holding it: the dictionary does not grow without
        bound. Safe with the double-check: the waiters wake up and find the
        file on disk."""
        if self._locks.get(vid) is lock:
            self._locks.pop(vid, None)

    # -- preparation --

    @staticmethod
    def _trim_info(info: dict) -> dict:
        """The service info_dict of yt-dlp -> a compact cache digest (the input of the
        tag cascade of /api/download). The full yt-dlp sheet is not kept in the cache."""
        return {"channel": info.get("channel") or info.get("uploader") or "",
                "title": info.get("title") or "",
                "artist": info.get("artist") or "",
                "track": info.get("track") or "",
                "album": info.get("album") or "",
                "release_date": info.get("release_date") or "",
                "upload_date": info.get("upload_date") or "",
                "duration": info.get("duration") or 0}

    async def _do_engine_download(self, vid: str, url: str | None = None,
                                  link: bool = False) -> tuple[Path, dict]:
        """Downloads through the engine and moves the artefacts to the cache. Raises
        when the engine refuses (circuit open / yt-dlp timeout): the caller
        answers 404. url: the address of a link to another platform (then
        link=True: the engine gets empty network flags, the cookies and the
        YouTube solver are not taken along); without it, a YouTube video."""
        if url is None:
            url = f"https://www.youtube.com/watch?v={vid}"
        if link:
            m4a_path, thumb_path, info = await self._svc.download_audio(url, net_args=[])
        else:
            m4a_path, thumb_path, info = await self._svc.download_audio(url)
        ext = Path(m4a_path).suffix or ".m4a"
        target = self.cache_dir / f"{vid}{ext}"
        dl_dir = Path(m4a_path).parent
        try:
            await asyncio.to_thread(_move, m4a_path, target)
            # info_dict is the input of the tag cascade for /api/download
            await asyncio.to_thread(
                self._write_json, self._info_path(vid), self._trim_info(info))
            if thumb_path and Path(thumb_path).exists():
                await asyncio.to_thread(_move, thumb_path,
                                        self.cache_dir / f"{vid}.thumb.jpg")
        finally:
            # the leftovers of dl_* (empty .part and the like) do not wait for the TTL cleanup
            await asyncio.to_thread(shutil.rmtree, dl_dir, True)
        return target, info

    @staticmethod
    def _write_json(path: Path, data: dict) -> None:
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def _load_json(self, path: Path) -> dict | None:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    # -- fast path (without a re-encode) --

    async def _do_fast_download(self, vid: str) -> Path:
        """A dedicated yt-dlp call of the web cache: without --extract-audio/--audio-quality.

        The engine download_audio drives a full ffmpeg VBR re-encode (5-15 s
        of CPU per track), the main part of the start delay. Here -f prefers
        a ready m4a (AAC): the file lands in the cache playable at once; a
        non-m4a container is remuxed by copying (seconds). The cookies / EJS
        flags are the same as in the engine (MediaService._ytdlp_net_args),
        the binary is the deterministic _YTDLP_BIN of the same venv. The
        download goes straight to cache_dir: during the transfer the file is
        named {id}.<ext>.part and is not seen as a ready cache file. Raises
        on any failure: the caller goes to the fallback."""
        url = f"https://www.youtube.com/watch?v={vid}"
        outtmpl = str(self.cache_dir / f"{vid}.%(ext)s")
        args = [
            _YTDLP_BIN, "--socket-timeout", "30",
            *MediaService._ytdlp_net_args(),
            "-f", _FAST_FMT,
            "--no-playlist", "--no-warnings", "--no-progress",
            "--write-info-json",
            "-o", outtmpl, url,
        ]
        # the semaphore slot of the fast path feeds the same gauges
        # msm_ytdlp_active/waiting (this is a yt-dlp download too)
        t0 = time.perf_counter()
        async with _slot(self._fast_sem):
            rc, stderr = await _run_cmd(args, _PREPARE_TIMEOUT)
        if rc != 0:
            metrics.observe_external("ytdlp_fast", "error",
                                     time.perf_counter() - t0)
            raise RuntimeError(f"yt-dlp fast rc={rc}: "
                               f"{stderr.decode(errors='ignore')[-200:]!r}")
        metrics.observe_external("ytdlp_fast", "ok", time.perf_counter() - t0)
        src = None
        for ext in _MEDIA_EXTS:                    # m4a first: the ready file
            p = self.cache_dir / f"{vid}{ext}"
            if p.is_file() and p.stat().st_size > 0:
                src = p
                break
        if src is None:
            raise RuntimeError("yt-dlp fast: no media output")
        if src.suffix not in (".m4a", ".mp3"):     # webm/opus/aac -> remux
            src = await self._remux_to_m4a(vid, src)
        # info_dict for the tag cascade of /api/download: yt-dlp has already
        # written the full sheet next to it: replace it with a compact digest,
        # so the download does not re-download the track through the engine
        # because of a missing info.json
        info_path = self._info_path(vid)
        raw = await asyncio.to_thread(self._load_json, info_path)
        if raw:
            await asyncio.to_thread(self._write_json, info_path,
                                    self._trim_info(raw))
        return src

    async def _remux_to_m4a(self, vid: str, src: Path) -> Path:
        """Remux without a re-encode: ffmpeg -vn -acodec copy (seconds against
        5-15 s of CPU). On a failure the source is deleted (the cache must not
        collect garbage) and an exception is raised: the caller goes to the
        engine fallback, where the full --extract-audio chews any container."""
        tmp = self.cache_dir / f"{vid}.remux.m4a"
        target = self.cache_dir / f"{vid}.m4a"
        rc, stderr = await _run_cmd(
            ["ffmpeg", "-y", "-i", str(src), "-vn", "-acodec", "copy",
             str(tmp)], _REMUX_TIMEOUT)
        ok = rc == 0 and tmp.is_file() and tmp.stat().st_size > 0
        if ok:
            await asyncio.to_thread(_move, tmp, target)
        else:
            await asyncio.to_thread(tmp.unlink, True)   # an unfinished leftover
        await asyncio.to_thread(src.unlink, True)       # the source is not needed any more
        if not ok:
            raise RuntimeError(f"remux rc={rc}: "
                               f"{stderr.decode(errors='ignore')[-120:]!r}")
        return target

    def _stream_source(self, path: Path) -> str:
        """Source of the ready file for the metrics: pool (the audio pool of
        popular tracks) or cache (the cache root); fast/engine is named by the
        preparation path itself in _prepare_uncached."""
        try:
            if path.is_relative_to(self.cache_dir / "pool"):
                return "pool"
        except (AttributeError, OSError, ValueError):
            pass
        return "cache"

    async def _link_url(self, vid: str) -> str | None:
        """The address of a link to another platform for this identifier, or None.

        The record is read again at the very door of the engine: the address is
        checked by the common host policy (services/url_policy.py), whatever
        the store says. What does not pass is not a link identifier and is
        handled as a YouTube video. A failure of the store means the same and
        goes to the log; the address itself is not written to the log."""
        if self._links is None:
            return None
        try:
            record = await self._links.get(vid)
        except Exception as e:
            log.warning("link store read failed %s: %s", vid, str(e)[:120])
            return None
        if not record or not allowed_link_host(record.get("url"), config.LINK_HOSTS):
            return None
        return record["url"]

    async def _prepare_uncached(self, vid: str, link: str | None = None) -> Path:
        """Cache miss: first the fast path (without a re-encode), on any failure the
        engine --extract-audio (VBR, the quality of the bot is not touched).
        Called under the video_id lock and the common _PREPARE_TIMEOUT ceiling.

        The metrics msm_prepare_duration{path} and msm_streams_total{path}
        live here (fast/engine is known to this method only); the engine
        fallback carries the engine label even when the fast attempt has
        fallen (its failure is visible in msm_external_calls{call='ytdlp_fast'}).

        A link to another platform (link) goes straight through the
        engine with the engine label: the fast path is built on the YouTube
        format and on the cookies."""
        if link is not None:
            t0 = time.perf_counter()
            try:
                path, _ = await self._do_engine_download(vid, url=link, link=True)
            except Exception:
                metrics.observe_prepare(time.perf_counter() - t0, "engine")
                metrics.observe_stream("error", "engine")
                raise
            metrics.observe_prepare(time.perf_counter() - t0, "engine")
            metrics.observe_stream("ok", "engine")
            return path
        t0 = time.perf_counter()
        try:
            path = await self._do_fast_download(vid)
        except Exception as e:
            log.warning("fast download failed %s: %s, fallback to the engine",
                        vid, str(e)[:120])
            try:
                path, _ = await self._do_engine_download(vid)
            except Exception:
                metrics.observe_prepare(time.perf_counter() - t0, "engine")
                metrics.observe_stream("error", "engine")
                raise
            metrics.observe_prepare(time.perf_counter() - t0, "engine")
            metrics.observe_stream("ok", "engine")
            return path
        metrics.observe_prepare(time.perf_counter() - t0, "fast")
        metrics.observe_stream("ok", "fast")
        return path

    async def prepare(self, video_id: str) -> Path:
        """Audio for streaming: from the cache or a download (the first request).

        The fast path is yt-dlp without a re-encode (a ready m4a from YouTube,
        seconds instead of 5-30 s of the engine --extract-audio); on a failure
        the engine fallback. A cache hit refreshes the mtime (the file is
        alive, the TTL cleanup does not take it). Parallel requests for the
        same id wait for the lock and take it from the cache. The common
        ceiling is _PREPARE_TIMEOUT (~150 s): a hung yt-dlp does not drag the
        request to infinity, /api/stream answers 404.

        Cache hits (cache/pool) and the timeout of the ceiling feed
        msm_prepare_duration/msm_streams_total too; the prewarm from SSE
        (on_track) drives the same prepare and is counted by the same
        metrics."""
        t0 = time.perf_counter()
        path = self._audio_path(video_id)
        if path:
            self._touch(path)
            src = self._stream_source(path)
            metrics.observe_prepare(time.perf_counter() - t0, src)
            metrics.observe_stream("ok", src)
            return path
        lock = self._lock(video_id)
        async with lock:
            try:
                path = self._audio_path(video_id)          # double-check under the lock
                if path:
                    self._touch(path)
                    src = self._stream_source(path)
                    metrics.observe_prepare(time.perf_counter() - t0, src)
                    metrics.observe_stream("ok", src)
                    return path
                try:
                    # a link to another platform: the single engine path, without the fast one
                    link = await self._link_url(video_id)
                    return await asyncio.wait_for(
                        self._prepare_uncached(video_id, link), timeout=_PREPARE_TIMEOUT)
                except TimeoutError:
                    # the ceiling fired before the inner observe (cancel in
                    # flight): record the timeout here; the inner errors of
                    # _prepare_uncached are already counted by it
                    metrics.observe_stream("timeout", "engine")
                    raise
            finally:
                self._release_lock(video_id, lock)

    async def prepare_download(self, video_id: str) -> tuple[Path, str]:
        """The file to download: the tagged copy + a human-readable name.

        The same enrichment cascade as the card (MetadataService.resolve:
        yt-dlp info -> Last.fm -> iTunes artwork) + tag_enrichment.enrich (as
        the send of the bot). The copy is tagged, not the stream cache: ffmpeg
        rewrites the moov atom, and a parallel streaming of the same file
        would break.
        """
        lock = self._lock(video_id)
        async with lock:
            try:
                ext = ".mp3"
                src = self._audio_path(video_id)
                if src is not None:
                    ext = src.suffix or ".m4a"
                tagged = self.cache_dir / f"{video_id}.tagged{ext}"
                name_path = self.cache_dir / f"{video_id}.name.json"
                if tagged.exists() and name_path.exists():
                    name = self._load_json(name_path) or {}
                    if name.get("filename"):
                        return tagged, name["filename"]

                info = self._load_json(self._info_path(video_id))
                # a link to another platform: download from its address, the file
                # name comes from the engine record (artist and track); the
                # metadata cascade (Last.fm/iTunes by video_id) does not apply
                link = await self._link_url(video_id)
                if src is None or info is None:
                    # the cache/info is gone (TTL cleanup): download again; without
                    # channel/title the tag cascade gets empty fields
                    src, info = await self._do_engine_download(
                        video_id, url=link, link=link is not None)
                    ext = src.suffix or ".m4a"
                    tagged = self.cache_dir / f"{video_id}.tagged{ext}"

                meta = None
                if self._metadata is not None and link is None:
                    try:
                        meta = await asyncio.wait_for(
                            self._metadata.resolve(info, video_id),
                            timeout=_META_TIMEOUT)
                    except Exception as e:  # the cascade must not break the download
                        log.warning("download meta cascade failed %s: %s",
                                    video_id, str(e)[:80])

                await asyncio.to_thread(shutil.copyfile, src, tagged)
                artwork = None
                if meta and meta.artwork_path and Path(meta.artwork_path).exists():
                    artwork = meta.artwork_path
                thumb = self.cache_dir / f"{video_id}.thumb.jpg"
                fallback_thumb = str(thumb) if thumb.exists() else None
                artist = (getattr(meta, "artist", "") or "") or \
                    _clean_channel(info.get("channel") or "")
                title = (getattr(meta, "track", "") or "") or \
                    pretty_title(info.get("title") or "")
                if link is not None:
                    # for a track of another platform the artist and the title are
                    # named by the engine (Bandcamp repeats the artist in the title)
                    artist = (info.get("artist") or "").strip() or artist
                    title = (info.get("track") or "").strip() or title
                try:
                    await asyncio.to_thread(
                        tag_enrichment.enrich, str(tagged),
                        track=title, artist=artist,
                        album=(getattr(meta, "album", "") or ""),
                        year=(getattr(meta, "year", "") or ""),
                        artwork=artwork, fallback_thumb=fallback_thumb)
                except Exception:
                    log.exception("enrich failed %s, serving without tags", video_id)

                a_s = _sanitize_filename(artist)
                t_s = _sanitize_filename(title)
                if a_s and t_s:
                    filename = f"{a_s} - {t_s}{ext}"
                elif t_s:
                    filename = f"{t_s}{ext}"
                elif a_s:
                    filename = f"{a_s}{ext}"
                else:
                    filename = f"{video_id}{ext}"
                await asyncio.to_thread(
                    self._write_json, name_path, {"filename": filename})
                return tagged, filename
            finally:
                self._release_lock(video_id, lock)

    @staticmethod
    def _touch(path: Path) -> None:
        """mtime forward: the TTL cleanup walks by mtime, an alive (played) track
        is not deleted. A cheap syscall: allowed on every access to the cache."""
        try:
            os.utime(path)
        except OSError:
            pass

    def touch(self, video_id: str) -> None:
        """Refresh the mtime of the cache file (the file is served right now)."""
        path = self._audio_path(video_id)
        if path:
            self._touch(path)

    # -- audio pool of popular tracks --

    def _pool_files(self) -> list[tuple[str, Path, float, int]]:
        """Pool files: [(vid, path, mtime, size)] (sync, called from the threadpool)."""
        out = []
        try:
            for p in sorted(self.pool_dir.iterdir()):
                m = _STREAM_NAME_RE.match(p.name)
                if not m or not p.is_file():
                    continue
                try:
                    st = p.stat()
                except OSError:
                    continue
                if st.st_size > 0:
                    out.append((m.group("vid"), p, st.st_mtime, st.st_size))
        except OSError:
            pass
        return out

    def _pool_evict_sync(self, top: dict[str, int], limit: int) -> int:
        """Eviction: pool/ is above the limit, the file with the least plays
        (the oldest on a tie) goes, until it fits. Returns the number removed."""
        removed = 0
        while True:
            files = self._pool_files()
            total = sum(f[3] for f in files)
            if total <= limit or not files:
                return removed
            victim = min(files, key=lambda f: (top.get(f[0], 0), f[2], f[0]))
            try:
                victim[1].unlink()
                removed += 1
                log.info("audio pool evict %s (plays=%d, pool %.1fMB > %.1fMB)",
                         victim[1].name, top.get(victim[0], 0),
                         total / 1048576.0, limit / 1048576.0)
            except OSError:
                return removed

    def _pool_make_room_sync(self, plays: int, size: int, limit: int,
                             top: dict[str, int]) -> bool:
        """Room for a candidate in a full pool: files with fewer plays than the
        candidate (the least, the oldest on a tie) go one by one until the
        candidate fits. False = there are no losers in the pool, the candidate
        stays outside the pool.

        Without this step a pool filled to the limit froze: the eviction above
        fires only above the limit, and the move needs room below it."""
        while True:
            files = self._pool_files()
            if sum(f[3] for f in files) + size <= limit:
                return True
            losers = [f for f in files if top.get(f[0], 0) < plays]
            if not losers:
                return False
            victim = min(losers, key=lambda f: (top.get(f[0], 0), f[2], f[0]))
            try:
                victim[1].unlink()
                log.info("audio pool evict %s (plays=%d) for a track with plays=%d",
                         victim[1].name, top.get(victim[0], 0), plays)
            except OSError:
                return False

    def _pool_move_sync(self, path: Path) -> Path:
        """Move of the stream copy to the pool + mtime forward (does not count as expired)."""
        dst = self.pool_dir / path.name
        _move(path, dst)
        try:
            os.utime(dst)
        except OSError:
            pass
        return dst

    def _expiring_stream_copies(self, cutoff: float) -> list[tuple[int, float, Path, int, str]]:
        """Stream copies in the cache root with mtime < cutoff: [(plays_placeholder,
        mtime, path, size, vid)]: sorting and filtering by plays go further (sync)."""
        out = []
        try:
            for p in sorted(self.cache_dir.iterdir()):
                m = _STREAM_NAME_RE.match(p.name)
                if not m or not p.is_file():
                    continue
                try:
                    st = p.stat()
                except OSError:
                    continue
                if st.st_size > 0 and st.st_mtime < cutoff:
                    out.append((0, st.st_mtime, p, st.st_size, m.group("vid")))
        except OSError:
            pass
        return out

    def _pool_touch_all_sync(self) -> None:
        """mtime of all pool files forward: cleanup_temp walks TEMP_DIR
        recursively (web-media/pool included) and cuts by mtime; the pool lives
        by its own eviction by plays, so it is refreshed on every cleanup pass."""
        for _, p, _, _ in self._pool_files():
            try:
                os.utime(p)
            except OSError:
                pass

    async def pool_sweep(self, ttl_minutes: int) -> int:
        """One step of the audio pool, before cleanup_temp (500 MB, stream copies only):

        1) eviction: pool/ is above the limit, files with the least plays
           go (the oldest on a tie);
        2) rescue: {vid}.m4a/.mp3 in the cache root, ready for the TTL deletion
           and inside top_played(200), move to pool/: the more popular first,
           while the total size of the pool with the file <= the limit; in a
           full pool room for a candidate is freed by files with fewer plays;
        3) the mtime of the pool forward (see _pool_touch_all_sync).

        Returns the number of moved files; never raises."""
        if self._meta is None:
            return 0
        try:
            top = dict(await self._meta.top_played(_POOL_TOP))
        except Exception:
            return 0  # MetaCache swallows its own errors; this is a second guard
        limit = _pool_limit_bytes()
        cutoff = time.time() - max(0, int(ttl_minutes)) * 60
        moved = 0
        try:
            await asyncio.to_thread(self._pool_evict_sync, top, limit)
            candidates = await asyncio.to_thread(
                self._expiring_stream_copies, cutoff)
            # top played only; the more popular first (when room is short the
            # pool gets the most played), on a tie the older first
            cand = [(top[vid], mtime, path, size, vid)
                    for _, mtime, path, size, vid in candidates if vid in top]
            cand.sort(key=lambda c: (-c[0], c[1], c[4]))
            pool_size = sum(f[3] for f in
                            await asyncio.to_thread(self._pool_files))
            pooled = {f[0] for f in await asyncio.to_thread(self._pool_files)}
            for plays, _, path, size, vid in cand:
                if vid in pooled:
                    continue  # already in the pool: a move would only double the size count
                if size > limit:
                    continue  # larger than the whole pool: nobody is evicted for it
                if pool_size + size > limit:
                    # the pool is full: room is freed only for a more played track
                    made = await asyncio.to_thread(
                        self._pool_make_room_sync, plays, size, limit, top)
                    if not made:
                        continue  # this one does not fit, a younger one may be smaller
                    pool_size = sum(f[3] for f in
                                    await asyncio.to_thread(self._pool_files))
                await asyncio.to_thread(self._pool_move_sync, path)
                pool_size += size
                pooled.add(vid)
                moved += 1
                log.info("audio pool rescue %s (plays=%d)", path.name, plays)
            await asyncio.to_thread(self._pool_touch_all_sync)
        except Exception:
            log.exception("audio pool sweep failed")
        return moved

    async def cleanup_with_pool(self, ttl_minutes: int) -> int:
        """Background cleanup (the lifespan of web/app.py): first the step of the
        audio pool (the top played stream copies move to pool/ before the
        deletion), then the engine cleanup_temp, which removes everything old
        in TEMP_DIR ({vid}.tagged.m4a and the service files of web-media
        included, the usual TTL), but the pool files were just touched with
        the mtime forward and never count as "expired". Returns the number
        removed by cleanup_temp."""
        await self.pool_sweep(ttl_minutes)
        return await asyncio.to_thread(cleanup_temp, ttl_minutes)
