"""msm_sid sessions, the rate limit ladder, /api/events (v2 envelope),
localized SSE stages, and the daily web budget. No network: the search
engine is mocked, analytics goes to a tmp dir (conftest.py)."""
import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app
import web.pipeline as web_pipeline
from services.llm_search import Candidate, SearchOut
from web import analytics as web_analytics
from web import sessions as web_sessions


# ---------- helpers ----------

def _cand(vid="abc12345678"):
    return Candidate(vid, "Artist - Track", "Artist - Topic", 240, 1000, 0.9,
                     source="youtube")


def _out(**kw):
    base = dict(intent="this_track", signals={}, queries=["q"], assoc=[],
                candidates=[], best_index=-1, confidence="high")
    base.update(kw)
    return SearchOut(**base)


@pytest.fixture
def engine(monkeypatch, quiet_card_meta):
    """Replaces search_candidates: records the call arguments (including the
    bothub type) and returns state["out"]. The card metadata cascade is
    silenced by quiet_card_meta from conftest.py; without it a search with
    a winner goes to iTunes."""
    state = {"out": _out(), "raise": None, "calls": [], "stages": []}

    async def fake_search(description, bothub, context=None, excluded_ids=None,
                          on_progress=None, metadata_svc=None, trace=None):
        state["calls"].append({
            "description": description,
            "bothub_type": type(bothub).__name__,
        })
        if state["stages"]:
            progress = on_progress or (lambda *a, **kw: None)
            for stage, text in state["stages"]:
                await progress(stage, text)
        if state["raise"] is not None:
            raise state["raise"]
        return state["out"]

    monkeypatch.setattr(web_pipeline, "search_candidates", fake_search)
    return state


def _client(monkeypatch, client_addr=None, **env):
    """App created with the given limit variables in env.

    The engine is mocked separately. client_addr is the direct TestClient
    address (default "testclient"; X-Forwarded-For tests pass a real IP,
    for example 127.0.0.1)."""
    base = {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "",
            "LASTFM_API_KEY": "", "WEB_CLEANUP_INTERVAL_SEC": "0",
            # The ladder is off by default; each test enables its own level.
            "WEB_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SESSION_RATE_LIMIT_PER_HOUR": "100000",
            "WEB_SUBNET_RATE_LIMIT_PER_HOUR": "100000"}
    base.update(env)
    for k, v in base.items():
        monkeypatch.setenv(k, v)
    if client_addr is not None:
        return TestClient(web_app.create_app(), client=client_addr)
    return TestClient(web_app.create_app())


def _parse_sse(text: str) -> list[dict]:
    events = []
    for block in text.strip().split("\n\n"):
        if block.startswith("event: "):
            continue  # named frame (event: cand is the artwork queue)
        for line in block.splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))
    return events


# ---------- msm_sid session ----------

def test_session_cookie_issued_once_and_sticky(monkeypatch):
    with _client(monkeypatch) as c:
        # /api/health does not issue the cookie (monitors must not create
        # sessions), so issuing is checked on the site root
        r0 = c.get("/api/health")
        assert "set-cookie" not in r0.headers
        r1 = c.get("/")
        cookie = r1.headers.get("set-cookie", "")
        assert "msm_sid=" in cookie
        assert "httponly" in cookie.lower()
        assert "samesite=lax" in cookie.lower()
        assert "max-age=2592000" in cookie.lower()
        sid = c.cookies.get("msm_sid")
        assert sid
        r2 = c.get("/api/health")
        assert "set-cookie" not in r2.headers  # not reissued, the sid sticks
        assert c.cookies.get("msm_sid") == sid


def test_parse_sid_garbage_rejected():
    assert web_sessions.parse_sid("msm_sid=not-a-uuid-at-all") is None
    assert web_sessions.parse_sid(f"msm_sid={'a' * 100}") is None
    good = web_sessions.parse_sid("msm_sid=0123456789abcdef0123456789abcdef")
    assert good == "0123456789abcdef0123456789abcdef"
    assert web_sessions.parse_sid("msm_sid=01234567-89ab-cdef-0123-456789abcdef") \
        == "01234567-89ab-cdef-0123-456789abcdef"


# ---------- rate limit ladder ----------

def test_subnet_key_versions():
    assert web_app._subnet_key("192.168.1.77") == "192.168.1.0/24"
    assert web_app._subnet_key("2001:db8:1:2:3::1") == "2001:db8:1::/48"
    assert web_app._subnet_key("testclient") == "host:testclient"  # not an IP: used as is


def test_session_limit_level(monkeypatch, engine):
    """Session limit set to 2 through env: the third search of the same
    session gets 429 with retry_after. The queries differ because a repeat
    of the same text is a free cache hit (web/search_cache.py)."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    with _client(monkeypatch, WEB_SESSION_RATE_LIMIT_PER_HOUR="2") as c:
        codes = [c.get("/api/search", params={"q": f"q{i}"}).status_code
                 for i in range(3)]
        assert codes == [200, 200, 429]
        r = c.get("/api/search", params={"q": "ещё"})
        assert r.json()["retry_after"] >= 1
        assert int(r.headers["retry-after"]) >= 1
        assert r.headers["x-ratelimit-remaining"] == "0"


def test_ip_limit_shared_across_sessions(monkeypatch, engine):
    """The IP level is shared by sessions: two clients, two msm_sid
    cookies, one address."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_CLEANUP_INTERVAL_SEC", "0")
    monkeypatch.setenv("WEB_RATE_LIMIT_PER_HOUR", "2")
    monkeypatch.setenv("WEB_SESSION_RATE_LIMIT_PER_HOUR", "100000")
    monkeypatch.setenv("WEB_SUBNET_RATE_LIMIT_PER_HOUR", "100000")
    app = web_app.create_app()
    with TestClient(app) as c1:
        assert c1.get("/api/search", params={"q": "x"}).status_code == 200
        assert c1.get("/api/search", params={"q": "y"}).status_code == 200
        sid1 = c1.cookies.get("msm_sid")
    # A second TestClient on the same app: a new cookie session, but the
    # same client address testclient, so the IP level is used up
    with TestClient(app) as c2:
        assert c2.get("/api/search", params={"q": "z"}).status_code == 429
        assert c2.cookies.get("msm_sid") != sid1


def test_subnet_limit_blocks_fourth_ip(monkeypatch, engine):
    """/24: the fourth address of the same subnet gets 429, another subnet
    is free.

    X-Forwarded-For is honored because the direct peer 127.0.0.1 is in the
    default trusted proxies (WEB_TRUSTED_PROXIES). The queries differ: a
    repeat of the same text would be served from the cache without using
    a subnet slot."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    with _client(monkeypatch, WEB_SUBNET_RATE_LIMIT_PER_HOUR="3",
                 client_addr=("127.0.0.1", 50000)) as c:
        ok = [c.get("/api/search", params={"q": f"трек {n}"},
                    headers={"X-Forwarded-For": f"1.2.3.{n}"}).status_code
              for n in (4, 5, 6)]
        assert ok == [200, 200, 200]
        assert c.get("/api/search", params={"q": "трек 99"},
                     headers={"X-Forwarded-For": "1.2.3.99"}).status_code == 429
        assert c.get("/api/search", params={"q": "другой"},
                     headers={"X-Forwarded-For": "9.9.9.1"}).status_code == 200


def test_remaining_is_min_across_levels(monkeypatch, engine):
    """remaining is the minimum across levels: ip=10, session=10,
    subnet=5 -> 4."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    with _client(monkeypatch, WEB_RATE_LIMIT_PER_HOUR="10",
                 WEB_SESSION_RATE_LIMIT_PER_HOUR="10",
                 WEB_SUBNET_RATE_LIMIT_PER_HOUR="5") as c:
        r = c.get("/api/search", params={"q": "metallica"})
        assert r.status_code == 200
        assert r.headers["x-ratelimit-remaining"] == "4"
        assert r.json()["remaining"] == 4


def test_429_retry_after_seconds(monkeypatch, engine):
    """429 carries retry_after (seconds until the window resets) in the JSON
    body and in the Retry-After header. The second query differs: a repeat
    of the same q is served from the cache before the ladder, even with the
    limit used up (see the next test)."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    with _client(monkeypatch, WEB_RATE_LIMIT_PER_HOUR="1") as c:
        r1 = c.get("/api/search", params={"q": "x"})
        assert r1.status_code == 200
        assert r1.headers["x-ratelimit-remaining"] == "0"
        r2 = c.get("/api/search", params={"q": "y"})
        assert r2.status_code == 429
        body = r2.json()
        assert isinstance(body["retry_after"], int) and body["retry_after"] >= 1
        assert int(r2.headers["retry-after"]) == body["retry_after"]
        assert body["remaining"] == 0


def test_cache_repeat_served_even_when_ladder_exhausted(monkeypatch, engine):
    """The cache is checked before the ladder: with the limit used up, a
    repeat of the same query is served from the cache (200, cache: true)
    and uses no slot; the SSE route does the same with one stage event."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    with _client(monkeypatch, WEB_RATE_LIMIT_PER_HOUR="1") as c:
        r1 = c.get("/api/search", params={"q": "хит"})
        assert r1.status_code == 200
        r2 = c.get("/api/search", params={"q": "хит"})
        assert r2.status_code == 200
        assert r2.json().get("cache") is True
        # limit used up, but a new query still gets 429
        r3 = c.get("/api/search", params={"q": "другой"})
        assert r3.status_code == 429
        # an SSE repeat is served from the cache too, not 429
        with c.stream("GET", "/api/search/stream",
                      params={"q": "хит"}) as sse:
            assert sse.status_code == 200
            body = "".join(chunk for chunk in sse.iter_text())
        assert '"cache": true' in body or '"cache":true' in body


# ---------- defaults: three searches per hour for everyone ----------

def test_ladder_defaults_three_per_hour(monkeypatch, engine):
    """Ladder defaults (the env variables are not set): session 3/h and IP
    3/h, so the fourth search is rejected. remaining is the minimum over
    the levels (3/3; the subnet default of 15 is not the bottleneck)."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    for k in ("WEB_RATE_LIMIT_PER_HOUR", "WEB_SESSION_RATE_LIMIT_PER_HOUR",
              "WEB_SUBNET_RATE_LIMIT_PER_HOUR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_CLEANUP_INTERVAL_SEC", "0")
    with TestClient(web_app.create_app()) as c:
        codes = [c.get("/api/search", params={"q": f"трек {i}"}).status_code
                 for i in range(3)]
        assert codes == [200, 200, 200]
        assert c.get("/api/search", params={"q": "четвёртый"}).status_code == 429


def test_ladder_default_subnet_fifteen(monkeypatch, engine):
    """Subnet default of 15/h: the 16th search from the same /24 gets 429
    (a fresh session and IP each time, so only the network level applies);
    another subnet is free. The trusted peer 127.0.0.1 makes
    X-Forwarded-For count."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    for k in ("WEB_RATE_LIMIT_PER_HOUR", "WEB_SESSION_RATE_LIMIT_PER_HOUR",
              "WEB_SUBNET_RATE_LIMIT_PER_HOUR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("BOT_TOKEN", "test-token")
    monkeypatch.setenv("BOTHUB_API_KEY", "")
    monkeypatch.setenv("LASTFM_API_KEY", "")
    monkeypatch.setenv("WEB_CLEANUP_INTERVAL_SEC", "0")
    with TestClient(web_app.create_app(),
                    client=("127.0.0.1", 50000)) as c:
        for i in range(15):  # 15 searches from one /24 pass
            r = c.get("/api/search", params={"q": f"трек {i}"},
                      headers={"X-Forwarded-For": f"1.2.3.{i}",
                               # fresh session per request, so only
                               # the subnet level applies
                               "Cookie": f"msm_sid={i:032x}"})
            assert r.status_code == 200, i
        # the 16th from the same /24 is rejected by the network level
        assert c.get("/api/search", params={"q": "шестнадцатый"},
                     headers={"X-Forwarded-For": "1.2.3.99",
                              "Cookie": f"msm_sid={15:032x}"}).status_code == 429
        # another subnet is free
        assert c.get("/api/search", params={"q": "другая сеть"},
                     headers={"X-Forwarded-For": "9.9.9.1",
                              "Cookie": f"msm_sid={16:032x}"}).status_code == 200


def test_429_notification_localized_detail_and_retry_after_in_body(monkeypatch, engine):
    """Limit reached: 429 from both /api/search and the SSE
    /api/search/stream (before the stream starts) carries a human-readable
    localized detail and retry_after > 0 in the body, not only in the
    Retry-After header; remaining is 0 (the frontend does not show this
    field, the API keeps it for compatibility)."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    with _client(monkeypatch, WEB_SESSION_RATE_LIMIT_PER_HOUR="3") as c:
        for i in range(3):  # use up the three tries
            assert c.get("/api/search", params={"q": f"q{i}"}).status_code == 200
        r = c.get("/api/search", params={"q": "ещё"})
        assert r.status_code == 429
        body = r.json()
        assert body["detail"] == "Слишком много запросов, подождите немного и попробуйте снова."
        assert isinstance(body["retry_after"], int) and body["retry_after"] > 0
        assert body["remaining"] == 0
        assert int(r.headers["retry-after"]) == body["retry_after"]
        # SSE search: the same 429 JSON before the stream starts; with
        # lang=en the frontend shows this text plus the wait seconds
        rs = c.get("/api/search/stream", params={"q": "ещё", "lang": "en"})
        assert rs.status_code == 429
        sbody = rs.json()
        assert sbody["detail"] == "Too many searches, please wait and try again."
        assert isinstance(sbody["retry_after"], int) and sbody["retry_after"] > 0
        assert sbody["remaining"] == 0
        assert int(rs.headers["retry-after"]) == sbody["retry_after"]


# ---------- X-Forwarded-For: trusted proxies only ----------

def test_client_ip_trust_rules():
    """Unit rules of _client_ip: a peer not in trusted ignores XFF; a
    trusted peer takes the rightmost non-proxy entry of XFF; an XFF made
    of proxies only falls back to the peer. Bypass through either end of
    the list is ruled out."""

    class _Req:
        def __init__(self, host, xff=""):
            self.client = type("C", (), {"host": host})()
            self.headers = {"x-forwarded-for": xff} if xff else {}

    trusted = web_app._parse_trusted_proxies("127.0.0.1,::1")
    # direct client (not a proxy): a forged XFF is ignored
    assert web_app._client_ip(_Req("203.0.113.5", "1.2.3.4"), trusted) == "203.0.113.5"
    # trusted proxy: take the rightmost non-proxy entry in XFF
    assert web_app._client_ip(_Req("127.0.0.1", "9.9.9.9"), trusted) == "9.9.9.9"
    assert web_app._client_ip(_Req("127.0.0.1", "spoofed,8.8.8.8"), trusted) == "8.8.8.8"
    assert web_app._client_ip(_Req("::1", "1.1.1.1, 2.2.2.2"), trusted) == "2.2.2.2"
    # every XFF entry is one of our proxy hops: use the peer
    assert web_app._client_ip(_Req("127.0.0.1", "127.0.0.1,::1"), trusted) == "127.0.0.1"
    # no XFF: the direct address; an empty trusted list: the same
    assert web_app._client_ip(_Req("127.0.0.1"), trusted) == "127.0.0.1"
    assert web_app._client_ip(_Req("127.0.0.1", "9.9.9.9"), frozenset()) == "127.0.0.1"
    # the parser returns TrustedProxies (exact IPs and CIDRs); both
    # addresses are in, an outsider is not
    _t = web_app._parse_trusted_proxies(" 10.0.0.1 , 10.0.0.2 , 172.16.0.0/12")
    assert "10.0.0.1" in _t and "10.0.0.2" in _t
    assert "172.19.0.4" in _t and "8.8.8.8" not in _t
    assert not web_app._parse_trusted_proxies("")   # empty: nobody is trusted


def test_xff_ignored_when_peer_not_trusted(monkeypatch, engine):
    """A direct request with XFF "1.2.3.4" and a peer not in trusted: the
    spoof is ignored, and all requests (any XFF or none) share the bucket
    of the real address."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    with _client(monkeypatch, WEB_RATE_LIMIT_PER_HOUR="2",
                 WEB_TRUSTED_PROXIES="10.0.0.9",  # a different proxy: the client is not behind it
                 client_addr=("127.0.0.1", 50000)) as c:
        codes = [c.get("/api/search", params={"q": f"q{i}"},
                       headers={"X-Forwarded-For": f"1.2.3.{i}"}).status_code
                 for i in range(3)]
        assert codes == [200, 200, 429]  # forged XFF values stay in one bucket
        # no XFF: the same bucket of the real 127.0.0.1 (already used up)
        assert c.get("/api/search", params={"q": "без xff"}).status_code == 429


def test_xff_used_when_peer_trusted(monkeypatch, engine):
    """Peer 127.0.0.1 is trusted (default): with XFF "9.9.9.9" the limit
    counts 9.9.9.9, and another XFF is a separate free bucket."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    with _client(monkeypatch, WEB_RATE_LIMIT_PER_HOUR="2",
                 WEB_TRUSTED_PROXIES="127.0.0.1,::1",
                 client_addr=("127.0.0.1", 50000)) as c:
        xff = {"X-Forwarded-For": "9.9.9.9"}
        assert c.get("/api/search", params={"q": "a"}, headers=xff).status_code == 200
        assert c.get("/api/search", params={"q": "b"}, headers=xff).status_code == 200
        assert c.get("/api/search", params={"q": "c"}, headers=xff).status_code == 429
        # a different real client behind the proxy: its bucket is free
        assert c.get("/api/search", params={"q": "d"},
                     headers={"X-Forwarded-For": "8.8.8.8"}).status_code == 200


def test_xff_rightmost_non_trusted_wins(monkeypatch, engine):
    """Peer 127.0.0.1 with XFF "spoofed,8.8.8.8": the proxy appends the real
    client on the right, so 8.8.8.8 counts and the forged left part is
    not read."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    with _client(monkeypatch, WEB_RATE_LIMIT_PER_HOUR="2",
                 client_addr=("127.0.0.1", 50000)) as c:  # trusted: the default
        xff = {"X-Forwarded-For": "spoofed,8.8.8.8"}
        assert c.get("/api/search", params={"q": "a"}, headers=xff).status_code == 200
        assert c.get("/api/search", params={"q": "b"}, headers=xff).status_code == 200
        assert c.get("/api/search", params={"q": "c"}, headers=xff).status_code == 429
        assert c.get("/api/search", params={"q": "d"},
                     headers={"X-Forwarded-For": "7.7.7.7"}).status_code == 200


# ---------- /api/events (v2 envelope) ----------

def test_events_batch_accepted(monkeypatch):
    """v2 envelope: event/ts(ms)/puid/session_key/session_start_ts/event_uid/
    props; unknown fields are ignored silently."""
    with _client(monkeypatch) as c:
        r = c.post("/api/events", json=[
            {"event": "page_view", "ts": 1731280000000, "puid": "a" * 32,
             "session_key": "sess-key-1", "session_start_ts": 1731279990,
             "event_uid": "ev-001", "props": {"theme": "light"},
             "unknown_field": "ignored"},
            {"event": "search_start", "ts": 1731280065500,
             "props": {}},
        ])
        assert r.status_code == 200
        assert r.json() == {"accepted": 2}


def test_events_unknown_and_malformed_dropped_silently(monkeypatch):
    """Unknown names and malformed items are dropped silently, without a 500."""
    with _client(monkeypatch) as c:
        r = c.post("/api/events", json=[
            {"event": "click", "props": {"x": 1}},      # valid
            {"event": "seek", "props": {"to": 45}},     # not in the v2 allowlist
            {"event": "hax0r", "props": {}},            # unknown name
            {"props": {"event": "click"}},              # no event field
            "garbage",                                  # not an object
            {"event": "click", "props": "not-a-dict"},  # props is not a dict
            {"event": "ghost_seen"},                    # no props: valid
        ])
        assert r.status_code == 200
        assert r.json() == {"accepted": 2}


def test_events_batch_over_50_rejected(monkeypatch):
    with _client(monkeypatch) as c:
        r = c.post("/api/events",
                   json=[{"event": "click", "props": {}} for _ in range(51)])
        assert r.status_code == 400


def test_events_wrapped_form_accepted(monkeypatch):
    """The {"events": [...]} wrapper is accepted like a bare list."""
    with _client(monkeypatch) as c:
        r = c.post("/api/events", json={"events": [{"event": "chip_click"}]})
        assert r.status_code == 200
        assert r.json() == {"accepted": 1}


def test_events_bad_body_400(monkeypatch):
    with _client(monkeypatch) as c:
        assert c.post("/api/events", content=b"not json",
                      headers={"content-type": "application/json"}).status_code == 400
        assert c.post("/api/events", json=[]).status_code == 400
        assert c.post("/api/events", json={"events": "nope"}).status_code == 400


def test_events_batches_rate_limited(monkeypatch):
    """60 batches per hour per session (lowered to 2 through env here)."""
    with _client(monkeypatch, WEB_EVENTS_BATCHES_PER_HOUR="2") as c:
        for _ in range(2):
            assert c.post("/api/events",
                          json=[{"event": "click"}]).status_code == 200
        assert c.post("/api/events",
                      json=[{"event": "click"}]).status_code == 429


def test_events_subnet_rate_limited(monkeypatch):
    """Subnet level of /api/events: rotating the cookie and the IP inside
    one /24 (a fresh session and address per batch, so the sid and IP
    levels do not apply) hits the network ceiling with the same 429
    format; another subnet is free. The trusted peer 127.0.0.1 makes
    X-Forwarded-For count (default 600/h, lowered to 3 through env here)."""
    with _client(monkeypatch, WEB_EVENTS_SUBNET_HOURLY="3",
                 client_addr=("127.0.0.1", 50000)) as c:
        for i in range(3):  # three batches from one /24 pass
            r = c.post("/api/events", json=[{"event": "click"}],
                       headers={"X-Forwarded-For": f"1.2.3.{i}",
                                "Cookie": f"msm_sid={i:032x}"})
            assert r.status_code == 200, i
        # the fourth from the same /24 is rejected by the network level
        assert c.post("/api/events", json=[{"event": "click"}],
                      headers={"X-Forwarded-For": "1.2.3.99",
                               "Cookie": f"msm_sid={99:032x}"}).status_code == 429
        # another subnet is free
        assert c.post("/api/events", json=[{"event": "click"}],
                      headers={"X-Forwarded-For": "9.9.9.1",
                               "Cookie": f"msm_sid={100:032x}"}).status_code == 200


# ---------- logging setup of the web process ----------

def test_create_app_configures_root_logging():
    """create_app calls basicConfig on a bare root logger, as in a uvicorn
    process without bot/main.py (otherwise INFO is lost and WARNING goes
    through lastResort): INFO level and the bot's format. An already
    configured logger (pytest, uvicorn --log-config) is left alone."""
    root = logging.getLogger()
    # already configured (under pytest the root has handlers): nothing added
    before = root.handlers[:]
    web_app.create_app()
    assert root.handlers == before
    # bare root (as in a uvicorn process): basicConfig adds a handler
    saved_handlers, saved_level = root.handlers, root.level
    root.handlers = []
    try:
        web_app.create_app()
        assert root.handlers, "root logger must get a handler via basicConfig"
        assert root.level <= logging.INFO
        fmt = root.handlers[0].formatter
        assert fmt is not None
        assert fmt._fmt == "%(asctime)s %(levelname)s %(name)s: %(message)s"
    finally:
        root.handlers = saved_handlers
        root.setLevel(saved_level)


# ---------- analytics IP hash ----------

def test_ip_hash_daily_and_no_raw_ip():
    """The IP hash depends on the day (daily salt) and does not contain the IP."""
    db = web_analytics.WebEventsDB(Path("/nonexistent/web-events.db"), salt="s")
    h1 = db.ip_hash("1.2.3.4")
    assert h1 == db.ip_hash("1.2.3.4")
    assert len(h1) == 64 and "1.2.3.4" not in h1
    # another day, another hash: the date is patched in the analytics module
    orig = web_analytics._utc_today
    try:
        web_analytics._utc_today = lambda: "2000-01-01"
        assert db.ip_hash("1.2.3.4") != h1
    finally:
        web_analytics._utc_today = orig


# ---------- SSE: stage localization ----------

def test_sse_stages_localized_en(monkeypatch, engine):
    """lang=en: the engine's fixed Russian stage texts are translated and
    the parameters are filled in."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    engine["stages"] = [
        ("intro", "Понял, копаю…"),
        ("intro", "Ищу: металлика, мастер оф пампец."),  # the engine's intro format
        # the engine's start phrase pool (llm_search._START_PHRASES) in full,
        # each phrase localized
        ("search", "Изучаю запрос…"),
        ("search", "Проверяю каталог…"),
        ("search", "Сверяю источники…"),
        ("search", "Ищу по описанию…"),
        ("search", "Собираю варианты…"),
        ("search", "Смотрю дискографии…"),
        ("search", "Фильтрую находки…"),
        ("search", "Уточняю детали…"),
        ("search", "Проверяю релизы…"),
        ("search", "Ищу совпадения…"),
        ("search", "Сопоставляю описания…"),
        ("search", "Открываю справочник…"),
        ("search", "Ищу на YouTube…"),
        ("search", "Ищу… нашёл 7"),
        ("filter", "Отобрано 5 вариантов"),
        ("filter", "Уточняю данные треков…"),
        ("rank", "Сравниваю кандидатов…"),
        ("custom", "Странная стадия"),  # text without a translation: passed as is
    ]
    with _client(monkeypatch) as c:
        r = c.get("/api/search/stream", params={"q": "x", "lang": "en"})
    assert r.status_code == 200
    events = _parse_sse(r.text)
    texts = [e["text"] for e in events if e["type"] == "stage"]
    assert texts == ["Got it, digging…",
                     "Searching: металлика, мастер оф пампец.",
                     "Studying the request…",
                     "Checking the catalog…",
                     "Cross-checking sources…",
                     "Searching by description…",
                     "Collecting options…",
                     "Looking through discographies…",
                     "Filtering finds…",
                     "Nailing down details…",
                     "Checking releases…",
                     "Looking for matches…",
                     "Matching descriptions…",
                     "Opening the reference…",
                     "Searching YouTube…",
                     "Searching… found 7", "Shortlisted 5 options",
                     "Refining track details…", "Comparing candidates…",
                     "Странная стадия"]
    result = events[-1]
    assert result["type"] == "result" and "remaining" in result
    assert r.headers["x-ratelimit-remaining"] == str(result["remaining"])


def test_sse_stages_ru_passthrough(monkeypatch, engine):
    """lang=ru: the engine texts pass through unchanged."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    engine["stages"] = [("search", "Ищу на YouTube…"),
                        ("filter", "Отобрано 3 варианта")]
    with _client(monkeypatch) as c:
        r = c.get("/api/search/stream", params={"q": "x", "lang": "ru"})
    texts = [e["text"] for e in _parse_sse(r.text) if e["type"] == "stage"]
    assert texts == ["Ищу на YouTube…", "Отобрано 3 варианта"]


# ---------- daily web budget ----------

def test_budget_exhaustion_flag_and_stub_llm(monkeypatch, engine):
    """GLOBAL_DAILY_SEARCH_BUDGET=2: the third search keeps its status but
    gets budget_exhausted and a stub instead of the LLM (the engine
    degrades on its own)."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    with _client(monkeypatch, GLOBAL_DAILY_SEARCH_BUDGET="2") as c:
        b1 = c.get("/api/search", params={"q": "a"}).json()
        b2 = c.get("/api/search", params={"q": "b"}).json()
        assert "budget_exhausted" not in b1 and "budget_exhausted" not in b2
        assert b1["status"] == "ok"
        b3 = c.get("/api/search", params={"q": "c"}).json()
        assert b3["status"] == "ok"  # the response status does not change
        assert b3["budget_exhausted"] is True
        # the engine got the stub (no network LLM calls), not the real client
        assert engine["calls"][2]["bothub_type"] == "_NoBudgetLLM"
        assert engine["calls"][0]["bothub_type"] == "BothubClient"


def test_budget_sse_pause_stage(monkeypatch, engine):
    """SSE under an exhausted budget: a stage about the paused LLM part
    (localized) plus the flag in result."""
    engine["out"] = _out(candidates=[_cand()], best_index=0)
    with _client(monkeypatch, GLOBAL_DAILY_SEARCH_BUDGET="1") as c:
        assert "budget_exhausted" not in c.get(
            "/api/search", params={"q": "a"}).json()
        r = c.get("/api/search/stream", params={"q": "b", "lang": "en"})
    events = _parse_sse(r.text)
    stages = [e["text"] for e in events if e["type"] == "stage"]
    assert stages == ["Sorry, the daily limit is used up"]
    result = events[-1]
    assert result["type"] == "result"
    assert result["budget_exhausted"] is True
