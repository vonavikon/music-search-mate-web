"""Heavy GET requests do not run for a foreign site: a page on another
domain cannot make the visitor's browser send a request and so spend the
visitor's limit and the service budget. The network is mocked after
test_abuse.py.
"""
import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import SearchOut
from web import facts as web_facts

VID = "dQw4w9WgXcQ"
DENIED = {"detail": "cross-site request rejected"}

HEAVY_GETS = (
    ("/api/search", {"q": "metallica"}),
    ("/api/search/stream", {"q": "metallica"}),
    (f"/api/meta/{VID}", {}),
    (f"/api/stream/{VID}", {}),
    (f"/api/download/{VID}", {}),
    ("/api/fact", {"q": "metallica"}),
    ("/api/lyrics", {"artist": "Metallica", "track": "Master of Puppets"}),
    (f"/og/{VID}.jpg", {}),
)

FOREIGN = (
    {"Sec-Fetch-Site": "cross-site"},
    {"Origin": "https://evil.example"},
    {"Sec-Fetch-Site": "same-site", "Origin": "https://evil.example"},
)


@pytest.fixture
def engine(monkeypatch):
    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          on_progress=None, metadata_svc=None, trace=None):
        return SearchOut(intent="this_track", signals={}, queries=["q"], assoc=[],
                         candidates=[], best_index=-1, confidence="high")

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)


@pytest.fixture
def no_network(monkeypatch):
    """Audio preparation and the metadata cascade without network: an honest refusal."""
    async def refuse_download(self, url, on_progress=None):
        raise RuntimeError("no network in this test")

    async def refuse_meta(self, info, video_id):
        return None

    monkeypatch.setattr("services.media.MediaService.download_audio", refuse_download)
    monkeypatch.setattr("services.metadata.MetadataService.resolve", refuse_meta)


@pytest.fixture
def fact_mocks(monkeypatch):
    state = {"sonar_calls": 0}

    async def fake_get_cached(artist, track, lang):
        return None

    async def fake_save_cached(artist, track, lang, fact):
        pass

    async def fake_sonar(bothub, artist, track, album="", year="", lang="ru", trace=None):
        state["sonar_calls"] += 1
        return "Альбом записан в Копенгагене."

    monkeypatch.setattr(web_facts, "get_cached_fact", fake_get_cached)
    monkeypatch.setattr(web_facts, "save_cached_fact", fake_save_cached)
    monkeypatch.setattr(web_facts, "sonar_track_fact", fake_sonar)
    return state


def _client(monkeypatch, tmp_path):
    for k, v in {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
                 "LASTFM_API_KEY": "", "WEB_CLEANUP_INTERVAL_SEC": "0",
                 "WEB_MEDIA_CACHE_DIR": str(tmp_path / "web-media"),
                 "LANGFUSE_PUBLIC_KEY": "", "LANGFUSE_SECRET_KEY": "",
                 "LANGFUSE_HOST": "", "WEB_LANGFUSE_PUBLIC_KEY": "",
                 "WEB_LANGFUSE_SECRET_KEY": "",
                 "WEB_RATE_LIMIT_PER_HOUR": "100000",
                 "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
                 "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000"}.items():
        monkeypatch.setenv(k, v)
    return TestClient(web_app.create_app(), base_url="http://test")


@pytest.mark.parametrize("path,params", HEAVY_GETS,
                         ids=[p.split("/")[-1] or "search" for p, _ in HEAVY_GETS])
def test_cross_site_get_is_refused_before_the_handler(monkeypatch, tmp_path, engine,
                                                      no_network, fact_mocks,
                                                      path, params):
    with _client(monkeypatch, tmp_path) as c:
        for headers in FOREIGN:
            r = c.get(path, params=params, headers=headers)
            assert r.status_code == 403, (path, headers, r.text)
            assert r.json() == DENIED
    assert fact_mocks["sonar_calls"] == 0


def test_same_origin_and_header_less_requests_reach_the_handler(monkeypatch, tmp_path,
                                                                engine, no_network,
                                                                fact_mocks):
    with _client(monkeypatch, tmp_path) as c:
        own = c.get("/api/search", params={"q": "metallica"},
                    headers={"Sec-Fetch-Site": "same-origin"})
        assert own.status_code == 200
        # Origin carrying the site host: as in a fetch after a cross-site navigation
        same_host = c.get("/api/search", params={"q": "metallica"},
                          headers={"Origin": "http://test"})
        assert same_host.status_code == 200
        # a subdomain and a messenger: same-site, and no headers at all
        sibling = c.get("/api/fact", params={"q": "metallica"},
                        headers={"Sec-Fetch-Site": "same-site"})
        assert sibling.status_code == 200 and sibling.json()["cached"] is False
        # without headers (curl, a messenger preview): the parameterized path
        # reaches the preparation, which refuses honestly without network
        bare = c.get(f"/api/stream/{VID}")
        assert bare.status_code == 404
        assert bare.json()["detail"] != DENIED["detail"]


def test_post_guard_still_demands_json_and_refuses_foreign_origin(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as c:
        foreign = c.post("/api/resolve", json={"video_id": VID},
                         headers={"Origin": "https://evil.example"})
        assert foreign.status_code == 403 and foreign.json() == DENIED
        form = c.post("/api/resolve", content=b"video_id=x",
                      headers={"Content-Type": "application/x-www-form-urlencoded"})
        assert form.status_code == 415
