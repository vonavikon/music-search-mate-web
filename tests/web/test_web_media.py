"""Tests of the media endpoints and SSE (tests/web/). No network: yt-dlp
(MediaService), the metadata cascade and the ffmpeg tags are mocked; the cache
lives in the pytest temporary directory."""
import asyncio
import json
import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut
from services.metadata import MetaOut

_SIZE = 5000  # a "track" of 5000 pattern bytes


# ---------- helpers ----------

def _cand(vid="abc12345678", title="Nirvana - Smells Like Teen Spirit",
          channel="Nirvana - Topic", score=0.9):
    return Candidate(vid, title, channel, 240, 1000, score, source="youtube")


def _out(**kw):
    base = dict(intent="this_track", signals={}, queries=["q"], assoc=[],
                candidates=[], best_index=-1, confidence="high")
    base.update(kw)
    return SearchOut(**base)


@pytest.fixture
def media_engine(monkeypatch, tmp_path):
    """Replaces MediaService.download_audio: writes a fixture file into the dl
    directory, returns (path, thumb, info). Counts calls, the base for the
    cache tests."""
    state = {"calls": 0, "raise": None, "sleep": 0.0}

    async def fake_download(self, url, on_progress=None):
        state["calls"] += 1
        if state["sleep"]:
            await asyncio.sleep(state["sleep"])
        if state["raise"] is not None:
            raise state["raise"]
        dl_dir = tmp_path / "dl_x"
        dl_dir.mkdir(exist_ok=True)
        f = dl_dir / "track.m4a"
        f.write_bytes(bytes(range(256)) * (_SIZE // 256) + b"\x00" * (_SIZE % 256))
        vid = url.rsplit("=", 1)[-1]
        return (str(f), None,
                {"id": vid, "channel": "Nirvana - Topic",
                 "title": "Nirvana - Smells Like Teen Spirit (Official Video)"})

    monkeypatch.setattr("services.media.MediaService.download_audio", fake_download)
    return state


@pytest.fixture
def fast_dl(monkeypatch):
    """Replaces web.media._run_cmd (the fast path): yt-dlp "downloads" a file
    by the -o template (+ info.json), the ffmpeg remux copies the bytes.
    Controls: ext (.m4a/.webm/...), yt_rc / ffmpeg_rc (a non-zero rc = the
    command "failed"). Overrides the autouse stub _no_real_subprocess from
    conftest (LIFO)."""
    state = {"yt": [], "ffmpeg": [], "ext": ".m4a", "yt_rc": 0, "ffmpeg_rc": 0}

    async def fake_run_cmd(args, timeout):
        if "yt-dlp" in args[0]:
            state["yt"].append(args)
            if state["yt_rc"] != 0:
                return state["yt_rc"], b"yt-dlp fast test failure"
            i = args.index("-o")
            out = args[i + 1]
            media = out.replace("%(ext)s", state["ext"].lstrip("."))
            Path(media).write_bytes(
                bytes(range(256)) * (_SIZE // 256) + b"\x00" * (_SIZE % 256))
            if "--write-info-json" in args:
                info = out.replace("%(ext)s", "info.json")
                Path(info).write_text(json.dumps({
                    "id": "x", "channel": "Nirvana - Topic",
                    "title": "Nirvana - Smells Like Teen Spirit (Official Video)",
                    "duration": 240}), encoding="utf-8")
            return 0, b""
        state["ffmpeg"].append(args)
        if state["ffmpeg_rc"] != 0:
            return state["ffmpeg_rc"], b"ffmpeg remux test failure"
        src = Path(args[args.index("-i") + 1])
        Path(args[-1]).write_bytes(src.read_bytes())
        return 0, b""

    monkeypatch.setattr("web.media._run_cmd", fake_run_cmd)
    return state


@pytest.fixture
def resolve_meta(monkeypatch):
    """Replaces the Last.fm/iTunes cascade (as test_api.card_meta does)."""
    state = {"meta": None, "calls": 0}

    async def fake_resolve(self, info, video_id):
        state["calls"] += 1
        return state["meta"]

    monkeypatch.setattr("services.metadata.MetadataService.resolve", fake_resolve)
    return state


@pytest.fixture
def enrich(monkeypatch):
    """ffmpeg tags -> no-op (calls are counted, the file is not changed)."""
    state = {"calls": []}

    def fake_enrich(path, *, track, artist, album="", year="",
                    artwork=None, fallback_thumb=None):
        state["calls"].append({"path": path, "track": track, "artist": artist,
                               "album": album, "artwork": artwork})
        return path

    monkeypatch.setattr("services.tag_enrichment.enrich", fake_enrich)
    return state


def _client(monkeypatch, tmp_path, **env):
    """The application with the cache in tmp_path, no background cleanup and a free search."""
    base = {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
            "LASTFM_API_KEY": "", "WEB_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_MEDIA_CACHE_DIR": str(tmp_path / "web-media"),
            "WEB_CLEANUP_INTERVAL_SEC": "0"}
    base.update(env)
    for k, v in base.items():
        monkeypatch.setenv(k, v)
    return TestClient(web_app.create_app())


def _parse_sse(text: str) -> list[dict]:
    events = []
    for block in text.strip().split("\n\n"):
        if block.startswith("event: "):
            continue  # a named frame (event: cand, the cover queue)
        for line in block.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))
    return events


# ---------- /api/stream: Range ----------

def test_stream_full_200_no_range(monkeypatch, tmp_path, media_engine):
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/stream/vid11111111")
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/mp4"
    assert r.headers["accept-ranges"] == "bytes"
    assert int(r.headers["content-length"]) == _SIZE
    assert len(r.content) == _SIZE


def test_stream_range_206_single_part(monkeypatch, tmp_path, media_engine):
    with _client(monkeypatch, tmp_path) as c:
        full = c.get("/api/stream/vid11111111").content
        r = c.get("/api/stream/vid11111111", headers={"Range": "bytes=100-299"})
    assert r.status_code == 206
    assert r.headers["content-type"] == "audio/mp4"
    assert r.headers["content-range"] == f"bytes 100-299/{_SIZE}"
    assert int(r.headers["content-length"]) == 200
    assert r.content == full[100:300]  # an exact slice of the full file


def test_stream_range_206_multipart(monkeypatch, tmp_path, media_engine):
    with _client(monkeypatch, tmp_path) as c:
        full = c.get("/api/stream/vid11111111").content
        r = c.get("/api/stream/vid11111111",
                  headers={"Range": "bytes=0-9,100-109"})
    assert r.status_code == 206
    assert r.headers["content-type"].startswith("multipart/byteranges; boundary=")
    body = r.content
    # both parts are present in full, with correct Content-Range
    assert full[0:10] in body and full[100:110] in body
    assert b"Content-Range: bytes 0-9/5000" in body
    assert b"Content-Range: bytes 100-109/5000" in body
    # the parts do not overlap and end with the boundary
    assert body.rstrip().endswith(b"--")


def test_stream_range_end_clamped_to_size(monkeypatch, tmp_path, media_engine):
    """An end beyond the end of the file is clamped to size-1: a valid 206."""
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/stream/vid11111111", headers={"Range": "bytes=4990-999999"})
    assert r.status_code == 206
    assert r.headers["content-range"] == f"bytes 4990-4999/{_SIZE}"
    assert len(r.content) == 10


def test_stream_range_start_beyond_end_416(monkeypatch, tmp_path, media_engine):
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/stream/vid11111111", headers={"Range": "bytes=6000-"})
    assert r.status_code == 416
    assert r.headers["content-range"] == f"bytes */{_SIZE}"


# ---------- /api/stream: cache and errors ----------

def test_stream_second_request_from_cache(monkeypatch, tmp_path, media_engine):
    with _client(monkeypatch, tmp_path) as c:
        r1 = c.get("/api/stream/vid22222222")
        r2 = c.get("/api/stream/vid22222222",
                   headers={"Range": "bytes=0-99"})
    assert r1.status_code == 200 and r2.status_code == 206
    assert media_engine["calls"] == 1  # no re-download


def test_stream_garbage_id_404(monkeypatch, tmp_path, media_engine):
    with _client(monkeypatch, tmp_path) as c:
        # a garbage id: path injection and unsafe characters are cut off before the disk
        assert c.get("/api/stream/..%2Fetc%2Fpasswd").status_code == 404
        assert c.get("/api/stream/bad..id").status_code == 404
        assert c.get("/api/stream/").status_code == 404
    assert media_engine["calls"] == 0  # the engine was not called


def test_stream_engine_fail_404(monkeypatch, tmp_path, media_engine):
    media_engine["raise"] = RuntimeError("yt-dlp circuit open")
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/stream/vid33333333")
    assert r.status_code == 404
    assert "detail" in r.json() and "yt-dlp" not in r.json()["detail"]


def _minimal_cfg():
    """A minimal Config for WebMedia (no access to .env secrets)."""
    from config import Config
    return Config(
        bot_token="t", bothub_api_key="", bothub_base="", llm_model="",
        llm_model_sonar="", max_concurrent_downloads=1, temp_ttl_minutes=30,
        user_rate_limit_per_hour=20, lastfm_api_key="",
        langfuse_public_key="", langfuse_secret_key="", langfuse_host="",
        langfuse_environment="development", tg_api_id=0,
        local_bot_api_url="", allowed_user_ids=(), bot_owner_id=0,
        search_daily_limit=1, url_daily_limit=1, global_daily_search_budget=1,
        fact_daily_limit=1, global_daily_fact_budget=1, video_daily_limit=1,
        sends_daily_limit=1, url_allowed_hosts=(), data_retention_days=1,
    )


def test_prepare_concurrent_single_download(monkeypatch, tmp_path, media_engine):
    """Concurrent prepare calls for one id download once (lock + double-check)."""
    from web.media import WebMedia
    media_engine["sleep"] = 0.05
    media = WebMedia(_minimal_cfg(), None, cache_dir=tmp_path / "web-media")

    async def run():
        return await asyncio.gather(*(media.prepare("vid44444444") for _ in range(3)))

    paths = asyncio.run(run())
    assert media_engine["calls"] == 1
    assert all(p == paths[0] for p in paths)


# ---------- prepare: the fast path without transcoding ----------

def test_prepare_fast_path_downloads_ready_m4a(tmp_path, fast_dl, media_engine):
    """yt-dlp WITHOUT --extract-audio/--audio-quality: a ready m4a (AAC) is not
    re-encoded, the file is in the cache right after the download, the engine
    is not called."""
    from web.media import WebMedia
    media = WebMedia(_minimal_cfg(), None, cache_dir=tmp_path / "web-media")
    path = asyncio.run(media.prepare("fast1111111"))
    assert path.name == "fast1111111.m4a"
    assert path.is_file() and path.stat().st_size == _SIZE
    (args,) = fast_dl["yt"]
    i = args.index("-f")
    assert args[i + 1] == "bestaudio[ext=m4a]/bestaudio[ext=aac]/bestaudio"
    assert "--extract-audio" not in args       # no ffmpeg VBR transcoding
    assert "--audio-quality" not in args
    assert fast_dl["ffmpeg"] == []             # no remux, no re-encode
    assert media_engine["calls"] == 0          # the engine path was not needed
    # the info.json of the fast path is the input of the tag cascade, so that
    # /api/download does not re-download the track with the engine
    assert json.loads((tmp_path / "web-media" / "fast1111111.info.json")
                      .read_text(encoding="utf-8"))["channel"] == "Nirvana - Topic"


def test_prepare_fast_path_remuxes_webm(tmp_path, fast_dl, media_engine):
    """A non-m4a source (webm/opus): a remux by copying the codec, ffmpeg
    exactly once, the .webm is removed after the remux, {id}.m4a lies in the
    cache."""
    from web.media import WebMedia
    fast_dl["ext"] = ".webm"
    media = WebMedia(_minimal_cfg(), None, cache_dir=tmp_path / "web-media")
    path = asyncio.run(media.prepare("fast2222222"))
    assert path.name == "fast2222222.m4a"
    assert path.is_file() and path.stat().st_size == _SIZE
    assert len(fast_dl["ffmpeg"]) == 1
    (ff,) = fast_dl["ffmpeg"]
    assert ff[0] == "ffmpeg" and "-vn" in ff
    i = ff.index("-acodec")
    assert ff[i + 1] == "copy"                  # a copy, not a re-encode
    assert not (tmp_path / "web-media" / "fast2222222.webm").exists()
    assert media_engine["calls"] == 0


def test_prepare_fast_remux_fail_falls_back_to_engine(tmp_path, fast_dl,
                                                      media_engine):
    """The remux failed (opus does not fit into m4a and the like): the engine
    path takes over with a full --extract-audio, the broken .webm is removed
    from the cache."""
    from web.media import WebMedia
    fast_dl["ext"] = ".webm"
    fast_dl["ffmpeg_rc"] = 1
    media = WebMedia(_minimal_cfg(), None, cache_dir=tmp_path / "web-media")
    path = asyncio.run(media.prepare("fast3333333"))
    assert path.name == "fast3333333.m4a" and path.is_file()
    assert len(fast_dl["ffmpeg"]) == 1
    assert media_engine["calls"] == 1           # fallback to the engine
    assert not (tmp_path / "web-media" / "fast3333333.webm").exists()
    assert not (tmp_path / "web-media" / "fast3333333.remux.m4a").exists()


def test_prepare_fast_ytdlp_fail_falls_back_to_engine(tmp_path, fast_dl,
                                                      media_engine):
    """The fast yt-dlp failed (rc!=0 / format unavailable): the engine fallback,
    and prepare behaves the same from the outside: a ready {id}.m4a in the
    same cache."""
    from web.media import WebMedia
    fast_dl["yt_rc"] = 1
    media = WebMedia(_minimal_cfg(), None, cache_dir=tmp_path / "web-media")
    path = asyncio.run(media.prepare("fast7777777"))
    assert path.name == "fast7777777.m4a" and path.is_file()
    assert media_engine["calls"] == 1


def test_prepare_cached_hit_skips_ytdlp_and_touches_mtime(tmp_path, fast_dl,
                                                          media_engine):
    """A repeated prepare of a ready file does NOT call yt-dlp (cache) and
    updates mtime: a popular track is not taken away by the TTL cleanup."""
    from web.media import WebMedia
    media = WebMedia(_minimal_cfg(), None, cache_dir=tmp_path / "web-media")
    p1 = asyncio.run(media.prepare("fast44444444"))
    old = time.time() - 3600
    os.utime(p1, (old, old))                    # the file has been sitting for an hour
    p2 = asyncio.run(media.prepare("fast44444444"))
    assert p2 == p1
    assert len(fast_dl["yt"]) == 1              # no re-download
    assert p2.stat().st_mtime > old             # touch extended the life of the cache


def test_prepare_total_timeout_caps_fast_path(tmp_path, fast_dl, media_engine,
                                              monkeypatch):
    """The total cap of prepare: a hung yt-dlp is cancelled by the timeout,
    /api/stream gets an exception (404), not an endless wait."""
    from web.media import WebMedia
    monkeypatch.setattr("web.media._PREPARE_TIMEOUT", 0.05)

    async def hang(args, timeout):
        await asyncio.sleep(5)

    monkeypatch.setattr("web.media._run_cmd", hang)
    media = WebMedia(_minimal_cfg(), None, cache_dir=tmp_path / "web-media")
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(media.prepare("fast5555555"))
    assert media_engine["calls"] == 0           # the fallback did not have time, and it should not


def test_download_after_fast_stream_uses_cached_info(tmp_path, fast_dl,
                                                     media_engine, enrich):
    """/api/download after a fast stream does NOT re-download the track: the
    info.json of the fast path is enough for the tag cascade (artist from
    the channel)."""
    from web.media import WebMedia
    media = WebMedia(_minimal_cfg(), None, cache_dir=tmp_path / "web-media")
    asyncio.run(media.prepare("fast66666666"))
    tagged, filename = asyncio.run(media.prepare_download("fast66666666"))
    assert media_engine["calls"] == 0           # the engine was not touched
    assert enrich["calls"] and enrich["calls"][0]["artist"] == "Nirvana"
    assert tagged.name == "fast66666666.tagged.m4a"
    assert filename.endswith(".m4a")


# ---------- /api/download ----------

def test_download_headers_and_tags(monkeypatch, tmp_path, media_engine,
                                   resolve_meta, enrich):
    resolve_meta["meta"] = MetaOut(artist="Nirvana", track="Smells Like Teen Spirit",
                                   album="Nevermind", year="1991",
                                   artwork_url="https://itunes/x600.jpg")
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/download/vid55555555")
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/mp4"
    disp = r.headers["content-disposition"]
    assert disp.startswith("attachment;")
    # starlette encodes spaces with RFC 5987 (filename*=utf-8''...):
    # compare after decoding
    from urllib.parse import unquote
    assert "Nirvana-Smells" not in disp  # spaces are encoded, not cut out
    assert unquote(disp).endswith("Nirvana - Smells Like Teen Spirit.m4a")
    # the tags are written by the same cascade as the card: resolve + enrich with canonical fields
    assert resolve_meta["calls"] == 1
    assert enrich["calls"][0]["artist"] == "Nirvana"
    assert enrich["calls"][0]["track"] == "Smells Like Teen Spirit"
    assert enrich["calls"][0]["album"] == "Nevermind"
    # a repeated download takes the ready tagged file from the cache
    with _client(monkeypatch, tmp_path) as c2:
        c2.get("/api/download/vid55555555")
    assert enrich["calls"] and len(enrich["calls"]) == 1


def test_download_daily_limit_429(monkeypatch, tmp_path, media_engine, resolve_meta):
    with _client(monkeypatch, tmp_path, WEB_DOWNLOAD_DAILY_LIMIT="2") as c:
        codes = [c.get("/api/download/vid66666666").status_code for _ in range(3)]
        last = c.get("/api/download/vid66666666").json()
    assert codes == [200, 200, 429]
    assert "detail" in last


def test_download_garbage_id_404(monkeypatch, tmp_path, media_engine):
    with _client(monkeypatch, tmp_path) as c:
        assert c.get("/api/download/%2E%2E%2Fsecret").status_code == 404
    assert media_engine["calls"] == 0


# ---------- /api/search/stream: SSE ----------

def test_sse_stages_before_result_with_card(monkeypatch, tmp_path, media_engine,
                                            resolve_meta):
    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          on_progress=None, metadata_svc=None, trace=None):
        if on_progress:
            await on_progress("intro", "Понял, копаю…")
            await on_progress("search", "Ищу на YouTube…")
            await on_progress("rank", "Сравниваю кандидатов…")
        return _out(candidates=[_cand()], best_index=0)

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/search/stream", params={"q": "nirvana smells"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.headers["x-accel-buffering"] == "no"
    assert r.headers["cache-control"] == "no-cache"
    events = _parse_sse(r.text)
    kinds = [e["type"] for e in events]
    # all stage events arrive BEFORE track; track (the best is chosen)
    # BEFORE result; result is the last one
    assert kinds == ["stage", "stage", "stage", "track", "result"]
    assert events[0]["text"] == "Понял, копаю…"
    track = events[3]
    assert track["video_id"] == "abc12345678"
    assert track["title"]  # the winner's title for the early warm-up of the front end
    result = events[-1]
    assert isinstance(result["took_ms"], int)
    assert result["status"] == "ok"
    assert result["card"]["video_id"] == "abc12345678"
    assert result["card"]["artist"]  # the channel without "- Topic"


def test_sse_error_event_on_exception(monkeypatch, tmp_path, media_engine):
    async def broken(description, bothub, **kw):
        raise RuntimeError("boom")

    monkeypatch.setattr(web_pipeline, "search_candidates", broken)
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/search/stream", params={"q": "anything"})
    assert r.status_code == 200  # the stream opened; the error is an event inside
    events = _parse_sse(r.text)
    assert len(events) == 1
    assert events[0]["type"] == "error"
    assert "detail" in events[0] and "boom" not in events[0]["detail"]


def test_sse_timeout_error_event(monkeypatch, tmp_path, media_engine):
    async def slow(description, bothub, **kw):
        await asyncio.sleep(0.5)
        return _out()

    monkeypatch.setattr(web_pipeline, "search_candidates", slow)
    monkeypatch.setattr(web_app, "SEARCH_TIMEOUT_SEC", 0.05)
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/search/stream", params={"q": "slow"})
    events = _parse_sse(r.text)
    assert [e["type"] for e in events] == ["error"]
    assert events[0]["detail"]  # localized timeout text


def test_sse_empty_q_400(monkeypatch, tmp_path, media_engine):
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/search/stream", params={"q": "   "})
    assert r.status_code == 400
    assert "detail" in r.json()


def test_sse_rate_limit_shared_with_search(monkeypatch, tmp_path, media_engine):
    """The limit window is shared with /api/search: 2 requests of any types, the third is 429."""
    async def fake_search(description, bothub, **kw):
        return _out()

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    with _client(monkeypatch, tmp_path, WEB_RATE_LIMIT_PER_HOUR="2") as c:
        assert c.get("/api/search", params={"q": "x"}).status_code == 200
        assert c.get("/api/search/stream", params={"q": "x"}).status_code == 200
        r = c.get("/api/search/stream", params={"q": "x"})
        assert r.status_code == 429
        assert "detail" in r.json()
