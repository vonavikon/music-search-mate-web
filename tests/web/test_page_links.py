"""The link row «О сервисе · Автор · Контакты · Конфиденциальность» (RU:
"About · Author · Contacts · Privacy").

On the main page the row is pinned to the bottom, under the player. Every
page carries the same block as the main page, in the language of the app
for the visitor (on inner pages theme.js sets it from the start through
data-msm-lang; on the main page the lang attribute of <html> still governs
it).

Checked here by parsing the markup, the styles and the early script."""

import json
import pathlib
import re
import shutil
import subprocess
import tempfile

import pytest

STATIC = pathlib.Path(__file__).resolve().parents[2] / "web" / "static"
_PAGES = ("index.html", "about/index.html", "author/index.html", "contact/index.html", "privacy/index.html")
_INFO_PAGES = _PAGES[1:]
_COMPONENTS = (STATIC / "styles" / "components.css").read_text(encoding="utf-8")
_PLAYER = (STATIC / "styles" / "player.css").read_text(encoding="utf-8")
_THEME = (STATIC / "theme.js").read_text(encoding="utf-8")
_DOCK = (STATIC / "infodock.js").read_text(encoding="utf-8")

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not in PATH")

_NAV_RE = re.compile(r'    <nav class="msm-pagelinks"[^>]*>\n(?:      <a href="[^"]+">.*</a>\n)+    </nav>')


def _html(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def _nav(name: str) -> str:
    found = _NAV_RE.findall(_html(name))
    assert len(found) == 1, (name, len(found))
    return found[0]


def test_every_page_has_exactly_the_main_page_link_block():
    """The block on inner pages is byte-identical to the main page block: the
    same four links, the same order, the same captions in two languages."""
    main = _nav("index.html")
    assert re.findall(r'href="(/[^"]*)"', main) == ["/about", "/author", "/contact", "/privacy"]
    assert "О сервисе" in main and "Автор" in main and "About" in main and "Author" in main
    for name in _INFO_PAGES:
        assert _nav(name) == main, name


def test_the_old_link_block_is_gone_everywhere():
    """The legacy block (.msm-doclinks: five links with an extra "Music Search
    Mate", English only) is absent from every page."""
    for name in _PAGES:
        html = _html(name)
        assert "msm-doclinks" not in html, name
        assert ">Music Search Mate</a>" not in html, name


def test_link_block_styles_live_in_one_place():
    """The block rules live in the shared components.css, which inner pages
    load too, and not in the inline style of the main page. The pinning
    under the player lives in player.css: the dock sits 46 px above the
    bottom, the link row at the very bottom."""
    for needle in (".msm-pagelinks {\n", ".msm-pagelinks a { color: inherit; text-decoration: none; }\n",
                   "html[lang=\"en\"] .msm-info-ru,\nhtml[data-msm-lang=\"en\"] .msm-info-ru,\nhtml[lang=\"ru\"] .msm-info-en,\nhtml[data-msm-lang=\"ru\"] .msm-info-en { display: none; }\n",
                   "html[data-msm-lang=\"ru\"] .msm-info-ru,\nhtml[data-msm-lang=\"en\"] .msm-info-en { display: inline; }\n",
                   "html:not([lang=\"en\"]):not([lang=\"ru\"]):not([data-msm-lang]) .msm-info-en { display: none; }\n"):
        assert needle in _COMPONENTS, needle
    assert ".msm-pagelinks {" not in _html("index.html")
    assert ".msm-info-ru" not in _html("index.html")
    fixed = _PLAYER[_PLAYER.index("body .msm-pagelinks {"):_PLAYER.index("@media (max-width: 559.98px) {\n  body .msm-pagelinks")]
    assert "  position: fixed;" in fixed and "  bottom: calc(1px + env(safe-area-inset-bottom));" in fixed
    dock = _PLAYER[_PLAYER.index(".msm-dock {"):_PLAYER.index(".msm-dock::after")]
    assert "  bottom: calc(46px + env(safe-area-inset-bottom));" in dock


def test_info_pages_reserve_room_so_content_is_never_hidden_by_the_row():
    """Without the player room for the link row stays at the bottom; with the
    player that room is already reserved by the shared rule body.msm-hasq
    .msm-page."""
    assert "body.msm-infopage:not(.msm-hasq) .msm-page {\n  padding-bottom: calc(46px + env(safe-area-inset-bottom));\n}" in _COMPONENTS
    assert "body.msm-hasq .msm-page { padding-bottom: calc(142px + env(safe-area-inset-bottom)); }" in _PLAYER
    for name in _INFO_PAGES:
        assert '<body class="msm-bg_off msm-infopage">' in _html(name), name
    assert '<body data-state="idle">' in _html("index.html")
    assert "msm-infopage" not in _html("index.html")


@needs_node
@pytest.mark.parametrize("saved, locale, path, info, want", [
    ("ru", "en-US", "/about", True, "ru"), ("en", "ru-RU", "/about", True, "en"),
    (None, "en-US", "/about", True, "en"), (None, "ru-RU", "/about", True, "ru"),
    ("junk", "en-US", "/about", True, "en"), ("throws", "ru-RU", "/privacy", True, "ru"),
    (None, "en-US", "/ru", True, "ru"), ("en", "ru-RU", "/ru", True, "en"),
    ("ru", "en-US", "/", False, None), (None, "ru-RU", "/", False, None),
])
def test_early_script_sets_the_link_language_on_info_pages_only(saved, locale, path, info, want):
    """On an inner page the row language comes from msm_lang, or from the
    browser language when it is absent (like detectLang in the app). The
    attribute is not set on the main page: app.js governs it there, and a
    second source would drift on a language change."""
    script = (
        "let set = null, theme = null;"
        "Object.defineProperty(globalThis, 'navigator', { value: { language: " + json.dumps(locale) + " }, configurable: true });"
        "globalThis.window = {"
        "  location: { pathname: " + json.dumps(path) + " },"
        "  localStorage: { getItem: (k) => { if (k === 'msm_lang' && " + json.dumps(saved) + " === 'throws') throw new Error('denied'); return k === 'msm_lang' ? " + json.dumps(saved) + " : null; } },"
        "  matchMedia: () => ({ matches: false }),"
        "};"
        "globalThis.document = { documentElement: { setAttribute: (n, v) => { if (n === 'data-msm-lang') set = v; } },"
        "  body: { classList: { contains: (c) => c === 'msm-infopage' && " + json.dumps(info) + " }, setAttribute: (n, v) => { if (n === 'data-theme') theme = v; } } };\n"
        + _THEME + "\nprocess.stdout.write(JSON.stringify([set, theme]));"
    )
    with tempfile.TemporaryDirectory() as tmp:
        path_ = pathlib.Path(tmp) / "t.js"
        path_.write_text(script, encoding="utf-8")
        proc = subprocess.run(["node", str(path_)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == [want, "light"]


def test_return_to_the_main_page_clears_the_link_language():
    """When the main page boots in place, the attribute is removed: otherwise
    both captions of the row would stay hidden after a language change in
    the app."""
    boot = _DOCK[_DOCK.index("  var bootMain = async function (push) {"):_DOCK.index("  document.addEventListener('click', function (e) {")]
    assert "document.documentElement.removeAttribute('data-msm-lang');" in boot
    assert boot.index("document.documentElement.lang = ") < boot.index("removeAttribute('data-msm-lang')")


def test_every_page_loads_the_new_versions():
    for name in _PAGES:
        html = _html(name)
        assert html.count("theme.js?v=2") == 2, name
        assert "components.css?v=133" in html, name
    for name in _INFO_PAGES:
        assert "infodock.js?v=6" in _html(name), name


def test_app_state_rules_do_not_reach_the_sheet():
    """The author card is built inside the .msm-results block, and on the
    main page the "idle" state rule hides that block until the first search.
    In the sheet over a fresh main page the card would disappear. The rule
    reaches only the main element of the app itself, and the sheet width
    does not depend on the app state."""
    assert "body[data-state=\"idle\"] > main .msm-results { display: none; }" in _PLAYER
    assert "body[data-state=\"idle\"] .msm-results" not in _PLAYER
    assert ".msm-infosheet > main.msm-page {\n    max-width: 952px;\n  }" in _COMPONENTS
    assert "msm-author-card" in _html("author/index.html")

