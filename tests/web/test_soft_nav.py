"""Soft navigation between the main page and the info pages:
- from the main page an info page opens as a sheet over the application
  (app.js, initInfoNav): the document stays the same, the sound is not
  interrupted; back, forward and Escape work with the browser history;
- a page opened directly swaps a neighboring one in place, and going to the
  main page starts the application in the same document and hands the live
  sound over to it (infodock.js, window.__msmHandoff);
- every transition has its own sound, as with a theme change: opening
  whoosh_up, returning whoosh_down.

Checked here: the parsing of addresses, and that both halves agree."""

import json
import pathlib
import re
import shutil
import subprocess
import tempfile

import pytest

STATIC = pathlib.Path(__file__).resolve().parents[2] / "web" / "static"
_APP = (STATIC / "app.js").read_text(encoding="utf-8")
_DOCK = (STATIC / "infodock.js").read_text(encoding="utf-8")
_PAGE = (STATIC / "infopage.js").read_text(encoding="utf-8")
_CSS = (STATIC / "styles" / "components.css").read_text(encoding="utf-8")

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not in PATH")


def _fn(src: str, start: str) -> str:
    i = src.index(start)
    return src[i:src.index("\n  };", i) + len("\n  };")]


def _pages(src: str) -> list:
    return re.findall(r"['\"](/[a-z]+)['\"]", re.search(r"(?:INFO_PAGES = \[)([^\]]+)\]", src).group(1))


def test_both_halves_know_the_same_pages():
    assert _pages(_APP) == _pages(_DOCK) == ["/about", "/author", "/contact", "/privacy"]


@needs_node
@pytest.mark.parametrize("src, start", [(_APP, "  const infoPathOf = (href) => {"), (_DOCK, "  var pathOf = function (href) {")])
def test_internal_addresses_are_recognized(src, start):
    fn = _fn(src, start)
    cases = {
        "/about": "/about", "/about/": "/about", "about": "/about", "/": "/", "/ru": "/", "/ru/": "/",
        "https://musicsearchmate.pro/author": "/author", "/?v=abc": "/", "/ru?x=1": "/",
        "https://evil.example/about": "", "mailto:a@b.c": "", "/nothing": "", "/about/extra": "",
        "/api/search": "", "": "", None: "",
    }
    script = (
        "const ORIGIN = 'https://musicsearchmate.pro';"
        "globalThis.window = { location: { href: ORIGIN + '/ru', origin: ORIGIN } };"
        "globalThis.URL = URL;"
        "const INFO_PAGES = ['/about', '/author', '/contact', '/privacy'];"
        + fn.replace("const infoPathOf", "const f").replace("var pathOf", "var f").replace("const pathOf", "const f")
        + ";process.stdout.write(JSON.stringify(" + json.dumps(list(cases)) + ".map((h) => [h, f(h)])));"
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "p.js"
        path.write_text(script, encoding="utf-8")
        proc = subprocess.run(["node", str(path)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    got = dict((k, v) for k, v in json.loads(proc.stdout))
    assert got == cases, got


def test_main_app_opens_pages_as_a_sheet_and_closes_them_on_demand():
    assert "    initInfoNav();\n" in _APP
    assert "const sheet = el('div', 'msm-infosheet');" in _APP
    assert "window.history.pushState({ msmInfo: path }, '', path);" in _APP
    show = _APP[_APP.index("  const infoShow = async (path, push) => {"):_APP.index("  const infoHide = (push) => {")]
    hide = _APP[_APP.index("  const infoHide = (push) => {"):_APP.index("  const infoWire = (sheet) => {")]
    assert "play('whoosh_up');" in show and "dockPanelClose();" in show
    assert "play('whoosh_down');" in hide and "infoHead({ title: T.pageTitle, desc: T.metaDescription, canonical: infoMainHead.canonical });" in hide
    nav = _APP[_APP.index("  const initInfoNav = () => {"):_APP.index("  const init = () => {")]
    assert "window.addEventListener('popstate'" in nav and "e.key !== 'Escape'" in nav
    assert "        e.preventDefault();\n        infoShow(target, true);" in nav
    # a search or a track opened from the dock returns the user to the app
    assert "    ratePopoverHide();\n    if (infoOpen) infoHide(true);" in _APP
    assert "    if (historyFlyBusy) return;\n    if (infoOpen) infoHide(true);" in _APP
    # a page that fails to load still opens, the hard way
    assert "window.location.href = path;" in show


def test_dock_adopts_the_live_sound_handed_over_by_an_info_page():
    resume = _APP[_APP.index("  const dockHandoffResume = () => {"):_APP.index("  const dockHandoffOtherTab = (e) => {")]
    assert "window.__msmHandoff && window.__msmHandoff.audio" in resume
    assert "dock.audio = live;" in resume and "dockBindAudio(live);" in resume
    assert resume.index("dockShow();") < resume.index("const live = window.__msmHandoff") < resume.index("dockLoad(n.v")


def test_info_page_boots_the_app_in_place_and_keeps_the_audio():
    boot = _DOCK[_DOCK.index("  var bootMain = async function (push) {"):_DOCK.index("  document.addEventListener('click', function (e) {")]
    assert "window.__msmHandoff = { audio: audio };" in boot
    assert "if (audio) unbind(audio);" in boot
    assert "document.body.replaceChildren.apply(document.body," in boot
    assert "for (var i = 0; i < srcs.length; i++) await loadScript(srcs[i]);" in boot
    assert "if (push) window.history.pushState({ msmMain: true }, '', GO_HOME);" in boot
    assert "window.location.href = GO_HOME;" in boot
    swap = _DOCK[_DOCK.index("  var swapInfo = async function (path, push) {"):_DOCK.index("  var loadScript = function (src) {")]
    assert "sound('whoosh_up');" in swap and "if (window.msmInfoWire) window.msmInfoWire();" in swap
    assert "sound('whoosh_down');" in boot
    assert "var goHome = function () { bootMain(true); };" in _DOCK
    assert "if (booted || !cur || !audio || pending) return;" in _DOCK
    assert "if (booted || e.key !== NOW_KEY) return;" in _DOCK
    assert "if (booted) return;\n    var target = pathOf(window.location.pathname);" in _DOCK


def test_info_page_controls_are_rewirable_and_the_theme_has_its_sound():
    assert "window.msmInfoWire = wire;" in _PAGE
    assert "sound(goingDark ? 'whoosh_down' : 'whoosh_up');" in _PAGE


def test_sheet_styles_hide_the_app_and_respect_reduced_motion():
    for needle in (".msm-infosheet {", "  z-index: 20;", "body.msm-info-open > header.msm-top,\nbody.msm-info-open > main.msm-page {\n  visibility: hidden;",
                   ".msm-infosheet .msm-results {\n  display: flex;\n  flex: none;", "@keyframes msm-fade-out {"):
        assert needle in _CSS, needle
    media = _CSS.rindex("@media (prefers-reduced-motion: reduce) {\n  .msm-infosheet.is-entering,")
    assert ".msm-infosheet.is-leaving { animation: none; }" in _CSS[media:media + 140]
