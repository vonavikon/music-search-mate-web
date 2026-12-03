"""Animations and transitions between pages. The behavior pinned here:
- the theme before the first paint: theme.js right after <body> sets
  data-theme from msm_theme, the dark theme does not flash light; a return
  from an info page to the main one does not reset the theme;
- without WebGL the fallback background turns on, the light theme does not
  stand on a black backing;
- a theme change: the backdrop keeps up with the text (350 ms, not 1400);
- Escape closes the info sheet and does not reset the search results;
- the toast, the dock cover and the Nope crumbs: without flicker and
  without a dip;
- a language change does not replay the entrance animations;
- the arrival of the lyrics re-targets the flying cover to the new place;
- the fact skeleton has the same height as the text: the button does not
  jump.
"""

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
_BG = (STATIC / "bg.js").read_text(encoding="utf-8")
_THEME = (STATIC / "theme.js").read_text(encoding="utf-8")
_BASE = (STATIC / "styles" / "base.css").read_text(encoding="utf-8")
_CSS = (STATIC / "styles" / "components.css").read_text(encoding="utf-8")
_TOKENS = (STATIC / "styles" / "tokens.css").read_text(encoding="utf-8")

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not in PATH")


@needs_node
@pytest.mark.parametrize("saved, sys_dark, want", [
    ("dark", False, "dark"), ("light", True, "light"), ("junk", True, "dark"),
    ("junk", False, "light"), (None, True, "dark"), (None, False, "light"),
    ("throws", True, "dark"), ("throws", False, "light"),
])
def test_theme_script_reads_the_saved_theme_or_the_system(saved, sys_dark, want):
    """The saved theme beats the system; a corrupt or inaccessible storage
    falls back to the system; the script throws no errors."""
    script = (
        "let set = null;"
        "globalThis.window = {"
        "  localStorage: { getItem: () => { if (" + json.dumps(saved) + " === 'throws') throw new Error('denied'); return " + json.dumps(saved) + "; } },"
        "  matchMedia: (q) => ({ matches: q.includes('dark') && " + json.dumps(sys_dark) + " }),"
        "};"
        "globalThis.document = { documentElement: { setAttribute: () => {} }, body: { classList: { contains: () => false }, setAttribute: (n, v) => { if (n === 'data-theme') set = v; } } };\n"
        + _THEME + "\nprocess.stdout.write(String(set));"
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "t.js"
        path.write_text(script, encoding="utf-8")
        proc = subprocess.run(["node", str(path)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == want


def test_theme_script_is_tiny_and_has_no_dependencies():
    """The script blocks the page parsing: it must be small and go only to
    localStorage, matchMedia and the browser language, without fetch."""
    code = _THEME[_THEME.index("*/") + 2:]
    assert len(code.encode("utf-8")) < 900
    for needle in ("read('msm_theme')", "window.localStorage.getItem(key)", "prefers-color-scheme: dark", "setAttribute('data-theme'"):
        assert needle in _THEME, needle
    assert "fetch(" not in _THEME and "import " not in _THEME


def test_no_page_hard_codes_a_theme_on_the_body():
    """The markup has no data-theme: until theme.js the page follows the
    system. A light theme written into the markup would make the first
    frame light for a visitor with the dark theme saved."""
    for name in ("index.html", "about/index.html", "author/index.html", "contact/index.html", "privacy/index.html"):
        html = (STATIC / name).read_text(encoding="utf-8")
        assert "<body data-theme=" not in html, name


def test_theme_script_is_preloaded_before_the_stylesheets():
    """The theme script is preloaded first, before the styles. A tiny file
    requested before the styles arrives before the first paint, which
    waits for the styles."""
    for name, href in (("index.html", "theme.js?v=2"), ("about/index.html", "/theme.js?v=2"),
                       ("author/index.html", "/theme.js?v=2"), ("contact/index.html", "/theme.js?v=2"),
                       ("privacy/index.html", "/theme.js?v=2")):
        html = (STATIC / name).read_text(encoding="utf-8")
        tag = '<link rel="preload" as="script" href="' + href + '">'
        assert html.count(tag) == 1, name
        assert html.index(tag) < html.index('rel="stylesheet"'), name
        assert html.index(tag) < html.index('<script src='), name


def test_return_to_the_main_page_keeps_the_live_theme():
    boot = _DOCK[_DOCK.index("  var bootMain = async function (push) {"):_DOCK.index("  document.addEventListener('click', function (e) {")]
    assert "var liveTheme = document.body.getAttribute('data-theme');" in boot
    assert "if (liveTheme === 'dark' || liveTheme === 'light') document.body.setAttribute('data-theme', liveTheme);" in boot
    assert boot.index("var liveTheme = ") < boot.index("removeAttribute(a.name)") < boot.index("setAttribute('data-theme', liveTheme)")


def test_background_falls_back_without_webgl_and_keeps_up_with_the_theme():
    init = _BG[_BG.index("  function init() {"):_BG.index("  if (document.body) init();")]
    assert "if (!setup()) { markBgOff(); return; }" in init
    assert "syncDarkTarget();\n    darkCur = darkTarget;" in init
    assert "darkCur += (darkTarget - darkCur) * Math.min(1, dt / 110);" in _BG
    assert "darkCur += (darkTarget - darkCur)" not in _BG.replace("darkCur += (darkTarget - darkCur) * Math.min(1, dt / 110);", "")


def test_light_theme_stands_on_a_light_backdrop():
    assert "body[data-theme=\"light\"] {\n  background-color: #f8f7fc;\n}" in _BASE
    assert "  body:not([data-theme=\"dark\"]) {\n    background-color: #f8f7fc;\n  }" in _BASE
    assert "linear-gradient(180deg, #000000 0%, #1c1c1e 100%)" not in _BASE
    light = _BASE[_BASE.index("body[data-theme=\"light\"] .msm-page::before {"):_BASE.index("@media (prefers-color-scheme: light) {\n  body:not([data-theme=\"dark\"]) .msm-page::before")]
    assert "linear-gradient(180deg, #f8f7fc 0%, #eef0f9 100%)" in light


def test_backdrop_follows_the_text_when_the_theme_changes():
    """The theme change: the backdrop filter takes the base duration (350 ms),
    the same as the text recolor, otherwise a light text stands on a light
    background for a fraction of a second."""
    assert "  transition: filter var(--msm-dur-base) var(--msm-ease-out);" in _BASE
    assert "1400ms" not in _BASE
    assert re.search(r"--msm-dur-base:\s+350ms", _TOKENS)


def test_escape_closes_only_the_info_sheet():
    nav = _APP[_APP.index("  const initInfoNav = () => {"):_APP.index("  const init = () => {")]
    at = nav.index("    document.addEventListener('keydown', (e) => {\n      if (e.key !== 'Escape'")
    handler = nav[at:]
    for needle in ("const vol = document.getElementById('dockVolWrap');",
                   "if (vol && vol.classList.contains('is-open')) return;",
                   "      e.preventDefault();\n      e.stopPropagation();\n      infoHide(true);\n    }, true);"):
        assert needle in handler, needle
    # the other document Escape handlers still receive the presses the sheet does not take
    assert "if (e.key !== 'Escape' || e.defaultPrevented || e.repeat) return;" in _APP


def test_toast_dock_cover_and_crumbs_do_not_flicker():
    toast = _APP[_APP.index("  const toast = (msg) => {"):_APP.index("  const copyText = (text) =>")]
    assert "      els.body.appendChild(node);\n      void node.offsetWidth;\n    }\n    node.textContent = msg;" in toast
    cover = _APP[_APP.index("  const dockRenderDock = () => {"):_APP.index("      if (dockEls.miniArt && dockEls.miniArt.getAttribute('src') !== wantSrc)")]
    assert "const lastImg = cover.lastElementChild;" in cover
    assert "if (!lastImg || lastImg.tagName !== 'IMG' || lastImg.getAttribute('src') !== wantSrc) {" in cover
    assert "cover.querySelector('img')" not in cover
    crumble = _APP[_APP.index("  const crumbleCard = (card, fromBtn) => {"):_APP.index("  const el = (tag, cls, text) =>")]
    assert "tpl.querySelectorAll('img').forEach((n) => { n.loading = 'eager'; n.decoding = 'sync'; });" in crumble


def test_language_switch_rerenders_without_entrance_animations():
    set_lang = _APP[_APP.index("  const setLang = (l) => {"):_APP.index("  const initLangBtn = () => {")]
    assert "if (!state.ctrl) rerenderResults({ quiet: true });" in set_lang
    rerender = _APP[_APP.index("  const rerenderResults = (opts) => {"):_APP.index("  const ghost = { timer: null")]
    assert "likeOnly: state.likeOnlyView, still: true, quiet: !!(opts && opts.quiet) });" in rerender
    assert rerender.index("clearResults();") < rerender.index("els.results.classList.toggle('is-rel10n', !!(opts && opts.quiet));") < rerender.index("applyResponse(")
    # the class is removed only by a new show (not quiet), not by every
    # clear: the clear is called inside the show itself
    apply = _APP[_APP.index("  let applyResponse = async (data, opts) => {"):_APP.index("  let applyResponse = async (data, opts) => {") + 200]
    assert "    if (!(opts && opts.quiet)) els.results.classList.remove('is-rel10n');\n    await applyResponseCore(data, opts);" in apply
    clear = _APP[_APP.index("  const clearResults = () => {"):_APP.index("  const heroGoneClear = ")]
    assert "is-rel10n" not in clear
    for needle in (".msm-results.is-rel10n .msm-card,\n", ".msm-results.is-rel10n .msm-card__float,\n",
                   ".msm-results.is-rel10n .msm-picks,\n", ".msm-results.is-rel10n .msm-pick,\n",
                   ".msm-results.is-rel10n .msm-card > .msm-card__fact {\n  transition: none;"):
        assert needle in _CSS, needle
    block = _CSS[_CSS.index(".msm-results.is-rel10n .msm-card,"):_CSS.index(".msm-results.is-rel10n .msm-card > .msm-card__fact {")]
    assert "animation: none;" in block and "!important" not in block


def test_lyrics_arrival_retargets_the_flying_cover():
    flight = _APP[_APP.index("  const flipMorphArt = (deckCard, artBox, artUrl) => {"):_APP.index("  const renderArtBack = (tr) => {")]
    assert "if (flipLive && flipLive.clone === clone) flipLive = null;" in flight[flight.index("const finish = () => {"):flight.index("const finish = () => {") + 200]
    assert "flipLive = {\n          artBox: artBox,\n          clone: clone,\n          move: () => {" in flight
    move = flight[flight.index("move: () => {"):]
    assert "const to2 = morphSettledRect(artBox) || artBox.getBoundingClientRect();" in move
    assert move.index("const to2 = morphSettledRect(artBox)") < move.index("anim.cancel();") < move.index("anim = clone.animate([") < move.index("anim.onfinish = finish;")
    mount = _APP[_APP.index("const attachLyrics = (tr, card, playerBox, anchor) => {"):_APP.index("  const FLIP_MORPH_MS = 540;")]
    assert "      card.classList.add('has-lyrics');\n\n      const ab = card.querySelector('.msm-card__artbox');\n      if (flipLive && ab && flipLive.artBox === ab) flipLive.move();" in mount
    assert "  let flipLive = null;" in _APP


def test_fact_skeleton_matches_the_text_height():
    bar = re.search(r"\.msm-card__fact-bar \{\n  display: block;\n  height: (\d+)px; \s*\n  margin-block: ([\d.]+)px;\n  border-radius: \d+px;\n\}", _CSS)
    assert bar, "fact bar rule not found"
    bars = 3 * (int(bar.group(1)) + 2 * float(bar.group(2)))
    text = re.search(r"\.msm-card__fact-text \{[^}]*?min-height: calc\(2 \* var\(--msm-leading-body\) \* 1em\);", _CSS)
    assert text, "fact text min-height not found"
    leading = float(re.search(r"--msm-leading-body:\s+([\d.]+)", _TOKENS).group(1))
    size = float(re.search(r"--msm-text-subhead:\s+(\d+)px", _TOKENS).group(1))
    assert abs(bars - 2 * leading * size) <= 2, (bars, 2 * leading * size)
