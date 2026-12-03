"""The lyrics area in the dock grows on hover.

The behavior in the browser is not checked here. What is checked is the ties
that hold the joint: the markup of the card, listeners for hovering pointers
only, "reduce motion", and the common check for code swallowed by a comment."""
import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_SRC = (_ROOT / "web" / "static" / "app.js").read_text(encoding="utf-8")
_HTML = (_ROOT / "web" / "static" / "index.html").read_text(encoding="utf-8")
_CSS = (_ROOT / "web" / "static" / "styles" / "player.css").read_text(encoding="utf-8")

# an indented code line inside a comment: this is what a definition that
# closed in the wrong place and swallowed the code after it looks like
_CODE_LINE = re.compile(r"\n[ \t]+(?:const |let |var |function |async function |class |if \(|return\b|document\.|window\.|await )")


def test_app_js_comments_hold_no_code():
    """No block comment is unclosed and none holds code lines: an unclosed
    comment swallows the code after it up to a foreign */ without a syntax
    error."""
    i, spans = 0, []
    while True:
        a = _SRC.find("/*", i)
        if a < 0:
            break
        b = _SRC.find("*/", a + 2)
        assert b >= 0, "незамкнутый комментарий /* на строке %d" % (_SRC.count("\n", 0, a) + 1,)
        spans.append((a, b))
        i = b + 2
    assert _SRC.count("/*") == len(spans) and _SRC.count("*/") == len(spans)
    swallowed = [_SRC.count("\n", 0, a) + 1 for a, b in spans if _CODE_LINE.search(_SRC[a:b])]
    assert not swallowed, "внутри комментария строки кода, начинающиеся на строках %s" % swallowed


def test_lyrics_box_markup_and_styles():
    assert '<div class="msm-lyricsbox" id="dockLyricsBox" aria-hidden="true">' in _HTML
    assert '<div class="msm-lyricsbox__lines" id="dockLyricsBoxLines"></div>' in _HTML
    closed = _CSS[_CSS.index(".msm-lyricsbox {"):_CSS.index(".msm-lyricsbox.is-open {")]
    assert "pointer-events: none;" in closed and "visibility: hidden;" in closed
    assert "width: min(560px, calc(100vw - 24px));" in closed
    # the ceiling of the card lives in a variable: app.js pins the height of
    # the open card as min(previous height, ceiling), so when the window gets
    # smaller the pin cannot grow above the ceiling
    assert "--msm-lyrbox-max: min(45vh, 320px);" in closed
    assert "max-height: var(--msm-lyrbox-max);" in closed
    assert "overflow-wrap: anywhere;" in _CSS[_CSS.index(".msm-lyricsbox__line {"):]
    # the last prefers-reduced-motion block in player.css: the lyrics card
    # does not rise under "reduce motion" (see .msm-lyricsbox.is-open)
    reduce = _CSS[_CSS.rindex("@media (prefers-reduced-motion: reduce)"):]
    assert ".msm-lyricsbox.is-open {" in reduce and "transition-property: opacity, visibility;" in reduce


def test_hover_listeners_are_gated():
    """The hover listeners are attached only under (hover: hover), a touch is
    ignored, the card closes with a delay and on an empty queue."""
    gate = _SRC.index("dockEls.dockLyricsBox && window.matchMedia('(hover: hover)').matches) {")
    block = _SRC[gate:gate + 2600]
    assert "if (e.pointerType === 'touch') return;" in block
    assert "dockLyricsBoxOpen(true);" in block
    assert "dockLyricsBoxArmClose();" in block
    assert "dockHover = true;" in block and "dockExpand();" in block
    assert "window.setTimeout(() => dockLyricsBoxOpen(false), 220)" in _SRC
    hide = _SRC.index("const dockHideAll = () => {")
    assert "dockLyricsBoxOpen(false);" in _SRC[hide:hide + 400]
    assert "dockMiniArm();" in block   # its own exit from the dock inside the same gate


def test_card_review_fixes():
    """Plain text in the card makes lines, the card is placed by the computed
    geometry of the dock (not by the right angle during an animation), on a
    track change it waits for the lyrics of the new one, leaving the card
    arms the timer of the dock collapse again."""
    fill = _SRC[_SRC.index("const dockLyricsBoxFill = () => {"):]
    fill = fill[:fill.index("const dockLyricsBoxMark")]
    assert "node.textContent = typeof ln === 'string' ? ln : String((ln && ln.text) || '');" in fill
    place = _SRC[_SRC.index("const dockLyricsBoxPlace = () => {"):]
    place = place[:place.index("const dockLyricsBoxFill")]
    assert "bottomCss + dockEls.dock.offsetHeight + 10" in place
    assert "parseFloat(getComputedStyle(dockEls.dock).bottom) || 0" in place
    assert "dock.lrcSettledKey === dock.lrcKey) dockLyricsBoxOpen(false);" in _SRC
    assert "else dockLyricsBoxHold();" in _SRC   # wait while holding the height
    fetch_ = _SRC[_SRC.index("const lyricsFetch = (key, qs) => {"):]
    fetch_ = fetch_[:fetch_.index("const VOLUME_KEY")]
    assert "if (lyricsInflight[key] === p) delete lyricsInflight[key];" in fetch_
    assert "lyricsInflight[key] === base" not in fetch_


def test_search_chip_does_not_cover_the_card():
    """The search chip and the card share one z-index: the card comes later in the document."""
    assert _HTML.index('id="searchChip"') < _HTML.index('id="dockLyricsBox"')


def test_card_keeps_height_while_next_lyrics_travel():
    """On a track change the previous lines are hidden but hold the height,
    and the height of the open card is pinned until it closes: otherwise the
    card would shrink under the cursor, pointerleave would fire, and it
    would close.

    The height is pinned by the card itself, and not above its ceiling (not
    above 45vh): a pin in pixels on the column of lines would stick out of
    the card onto the dock when the window gets smaller."""
    assert "else dockLyricsBoxHold();" in _SRC
    assert "host.style.visibility = 'hidden';" in _SRC[_SRC.index("const dockLyricsBoxHold = () => {"):]
    fill = _SRC[_SRC.index("const dockLyricsBoxFill = () => {"):]
    fill = fill[:fill.index("const dockLyricsBoxMark")]
    # the condition and the pin are checked with one line: the inverse of
    # the condition (pinning a closed card) does not pass
    assert ("if (dock.lrcBoxOpen && host.offsetHeight > 40) {\n"
            "      dockEls.dockLyricsBox.style.minHeight = 'min(' + dockEls.dockLyricsBox.offsetHeight "
            "+ 'px, var(--msm-lyrbox-max))';\n"
            "    }") in fill
    assert "host.style.minHeight" not in _SRC        # the column of lines holds nothing more
    assert "host.style.visibility = '';" in fill
    clear = _SRC[_SRC.index("const dockLyricsBoxClear = () => {"):]
    clear = clear[:clear.index("const dockLyricsBoxHold")]
    assert ("host.innerHTML = '';\n"
            "    if (dockEls.dockLyricsBox) dockEls.dockLyricsBox.style.minHeight = '';\n"
            "    host.style.visibility = '';") in clear
