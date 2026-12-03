"""The site version 1.0.0 and the label at the bottom right.

One source: web.__version__. The label is a sticker with a catalog-style
inscription in the bottom right corner of every page; on a phone it sits a
line above the links so as not to overlap them. /api/health returns the same
version."""
import pathlib
import re
from types import SimpleNamespace

import web

STATIC = pathlib.Path(__file__).resolve().parents[2] / "web" / "static"
_PAGES = ("index.html", "about/index.html", "author/index.html", "contact/index.html", "privacy/index.html")
_TAG_RE = re.compile(r'<span class="msm-version">Music Search Web · <b>([^<]+)</b></span>')


def _html(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def test_version_is_1_0_0():
    assert web.__version__ == "1.0.0"


def test_every_page_shows_the_version_from_the_single_source():
    for name in _PAGES:
        html = _html(name)
        assert _TAG_RE.findall(html) == [web.__version__], name
        assert html.index('class="msm-pagelinks"') < html.index('class="msm-version"') < html.index("</main>")


def test_sticker_is_pinned_to_the_bottom_right_and_stacks_on_phones():
    css = (STATIC / "styles" / "components.css").read_text(encoding="utf-8")
    block = css[css.index(".msm-version {"):]
    for needle in ("position: fixed;", "right: 14px;", "bottom: 3px;", "z-index: 30;",
                   "text-transform: uppercase;", "letter-spacing: 0.14em;", "font-size: 10px;",
                   "pointer-events: none;"):
        assert needle in block[:700], needle
    media = block[block.index("@media (max-width: 719.98px) {\n  .msm-version {"):]
    assert "bottom: 29px;" in media[:200] and "font-size: 8.5px;" in media[:200] and "right: 10px;" in media[:200]


def test_health_carries_the_version():
    from web.pipeline import WebPipeline
    pipeline = WebPipeline.__new__(WebPipeline)
    pipeline._cfg = SimpleNamespace(bothub_api_key="k", lastfm_api_key="")
    assert pipeline.health() == {"ok": True, "version": web.__version__, "llm": True, "lastfm": False}
