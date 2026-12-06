"""The mini player button gets its translated label on the first load.

applyStaticL10n() runs at boot before initDock() fills dockEls, so the label
of #miniDock has to be looked up in the document, not in dockEls. Otherwise
a visitor who opens the site in English keeps the Russian label of the static
markup until a language switch. The function is cut out of app.js by markers
and run in node against a stub DOM, with dockEls still empty as at boot.
Without node the check is skipped."""

import json
import pathlib
import shutil
import subprocess

import pytest

_SRC = (pathlib.Path(__file__).resolve().parents[2] / "web" / "static" / "app.js").read_text(encoding="utf-8")


def _function() -> str:
    start = "  const applyStaticL10n = () => {"
    i = _SRC.index(start)
    end = "    dockApplyLang();\n  };"
    return _SRC[i:_SRC.index(end, i) + len(end)]


_SCRIPT = r"""
'use strict';
const made = new Map();
const stub = (name) => {
  if (made.has(name)) return made.get(name);
  const attrs = {};
  const el = {
    attrs,
    setAttribute: (k, v) => { attrs[k] = String(v); },
    getAttribute: (k) => (Object.prototype.hasOwnProperty.call(attrs, k) ? attrs[k] : null),
    style: { setProperty() {} },
    dataset: {},
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
  };
  made.set(name, el);
  return el;
};
globalThis.document = {
  title: '',
  getElementById: (id) => stub('#' + id),
  querySelector: (sel) => stub(sel),
};
const T = new Proxy({}, { get: (t, k) => (typeof k === 'string' ? 'T.' + k : undefined) });
globalThis.els = new Proxy({}, { get: (t, k) => stub('els.' + String(k)) });
globalThis.cancelBtn = stub('cancelBtn');
globalThis.chipLabel = stub('chipLabel');
globalThis.newSearchBtn = stub('newSearchBtn');
globalThis.newSearchLabel = stub('newSearchLabel');
globalThis.historyTitle = stub('historyTitle');
globalThis.historyClearBtn = stub('historyClearBtn');
globalThis.historyPager = stub('historyPager');
globalThis.historyPrevBtn = stub('historyPrevBtn');
globalThis.historyNextBtn = stub('historyNextBtn');
globalThis.similarTextBtn = stub('similarTextBtn');
globalThis.similarLabelSpan = stub('similarLabelSpan');
const dockEls = {};
const dockApplyLang = () => {};
const lang = 'en';
FUNCTION_SOURCE
applyStaticL10n();
const mini = made.get('#miniDock');
console.log(JSON.stringify({
  label: mini ? mini.attrs['aria-label'] : null,
  expected: T.dockExpandAria,
  nav: made.get('.msm-pagelinks').attrs['aria-label'],
  input: made.get('els.input').attrs['aria-label'],
}));
"""


def test_mini_dock_label_is_translated_at_boot():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    script = _SCRIPT.replace("FUNCTION_SOURCE", _function())
    out = subprocess.run([node, "-e", script], capture_output=True, text=True,
                         timeout=30, check=True)
    data = json.loads(out.stdout.strip().splitlines()[-1])
    assert data["label"] == "T.dockExpandAria"
    assert data["nav"] == "T.navAria"
    assert data["input"] == "T.searchLabel"
