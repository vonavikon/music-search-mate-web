"""Front-end analytics: the msmTrack batcher in app.js.

Static analysis of the source (style of test_front_layout.py): no DOM in
pytest, the contract is checked against the code. The sender is the single
entry point msmTrack(event, props): an in-memory buffer, a flush by timer
or by threshold through fetch with keepalive, navigator.sendBeacon when the
page is left; GPC/DNT gate the whole initialization. Every event name of
the contract (the v2 schema names) must occur in the code as a literal.
"""
import re
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "web" / "static" / "app.js"
_HTML = Path(__file__).resolve().parents[2] / "web" / "static" / "index.html"

EVENT_NAMES = [
    "page_view",
    "session_start",
    "search_start",
    "search_done",
    "resolve_open",
    "verdict_hit",
    "verdict_miss",
    "play_start",
    "play_blocked",
    "share_click",
    "svc_click",
    "download_click",
    "history_clear",
    
    "ghost_seen",
    "lang_switch",
    "theme_switch",
    "click",
    "scroll_depth",
    "session_end",
    "error_client",
    "web_vitals",
    "facts_shown",
    # player and the link in the search input
    "dock_play",
    "dock_pause",
    "dock_seek",
    "dock_open_card",
    "track_next",
    "track_prev",
    "repeat_mode",
    "queue_open",
    "queue_close",
    "queue_pick",
    "queue_reorder",
    "queue_delete",
    "queue_promote",
    "queue_filter",
    "link_unsupported",
    "similar_click",
    "volume_set",
]


def _src():
    return _SRC.read_text(encoding="utf-8")


def test_sender_exists_and_flushes_via_beacon_and_keepalive():
    """The single sender entry point msmTrack is declared; a regular flush
    goes through fetch with keepalive, leaving the page through
    navigator.sendBeacon."""
    src = _src()
    assert "const msmTrack = (event, props)" in src
    assert "navigator.sendBeacon(" in src
    assert "keepalive: true" in src
    assert "'/api/events'" in src


def test_batcher_limits_and_identifiers():
    """Batcher parameters of the contract: batch <=50, buffer <=200, a 15 s
    tick, a flush at 10 events; the session_key/session_start_ts identifiers
    in sessionStorage, the session counter msm_sn in localStorage."""
    src = _src()
    assert "MSM_BATCH_MAX = 50" in src
    assert "MSM_BUF_MAX = 200" in src
    assert "MSM_FLUSH_MS = 15000" in src
    assert "MSM_FLUSH_MIN = 10" in src
    assert "sessionStorage" in src
    assert "msm_sk" in src
    assert "msm_st" in src
    assert "msm_sn" in src
    assert "msm_puid" in src
    assert "event_uid" in src


def test_all_event_names_present():
    """Every v2 schema event name occurs in app.js as a string literal
    (msmTrack("name", ...) calls)."""
    src = _src()
    missing = [name for name in EVENT_NAMES if "'%s'" % name not in src]
    assert not missing, "нет событий: %s" % ", ".join(missing)


def test_gpc_dnt_gate():
    """GPC/DNT switch the collection off completely: the global flag msmOn
    is computed from globalPrivacyControl/doNotTrack before bootstrap."""
    src = _src()
    assert "globalPrivacyControl" in src
    assert "doNotTrack" in src
    assert "let msmOn = !msmDntOff();" in src
    assert "if (!msmOn) return;" in src


def test_index_bumped_to_v98():
    """Asset version tags in index.html: one ?v=90 reference left,
    tokens.css v=91, base.css v=91, bg.js v=92, components.css v=133,
    app.js v=153, player.css v=29, and no ?v=98."""
    html = _HTML.read_text(encoding="utf-8")
    assert len(re.findall(r"\?v=90", html)) == 1
    assert "tokens.css?v=91" in html
    assert "app.js?v=153" in html
    assert "components.css?v=133" in html
    assert "base.css?v=91" in html and "bg.js?v=92" in html
    assert "player.css?v=29" in html
    assert len(re.findall(r"\?v=98", html)) == 0


def test_favicon_is_header_logo_mark():
    """The favicon is the header logo (assets/logo.png, a dark squircle
    with a magnifier). scripts/build_icons.py builds every icon from
    logo.png: the png equals logo.png resized to 64 px, the ico carries
    four sizes, apple-touch-icon is 180 px without transparency, the svg is
    the same mark as a raster. Tags v=93."""
    from PIL import Image
    html = _HTML.read_text(encoding="utf-8")
    assert '<link rel="icon" href="/favicon.ico?v=93" sizes="any">' in html
    assert '<link rel="icon" href="/assets/favicon.svg?v=93" type="image/svg+xml">' in html
    assert "favicon.png?v=93" in html
    assert "apple-touch-icon.png?v=93" in html
    static = _HTML.resolve().parent
    logo = Image.open(static / "assets" / "logo.png").convert("RGBA")
    fav = Image.open(static / "assets" / "favicon.png")
    assert fav.size == (64, 64) and fav.mode == "RGBA"
    assert list(fav.convert("RGBA").getdata()) == list(logo.resize((64, 64), Image.LANCZOS).getdata())
    ico = Image.open(static / "favicon.ico")
    assert sorted(ico.info.get("sizes", [])) == [(16, 16), (32, 32), (48, 48), (64, 64)]
    apple = Image.open(static / "assets" / "apple-touch-icon.png")
    assert apple.size == (180, 180) and apple.mode == "RGB"
    assert "data:image/png;base64," in (static / "assets" / "favicon.svg").read_text(encoding="utf-8")


def test_web_vitals_collected_and_sent_once():
    """LCP/CLS/TTFB are collected by PerformanceObservers and leave as ONE
    web_vitals event in msmSessionEnd (before session_end); the send is
    guarded by the sent flag; without PerformanceObserver it is skipped
    silently."""
    src = _src()
    assert "msmVitalsInit" in src and "msmVitalsSend" in src
    assert "largest-contentful-paint" in src
    assert "layout-shift" in src
    assert "hadRecentInput" in src
    assert "getEntriesByType('navigation')" in src
    assert "msmTrack('web_vitals', {" in src
    assert "lcp_ms" in src and "ttfb_ms" in src and "cls" in src
    # INP: the worst interaction by Event Timing, in the same event
    assert "inp_ms: msmVitals.inp," in src
    assert "inpObs.observe({ type: 'event', buffered: true, durationThreshold: 40 });" in src
    session_end = src[src.index("const msmSessionEnd"):]
    head = session_end[:session_end.index("session_end',")]
    assert "msmVitalsSend();" in head
    assert "if (msmVitals.sent) return;" in src


def test_no_comment_lines_beyond_header():
    """app.js has no comment lines apart from the first header line, the
    "// Music Search Mate" title."""
    lines = _src().splitlines()
    comments = [
        (i + 1, ln.strip())
        for i, ln in enumerate(lines)
        if ln.lstrip().startswith("//")
    ]
    assert comments == [(1, "// Music Search Mate — web client")], \
        "лишние комментарии: %r" % (comments,)
