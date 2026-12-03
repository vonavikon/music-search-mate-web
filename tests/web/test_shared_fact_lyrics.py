"""Facts and lyrics of the site go through the shared site+bot cache.

Here the shared layer is replaced with a client over httpx.MockTransport with
a key-value store and a log of requests; no network."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.facts as web_facts
import web.pipeline as web_pipeline
from web.remote_meta_cache import RemoteMetaCache
from web.meta_cache import normalize_key

VID = "E0ozmU9cJDg"


class FakeService:
    """A fake msm-cache: facts and lyrics only, a log of requests."""

    def __init__(self):
        self.facts: dict = {}    # (artist, track, lang) -> fact
        self.lyrics: dict = {}   # (artist, track) -> data
        self.requests: list = []
        self.transport = httpx.MockTransport(self._handler)

    async def _handler(self, request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        body = json.loads(request.content) if request.content else None
        self.requests.append({"method": request.method, "path": request.url.path,
                              "params": params, "body": body})
        if request.url.path == "/fact":
            key = (normalize_key(params.get("artist", "")),
                   normalize_key(params.get("track", "")), params.get("lang"))
            if request.method == "GET":
                return httpx.Response(200, json={"fact": self.facts.get(key)})
            self.facts[key] = body.get("fact")
        elif request.url.path == "/lyrics":
            key = (normalize_key(params.get("artist", "")),
                   normalize_key(params.get("track", "")))
            if request.method == "GET":
                return httpx.Response(200, json={"lyrics": self.lyrics.get(key)})
            self.lyrics[key] = body.get("data")
        return httpx.Response(200, json={"ok": True})

    def calls(self, method: str, path: str) -> list:
        return [r for r in self.requests if r["method"] == method and r["path"] == path]


@pytest.fixture
def shared(monkeypatch):
    """The pipeline gets the shared layer over its local cache (the layer is
    built from the token in env)."""
    svc = FakeService()
    made = {}

    def factory(cfg, local=None, transport=None, art_dir=None):
        made["cache"] = RemoteMetaCache(local, base_url="http://msm-cache.test",
                                         token="t", transport=svc.transport)
        return made["cache"]

    monkeypatch.setattr(web_pipeline, "remote_meta_cache", factory)
    svc.made = made
    return svc


@pytest.fixture
def fact_mocks(monkeypatch):
    """The facts layer: the context by video_id, the 30 day cache (empty), sonar."""
    state = {"sonar_calls": [], "reply": "Альбом записан в Копенгагене."}

    async def fake_resolve(cfg, metadata, video_id):
        return {"artist": "Metallica", "track": "Master of Puppets",
                "album": "Master of Puppets", "year": "1986"}

    async def fake_get_cached(artist, track, lang):
        return None

    async def fake_save_cached(artist, track, lang, fact):
        return None

    async def fake_sonar(bothub, artist, track, album="", year="", lang="ru", trace=None):
        state["sonar_calls"].append({"artist": artist, "track": track, "lang": lang})
        return state["reply"]

    monkeypatch.setattr(web_facts, "resolve_track_context", fake_resolve)
    monkeypatch.setattr(web_facts, "get_cached_fact", fake_get_cached)
    monkeypatch.setattr(web_facts, "save_cached_fact", fake_save_cached)
    monkeypatch.setattr(web_facts, "sonar_track_fact", fake_sonar)
    return state


@pytest.fixture
def lrclib(monkeypatch):
    state = {"calls": [], "reply": {"status": 200, "synced": "[00:12.50] строка",
                                    "plain": "строка"}}

    async def fake_get(http, artist, track, duration):
        state["calls"].append({"artist": artist, "track": track})
        return state["reply"]

    monkeypatch.setattr(web_app, "_lrclib_get", fake_get)
    return state


def _client(monkeypatch, tmp_path):
    base = {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
            "LASTFM_API_KEY": "", "WEB_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_MEDIA_CACHE_DIR": str(tmp_path / "web-media"),
            "WEB_CLEANUP_INTERVAL_SEC": "0"}
    for k, v in base.items():
        monkeypatch.setenv(k, v)
    return TestClient(web_app.create_app())


def _fact(c):
    return c.get("/api/fact", params={"q": "metallica", "video_id": VID,
                                      "lang": "ru"})


# ---------- fact ----------

def test_fact_route_reads_shared_cache_first(monkeypatch, tmp_path, shared, fact_mocks):
    """A fact saved by the bot is served by the site from the shared cache:
    sonar is not called, the daily limit is not spent."""
    shared.facts[("metallica", "master of puppets", "ru")] = "**Факт бота** [1]"
    with _client(monkeypatch, tmp_path) as c:
        assert shared.made, "общий слой не собран: маршрут снова идёт мимо него"
        r = _fact(c)
    assert r.status_code == 200
    body = r.json()
    assert body["fact"] == "Факт бота" and body["cached"] is True
    assert body["remaining"] == 2
    assert fact_mocks["sonar_calls"] == []
    gets = shared.calls("GET", "/fact")
    assert len(gets) == 1 and gets[0]["params"]["lang"] == "ru"


def test_generated_fact_goes_to_shared_cache(monkeypatch, tmp_path, shared, fact_mocks):
    """A fact the site got from sonar goes to the bot in the shared cache."""
    with _client(monkeypatch, tmp_path) as c:
        r = _fact(c)
    assert r.status_code == 200 and r.json()["cached"] is False
    puts = shared.calls("PUT", "/fact")
    assert len(puts) == 1
    assert puts[0]["body"] == {"lang": "ru", "fact": "Альбом записан в Копенгагене."}
    assert puts[0]["params"]["artist"] == "Metallica"


# ---------- lyrics ----------

def test_lyrics_route_reads_shared_cache_first(monkeypatch, tmp_path, shared, lrclib):
    """Lyrics from the shared cache are served without a request to LRCLIB
    and are written to the local copy (write-through)."""
    shared.lyrics[("metallica", "one")] = {
        "synced": "[00:01.00] общая строка", "plain": None,
        "provider": "lrclib", "duration_sec": 267}
    with _client(monkeypatch, tmp_path) as c:
        assert shared.made
        r = c.get("/api/lyrics", params={"artist": "Metallica", "track": "One",
                                         "duration": 267})
        r2 = c.get("/api/lyrics", params={"artist": "Metallica", "track": "One"})
    assert r.status_code == 200
    assert r.json() == {"found": True, "synced": "[00:01.00] общая строка",
                        "plain": None, "provider": "lrclib"}
    assert r2.json() == r.json()
    assert lrclib["calls"] == []
    assert len(shared.calls("GET", "/lyrics")) >= 1
    assert shared.calls("PUT", "/lyrics") == []   # a hit is not rewritten


def test_fetched_lyrics_go_to_shared_cache(monkeypatch, tmp_path, shared, lrclib):
    """Lyrics the site downloaded from LRCLIB go to the shared cache."""
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/lyrics", params={"artist": "Metallica", "track": "One",
                                         "duration": 267})
    assert r.status_code == 200 and r.json()["found"] is True
    assert len(lrclib["calls"]) == 1
    puts = shared.calls("PUT", "/lyrics")
    assert len(puts) == 1
    assert puts[0]["body"]["data"]["synced"] == "[00:12.50] строка"
    assert puts[0]["body"]["data"]["duration_sec"] == 267


def test_local_lyrics_are_pushed_to_shared_on_read(monkeypatch, tmp_path, shared, lrclib):
    """A local entry older than the shared cache: the site serves it and sends
    it to the bot on the first read (push-on-read), LRCLIB is not called."""
    with _client(monkeypatch, tmp_path) as c:
        first = c.get("/api/lyrics", params={"artist": "Daft Punk",
                                             "track": "One More Time"})
        shared.lyrics.clear()          # "the shared cache knew nothing": the hit was local
        before = len(shared.calls("PUT", "/lyrics"))
        second = c.get("/api/lyrics", params={"artist": "Daft Punk",
                                              "track": "One More Time"})
        puts = shared.calls("PUT", "/lyrics")[before:]
    assert first.status_code == second.status_code == 200
    assert second.json() == first.json()
    assert len(lrclib["calls"]) == 1
    assert len(puts) == 1 and puts[0]["body"]["data"]["synced"] == "[00:12.50] строка"


def test_without_shared_layer_routes_stay_local(monkeypatch, tmp_path, lrclib):
    """The shared cache is off (no token): both routes work as usual."""
    monkeypatch.setattr(web_pipeline, "remote_meta_cache", lambda *a, **k: None)
    with _client(monkeypatch, tmp_path) as c:
        r = c.get("/api/lyrics", params={"artist": "Metallica", "track": "One"})
    assert r.status_code == 200 and r.json()["found"] is True
    assert len(lrclib["calls"]) == 1
