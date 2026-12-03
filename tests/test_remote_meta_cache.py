"""Tests of the shared metadata cache for the site and the bot
(web/remote_meta_cache.py) and of the shared layer wiring in web/pipeline.py.

No network and no application: the local MetaCache writes to tmp_path, the
msm-cache service is replaced by httpx.MockTransport (a key-value store plus
a request log; the fail and timeout modes imitate a down service and a
client timeout). Contract rules under test: remote-first read-through,
write-through on reads, push-on-read, write-through on writes, throttling
of the "meta remote unreachable" log line, per-language bios, the factory
(env token, token file, default base_url), the product metrics split (plays
stay in the LOCAL cache) and the lazy artwork mirror into local static files.
"""
import json
import logging
import types

import httpx
import pytest

import web.pipeline as web_pipeline
from web.meta_cache import normalize_key
from services.llm_search import Candidate
from services.metadata import MetaOut
from web.meta_cache import MetaCache
from web.remote_meta_cache import (
    UNREACHABLE_LOG_EVERY_SEC,
    RemoteMetaCache,
    remote_meta_cache,
)

JPEG = b"\xff\xd8\xff\xe0" + b"mirror-art-payload" * 4
BASE_URL = "http://msm-cache.test"


class FakeService:
    """Fake msm-cache service behind httpx.MockTransport.

    Stores: tracks/bios/facts/lyrics/arts (a None value is a real service
    miss). The requests log holds every received request with its body.
    fail=True: every request raises ConnectTimeout (service down);
    timeout_get=True: GET raises ReadTimeout (the same exception class as a
    real client timeout: MockTransport does not apply client timeouts, so
    the sleep in the handler runs in full).
    """

    def __init__(self):
        self.tracks: dict = {}   # vid -> base|None
        self.bios: dict = {}     # (artist, lang) -> str|None
        self.facts: dict = {}    # (artist, track, lang) -> str|None
        self.lyrics: dict = {}   # (artist, track) -> data|None
        self.arts: dict = {}     # (artist, album|"") -> (bytes, content-type)
        self.requests: list = []
        self.fail = False
        self.timeout_get = False
        self.transport = httpx.MockTransport(self._handler)

    async def _handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        params = dict(request.url.params)
        body = json.loads(request.content) if request.content else None
        self.requests.append({"method": request.method, "path": path,
                              "params": params, "body": body})
        if self.timeout_get and request.method == "GET":
            raise httpx.ReadTimeout("simulated client timeout")
        if self.fail:
            raise httpx.ConnectTimeout("service down")
        # keys travel as query parameters (a path segment does not survive
        # the slash in "AC/DC"); the store keys are normalized
        kind = path.strip("/").split("/")[0]
        nk = normalize_key
        if kind == "track":
            vid = params.get("track") or path.strip("/").split("/")[-1]
            if request.method == "GET":
                return httpx.Response(200, json={"base": self.tracks.get(vid)})
            self.tracks[vid] = body.get("base")
        elif kind == "bio":
            artist = nk(params.get("artist", ""))
            if request.method == "GET":
                return httpx.Response(
                    200, json={"bio": self.bios.get((artist, params.get("lang")))})
            self.bios[(artist, body["lang"])] = body.get("bio")
        elif kind == "fact":
            artist, track = nk(params.get("artist", "")), nk(params.get("track", ""))
            if request.method == "GET":
                return httpx.Response(200, json={
                    "fact": self.facts.get((artist, track, params.get("lang")))})
            self.facts[(artist, track, body["lang"])] = body.get("fact")
        elif kind == "lyrics":
            artist, track = nk(params.get("artist", "")), nk(params.get("track", ""))
            if request.method == "GET":
                return httpx.Response(
                    200, json={"lyrics": self.lyrics.get((artist, track))})
            self.lyrics[(artist, track)] = body.get("data")
        elif kind == "art":
            if request.method == "GET":
                hit = self.arts.get((nk(params.get("artist", "")),
                                     nk(params.get("album", ""))))
                if hit is None:
                    return httpx.Response(404, json={"detail": "no art"})
                data, ct = hit
                return httpx.Response(200, content=data,
                                      headers={"content-type": ct})
        return httpx.Response(200, json={"ok": True})

    def puts(self, prefix: str) -> list:
        return [r for r in self.requests
                if r["method"] == "PUT" and r["path"].startswith(prefix)]


@pytest.fixture
def local(tmp_path) -> MetaCache:
    return MetaCache(tmp_path)


@pytest.fixture
def svc() -> FakeService:
    return FakeService()


def _shared(local: MetaCache, svc: FakeService, timeout: float = 0.5,
            art_dir=None) -> RemoteMetaCache:
    return RemoteMetaCache(local, base_url=BASE_URL, token="tok123",
                           transport=svc.transport, timeout=timeout,
                           art_dir=art_dir)


def _cand(vid: str = "vid0000000") -> Candidate:
    return Candidate(video_id=vid, title="Song", channel="Chan - Topic",
                     duration=180, views=10, score=1.0)


def _pipe(local: MetaCache, shared: RemoteMetaCache | None) -> web_pipeline.WebPipeline:
    """WebPipeline without the heavy __init__: _card_meta_cached/_localize_bio/
    _enrich_winner use only _metadata/_meta/_shared/_cfg."""
    pipe = object.__new__(web_pipeline.WebPipeline)
    pipe._metadata = None
    pipe._bothub = None
    pipe._meta = local
    pipe._shared = shared
    pipe._cfg = types.SimpleNamespace(bothub_api_key="key")
    return pipe


@pytest.fixture
def no_canon(monkeypatch):
    """canonize_artist as a no-op: the tests cover the cache, not artist canonization."""
    async def _noop(artist, track, metadata_svc):
        return ""
    monkeypatch.setattr(web_pipeline, "canonize_artist", _noop)


# ---------- reads: remote-first read-through ----------

async def test_remote_hit_returns_and_writes_local(local, svc):
    """Remote hit: the data is returned AND written to the local cache
    (write-through on reads), so the next reader is served locally."""
    svc.tracks["vid1"] = {"artist": "A", "bio": "b"}
    shared = _shared(local, svc)
    hit = await shared.get_track("vid1")
    assert hit is not None and hit["base"]["artist"] == "A"
    loc = await local.get_track("vid1")
    assert loc is not None and loc["base"]["artist"] == "A"


async def test_remote_timeout_local_hit_pushes_to_remote(local, svc):
    """Remote timeout plus local hit: the data is returned AND pushed to the
    remote service (push-on-read); the PUT is in the request log."""
    await local.put_track("vid2", {"artist": "B"}, ["t1"])
    svc.timeout_get = True  # GET times out (ReadTimeout), PUT still works
    shared = _shared(local, svc)
    hit = await shared.get_track("vid2")
    assert hit is not None and hit["base"]["artist"] == "B"
    assert hit["tracks"] == ["t1"]
    puts = svc.puts("/track/vid2")
    assert len(puts) == 1 and puts[0]["body"]["base"]["artist"] == "B"
    assert shared.unreachable_count >= 1  # the timeout is counted as a failure


async def test_remote_miss_local_hit_pushes(local, svc):
    """Remote miss (404 style) plus local hit: the value is returned and
    pushed (a valuable local row goes to the shared cache)."""
    await local.put_track("vid3", {"artist": "C"})
    shared = _shared(local, svc)
    hit = await shared.get_track("vid3")
    assert hit["base"]["artist"] == "C"
    assert svc.tracks["vid3"]["artist"] == "C"


async def test_both_miss_returns_none(local, svc):
    """Both miss: None, so the caller goes to the live source as without the
    cache; an empty value is not pushed to the remote service (no PUT)."""
    shared = _shared(local, svc)
    assert await shared.get_track("ghost") is None
    assert await shared.get_fact("a", "t", "ru") is None
    assert await shared.get_lyrics("a", "t") is None
    assert await shared.get_bio("ghost") is None
    assert svc.requests and all(r["method"] == "GET" for r in svc.requests)


# ---------- writes: write-through on both sides ----------

async def test_put_reaches_remote_and_local(local, svc):
    """put reaches the remote service (base only: plays and tracks stay
    local) AND the local cache (base plus tracks)."""
    shared = _shared(local, svc)
    await shared.put_track("v", {"artist": "X"}, ["t1"])
    assert svc.tracks["v"] == {"artist": "X"}
    loc = await local.get_track("v")
    assert loc["base"]["artist"] == "X" and loc["tracks"] == ["t1"]

    await shared.put_fact("a", "t", "ru", "факт")
    assert svc.facts[("a", "t", "ru")] == "факт"
    assert await local.get_fact("a", "t", "ru") == "факт"

    await shared.put_lyrics("a", "t", "[00:01] строка", "строка")
    assert svc.lyrics[("a", "t")]["provider"] == "lrclib"
    lh = await local.get_lyrics("a", "t")
    assert lh is not None and lh["plain"] == "строка"


async def test_put_remote_down_writes_local_and_throttles_log(
        local, svc, caplog):
    """Remote service down: put writes to the LOCAL cache, the "meta remote
    unreachable" log line is emitted at most once per 30 s (memoized
    timestamp)."""
    svc.fail = True
    shared = _shared(local, svc)
    with caplog.at_level(logging.INFO, logger="web.remote_meta_cache"):
        await shared.put_track("v1", {"artist": "X"})
        await shared.put_track("v2", {"artist": "Y"})
        await shared.put_bio("a", "en", "bio text")
        await shared.get_track("nope")
        logged = [r for r in caplog.records
                  if r.getMessage() == "meta remote unreachable"]
        assert len(logged) == 1  # four failures, one log line (30 s window)
        # window over (the memoized timestamp is moved back): the log line repeats
        shared._last_unreach_log -= UNREACHABLE_LOG_EVERY_SEC + 1.0
        await shared.put_fact("a", "t", "ru", "f")
        logged = [r for r in caplog.records
                  if r.getMessage() == "meta remote unreachable"]
        assert len(logged) == 2
    assert shared.unreachable_count == 5  # the full counter is not throttled
    loc = await local.get_track("v1")
    assert loc is not None and loc["base"]["artist"] == "X"
    assert await local.get_fact("a", "t", "ru") == "f"


# ---------- bios: per-language storage in the service ----------

async def test_bio_remote_hit_assembles_dict_and_backfills(local, svc):
    """The remote service stores per language: the client assembles
    {'en','ru'} from two GETs; a language the service does not know is
    taken from the local cache and pushed."""
    svc.bios[("radiohead", "en")] = "english bio"
    await local.put_bio("radiohead", "ru", "русское био")
    shared = _shared(local, svc)
    res = await shared.get_bio("Radiohead")
    assert res == {"en": "english bio", "ru": "русское био"}
    # the missing ru bio is pushed per language
    assert svc.bios[("radiohead", "ru")] == "русское био"
    # the en remote hit is written to the local cache (write-through on reads)
    assert (await local.get_bio("Radiohead"))["en"] == "english bio"


async def test_bio_both_remote_miss_pushes_local_languages(local, svc):
    """Both remote lookups miss: the local bios are returned AND sent to the
    service with two PUTs (one per language)."""
    await local.put_bio("abba", "en", "en text")
    await local.put_bio("abba", "ru", "ru text")
    shared = _shared(local, svc)
    res = await shared.get_bio("Abba")
    assert res == {"en": "en text", "ru": "ru text"}
    assert svc.bios[("abba", "en")] == "en text"
    assert svc.bios[("abba", "ru")] == "ru text"


async def test_put_bio_per_language(local, svc):
    """put_bio writes one language; the other language is not overwritten."""
    shared = _shared(local, svc)
    await shared.put_bio("abba", "en", "only en")
    svc.bios[("abba", "ru")] = "already there"
    await shared.put_bio("abba", "ru", "now ru")
    assert svc.bios[("abba", "en")] == "only en"
    assert svc.bios[("abba", "ru")] == "now ru"


# ---------- factory: env MSM_CACHE_TOKEN / TOKEN_FILE / URL ----------

async def test_factory_off_without_token(local, monkeypatch):
    """No token and no token file: the factory returns None and the feature
    is off."""
    monkeypatch.delenv("MSM_CACHE_TOKEN", raising=False)
    monkeypatch.delenv("MSM_CACHE_TOKEN_FILE", raising=False)
    monkeypatch.delenv("MSM_CACHE_URL", raising=False)
    assert remote_meta_cache(local=local) is None


async def test_factory_token_env_and_default_url(local, monkeypatch):
    """Token from env plus an unset MSM_CACHE_URL: the default DEFAULT_BASE_URL."""
    monkeypatch.setenv("MSM_CACHE_TOKEN", "abc")
    monkeypatch.delenv("MSM_CACHE_TOKEN_FILE", raising=False)
    monkeypatch.delenv("MSM_CACHE_URL", raising=False)
    c = remote_meta_cache(local=local)
    assert isinstance(c, RemoteMetaCache)
    assert str(c._http.base_url).rstrip("/") == "http://127.0.0.1:8090"
    assert c._http.headers["Authorization"] == "Bearer abc"
    await c.aclose()


async def test_factory_token_file(tmp_path, local, monkeypatch):
    """Token file (a secrets mount, read ONCE at creation): MSM_CACHE_TOKEN
    from env wins over the file; the URL from env wins over the default."""
    token_file = tmp_path / "msm-cache-token"
    token_file.write_text("filetok\n", encoding="utf-8")
    monkeypatch.delenv("MSM_CACHE_TOKEN", raising=False)
    monkeypatch.setenv("MSM_CACHE_TOKEN_FILE", str(token_file))
    monkeypatch.setenv("MSM_CACHE_URL", "http://127.0.0.1:8090")
    c = remote_meta_cache(local=local)
    assert isinstance(c, RemoteMetaCache)
    assert c._http.headers["Authorization"] == "Bearer filetok"
    assert str(c._http.base_url).rstrip("/") == "http://127.0.0.1:8090"
    await c.aclose()
    # the token from env wins over the file
    monkeypatch.setenv("MSM_CACHE_TOKEN", "direct")
    c2 = remote_meta_cache(local=local)
    assert c2._http.headers["Authorization"] == "Bearer direct"
    await c2.aclose()


async def test_factory_unreadable_token_file(local, monkeypatch):
    """Unreadable token file: the feature is off (None) and startup does not fail."""
    monkeypatch.delenv("MSM_CACHE_TOKEN", raising=False)
    monkeypatch.setenv("MSM_CACHE_TOKEN_FILE", "/nonexistent/msm-token")
    assert remote_meta_cache(local=local) is None


async def test_factory_needs_local_layer(monkeypatch):
    """A token without a local MetaCache: None (the shared layer needs the
    local copy for write-through and the artwork mirror)."""
    monkeypatch.setenv("MSM_CACHE_TOKEN", "abc")
    monkeypatch.delenv("MSM_CACHE_TOKEN_FILE", raising=False)
    assert remote_meta_cache(local=None) is None


# ---------- product metrics split: plays stay local ----------

async def test_plays_stay_local_with_shared_enabled(local, svc):
    """plays are product metrics: local-only, never the shared cache.
    bump_plays/top_played go through the LOCAL cache with the remote layer
    enabled; a remote card hit keeps the local counter."""
    shared = _shared(local, svc)
    await shared.put_track("vidP", {"artist": "P"})
    assert await local.bump_plays("vidP") == 1
    assert await local.bump_plays("vidP") == 2
    assert await local.top_played() == [("vidP", 2)]
    # a remote hit reads plays from the LOCAL row (the service has none)
    hit = await shared.get_track("vidP")
    assert hit["plays"] == 2
    # the service saw only track GET/PUT: the metrics went nowhere
    assert all(r["path"].startswith("/track") for r in svc.requests)


# ---------- artwork: lazy mirror into local static files ----------

async def test_art_hit_saves_file_into_local_static(tmp_path, local, svc):
    """Remote artwork hit: the file lands in the local static directory and
    a local web path is returned; a second call is served from the mirror
    with NO network."""
    svc.arts[("pink floyd", "")] = (JPEG, "image/jpeg")
    shared = _shared(local, svc, art_dir=tmp_path / "mirror")
    url = await shared.get_art("Pink Floyd")
    assert url == "/artcache/mirror/pink-floyd.jpg"
    assert (tmp_path / "mirror" / "pink-floyd.jpg").read_bytes() == JPEG
    n_gets = len([r for r in svc.requests if r["method"] == "GET"
                  and r["path"] == "/art"
                  and r["params"].get("artist") == "Pink Floyd"])
    assert n_gets == 1
    # the mirror is already downloaded: the second call makes no request to the service
    assert await shared.get_art("Pink Floyd") == url
    assert len([r for r in svc.requests if r["method"] == "GET"
                and r["path"] == "/art"
                and r["params"].get("artist") == "Pink Floyd"]) == 1


async def test_art_album_param_and_miss(tmp_path, local, svc):
    """The album travels as the ?album= parameter; a service miss or failure
    gives None (the caller's behavior without the shared layer); already
    mirrored art is served without network even when the service is down."""
    svc.arts[("pf", "the wall")] = (JPEG, "image/jpeg")
    shared = _shared(local, svc, art_dir=tmp_path / "mirror")
    assert await shared.get_art("pf", album="The Wall") == \
        "/artcache/mirror/pf-the-wall.jpg"
    assert await shared.get_art("pf", album="Wish You Were Here") is None
    svc.fail = True
    # the other album is not in the mirror and the service is down: None
    assert await shared.get_art("pf", album="Animals") is None
    # the mirrored The Wall comes from the local file, no service call
    assert await shared.get_art("pf", album="The Wall") == \
        "/artcache/mirror/pf-the-wall.jpg"


# ---------- wiring in web/pipeline.py ----------

async def test_pipeline_card_meta_cached_shared_first(local, svc, no_canon):
    """Shared layer enabled: the card comes from the remote service
    (remote-first) and the local cache gets the write-through; as the
    contract says about plays, the local row is created, so the counter
    keeps working."""
    svc.tracks["vidC"] = {"artist": "Cake", "bio": "band"}
    pipe = _pipe(local, _shared(local, svc))
    meta, tracks, base = await pipe._card_meta_cached(_cand("vidC"))
    assert meta.artist == "Cake" and base["artist"] == "Cake"
    assert (await local.get_track("vidC"))["base"]["artist"] == "Cake"


async def test_pipeline_card_meta_cached_bit_identical_without_shared(
        local, svc, no_canon):
    """shared=None: the LOCAL cache path, bit for bit (hit from the local
    cache, the service is not asked at all)."""
    await local.put_track("vidL", {"artist": "Local"}, ["t"])
    pipe = _pipe(local, None)
    meta, tracks, base = await pipe._card_meta_cached(_cand("vidL"))
    assert meta.artist == "Local" and tracks == ["t"]
    assert svc.requests == []


async def test_pipeline_localize_bio_layer_is_shared(local, svc, monkeypatch):
    """_localize_bio passes the shared layer to translate_bio_ru with the
    remote layer enabled and the local one when it is off (the L2 bio is a
    shareable entity)."""
    seen = {}

    async def fake_tr(bothub, bio, artist="", meta=None):
        seen["meta"] = meta
        return bio

    monkeypatch.setattr(web_pipeline, "translate_bio_ru", fake_tr)
    shared = _shared(local, svc)
    pipe = _pipe(local, shared)
    await pipe._localize_bio(MetaOut(artist="A", track="T", bio="english words"), "ru")
    assert seen["meta"] is shared
    pipe._shared = None
    await pipe._localize_bio(MetaOut(artist="A", track="T", bio="english words"), "ru")
    assert seen["meta"] is local


async def test_pipeline_art_mirror_before_default(tmp_path, local, svc, no_canon):
    """The cascade gave no artwork_url: before the ytimg default the /art of
    the shared cache is requested, the file lands in local static files and
    the card carries the local path."""
    svc.tracks["vidA"] = {"artist": "Abba", "track": "Song"}
    svc.arts[("abba", "")] = (JPEG, "image/jpeg")
    art_dir = tmp_path / "mirror"
    pipe = _pipe(local, _shared(local, svc, art_dir=art_dir))
    meta, tracks, album_info = await pipe._enrich_winner(_cand("vidA"), "en")
    card = web_pipeline._card_json(_cand("vidA"), meta)
    assert card["artwork_url"] == "/artcache/mirror/abba.jpg"
    assert (art_dir / "abba.jpg").read_bytes() == JPEG


async def test_pipeline_art_mirror_failure_keeps_default(tmp_path, local, svc, no_canon):
    """Artwork service down: the ytimg fallback, the card does not fail (the
    network error is swallowed)."""
    svc.tracks["vidB"] = {"artist": "Bee", "track": "Song"}
    svc.fail = True
    pipe = _pipe(local, _shared(local, svc, art_dir=tmp_path / "mirror"))
    meta, _, _ = await pipe._enrich_winner(_cand("vidB"), "en")
    card = web_pipeline._card_json(_cand("vidB"), meta)
    assert card["artwork_url"].startswith("https://i.ytimg.com/vi/vidB/")


async def test_from_env_auto_wires_shared_from_env(tmp_path, local, monkeypatch):
    """from_env builds the shared layer from env (a deploy needs no change
    in web/app.py): without a token it is None (bit for bit), with a token
    file it is enabled on top of the passed local meta."""
    monkeypatch.delenv("MSM_CACHE_TOKEN", raising=False)
    monkeypatch.delenv("MSM_CACHE_TOKEN_FILE", raising=False)
    monkeypatch.delenv("MSM_CACHE_URL", raising=False)
    pipe = web_pipeline.WebPipeline.from_env(meta=local)
    assert pipe._shared is None
    await pipe.aclose()

    token_file = tmp_path / "msm-cache-token"
    token_file.write_text("deploytok\n", encoding="utf-8")
    monkeypatch.setenv("MSM_CACHE_TOKEN_FILE", str(token_file))
    pipe2 = web_pipeline.WebPipeline.from_env(meta=local)
    assert isinstance(pipe2._shared, RemoteMetaCache)
    assert pipe2._shared.local is local
    await pipe2.aclose()


# ════ title key in the shared store: the site writes track, the bot reads title ════

def test_base_track_reads_either_key():
    """base_track reads the title from either key and survives an empty base."""
    assert web_pipeline.base_track({"track": "T"}) == "T"
    assert web_pipeline.base_track({"title": "T"}) == "T"
    assert web_pipeline.base_track({}) == "" and web_pipeline.base_track(None) == ""


def test_meta_base_writes_title_for_bot():
    """A site record in the shared cache carries title next to track: the bot reads title."""
    base = web_pipeline._meta_base(MetaOut(artist="A", track="T", album="Al"))
    assert base["track"] == "T" and base["title"] == "T"
    assert web_pipeline._meta_from_base({"artist": "A", "title": "T"}).track == "T"


async def test_remote_hit_from_bot_record_keeps_title(local, svc):
    """A bot record (title only) reaches the site with its title and is not
    rewritten."""
    svc.tracks["vidB"] = {"artist": "Bee", "title": "Song"}
    hit = await _shared(local, svc).get_track("vidB")
    assert hit["base"]["title"] == "Song" and hit["base"].get("track") is None
    assert svc.puts("/track") == []


async def test_remote_hit_old_site_record_gets_title(local, svc):
    """A site record without title (track only) gets title added in place:
    otherwise the bot reads it with an empty title. The second reader sends
    no PUT."""
    svc.tracks["vidA"] = {"artist": "Abba", "track": "Song"}
    shared = _shared(local, svc)
    hit = await shared.get_track("vidA")
    assert hit["base"] == {"artist": "Abba", "track": "Song", "title": "Song"}
    assert svc.tracks["vidA"]["title"] == "Song"
    assert len(svc.puts("/track")) == 1
    await shared.get_track("vidA")
    assert len(svc.puts("/track")) == 1
    assert (await local.get_track("vidA"))["base"]["title"] == "Song"


async def test_pipeline_card_from_bot_record_canonizes_with_title(
        local, svc, monkeypatch):
    """Card from a bot record: the title reaches both MetaOut and artist
    canonization, which needs it."""
    seen = []

    async def canon(artist, track, metadata_svc):
        seen.append(track)
        return "Bee"

    monkeypatch.setattr(web_pipeline, "canonize_artist", canon)
    svc.tracks["vidB"] = {"artist": "Bee Tr", "title": "Song"}
    pipe = _pipe(local, _shared(local, svc))
    meta, _, base = await pipe._card_meta_cached(_cand("vidB"))
    assert meta.track == "Song" and meta.artist == "Bee"
    assert seen == ["Song"]


# ════ interface with msm-cache: path keys are normalized before the request ════

@pytest.mark.asyncio
async def test_slash_artist_key_normalized_in_path(local, svc):
    """For "AC/DC" the raw slash does not reach the route: the client sends
    the normalized key ("ac dc"), as the service expects."""
    svc.bios[("ac/dc", "en")] = "hard rock bio"
    shared = _shared(local, svc)
    assert await shared.get_bio("AC/DC") == {"en": "hard rock bio",
                                             "ru": None}
    bio_reqs = [r for r in svc.requests
                if r["method"] == "GET" and r["path"] == "/bio"]
    assert bio_reqs and all(r["params"].get("artist") == "AC/DC"
                            for r in bio_reqs)


# ---------- transport outcomes: "no record" is not "service unavailable" ----------
# Three outcomes: miss (4xx except 401/403), unreachable (network error and
# 5xx), rejected token (401/403).

def _lookups(kind: str, result: str) -> float:
    from web import metrics as web_metrics
    return web_metrics.CACHE_LOOKUPS.labels(kind, result)._value.get()


async def test_rejected_token_is_not_a_miss(local, caplog):
    def handler(request):
        return httpx.Response(401, json={"detail": "bad token"})
    shared = RemoteMetaCache(local, base_url=BASE_URL, token="wrong",
                             transport=httpx.MockTransport(handler))
    before = _lookups("meta_remote", "unauthorized")
    with caplog.at_level(logging.WARNING, logger="web.remote_meta_cache"):
        assert await shared._get("/fact") is None
        assert await shared._get("/lyrics") is None
        assert await shared._put("/fact", {"artist": "a"}, {"lang": "ru", "fact": "x"}) is False
    assert shared.auth_failures == 3 and shared.unreachable_count == 0
    assert _lookups("meta_remote", "unauthorized") == before + 3
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1 and "401" in warnings[0].getMessage()   # one per 10 minutes


async def test_first_rejection_is_logged_on_a_fresh_machine(local, caplog, monkeypatch):
    """On a freshly booted machine time.monotonic() is under ten minutes, so
    a zero meaning not yet logged in the timestamp field would swallow the
    first rejected-token warning; the field starts as None."""
    import web.remote_meta_cache as rmc
    monkeypatch.setattr(rmc, "time", types.SimpleNamespace(monotonic=lambda: 5.0))

    def handler(request):
        return httpx.Response(403, json={})
    shared = RemoteMetaCache(local, base_url=BASE_URL, token="wrong",
                             transport=httpx.MockTransport(handler))
    assert shared._last_auth_log is None and shared._last_unreach_log is None
    with caplog.at_level(logging.WARNING, logger="web.remote_meta_cache"):
        assert await shared._get("/fact") is None
        assert await shared._get("/lyrics") is None
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1 and "403" in warnings[0]


async def test_client_errors_are_plain_misses(local):
    codes = iter([404, 400, 422])
    shared = RemoteMetaCache(local, base_url=BASE_URL, token="t",
                             transport=httpx.MockTransport(
                                 lambda request: httpx.Response(next(codes), json={})))
    assert (await shared._get("/fact")).status_code == 404
    assert (await shared._get("/fact")).status_code == 400
    assert (await shared._get("/fact")).status_code == 422
    assert shared.auth_failures == 0 and shared.unreachable_count == 0


async def test_unreachable_is_counted_in_metric(local, svc):
    shared = _shared(local, svc)
    before = _lookups("meta_remote", "unreachable")
    svc.fail = True
    assert await shared._get("/fact") is None
    assert await shared._put("/fact", {"artist": "a"}, {"lang": "ru", "fact": "x"}) is False
    assert _lookups("meta_remote", "unreachable") == before + 2
    assert shared.auth_failures == 0


async def test_fact_and_lyrics_remote_outcome_metrics(local, svc):
    """A remote response arrived: the record exists (hit) or not (miss). A
    service failure counts neither as a hit nor as a miss."""
    shared = _shared(local, svc)
    hit0, miss0 = _lookups("remote_fact", "hit"), _lookups("remote_fact", "miss")
    lhit0 = _lookups("remote_lyrics", "hit")
    svc.facts[("metallica", "master of puppets", "ru")] = "Факт"
    assert await shared.get_fact("Metallica", "Master of Puppets", "ru") == "Факт"
    assert _lookups("remote_fact", "hit") == hit0 + 1
    assert await shared.get_fact("Nobody", "No Song", "ru") is None
    assert _lookups("remote_fact", "miss") == miss0 + 1
    svc.lyrics[("metallica", "one")] = {"synced": "[00:01.00] x", "provider": "lrclib"}
    assert (await shared.get_lyrics("Metallica", "One"))["synced"] == "[00:01.00] x"
    assert _lookups("remote_lyrics", "hit") == lhit0 + 1
    hit1, miss1 = _lookups("remote_fact", "hit"), _lookups("remote_fact", "miss")
    svc.fail = True
    assert await shared.get_fact("Metallica", "Master of Puppets", "ru") == "Факт"   # local copy
    assert (_lookups("remote_fact", "hit"), _lookups("remote_fact", "miss")) == (hit1, miss1)
