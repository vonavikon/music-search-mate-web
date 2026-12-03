"""The list of options (pick_list / degraded): a row does not stay a skeleton.

The backend sends artwork_url in every option (web/pipeline.py, _pick_json).
The address is assigned, and the titles are shown even without the picture:
a fallback timing of 2400 ms for the case of a slow or unreachable cover
host.

renderPicks is cut out of app.js and executed in node on a fake DOM, where
"the picture has loaded" is an explicit call of the load or error event.
Without node: the checks are skipped (as in test_pow_front)."""

import json
import pathlib
import shutil
import subprocess
import tempfile

import pytest

_SRC = (pathlib.Path(__file__).resolve().parents[2] / "web" / "static" / "app.js").read_text(encoding="utf-8")

_PRELUDE = r"""
'use strict';
class FakeEl {
  constructor(tag, cls) {
    this.tag = tag;
    this.className = cls || '';
    this.children = [];
    this.parentNode = null;
    this.handlers = {};
    this.hidden = false;
    this.classList = {
      add: (...c) => c.forEach((x) => this.__add(x)),
      remove: (...c) => c.forEach((x) => this.__del(x)),
      contains: (x) => this.className.split(' ').includes(x),
    };
  }
  __add(x) { if (!this.classList.contains(x)) this.className = (this.className + ' ' + x).trim(); }
  __del(x) { this.className = this.className.split(' ').filter((c) => c !== x).join(' '); }
  appendChild(c) { c.parentNode = this; this.children.push(c); return c; }
  remove() {
    if (!this.parentNode) return;
    this.parentNode.children = this.parentNode.children.filter((x) => x !== this);
    this.parentNode = null;
  }
  addEventListener(t, fn) { (this.handlers[t] = this.handlers[t] || []).push(fn); }
  fire(t) { (this.handlers[t] || []).forEach((fn) => fn({})); }
  setAttribute() {}
  querySelector(sel) { return this.children.find((c) => c.classList.contains(sel.slice(1))) || null; }
  focus() { this.focused = true; }
}
globalThis.el = (tag, cls) => new FakeEl(tag, cls);
globalThis.els = { results: new FakeEl('div') };
const timers = [];
globalThis.setTimeout = (fn, ms) => { timers.push({ fn, ms }); return timers.length; };
globalThis.clearTimeout = (id) => { if (timers[id - 1]) timers[id - 1].cleared = true; };
globalThis.play = () => {};
globalThis.resolvePick = () => {};
globalThis.doSearch = () => {};
globalThis.state = {};
"""

_HELPERS = r"""
const snap = (btn) => {
  const artbox = btn.children.find((c) => c.classList.contains('msm-pick__artbox')) || null;
  const img = artbox ? artbox.children[0] : null;
  const title = btn.children.find((c) => c.classList.contains('msm-pick__title'));
  const meta = btn.children.find((c) => c.classList.contains('msm-pick__meta'));
  return {
    artbox: !!artbox,
    src: img ? (img.src || '') : null,
    ready: !!(img && img.classList.contains('is-ready')),
    skeleton: !!(artbox && artbox.classList.contains('msm-skeleton')),
    bars: btn.children.filter((c) => c.classList.contains('msm-pick__sk')).length,
    titleHidden: title.hidden,
    metaHidden: meta ? meta.hidden : null,
  };
};
const render = (picks) => { timers.length = 0; renderPicks(picks); return els.results.children[0].children; };
const pending = () => timers.filter((t) => !t.cleared);
const firePending = () => pending().forEach((t) => { t.cleared = true; t.fn(); });
const img = (btn) => btn.children.find((c) => c.classList.contains('msm-pick__artbox')).children[0];
"""


def _region() -> str:
    start = _SRC.index("  const SVG_PICK_CHEVRON = ")
    fn = _SRC.index("  const renderPicks = (picks) => {", start)
    return _SRC[start:_SRC.index("\n  };", fn) + len("\n  };")]


def _run(scenario: str):
    script = (
        _PRELUDE + "\n" + _region() + "\n" + _HELPERS
        + "\ntry { const out = (" + scenario + ")(); process.stdout.write(JSON.stringify(out)); }"
        " catch (e) { process.stderr.write(String(e && e.stack || e)); process.exit(3); }\n"
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "picks.js"
        path.write_text(script, encoding="utf-8")
        proc = subprocess.run(["node", str(path)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not in PATH")

PICKS = (
    "{ videoId: 'A', title: 'Song A', channel: 'Chan A', art: 'https://i.ytimg.com/vi/A/hqdefault.jpg' },"
    "{ videoId: 'B', title: 'Song B', channel: 'Chan B', art: 'https://i.ytimg.com/vi/B/hqdefault.jpg' },"
    "{ videoId: 'C', title: 'Song C', channel: 'Chan C', art: '' }"
)


@needs_node
def test_art_url_is_assigned_and_title_shows_on_load():
    out = _run(
        "() => {"
        " const rows = render([" + PICKS + "]);"
        " const before = rows.map(snap);"
        " const delays = timers.map((t) => t.ms);"
        " const leftAfterRender = pending().length;"
        " img(rows[0]).fire('load');"
        " return { before, delays, leftAfterRender, a: snap(rows[0]), left: pending().length };"
        " }"
    )
    a, b, c = out["before"]
    assert a["src"].endswith("/vi/A/hqdefault.jpg") and b["src"].endswith("/vi/B/hqdefault.jpg")
    assert a["skeleton"] and a["bars"] == 2 and a["titleHidden"] and a["metaHidden"]
    assert c == {"artbox": False, "src": None, "ready": False, "skeleton": False, "bars": 0,
                 "titleHidden": False, "metaHidden": False}
    assert out["delays"] == [2400, 2400] and out["leftAfterRender"] == 2
    assert out["a"] == {"artbox": True, "src": a["src"], "ready": True, "skeleton": False, "bars": 0,
                        "titleHidden": False, "metaHidden": False}
    assert out["left"] == 1


@needs_node
def test_hanging_art_still_shows_the_title():
    """The cover has neither loaded nor failed (a slow or unreachable host)."""
    out = _run(
        "() => {"
        " const rows = render([" + PICKS + "]);"
        " const before = snap(rows[0]);"
        " firePending();"
        " return { before, after: snap(rows[0]), left: pending().length };"
        " }"
    )
    assert out["before"]["titleHidden"]
    assert out["after"] == {"artbox": True, "ready": False, "skeleton": False, "bars": 0,
                            "titleHidden": False, "metaHidden": False,
                            "src": out["before"]["src"]}
    assert out["left"] == 0


@needs_node
def test_failed_art_drops_the_artwork_box():
    out = _run(
        "() => {"
        " const rows = render([" + PICKS + "]);"
        " img(rows[0]).fire('error');"
        " return { row: snap(rows[0]), left: pending().length };"
        " }"
    )
    assert out["row"] == {"artbox": False, "src": None, "ready": False, "skeleton": False, "bars": 0,
                          "titleHidden": False, "metaHidden": False}
    assert out["left"] == 1  # the timer of the second option is still pending


@needs_node
def test_picks_without_art_have_no_skeleton_at_all():
    out = _run(
        "() => {"
        " const rows = render([{ videoId: 'C', title: 'Song C', channel: 'Chan C', art: '' }]);"
        " return { row: snap(rows[0]), timers: timers.length };"
        " }"
    )
    assert out["timers"] == 0
    assert out["row"]["titleHidden"] is False and out["row"]["bars"] == 0
