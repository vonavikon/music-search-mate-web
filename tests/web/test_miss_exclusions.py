"""The artist and title miss chain: the Nope button sends the search not
only the video_id, but also the artist and title of the rejected card plus
the counter of consecutive Nope clicks (the engine ladder "double Nope ->
a question").

Levels of the checks:
1. Unit parsers of web/pipeline.py: _parse_excluded (split by '|', empty
   items, duplicates, limits of 6 items and 120 characters) and
   _parse_restart_streak (garbage -> 0, clamp 0..5); the site imports
   _ref_key from the engine (the engine compares artists in this form,
   services/pipelines/legacy.py; raw strings would not match).
2. Pass-through to the engine over both endpoints: a search_candidates
   mock records excluded_artists (a set of _ref_key keys, the ' - Topic'
   suffix removed, as the bot does in handler.py), excluded_titles (raw
   titles, as a set) and restart_streak.
3. Limits on a live request: the 7th item is cut, the 121st character is
   cut, the streak is clamped; garbage values do not give 400 and are
   ignored quietly; the miss parameters bypass the exact-repeat cache
   (a live search, like context).
4. Frontend app.js (text checks, the pattern of test_front_layout.py): the
   miss branch accumulates the artist and title, sends them through '|',
   and the streak resets on Yes and on a new search.
5. Frontend app.js, the Find similar button and the dock wand (the
   reference is the bot's "similar", handler.py kind == "sim", the bot
   format "track - artist"): the query base is the track of the card the
   button sits on, not the reference of the last wave: after a like the
   similar search runs on the new track; state.lastQuery is never the
   base (otherwise a repeated click gives "similar to similar"). exclude
   holds the track itself, the whole miss chain and the tracks shown in
   the session (at most 20); sim_ref_artist travels with the query."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut, _ref_key as engine_ref_key
from services.metadata import MetadataService

VID = "aaaaaaaaaa1"  # 11 characters of [A-Za-z0-9_-], like a valid exclude

_APP_JS = Path(__file__).resolve().parents[2] / "web" / "static" / "app.js"
_INDEX_HTML = Path(__file__).resolve().parents[2] / "web" / "static" / "index.html"


def _out(**kw):
    base = dict(intent="this_track", signals={}, queries=["q"], assoc=[],
                candidates=[], best_index=-1, confidence="high")
    base.update(kw)
    return SearchOut(**base)


def _ok_out():
    return _out(candidates=[Candidate(VID, "Artist - Track", "Artist - Topic",
                                      200, 1000, 0.9, source="youtube")],
                best_index=0)


@pytest.fixture
def engine(monkeypatch):
    """Replaces search_candidates with the full engine signature and records
    the excluded_artists/excluded_titles/restart_streak passed through
    (these kwargs arrive only when filled)."""
    state = {"out": _out(), "calls": []}

    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          excluded_artists=None, excluded_titles=None,
                          restart_streak=0, on_progress=None,
                          metadata_svc=None, trace=None):
        state["calls"].append({
            "description": description,
            "context": context,
            "excluded_ids": excluded_ids,
            "excluded_artists": excluded_artists,
            "excluded_titles": excluded_titles,
            "restart_streak": restart_streak,
        })
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


@pytest.fixture
def card_meta(monkeypatch):
    """Card cascade without the network (as in test_api.py)."""
    state = {"meta": None}

    async def fake_resolve(self, info, video_id):
        return state["meta"]

    monkeypatch.setattr(MetadataService, "resolve", fake_resolve)
    return state


@pytest.fixture
def client(monkeypatch):
    """App without keys and with the rate limit ladder off."""
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SESSION_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SUBNET_RATE_LIMIT_PER_HOUR", "100000")
    with TestClient(web_app.create_app()) as c:
        yield c


# ---------- 1. unit: normalization and parsers ----------

_NAMES = [
    "Procol Harum", "AC/DC", "P!nk", "Simon & Garfunkel", "Кино",
    "Алёна Апина", "Йоко Оно", "Oasis - Topic", "  Мумий Тролль  ",
    "N.W.A", "Panic! At the Disco", "Béla Fleck", "twenty one pilots",
    "Die Ärzte", "Ry Cooder", "Ёлка", "", "!!!", "&",
]


def test_site_uses_engine_ref_key():
    """The site takes _ref_key from the engine instead of keeping a copy:
    the engine compares excluded_artists in exactly this form, and a
    diverging copy would silently break the exclusion."""
    assert web_pipeline._ref_key is engine_ref_key


def test_ref_key_expected_forms():
    """Expected normalization forms: punctuation to a space, & -> and,
    diacritics removed, casefold, spaces collapsed (the contract is pinned)."""
    assert web_pipeline._ref_key("AC/DC") == "ac dc"
    assert web_pipeline._ref_key("Simon & Garfunkel") == "simon and garfunkel"
    assert web_pipeline._ref_key("Алёна Апина") == "алена апина"
    assert web_pipeline._ref_key("  Мумий   Тролль ") == "мумий тролль"
    assert web_pipeline._ref_key("Panic! At the Disco") == "panic at the disco"


def test_parse_excluded_split_dedup_drop_empty():
    """Split by '|', strip, empty items dropped, exact duplicates removed
    (key-based dedup is done by the engine: _ref_key for artists,
    _title_keys for titles); commas in names are a legal part of an item
    (hence '|' and not ',')."""
    assert web_pipeline._parse_excluded(" Queen | Кино ||  Queen |X") == \
        ["Queen", "Кино", "X"]
    assert web_pipeline._parse_excluded("A, The|B") == ["A, The", "B"]
    assert web_pipeline._parse_excluded("") is None
    assert web_pipeline._parse_excluded("   ||||  ") is None
    assert web_pipeline._parse_excluded(None) is None


def test_parse_excluded_limits():
    """At most 6 items (the tail is cut), each cut to 120 characters: junk
    is cut quietly, without errors."""
    seven = "|".join(f"Artist{i}" for i in range(1, 8))
    assert web_pipeline._parse_excluded(seven) == \
        [f"Artist{i}" for i in range(1, 7)]
    assert web_pipeline._parse_excluded("A" * 121) == ["A" * 120]
    long_and_short = "B" * 130 + "|окей"
    assert web_pipeline._parse_excluded(long_and_short) == ["B" * 120, "окей"]


def test_parse_restart_streak():
    """streak: a number in 0..5; garbage and an empty string give 0 quietly,
    9 is clamped to 5 and -2 to 0."""
    p = web_pipeline._parse_restart_streak
    assert p("0") == 0 and p(0) == 0
    assert p("2") == 2 and p(2) == 2
    assert p("5") == 5
    assert p("9") == 5
    assert p("-2") == 0
    assert p("abc") == 0 and p("") == 0 and p(None) == 0 and p("2.5") == 0


# ---------- 2. pass-through to the engine: /api/search ----------

def test_search_passes_artists_titles_streak(client, engine, card_meta):
    """The miss chain from the frontend: artists arrive as a set of _ref_key
    keys (the ' - Topic' suffix removed, as in the bot's handler.py), titles
    as raw strings (the engine builds channel-independent _title_keys
    itself), and the streak arrives whole. The exclude (video_id) and
    context parameters sit next to them."""
    engine["out"] = _out()
    r = client.get("/api/search", params={
        "q": "песня из рекламы", "context": "Procol Harum",
        "exclude": VID,
        "excluded_artist": "Procol Harum - Topic|Кино",
        "excluded_title": "A Whiter Shade of Pale (2007 Remaster)",
        "restart_streak": "2",
    })
    assert r.status_code == 200
    call = engine["calls"][0]
    assert call["excluded_artists"] == {"procol harum", "кино"}
    assert call["excluded_titles"] == {"A Whiter Shade of Pale (2007 Remaster)"}
    assert call["restart_streak"] == 2
    assert call["excluded_ids"] == {VID}


def test_search_no_exclusions_keeps_engine_defaults(client, engine, card_meta):
    """A plain first search leaves the engine defaults alone: the mock sees
    None/None/0, so the call stays compatible with the engine signature."""
    engine["out"] = _out()
    assert client.get("/api/search", params={"q": "test"}).status_code == 200
    call = engine["calls"][0]
    assert call["excluded_artists"] is None
    assert call["excluded_titles"] is None
    assert call["restart_streak"] == 0


def test_search_garbage_params_quietly_ignored(client, engine, card_meta):
    """Garbage in the miss parameters does not give 400 (unlike bad
    video_ids in exclude): empty items are dropped, a name made of pure
    punctuation disappears after normalization, a bad streak gives 0. The
    search still works."""
    engine["out"] = _out()
    r = client.get("/api/search", params={
        "q": "test", "excluded_artist": " ||| !!! ",
        "excluded_title": "||", "restart_streak": "двойное",
    })
    assert r.status_code == 200
    call = engine["calls"][0]
    assert call["excluded_artists"] is None  # "!!!" gives an empty _ref_key
    assert call["excluded_titles"] is None
    assert call["restart_streak"] == 0


def test_search_punctuation_artist_still_normalized(client, engine, card_meta):
    """An artist with punctuation ('AC/DC', 'Simon & Garfunkel') arrives as
    a key in the form the engine uses to cut the pool with the legacy filter."""
    engine["out"] = _out()
    r = client.get("/api/search", params={
        "q": "test", "excluded_artist": "AC/DC|Simon & Garfunkel",
    })
    assert r.status_code == 200
    assert engine["calls"][0]["excluded_artists"] == {"ac dc", "simon and garfunkel"}


# ---------- 3. limits and cache on a live request ----------

def test_search_limits_truncate(client, engine, card_meta):
    """The 7th artist or title is cut (at most 6), the 121st character of an
    item is cut (at most 120), the streak is clamped to 5. All quiet, 200."""
    engine["out"] = _out()
    artists = "|".join([f"Artist{i}" for i in range(1, 7)] + ["Artist7"])
    titles = "|".join(["T" * 121] + [f"Title{i}" for i in range(1, 7)])
    r = client.get("/api/search", params={
        "q": "test", "excluded_artist": artists, "excluded_title": titles,
        "restart_streak": "9",
    })
    assert r.status_code == 200
    call = engine["calls"][0]
    assert call["excluded_artists"] == {f"artist{i}" for i in range(1, 7)}
    assert "artist7" not in call["excluded_artists"]
    assert call["excluded_titles"] == {"T" * 120} | {f"Title{i}" for i in range(1, 6)}
    assert all(len(t) <= 120 for t in call["excluded_titles"])
    assert call["restart_streak"] == 5


def test_search_stream_passes_miss_params(monkeypatch, engine, card_meta):
    """The SSE endpoint /api/search/stream passes the same parameters (the
    live frontend uses it through EventSource); the result arrives as a
    result frame, and the engine mock sees the artist keys and the streak."""
    engine["out"] = _ok_out()
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SESSION_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SUBNET_RATE_LIMIT_PER_HOUR", "100000")
    with TestClient(web_app.create_app()) as c:
        text = c.get("/api/search/stream", params={
            "q": "песня", "exclude": VID,
            "excluded_artist": "Procol Harum", "excluded_title": "Whiter Shade",
            "restart_streak": "3",
        }).text
    assert '"type": "result"' in text
    call = engine["calls"][0]
    assert call["excluded_artists"] == {"procol harum"}
    assert call["excluded_titles"] == {"Whiter Shade"}
    assert call["restart_streak"] == 3
    assert call["excluded_ids"] == {VID}


def test_miss_params_bypass_repeat_cache(client, engine, card_meta):
    """The exact-repeat cache stores only plain first searches: the same q
    with excluded_artist/excluded_title/restart_streak goes through a live
    search (like context/exclude), and the engine is called every time."""
    engine["out"] = _ok_out()
    assert client.get("/api/search", params={"q": "cache probe"}).status_code == 200
    assert len(engine["calls"]) == 1
    r = client.get("/api/search", params={"q": "cache probe",
                                          "excluded_artist": "Artist"})
    assert r.status_code == 200 and len(engine["calls"]) == 2
    r = client.get("/api/search", params={"q": "cache probe",
                                          "excluded_title": "Track"})
    assert r.status_code == 200 and len(engine["calls"]) == 3
    r = client.get("/api/search", params={"q": "cache probe",
                                          "restart_streak": "1"})
    assert r.status_code == 200 and len(engine["calls"]) == 4
    assert engine["calls"][1]["excluded_artists"] == {"artist"}
    assert engine["calls"][2]["excluded_titles"] == {"Track"}
    assert engine["calls"][3]["restart_streak"] == 1


# ---------- 4. frontend app.js: text checks of the miss chain ----------

def _src() -> str:
    return _APP_JS.read_text(encoding="utf-8")


def _segment(src: str, start: str, end: str) -> str:
    s = src.index(start)
    return src[s:src.index(end, s)]


def test_state_holds_miss_chain_fields():
    """state holds the accumulated lists of rejected artists and titles and
    the counter of consecutive Nope clicks (all start empty)."""
    seg = _segment(_src(), "const state = {", "let lang = detectLang()")
    assert "rejectedArtists: []," in seg
    assert "rejectedTitles: []," in seg
    assert "missStreak: 0," in seg


def test_miss_branch_accumulates_and_sends():
    """The Nope branch: the artist and title of the card accumulate in
    state, the streak grows, and the new search carries
    excludedArtist/excludedTitle/restartStreak next to context/exclude."""
    seg = _segment(_src(), "missBtn.addEventListener('click'",
                    "hitFlank = makeFlank(hitBtn")
    assert "state.rejectedArtists.includes(tr.artist)" in seg
    assert "state.rejectedArtists.push(tr.artist)" in seg
    assert "state.rejectedTitles.includes(tr.title)" in seg
    assert "state.rejectedTitles.push(tr.title)" in seg
    assert "state.missStreak += 1" in seg
    assert "excludedArtist: state.rejectedArtists.slice()" in seg
    assert "excludedTitle: state.rejectedTitles.slice()" in seg
    assert "restartStreak: state.missStreak" in seg


def test_build_api_url_pipe_delimited_params():
    """buildApiUrl: the new parameters take arrays and join them with '|'
    (commas in names stay intact), the streak is a number; only non-empty
    values are sent."""
    seg = _segment(_src(), "const buildApiUrl", "const requestSearch")
    assert "p.set('excluded_artist', opts.excludedArtist.join('|'))" in seg
    assert "p.set('excluded_title', opts.excludedTitle.join('|'))" in seg
    assert "p.set('restart_streak', String(opts.restartStreak))" in seg
    assert "if (opts.restartStreak)" in seg


def test_hit_and_new_search_reset_miss_streak():
    """Yes resets the streak (the chain is broken); every new-search entry
    point (idle, a peek without an id, deep link, manual input, history)
    clears the streak and both accumulated lists, like state.rejected."""
    src = _src()
    hit = _segment(src, "hitBtn.addEventListener('click'",
                   "const verdictsDone")
    assert "state.missStreak = 0" in hit
    assert src.count("state.missStreak = 0;") >= 5
    assert src.count("state.rejectedArtists = [];") >= 5
    assert src.count("state.rejectedTitles = [];") >= 5
    for marker in ("const resetToIdle", "const deepLinkResolve",
                   "const resetSession"):
        seg = _segment(src, marker, "};")
        assert "state.missStreak = 0;" in seg, marker


def test_no_new_user_facing_strings():
    """No user-facing strings: the new identifiers are technical parameter
    names only, and nothing was added to the T dictionaries."""
    src = _src()
    for key in ("excluded_artist", "excluded_title", "restart_streak",
                "excludedArtist", "excludedTitle", "restartStreak"):
        assert src.count(key) >= 1, key
    ru = _segment(src, "ru: {", "en: {")
    en = _segment(src, "en: {", "const LANG_KEY")
    for seg in (ru, en):
        assert "excluded" not in seg and "restart" not in seg


# ---------- 5. frontend app.js: the Find similar button ----------

def _sim_seg(src: str) -> str:
    return _segment(src, "similarTextBtn.addEventListener('click'", "const setLang")


def test_similar_state_holds_and_resets_last_ref():
    """state holds lastRef (the reference of the last wave of results) next
    to the miss fields and clears it at every new-search entry point, like
    rejected and streak."""
    src = _src()
    seg = _segment(src, "const state = {", "let lang = detectLang()")
    assert "lastRef: null," in seg
    assert src.count("state.lastRef = null;") >= 5
    for marker in ("const resetToIdle", "const deepLinkResolve",
                   "const resetSession"):
        seg = _segment(src, marker, "};")
        assert "state.lastRef = null;" in seg, marker


def test_ok_response_stores_reference():
    """The ok branch applies the response as usual and stores data.reference
    in state.lastRef (updates or clears it: the field may be absent). The
    instant response from the pool (sim_pool: true) takes the same ok path:
    the frontend has no separate branch (app.js never mentions sim_pool)."""
    src = _src()
    seg = _segment(src, "const applyResponseCore = async", "let applyResponse = async")
    assert "const ref = data.reference;" in seg
    assert "state.lastRef = (ref && typeof ref === 'object') ? ref : null;" in seg
    assert "sim_pool" not in src


def test_similar_button_base_is_the_card_track_not_last_query():
    """After a like, Find similar searches for tracks similar to THIS card,
    not again for the reference of the previous wave. The base uses the
    bot's "track - artist" format; state.lastQuery is never the base, so a
    repeated click does not give "similar to similar"."""
    src = _src()
    seg = _sim_seg(src)
    assert "state.lastQuery" not in seg
    assert "state.lastRef" not in seg
    # the query text drops the artist prefix from the title when it is there
    assert "const base = tr.artist ? stripArtistPrefix(tr.artist, tr.title) + ' - ' + tr.artist : tr.title;" in seg
    assert "doSearch(T.similarPrefix + base, similarOptions(tr));" in seg
    bar = _segment(src, "const renderNewSearchBar", "const applyResponseCore")
    assert "state.lastQuery" not in bar


def test_similar_options_exclude_shown_tracks():
    """The exclude of the similar search (the button and the wand): the track
    itself, every track shown as a card in the session, and the whole miss
    chain, without duplicates and at most 20 (the server cap,
    MAX_EXCLUDE_IDS). The order matters: with a long Nope chain the shown
    tracks must stay inside the first twenty, otherwise the similar search
    returns to already shown tracks. The shown list accumulates in the ok
    branch of the response and is cleared together with the miss chain."""
    src = _src()
    opts = _segment(src, "const similarOptions = ", "const buildApiUrl")
    assert "push(tr.videoId);" in opts
    assert opts.index("state.shown.forEach(push);") < opts.index("state.rejected.slice().reverse().forEach(push);")
    assert "exclude: exclude.slice(0, MAX_EXCLUDE)" in opts
    assert "const MAX_EXCLUDE = 20;" in _segment(src, "const SHOWN_MAX", "const similarOptions")
    assert "opts.simRefArtist = tr.artist;" in opts
    seg = _sim_seg(src)
    assert "doSearch(T.similarPrefix + base, similarOptions(tr));" in seg
    wand = _segment(src, "if (btnSimilar) btnSimilar.addEventListener('click'", "if (dockEls.btnDl)")
    assert "doSearch(T.similarPrefix + base, similarOptions(" in wand
    core = _segment(src, "const applyResponseCore = async", "let applyResponse = async")
    assert "state.shown = [tr.videoId].concat(" in core
    for marker in ("const resetToIdle", "const resetSession"):
        assert "state.shown = [];" in _segment(src, marker, "};"), marker


def test_similar_button_sends_reference_params():
    """sim_ref_artist travels with the query (the server uses it to find the
    instant pool of the same reference); buildApiUrl joins it into the
    query string. sim_ref_track is not sent: the server does not read it
    (the pipeline matches the reference by artist only)."""
    src = _src()
    url = _segment(src, "const buildApiUrl", "const requestSearch")
    assert "if (opts.simRefArtist) p.set('sim_ref_artist', opts.simRefArtist);" in url
    assert "sim_ref_track" not in src and "simRefTrack" not in src


def test_index_html_bumps_app_js_version():
    """index.html loads app.js with a bumped ?v= version, so the browser cache
    picks up the Find similar button and web-vitals changes."""
    html = _INDEX_HTML.read_text(encoding="utf-8")
    assert "app.js?v=153" in html
    assert "app.js?v=98" not in html
