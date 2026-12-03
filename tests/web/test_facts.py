"""Tests of the /api/fact layer, the web counterpart of the fact button of the bot.

No network and no shared database: the context by video_id, the 30-day
fact cache and the sonar call are mocked at the web.facts level (the
endpoint calls them through the module).
"""
import asyncio
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.facts as web_facts
# Originals taken before monkeypatch, for unit checks of the prompt and the context.
from web.facts import resolve_track_context, sonar_track_fact
from services.metadata import MetaOut


@pytest.fixture
def fact_mocks(monkeypatch):
    """Replaces the fact layer: context by video_id, 30-day cache, sonar call."""
    state = {
        # The context "found" by video_id (file cache and cascade are mocked).
        "ctx": {"artist": "Metallica", "track": "Master of Puppets",
                "album": "Master of Puppets", "year": "1986"},
        "cache": {},        # (artist, track, lang) -> fact, like the facts table
        "sonar_calls": [],  # every real (paid) sonar call
        "sonar_reply": "Альбом записан в Копенгагене, продюсер Флемминг Расмулсен.",
        "saved": [],
    }

    async def fake_resolve(cfg, metadata, video_id):
        return state["ctx"]

    async def fake_get_cached(artist, track, lang):
        return state["cache"].get((artist, track, lang))

    async def fake_save_cached(artist, track, lang, fact):
        state["saved"].append((artist, track, lang))
        state["cache"][(artist, track, lang)] = fact

    async def fake_sonar(bothub, artist, track, album="", year="", lang="ru", trace=None):
        state["sonar_calls"].append(
            {"artist": artist, "track": track, "album": album,
             "year": year, "lang": lang})
        return state["sonar_reply"]

    monkeypatch.setattr(web_facts, "resolve_track_context", fake_resolve)
    monkeypatch.setattr(web_facts, "get_cached_fact", fake_get_cached)
    monkeypatch.setattr(web_facts, "save_cached_fact", fake_save_cached)
    monkeypatch.setattr(web_facts, "sonar_track_fact", fake_sonar)
    return state


@contextmanager
def _fact_client(monkeypatch, fact_limit="2"):
    """App with a given daily fact limit (2 by default, same as the bot)."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_FACT_DAILY_LIMIT", fact_limit)
    with TestClient(web_app.create_app()) as c:
        yield c


# ---------- 1. first call: sonar, cached=false, remaining ----------

def test_fact_first_call_sonar(monkeypatch, fact_mocks):
    # A sonar reply with markdown noise and footnotes, as in Telegram: cleaned on output.
    fact_mocks["sonar_reply"] = "**Альбом** записан в Копенгагене [1] с продюсером."
    with _fact_client(monkeypatch) as c:
        r = c.get("/api/fact", params={"q": "metallica master of puppets",
                                       "video_id": "E0ozmU9cJDg"})
    assert r.status_code == 200
    body = r.json()
    assert body["fact"] == "Альбом записан в Копенгагене  с продюсером."
    assert body["cached"] is False
    assert body["remaining"] == 1  # limit 2, one slot used
    # The context is built from video_id (artist and title), not from the raw query.
    call = fact_mocks["sonar_calls"][0]
    assert call["artist"] == "Metallica"
    assert call["track"] == "Master of Puppets"
    assert call["year"] == "1986" and call["album"] == "Master of Puppets"
    # The fact is written to the cache shared with the bot.
    assert fact_mocks["saved"] == [("Metallica", "Master of Puppets", "ru")]


# ---------- 2. repeated request: the cache hit is free, sonar is not called ----------

def test_fact_cache_hit_free_no_sonar(monkeypatch, fact_mocks):
    with _fact_client(monkeypatch) as c:
        first = c.get("/api/fact", params={"q": "metallica", "video_id": "v1"}).json()
        second = c.get("/api/fact", params={"q": "metallica", "video_id": "v1"}).json()
    assert first["cached"] is False and second["cached"] is True
    assert second["fact"] == first["fact"]
    # Exactly one paid sonar call; the cache was not rewritten.
    assert len(fact_mocks["sonar_calls"]) == 1
    assert len(fact_mocks["saved"]) == 1
    # A cache hit does not burn the daily limit: remaining did not go down.
    assert second["remaining"] == first["remaining"] == 1


# ---------- 3. daily limit per IP: 429 with retry_after ----------

def test_fact_daily_limit_429(monkeypatch, fact_mocks):
    with _fact_client(monkeypatch, fact_limit="1") as c:
        first = c.get("/api/fact", params={"q": "metallica", "video_id": "v1"})
        # Another track, or the repeat would hit the free cache.
        fact_mocks["ctx"] = {"artist": "Daft Punk", "track": "One More Time",
                             "album": "Discovery", "year": "2000"}
        second = c.get("/api/fact", params={"q": "daft punk", "video_id": "v2",
                                            "lang": "en"})
    assert first.status_code == 200
    assert second.status_code == 429
    body = second.json()
    assert body["remaining"] == 0
    assert isinstance(body["retry_after"], int) and body["retry_after"] > 0
    assert second.headers["Retry-After"] == str(body["retry_after"])
    # Error localization (the fact_cap_user string of the bot).
    assert body["detail"] == "No more facts today, come back tomorrow."
    assert len(fact_mocks["sonar_calls"]) == 1  # the second call was not paid


# ---------- 4. missing q: 400 with localization ----------

def test_fact_missing_q_400(monkeypatch, fact_mocks):
    with _fact_client(monkeypatch) as c:
        ru = c.get("/api/fact", params={"video_id": "E0ozmU9cJDg"})
        en = c.get("/api/fact", params={"q": "   ", "lang": "en"})
    assert ru.status_code == 400
    assert ru.json()["detail"] == "Пустой запрос. Опишите, что искать."
    assert en.status_code == 400
    assert en.json()["detail"] == "Empty query. Describe what to search for."
    assert fact_mocks["sonar_calls"] == []  # no q, no fact lookup


# ---------- 5. empty model answer: 502, honest degradation ----------

def test_fact_empty_model_answer_502(monkeypatch, fact_mocks):
    fact_mocks["sonar_reply"] = ""
    with _fact_client(monkeypatch) as c:
        r = c.get("/api/fact", params={"q": "metallica", "video_id": "v1"})
    assert r.status_code == 502
    assert r.json()["detail"] == "Про этот трек факта не нашлось."
    # An empty fact is not cached (or a cache hit would serve "no fact").
    assert fact_mocks["saved"] == []


# ---------- 6. lang reaches the fact function and the prompt ----------

def test_fact_lang_passed(monkeypatch, fact_mocks):
    with _fact_client(monkeypatch) as c:
        r = c.get("/api/fact", params={"q": "metallica", "video_id": "v1",
                                       "lang": "en"})
    assert r.status_code == 200
    assert fact_mocks["sonar_calls"][0]["lang"] == "en"
    # The fact is saved to the cache with the same lang (the cache key has three parts, as in the bot).
    assert fact_mocks["saved"] == [("Metallica", "Master of Puppets", "en")]

    # Unit check of the prompt logic itself (a copy of
    # bot/handler.py::_sonar_track_fact): the language goes into the system
    # prompt; the model and the token limit are those of the bot.
    class _StubBothub:
        sonar_enabled = True
        _sonar_model = "sonar-test"

        def __init__(self):
            self.calls = []

        async def chat_text(self, system, user, max_tokens=600, model=None):
            self.calls.append({"system": system, "user": user,
                               "max_tokens": max_tokens, "model": model})
            return "Достаточно длинный осмысленный факт о треке."

    stub = _StubBothub()
    out = asyncio.run(sonar_track_fact(
        stub, "Metallica", "Master of Puppets",
        album="Master of Puppets", year="1986", lang="en"))
    assert len(out) > 10
    (c0,) = stub.calls
    assert "English" in c0["system"]          # the fact is requested in the lang language
    assert "ОДИН интересный факт" in c0["system"]  # the prompt is a verbatim copy
    assert c0["user"] == "Metallica - Master of Puppets, 1986 (альбом: Master of Puppets)"
    assert c0["model"] == "sonar-test" and c0["max_tokens"] == 300


# ---------- 7. context by video_id: the bot file cache is the first source ----------

def test_fact_context_from_bot_file_cache(monkeypatch):
    """The same source as the fact button of the bot: services/store.get_cached_file."""
    async def fake_cached_file(vid):
        assert vid == "E0ozmU9cJDg"
        return {"artist": "Metallica", "track": "Master of Puppets",
                "album": "Master of Puppets", "year": "1986"}

    monkeypatch.setattr(web_facts, "get_cached_file", fake_cached_file)
    # cfg and metadata are not needed: a file cache hit does not reach the cascade.
    ctx = asyncio.run(resolve_track_context(None, None, "E0ozmU9cJDg"))
    assert ctx == {"artist": "Metallica", "track": "Master of Puppets",
                   "album": "Master of Puppets", "year": "1986"}


# ---------- 8. context: yt-dlp/Last.fm cascade, fallback to q itself ----------

def test_fact_context_cascade_and_q_fallback(monkeypatch, fact_mocks):
    # Empty file cache -> card cascade: extract_url_meta -> MetadataService.resolve.
    async def no_file(vid):
        return None

    class _StubMedia:
        async def extract_url_meta(self, url):
            assert "E0ozmU9cJDg" in url
            return {"video_id": "E0ozmU9cJDg", "title": "Metallica - Master of Puppets",
                    "channel": "Metallica - Topic", "duration": 515}

    async def fake_resolve_meta(self, info, video_id):
        return MetaOut(artist="Metallica", track="Master of Puppets",
                       album="Master of Puppets", year="1986")

    import services.metadata as metadata_mod
    monkeypatch.setattr(web_facts, "get_cached_file", no_file)
    monkeypatch.setattr(web_facts, "_get_media_svc", lambda cfg: _StubMedia())
    monkeypatch.setattr(metadata_mod.MetadataService, "resolve", fake_resolve_meta)
    svc = metadata_mod.MetadataService("")  # no key needed: resolve is mocked
    ctx = asyncio.run(resolve_track_context(None, svc, "E0ozmU9cJDg"))
    assert ctx == {"artist": "Metallica", "track": "Master of Puppets",
                   "album": "Master of Puppets", "year": "1986"}

    # No context at all -> the fact is looked up by q itself (the original query).
    fact_mocks["ctx"] = None
    with _fact_client(monkeypatch) as c:
        r = c.get("/api/fact", params={"q": "metallica master of puppets",
                                       "video_id": "zzz"})
    assert r.status_code == 200
    call = fact_mocks["sonar_calls"][0]
    assert call["artist"] == ""                       # no canonical artist
    assert call["track"] == "metallica master of puppets"  # sonar receives q
    assert fact_mocks["saved"] == []  # the raw q is not written to the shared bot cache
