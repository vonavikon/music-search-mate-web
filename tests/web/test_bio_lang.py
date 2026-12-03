"""Bio in the language of the site (the text about the band is in the site
language, like the fact).

The Last.fm wiki gives the bio in English; web/pipeline.py::translate_bio_ru
is the web copy of bot/handler.py::_translate_bio (LLM translation through
the engine BothubClient.chat_text, a 24h in-memory cache, an error gives the
original). No network here: chat_text and the metadata cascade are stubbed,
BOTHUB_API_KEY is non-empty (cost guard: without a key the translation is
not paid for).
"""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut
from services.metadata import MetaOut
from web import facts as web_facts

# English bio from the Last.fm wiki (as the services/metadata.py cascade gives it)
EN_BIO = ("American thrash metal band from Los Angeles. The band was formed "
          "in 1981 by vocalist/guitarist James Hetfield and drummer Lars Ulrich.")
RU_REPLY = "Американская трэш-метал-группа из Лос-Анджелеса, основана в 1981 году."
VALID_VID = "E0ozmU9cJDg"  # exactly 11 characters [A-Za-z0-9_-]


@pytest.fixture(autouse=True)
def _clear_bio_cache():
    """The module-level translation cache lives for the process: cleared
    before and after, otherwise tests stick together through a foreign hit."""
    web_pipeline._bio_tr_cache.clear()
    yield
    web_pipeline._bio_tr_cache.clear()


@pytest.fixture
def llm(monkeypatch):
    """Stub for BothubClient.chat_text: records the calls, answers as told."""
    state = {"reply": RU_REPLY, "calls": []}

    async def fake_chat_text(self, system, user, max_tokens=600, model=None):
        state["calls"].append({"system": system, "user": user,
                               "max_tokens": max_tokens, "model": model})
        return state["reply"]

    monkeypatch.setattr(web_pipeline.BothubClient, "chat_text", fake_chat_text)
    return state


@pytest.fixture
def card_meta(monkeypatch):
    """Card cascade without network. MetaOut is built ANEW on every call:
    the translation changes meta.bio in place, one shared object for a
    series of requests would break isolation (the second search would get
    the already translated text). artist is controllable: another artist =
    another key of the long-lived meta_artist bio cache."""
    state = {"bio": EN_BIO, "artist": "Metallica"}

    async def fake_resolve(self, info, video_id):
        return MetaOut(artist=state["artist"], track="Master of Puppets",
                       album="Master of Puppets", year="1986",
                       bio=state["bio"], artwork_url="https://itunes/x600.jpg")

    monkeypatch.setattr("services.metadata.MetadataService.resolve", fake_resolve)
    return state


@pytest.fixture
def engine(monkeypatch):
    """Stub for search_candidates: one winner candidate -> status ok."""
    state = {"out": _out()}

    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          on_progress=None, metadata_svc=None, trace=None):
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


@pytest.fixture
def resolve_mocks(monkeypatch):
    """Stub for the yt-dlp extract of /api/resolve (as in test_resolve.py)."""
    state = {"extract_calls": []}

    class _StubMedia:
        async def extract_url_meta(self, url):
            state["extract_calls"].append(url)
            return {"video_id": VALID_VID,
                    "title": "Metallica - Master of Puppets",
                    "channel": "Metallica - Topic",
                    "duration": 515, "extractor": "youtube"}

    monkeypatch.setattr(web_facts, "_get_media_svc", lambda cfg: _StubMedia())
    return state


def _out(**kw):
    base = dict(intent="this_track", signals={}, queries=["q"], assoc=[],
                candidates=[Candidate("abc12345678", "Metallica - Master of Puppets",
                                      "Metallica - Topic", 515, 1000, 0.9,
                                      source="youtube")], best_index=0,
                confidence="high")
    base.update(kw)
    return SearchOut(**base)


def _client(monkeypatch, bothub_key="test-key"):
    """App with the ladder off; BOTHUB_API_KEY is controllable: the
    translate_bio_ru guard looks at exactly it (LLM cost)."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", bothub_key)
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SESSION_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SUBNET_RATE_LIMIT_PER_HOUR", "100000")
    return TestClient(web_app.create_app())


def _sse_result(text: str) -> dict:
    """The result event of the SSE stream of /api/search/stream."""
    for chunk in text.split("\n\n"):
        if chunk.startswith("data: ") and '"type": "result"' in chunk:
            return json.loads(chunk[len("data: "):])
    raise AssertionError("no result event in SSE stream")


# ---------- 1. unit: the "English bio" check and the translator itself ----------

def test_bio_needs_ru():
    """Latin over Cyrillic: translated; Russian text (even with a Latin
    band name), empty text and text without Latin letters: untouched."""
    assert web_pipeline.bio_needs_ru(EN_BIO) is True
    assert web_pipeline.bio_needs_ru("Русская справка о группе Кино.") is False
    # Russian text with a Latin band name: more Cyrillic, NOT translated
    assert web_pipeline.bio_needs_ru(
        "Группа «Кино» Цоя; западная пресса звала их Kino.") is False
    assert web_pipeline.bio_needs_ru("") is False
    assert web_pipeline.bio_needs_ru("1976–1985, Лос-Анджелес") is False  # digits are not letters


def test_translate_bio_ru_unit():
    """Translation through an LLM stub, a 24h cache by hash(bio), Russian
    input skips the LLM."""
    class _Stub:
        def __init__(self):
            self.calls = []

        async def chat_text(self, system, user, max_tokens=600, model=None):
            self.calls.append(user)
            return "Перевод."

    stub = _Stub()
    assert asyncio.run(web_pipeline.translate_bio_ru(stub, EN_BIO)) == "Перевод."
    # the same bio again: from the cache, the model is not called
    assert asyncio.run(web_pipeline.translate_bio_ru(stub, EN_BIO)) == "Перевод."
    assert stub.calls == [EN_BIO]
    # text that is already Russian does not reach the model
    ru = "Русская справка."
    assert asyncio.run(web_pipeline.translate_bio_ru(stub, ru)) == ru
    assert stub.calls == [EN_BIO]


def test_translate_bio_ru_prompt_is_bot_copy():
    """The prompt is a verbatim copy of bot/handler.py::_translate_bio (the
    bot and site channels differ only in the lang source), the model is the
    main one, not sonar."""
    class _Stub:
        def __init__(self):
            self.calls = []

        async def chat_text(self, system, user, max_tokens=600, model=None):
            self.calls.append({"system": system, "user": user,
                               "max_tokens": max_tokens, "model": model})
            return RU_REPLY

    stub = _Stub()
    out = asyncio.run(web_pipeline.translate_bio_ru(stub, EN_BIO))
    assert out == RU_REPLY
    (call,) = stub.calls
    assert call["system"] == (
        "Ты переводчик музыкальных справок. Переведи текст на русский язык. "
        "Имена, названия треков и альбомов оставь в оригинале. "
        "Верни только перевод, без комментариев.")
    assert call["user"] == EN_BIO
    assert call["max_tokens"] == 550   # 550 fits under the 900 bio ceiling
    assert call["model"] is None       # the main engine model, not sonar


# ---------- 2. /api/search: bio in the language of the request ----------

def test_search_ru_translates_bio(monkeypatch, engine, card_meta, llm):
    """lang=ru (default): the English Last.fm bio goes into the card translated."""
    with _client(monkeypatch) as c:
        body = c.get("/api/search", params={"q": "metallica"}).json()
    assert body["status"] == "ok"
    assert body["card"]["bio"] == RU_REPLY
    assert len(llm["calls"]) == 1


def test_search_en_keeps_english_bio(monkeypatch, engine, card_meta, llm):
    """lang=en: the bio as is (the Last.fm wiki is English already), no LLM call."""
    with _client(monkeypatch) as c:
        body = c.get("/api/search", params={"q": "metallica", "lang": "en"}).json()
    assert body["card"]["bio"] == EN_BIO
    assert llm["calls"] == []


def test_search_ru_bio_already_russian_no_llm(monkeypatch, engine, card_meta, llm):
    """A bio that is already Russian (Runet artists) does not warm up the
    LLM even on the ru site."""
    card_meta["bio"] = "Легендарная ленинградская рок-группа."
    with _client(monkeypatch) as c:
        body = c.get("/api/search", params={"q": "kino"}).json()
    assert body["card"]["bio"] == "Легендарная ленинградская рок-группа."
    assert llm["calls"] == []


def test_search_no_llm_key_no_translation(monkeypatch, engine, card_meta, llm):
    """BOTHUB_API_KEY is empty (stand/tests): the translation is not paid
    for, the original stays."""
    with _client(monkeypatch, bothub_key="") as c:
        body = c.get("/api/search", params={"q": "metallica"}).json()
    assert body["card"]["bio"] == EN_BIO
    assert llm["calls"] == []


def test_search_llm_failure_keeps_original(monkeypatch, engine, card_meta, llm):
    """Model failure or empty answer: the original (as in the bot)."""
    llm["reply"] = None
    with _client(monkeypatch) as c:
        body = c.get("/api/search", params={"q": "metallica"}).json()
    assert body["card"]["bio"] == EN_BIO


def test_search_translation_cached_between_searches(monkeypatch, engine, card_meta, llm):
    """Translation cache (24h, hash(bio)): two LIVE searches (different q,
    past the search cache) with one bio pay for the translation once."""
    with _client(monkeypatch) as c:
        first = c.get("/api/search", params={"q": "metallica one"}).json()
        second = c.get("/api/search", params={"q": "metallica two"}).json()
    assert first["card"]["bio"] == second["card"]["bio"] == RU_REPLY
    assert len(llm["calls"]) == 1


def test_search_bio_translation_timeout_falls_back(monkeypatch, engine, card_meta, llm):
    """The translation timeout (_BIO_TR_TIMEOUT_SEC) does not stretch the
    search budget: waited_for exceeded: the card with the original, no
    error outside."""
    async def slow(self, system, user, max_tokens=600, model=None):
        await asyncio.sleep(0.3)
        return RU_REPLY

    monkeypatch.setattr(web_pipeline.BothubClient, "chat_text", slow)
    monkeypatch.setattr(web_pipeline, "_BIO_TR_TIMEOUT_SEC", 0.05)
    with _client(monkeypatch) as c:
        body = c.get("/api/search", params={"q": "metallica"}).json()
    assert body["status"] == "ok" and body["card"]["bio"] == EN_BIO


def test_search_long_translated_bio_clamped_900(monkeypatch, engine, card_meta, llm):
    """The bio ceiling of 900: a long translation is cut at the last space
    + "…"; up to 900 passes whole."""
    llm["reply"] = "слово " * 200  # 1200 characters of translated bio
    with _client(monkeypatch) as c:
        bio = c.get("/api/search", params={"q": "long bio"}).json()["card"]["bio"]
    assert len(bio) <= 901 and bio.endswith("…") and not bio.endswith("о …")
    # a short translation: not cut at all. The translation of the first
    # half is bought and lies not only in L1 (24h, hash(bio)) but also in
    # the long-lived meta_artist: L1 is cleared and ANOTHER artist is taken
    # with another bio and a new video_id (meta_track of the card), else
    # that layer serves the long one
    web_pipeline._bio_tr_cache.clear()
    card_meta["artist"] = "Nirvana"
    card_meta["bio"] = ("American rock band from Aberdeen, Washington, "
                        "formed in 1987.")
    engine["out"] = _out(candidates=[Candidate(
        "shortbio0001", "Nirvana - About a Girl", "Nirvana - Topic",
        515, 1000, 0.9, source="youtube")], best_index=0)
    llm["reply"] = "Короткая справка."
    with _client(monkeypatch) as c2:
        bio2 = c2.get("/api/search", params={"q": "short bio"}).json()["card"]["bio"]
    assert bio2 == "Короткая справка."


# ---------- 3. SSE path: lang travels through /api/search/stream too ----------

def test_search_stream_ru_translates_bio(monkeypatch, engine, card_meta, llm):
    text = None
    with _client(monkeypatch) as c:
        text = c.get("/api/search/stream",
                     params={"q": "metallica stream", "lang": "ru"}).text
    result = _sse_result(text)
    assert result["status"] == "ok" and result["card"]["bio"] == RU_REPLY
    assert len(llm["calls"]) == 1


# ---------- 4. /api/resolve: the bio is localized BEFORE the card cache ----------

def test_resolve_ru_translates_bio_and_cache_keeps_lang_split(
        monkeypatch, resolve_mocks, card_meta, llm):
    """resolve with lang=ru translates the bio; the resolve_cache keeps ru
    and en apart (key video_id+lang): each language has its own card, a
    repeated ru is a free hit with the translated bio, the LLM is paid
    once."""
    with _client(monkeypatch) as c:
        ru1 = c.post("/api/resolve", json={"video_id": VALID_VID, "lang": "ru"})
        en1 = c.post("/api/resolve", json={"video_id": VALID_VID, "lang": "en"})
        assert ru1.status_code == en1.status_code == 200
        assert ru1.json()["card"]["bio"] == RU_REPLY     # translated
        assert en1.json()["card"]["bio"] == EN_BIO       # original for en
        assert "x-cache" not in ru1.headers and "x-cache" not in en1.headers
        ru2 = c.post("/api/resolve", json={"video_id": VALID_VID, "lang": "ru"})
        assert ru2.headers["x-cache"] == "hit"
        assert ru2.json()["card"]["bio"] == RU_REPLY     # from the cache, the translation survived
    # en is not translated at all: the only paid call is the first ru
    assert len(llm["calls"]) == 1
    # the engine went twice: ru and en lived in the cache apart
    assert len(resolve_mocks["extract_calls"]) == 2
