"""The header on a narrow phone and the privacy page.

The header behaviour in a browser (320-430 px, main page and results) is
not checked here. What is checked are the ties that hold the seam: three
header rules that must not be lost silently, and the sync of the two
variants of the privacy page (the HTML and its markdown twin served by the
middleware)."""
import re
from html.parser import HTMLParser
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_COMPONENTS = (_ROOT / "web" / "static" / "styles" / "components.css").read_text(encoding="utf-8")
_PRIVACY_HTML = (_ROOT / "web" / "static" / "privacy" / "index.html").read_text(encoding="utf-8")
_PRIVACY_MD = (_ROOT / "web" / "static" / "privacy.md").read_text(encoding="utf-8")


def _block(css: str, selector: str) -> str:
    """The top-level rule (starting at the line start): the @media blocks
    have their own .msm-wordmark and .msm-top__actions, which do not
    count."""
    start = css.index("\n" + selector + " {") + 1
    return css[start:css.index("}", start)]


def test_header_buttons_share_the_shortfall_instead_of_overflowing():
    """On the search results page the header carries a seventh button (back
    to search). A row of seven 44 px buttons does not fit at 360-390 px: the
    last one would overflow the bar and make the page wider than the window.
    So the wordmark gives up its space first, the buttons share the shortfall
    equally and stay at least 32 px wide (the 44 px touch height stays)."""
    wordmark = _block(_COMPONENTS, ".msm-wordmark")
    assert "flex: 1 1 0;" in wordmark          # asks for zero space, takes the remainder
    assert "min-width: 0;" in wordmark
    assert "max-width: max-content;" in wordmark   # but never more than its own width
    actions = _block(_COMPONENTS, ".msm-top__actions")
    assert "flex: 0 1 auto;" in actions and "min-width: 0;" in actions
    assert "flex: none" not in actions
    # two classes in the selector: the rule beats the "flex: none" of
    # .msm-iconbtn and .msm-langbtn (components.css and player.css) wherever
    # those stand
    kids = _block(_COMPONENTS, ".msm-top .msm-top__actions > *")
    assert "flex: 0 1 auto;" in kids and "min-width: 32px;" in kids
    assert ".msm-top .msm-top__actions > *".count(".") == 2


class _MainText(HTMLParser):
    """Section headings and block texts inside <main>."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_main = False
        self.depth = 0
        self.blocks: list[tuple[str, str]] = []
        self.tag = ""
        self.buf: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag == "main":
            self.in_main = True
            self.depth = 0
        if not self.in_main:
            return
        if tag in ("h1", "h2", "h3", "p", "li"):
            self.tag, self.buf = tag, []
        elif self.tag and tag not in ("br", "img"):
            self.depth += 1

    def handle_endtag(self, tag: str) -> None:
        if not self.in_main:
            return
        if tag == "main":
            self.in_main = False
            return
        if self.tag and self.depth == 0 and tag == self.tag:
            self.blocks.append((self.tag, " ".join("".join(self.buf).split())))
            self.tag, self.buf = "", []
        elif self.tag and self.depth > 0:
            self.depth -= 1

    def handle_data(self, data: str) -> None:
        if self.tag:
            self.buf.append(data)


def _md_plain(md: str) -> str:
    """The markdown twin as one line: without hashes, list markers and asterisks."""
    out = []
    for line in md.splitlines():
        line = re.sub(r"^\s*(?:#{1,6}\s+|-\s+)", "", line)
        line = line.replace("**", "")
        out.append(line)
    return " ".join(" ".join(out).split())


def test_privacy_page_and_its_markdown_twin_say_the_same():
    """Every HTML heading and paragraph must be present in the twin verbatim."""
    parser = _MainText()
    parser.feed(_PRIVACY_HTML)
    blocks = parser.blocks
    # the section list includes traces, caches and third-party CDNs: the page
    # promises to list everything the service stores
    assert [text for tag, text in blocks if tag == "h2"] == [
        "Cookies", "Search events", "Diagnostics", "Caches", "Third parties",
        "Google Analytics", "Do Not Track", "Request limits",
        "Playback"], "состав разделов страницы приватности изменился"
    md = _md_plain(_PRIVACY_MD)
    missing = [text[:70] for _, text in blocks if text and text not in md]
    assert not missing, "в privacy.md нет текста из index.html: %r" % missing


def test_privacy_page_states_do_not_track_rules():
    """The page promises what the server does: with Do Not Track no behaviour
    events are stored, the visitor code cookie is not issued, reactions
    arrive without the visitor code, and server-side records of searches and
    of opened tracks are kept."""
    for text in (_PRIVACY_HTML, _md_plain(_PRIVACY_MD)):
        assert "Do Not Track" in text and "Global Privacy Control" in text
        assert "the server stores none from such requests" in text
        assert "The visitor code cookie is not set." in text
        assert "reactions «То» and «Не то» are delivered anyway" in text
        assert "Server-side records of searches and of tracks opened are kept regardless of this setting." in text
