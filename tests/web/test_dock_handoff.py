"""The player hands over to info pages and back.

The main app writes "what is playing now" to localStorage (key msm_now):
the track, the position, whether sound played, who writes (the tab id) and
when. An info page reads the record and resumes the track at the same
position (web/static/infodock.js), and the main app picks it up on return.
The record is fresh for 30 seconds only: past that the track is shown
paused and the sound does not start by itself. A tab does not start sound
over another tab.

The dock functions are cut out of app.js by markers and run in node against
a fake DOM and a fake <audio> (as in tests/web/test_queue_liked_only.py).
Without node the checks are skipped."""

import json
import pathlib
import re
import shutil
import subprocess
import tempfile

import pytest

_SRC = (pathlib.Path(__file__).resolve().parents[2] / "web" / "static" / "app.js").read_text(encoding="utf-8")


def _between(start: str, end: str) -> str:
    i = _SRC.index(start)
    return _SRC[i:_SRC.index(end, i)]


_REGIONS = [
    _between("  const QUEUE_KEY = 'msm_queue';", "  const dockTeardownEl = (a) => {"),
    _between("  const dockTeardownEl = (a) => {", "  const dockStep = (dir, by, navigate) => {"),
    _between("  const dockMarkCurrent = () => {", "  let dockDragState = null;"),
]

_PRELUDE = r"""
'use strict';
const now = { t: 1735000000000 };
Date.now = () => now.t;
const store = new Map();
globalThis.storage = {
  set: (k, v) => { store.set(k, v); },
  get: (k) => (store.has(k) ? store.get(k) : null),
};
const ses = new Map();
globalThis.sesStore = {
  set: (k, v) => { ses.set(k, v); },
  get: (k) => (ses.has(k) ? ses.get(k) : null),
};
let seq = 0;
globalThis.msmUuid = () => 'uuid-' + (++seq);
globalThis.msmTrack = () => {};
globalThis.lang = 'ru';
globalThis.pickStr = (v) => (v == null ? '' : String(v));
globalThis.durToSec = (d) => Number(d) || 0;
const bodyCls = [];
globalThis.els = {
  body: {
    dataset: { state: 'results' },
    classList: {
      contains: (c) => bodyCls.includes(c),
      add: (c) => { if (!bodyCls.includes(c)) bodyCls.push(c); },
      remove: (c) => { bodyCls.splice(bodyCls.indexOf(c), 1); },
      toggle() {},
    },
  },
  status: { textContent: '' },
};
globalThis.T = { queueEmptyStatus: 'empty', playerNoAudio: 'noaudio' };
globalThis.toast = () => {};
globalThis.dockRenderPlay = () => {};
globalThis.dockRenderDock = () => {};
globalThis.dockRenderProgress = () => {};
globalThis.dockRenderQueue = () => {};
globalThis.dockMiniArm = () => {};
globalThis.dockTickStart = () => {};
globalThis.dockPanelClose = () => {};
globalThis.dockLyricsBoxOpen = () => {};
globalThis.dockLrcRefresh = () => {};
globalThis.dockMediaSession = () => {};
globalThis.dockCacheHitBeacon = () => {};
globalThis.dockStep = () => {};
globalThis.clearResults = () => {};
globalThis.setHeroState = () => {};
globalThis.prefersReducedMotion = () => false;
globalThis.document = { activeElement: null };
globalThis.CSS = { escape: (s) => s };
globalThis.window = { setTimeout: () => 0, clearTimeout() {} };

class FakeEl {
  constructor(cls) {
    this.className = cls || '';
    this.dataset = {};
    this.children = [];
    this.parentNode = null;
    this.handlers = {};
    this.parts = {};
    this.textContent = '';
    this.style = {};
    this.classList = {
      add: (...c) => c.forEach((x) => this.__add(x)),
      remove: (...c) => c.forEach((x) => this.__del(x)),
      contains: (x) => this.className.split(' ').includes(x),
      toggle() {},
    };
  }
  __add(x) { if (!this.classList.contains(x)) this.className = (this.className + ' ' + x).trim(); }
  __del(x) { this.className = this.className.split(' ').filter((c) => c !== x).join(' '); }
  set innerHTML(v) { if (v === '') this.children = []; this._html = v; }
  get innerHTML() { return this._html || ''; }
  appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
  addEventListener(t, fn) { (this.handlers[t] = this.handlers[t] || []).push(fn); }
  click(e) { (this.handlers.click || []).forEach((fn) => fn(e || { stopPropagation() {} })); }
  querySelector(sel) { return this.parts[sel] || (this.parts[sel] = new FakeEl(sel)); }
  get firstElementChild() { return this.children[0] || null; }
  get isConnected() { return true; }
  setAttribute() {}
  getAttribute() { return ''; }
  toggleAttribute() {}
  fire(type) { (this.handlers[type] || []).forEach((fn) => fn({})); }
}
globalThis.el = (tag, cls) => new FakeEl(cls);
let dockDragState = null;
let dockSuppressClick = 0;
"""

_AUDIO_PRELUDE = r"""
class FakeAudio extends FakeEl {
  constructor() {
    super('audio');
    this.paused = true;
    this.ended = false;
    this.currentTime = 0;
    this.duration = 210;
    this.readyState = 0;
    this.volume = 0;
    this._src = '';
    this.plays = 0;
  }
  set src(v) { this._src = v; }
  get src() { return this._src; }
  play() { this.paused = false; this.plays += 1; return Promise.resolve(); }
  pause() { this.paused = true; }
  load() {}
  removeAttribute(n) { if (n === 'src') this._src = ''; }
  fire(type) { (this.handlers[type] || []).forEach((fn) => fn({})); }
}
globalThis.el = (tag, cls) => (tag === 'audio' ? new FakeAudio() : new FakeEl(cls));
globalThis.earlyFadeStop = () => {};
globalThis.earlyFadeTo = (a, v, ms, cb) => { if (cb) cb(); };
globalThis.clampVol = (v) => v;
const volume = 0.8;
const PLAYER_FADE_IN_MS = 120;
const PLAYER_FADE_OUT_MS = 160;
const easeInOutSine = (x) => x;
let msmPlayUser = false;
globalThis.preloader = { audio: null, videoId: '', warm: null };
"""

_HELPERS = r"""
dockEls.btnPlay = new FakeEl('play');
dockEls.queueList = new FakeEl('list');
dockReady = true;
const api = {
  store, bodyCls,
  item: (v) => ({ v, t: 'Song ' + v, a: 'Artist ' + v, art: '/art/' + v + '.jpg', d: 200 }),
  now: () => JSON.parse(store.get('msm_now') || 'null'),
  put: (o) => store.set('msm_now', JSON.stringify(o)),
  tick: (ms) => { now.t += ms; },
  shown: () => bodyCls.includes('msm-hasq'),
  guest: () => dock.guest,
  idx: () => dock.idx,
  audio: () => dock.audio,
};
"""


def _run(scenario: str):
    script = (
        _PRELUDE + "\n" + "\n".join(_REGIONS) + "\n" + _AUDIO_PRELUDE + "\n" + _HELPERS
        + "\n(async () => { const out = await (" + scenario + ")(api); process.stdout.write(JSON.stringify(out)); })()"
        ".catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(3); });\n"
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "handoff.js"
        path.write_text(script, encoding="utf-8")
        proc = subprocess.run(["node", str(path)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not in PATH")

GUEST = "dock.guest = api.item('G'); dockShow(); dockLoad('G', true);"
FRESH = "{ v: 'H', t: 'Song H', a: 'Artist H', art: '/art/H.jpg', d: 200, pos: 42, playing: true, q: false, owner: 'other', ts: Date.now() - 2000 }"


@needs_node
def test_playing_track_is_written_with_position_and_owner():
    out = _run("async (a) => {" + GUEST + " a.audio().currentTime = 7; a.audio().fire('play');"
               " return a.now(); }")
    assert out["v"] == "G" and out["t"] == "Song G" and out["a"] == "Artist G"
    assert out["pos"] == 7 and out["playing"] is True and out["q"] is False
    assert out["owner"] == "uuid-1" and out["ts"] == 1735000000000


@needs_node
def test_queue_track_is_marked_as_part_of_the_queue():
    out = _run("async (a) => { dock.items = [a.item('A'), a.item('G')]; dock.idx = 1;" + GUEST + " dock.guest = null;"
               " a.audio().fire('play'); return a.now(); }")
    assert out["v"] == "G" and out["q"] is True


@needs_node
def test_position_is_written_about_once_a_second_and_on_pause():
    out = _run("async (a) => {" + GUEST + " a.audio().fire('play'); a.audio().currentTime = 3; a.audio().fire('timeupdate');"
               " const first = a.now().pos; a.audio().currentTime = 9; a.audio().fire('timeupdate');"
               " const throttled = a.now().pos; a.tick(1100); a.audio().fire('timeupdate'); const later = a.now().pos;"
               " a.audio().pause(); a.audio().fire('pause'); return { first, throttled, later, paused: a.now() }; }")
    assert out["first"] == 3 and out["throttled"] == 3 and out["later"] == 9
    assert out["paused"]["playing"] is False and out["paused"]["pos"] == 9


@needs_node
def test_fresh_handoff_resumes_a_guest_from_the_same_second():
    out = _run("async (a) => { a.put(" + FRESH + "); dockHandoffResume();"
               " const loaded = { shown: a.shown(), guest: a.guest(), src: a.audio().src, plays: a.audio().plays };"
               " a.audio().duration = 210; a.audio().fire('loadedmetadata');"
               " return { loaded, pos: a.audio().currentTime, plays: a.audio().plays }; }")
    assert out["loaded"] == {"shown": True, "guest": {"v": "H", "t": "Song H", "a": "Artist H", "art": "/art/H.jpg", "d": 200},
                             "src": "/api/stream/H", "plays": 0}
    assert out["pos"] == 42 and out["plays"] == 1


@needs_node
def test_fresh_handoff_at_the_start_plays_without_waiting_for_metadata():
    out = _run("async (a) => { a.put(" + FRESH.replace("pos: 42", "pos: 0") + "); dockHandoffResume();"
               " return { plays: a.audio().plays, paused: a.audio().paused }; }")
    assert out == {"plays": 1, "paused": False}


@needs_node
def test_older_handoff_shows_the_track_paused_at_its_position():
    """A record older than 30 seconds: the track is shown and stays at the same position, the sound does not start by itself."""
    out = _run("async (a) => { a.put(" + FRESH.replace("ts: Date.now() - 2000", "ts: Date.now() - 120000") + "); dockHandoffResume();"
               " a.audio().duration = 210; a.audio().fire('loadedmetadata');"
               " return { shown: a.shown(), pos: a.audio().currentTime, plays: a.audio().plays, paused: a.audio().paused }; }")
    assert out == {"shown": True, "pos": 42, "plays": 0, "paused": True}


@needs_node
def test_handoff_older_than_half_a_day_is_ignored():
    out = _run("async (a) => { a.put(" + FRESH.replace("ts: Date.now() - 2000", "ts: Date.now() - 13 * 3600 * 1000") + ");"
               " dockHandoffResume(); return { shown: a.shown(), audio: !!a.audio(), guest: a.guest() }; }")
    assert out == {"shown": False, "audio": False, "guest": None}


@needs_node
def test_queue_track_resumes_in_place_without_becoming_a_guest():
    out = _run("async (a) => { dock.items = [a.item('A'), a.item('H')]; dock.idx = 1;"
               " a.put(" + FRESH.replace("q: false", "q: true") + "); dockHandoffResume();"
               " a.audio().duration = 210; a.audio().fire('loadedmetadata');"
               " return { idx: a.idx(), guest: a.guest(), src: a.audio().src, pos: a.audio().currentTime }; }")
    assert out == {"idx": 1, "guest": None, "src": "/api/stream/H", "pos": 42}


@needs_node
def test_the_queue_decides_what_plays_when_it_points_to_another_track():
    """The queue says "now A", the record says "H played": the queue is the
    newer source and is what counts. A fresh record does not reorder the
    queue."""
    out = _run("async (a) => { dock.items = [a.item('A'), a.item('H')]; dock.idx = 0;"
               " a.put(" + FRESH.replace("q: false", "q: true") + "); dockHandoffResume();"
               " return { idx: a.idx(), guest: a.guest(), audio: !!a.audio(), shown: a.shown() }; }")
    assert out == {"idx": 0, "guest": None, "audio": False, "shown": False}


@needs_node
def test_a_queue_without_a_current_track_takes_the_one_that_played():
    out = _run("async (a) => { dock.items = [a.item('A'), a.item('H')]; dock.idx = -1;"
               " a.put(" + FRESH.replace("q: false", "q: true") + "); dockHandoffResume();"
               " return { idx: a.idx(), src: a.audio().src }; }")
    assert out == {"idx": 1, "src": "/api/stream/H"}


@needs_node
def test_nothing_resumes_while_something_is_playing():
    out = _run("async (a) => {" + GUEST + " a.put(" + FRESH + "); dockHandoffResume();"
               " return { src: a.audio().src, guest: a.guest().v }; }")
    assert out == {"src": "/api/stream/G", "guest": "G"}


@needs_node
def test_another_tab_that_starts_playing_pauses_this_one():
    def storage_event(owner, playing):
        return ("a.audio().fire('play'); dockHandoffOtherTab({ key: 'msm_now', newValue: JSON.stringify({ owner: '" + owner
                + "', playing: " + str(playing).lower() + "}) }); return a.audio().paused;")
    assert _run("async (a) => {" + GUEST + " " + storage_event("uuid-1", True) + " }") is False
    assert _run("async (a) => {" + GUEST + " " + storage_event("other-tab", False) + " }") is False
    assert _run("async (a) => {" + GUEST + " " + storage_event("other-tab", True) + " }") is True


@needs_node
def test_clearing_the_queue_clears_the_handoff():
    out = _run("async (a) => {" + GUEST + " a.audio().fire('play'); const before = !!a.now(); dockHideAll();"
               " return { before, after: a.now() }; }")
    assert out == {"before": True, "after": None}


def test_dock_hooks_and_initialiser_are_wired():
    assert "dock.playing = true; dockRenderPlay(); dockMarkCurrent(); dockHandoff();" in _SRC
    assert "dock.playing = false; dockRenderPlay(); dockMarkCurrent(); dockEls.btnPlay.classList.remove('is-waiting'); dockHandoff();" in _SRC
    assert "a.addEventListener('timeupdate', dockHandoffTick);" in _SRC
    assert "window.addEventListener('pagehide', dockHandoff);" in _SRC
    assert "window.addEventListener('storage', dockHandoffOtherTab);" in _SRC
    init = _between("  const initDock = () => {", "  const dockDurOf = () => {")
    assert "dockHandoffResume();" in init
    assert init.index("dockHandoffResume();") < init.index("dockApplyLang();")
