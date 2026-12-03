"""The player on info pages: web/static/infodock.js.

The script is separate from app.js: it reads the "what is playing now"
record (localStorage msm_now), plays the same stream and writes the record
back. Checked here are the pure record functions (parsing, building, queue
neighbours) in node, and that both halves speak one language: the same
keys, the same freshness threshold, the same stream URL."""

import json
import pathlib
import shutil
import subprocess
import tempfile

import pytest

STATIC = pathlib.Path(__file__).resolve().parents[2] / "web" / "static"
_SRC = (STATIC / "infodock.js").read_text(encoding="utf-8")
_APP = (STATIC / "app.js").read_text(encoding="utf-8")


def _pure() -> str:
    start = _SRC.index("  var infodock = {")
    return _SRC[start:_SRC.index("\n  var NOW_KEY", start)]


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not in PATH")


def _node(body: str):
    script = _pure() + "\n" + body
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "infodock.js"
        path.write_text(script, encoding="utf-8")
        proc = subprocess.run(["node", str(path)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def _call(expr: str):
    return _node("process.stdout.write(JSON.stringify(" + expr + "));")


HANDOFF = {"v": "VID1", "t": "All I Want", "a": "Kodaline", "art": "/artcache/823.jpg", "d": 210,
           "pos": 42.5, "playing": True, "q": True, "owner": "tab-a", "ts": 1000000}
NOW = 1000000 + 5000


@needs_node
def test_parse_reads_the_record_the_main_page_wrote():
    out = _call(f"infodock.parse({json.dumps(json.dumps(HANDOFF))}, {NOW})")
    assert out == {"v": "VID1", "t": "All I Want", "a": "Kodaline", "art": "/artcache/823.jpg", "d": 210,
                   "pos": 42.5, "playing": True, "q": True, "resume": True, "owner": "tab-a", "ts": 1000000}


@needs_node
def test_resume_only_within_thirty_seconds_and_the_record_lives_half_a_day():
    parse = "infodock.parse(%s, %d)"
    raw = json.dumps(HANDOFF)
    assert _call(parse % (json.dumps(raw), 1000000 + 30000))["resume"] is True
    assert _call(parse % (json.dumps(raw), 1000000 + 30001))["resume"] is False
    assert _call(parse % (json.dumps(raw), 1000000 + 12 * 3600 * 1000)) is not None
    assert _call(parse % (json.dumps(raw), 1000000 + 12 * 3600 * 1000 + 1)) is None
    assert _call(parse % (json.dumps(raw), 1000000 - 120000)) is None


@needs_node
def test_parse_rejects_rubbish_and_unsafe_art():
    for raw in ("null", "{", "[]", '{"ts":1}', '{"v":123,"ts":1}', ''):
        assert _call(f"infodock.parse({json.dumps(raw)}, {NOW})") is None, raw
    art = _call("infodock.parse(" + json.dumps(json.dumps(dict(HANDOFF, art="javascript:alert(1)"))) + f", {NOW})")
    assert art["art"] == ""
    pos = _call("infodock.parse(" + json.dumps(json.dumps(dict(HANDOFF, pos="-4", d="x", playing=0))) + f", {NOW})")
    assert pos["pos"] == 0 and pos["d"] == 0 and pos["playing"] is False


@needs_node
def test_payload_matches_what_the_main_page_reads():
    out = _call("infodock.payload({v: 'V', t: 'T', a: 'A', art: '/a.jpg', d: 3}, 7.2, true, false, 'tab-b', 99)")
    assert out == {"v": "V", "t": "T", "a": "A", "art": "/a.jpg", "d": 3, "pos": 7.2, "playing": True,
                   "q": False, "owner": "tab-b", "ts": 99}
    assert _call(f"infodock.parse(JSON.stringify(infodock.payload({{v: 'V'}}, 0, false, false, 'x', {NOW})), {NOW})")["v"] == "V"


@needs_node
def test_queue_neighbours_follow_the_liked_queue():
    queue = json.dumps({"v": 2, "repeat": 0, "idx": 4, "items": [{"v": "A"}, None, {"v": "B"}, {"v": "C"}]})
    assert _call(f"infodock.queueOf({json.dumps(queue)}, 'B')") == {"items": [{"v": "A"}, {"v": "B"}, {"v": "C"}], "idx": 1}
    assert _call(f"infodock.queueOf({json.dumps(queue)}, 'Z')")["idx"] == -1
    assert _call(f"infodock.queueOf('nope', 'A')") == {"items": [], "idx": -1}
    moved = json.loads(_call(f"infodock.withIdx({json.dumps(queue)}, 2)"))
    assert moved["idx"] == 2 and moved["v"] == 2 and len(moved["items"]) == 4
    assert _call("infodock.withIdx('nope', 0)") is None


@needs_node
def test_time_and_placeholder_art():
    assert _call("[0, 59, 60, 617, -3, 'x'].map(infodock.fmt)") == ["0:00", "0:59", "1:00", "10:17", "0:00", "0:00"]
    assert _call("[infodock.safeArt('/a.jpg'), infodock.safeArt('https://i.ytimg.com/v/a.jpg'), infodock.safeArt(''), infodock.safeArt(null)]") == [
        "/a.jpg", "https://i.ytimg.com/v/a.jpg", "/assets/art-placeholder.svg", "/assets/art-placeholder.svg"]


def test_both_halves_speak_the_same_handoff_language():
    for key in ("'msm_now'", "'msm_queue'", "'msm_volume'", "'msm_tab'"):
        assert key in _SRC and key in _APP, key
    assert "FRESH_MS: 30000," in _SRC and "const NOW_FRESH_MS = 30000;" in _APP
    assert "TTL_MS: 12 * 60 * 60 * 1000" in _SRC and "const NOW_TTL_MS = 12 * 60 * 60 * 1000;" in _APP
    assert "'/api/stream/' + encodeURIComponent(" in _SRC and "'/api/stream/' + encodeURIComponent(" in _APP
    assert "'/api/download/' + encodeURIComponent(" in _SRC and "'/api/download/' + encodeURIComponent(" in _APP
    for field in ("v:", "t:", "a:", "art:", "d:", "pos:", "playing:", "q:", "owner:", "ts:"):
        assert field in _pure(), field


def test_dock_script_loads_on_info_pages_only():
    for page in ("about", "contact", "privacy", "author"):
        assert '<script src="/infodock.js?v=6" defer>' in (STATIC / page / "index.html").read_text(encoding="utf-8"), page
    assert "infodock.js" not in (STATIC / "index.html").read_text(encoding="utf-8")
