"""On "Nope" the card crumbles into shards.

The browser behavior is not checked here. The checks here: the scrubbing of
the clones, the cleanup after the flight (also in a hidden tab), no entrance
gleam in the clones, "reduce motion" and 380 ms before the next search.
"""
import pathlib
import re

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_SRC = (_ROOT / "web" / "static" / "app.js").read_text(encoding="utf-8")
_CSS = (_ROOT / "web" / "static" / "styles" / "components.css").read_text(encoding="utf-8")


def _fn(name: str) -> str:
    i = _SRC.index(f"const {name} = ")
    return _SRC[i:_SRC.index("\n  };", i)]


def test_miss_handler_cumbles_and_keeps_the_next_search_at_380ms():
    handler = _SRC[_SRC.index("missBtn.addEventListener('click', () => {"):]
    handler = handler[:handler.index("hitFlank = makeFlank(hitBtn")]
    assert "crumbleCard(card, missBtn);" in handler
    assert "card.classList.add('is-crumble');" in handler
    assert "window.setTimeout(proceed, 380);" in handler
    # "reduce motion": no shards, the next search at once
    assert handler.index("if (prefersReducedMotion()) { proceed(); return; }") < handler.index("crumbleCard(card, missBtn);")
    # the original is hidden in place: is-drop together with is-crumble gives
    # "no shift and no transition"
    assert "card.classList.add('is-drop');" in handler and handler.index("card.classList.add('is-drop');") < handler.index("card.classList.add('is-crumble');")


def test_clones_are_scrubbed_and_cleaned_up():
    fn = _fn("crumbleCard")
    # the entrance gleam in the clones is hidden, not removed: otherwise it
    # stands as a stripe among the shards, and the removal breaks the scroll
    # transfer by the element number
    assert "tpl.querySelectorAll('.liq-sweep').forEach((n) => { n.style.visibility = 'hidden'; });" in fn
    assert ".liq-sweep').forEach((n) => n.remove())" not in fn
    assert "wrap.inert = true;" in fn and "wrap.setAttribute('aria-hidden', 'true');" in fn
    assert "if (n.hasAttribute('id')) n.removeAttribute('id');" in fn
    assert "/^aria-/.test(n.attributes[i].name)" in fn
    # cleanup: by time, as a safety net and on leaving the tab; the listener
    # is removed
    assert "window.setTimeout(finish, CRUMBLE_MS + CRUMBLE_STAGGER_MS + 200);" in fn
    assert "document.addEventListener('visibilitychange', finish, { once: true });" in fn
    assert "document.removeEventListener('visibilitychange', finish);" in fn
    assert "anims.forEach((a) => { try { a.cancel(); } catch (e) { } });" in fn
    # the effect is decorative: on a failure the card just disappears
    assert re.search(r"\} catch \(e\) \{\n\s+if \(wrap\.isConnected\) wrap\.remove\(\);\n\s+return;", fn, re.S)


def test_flight_ends_before_the_next_search():
    ms = re.search(r"const CRUMBLE_MS = (\d+);", _SRC)
    stagger = re.search(r"const CRUMBLE_STAGGER_MS = (\d+);", _SRC)
    assert ms and stagger and int(ms.group(1)) + int(stagger.group(1)) < 380


def test_styles_are_scoped_and_obey_reduced_motion():
    for rule in (".msm-card.is-drop.is-crumble {", ".msm-crumbs {", ".msm-crumbs .msm-crumb {", ".msm-crumbs__frost {"):
        assert rule in _CSS, rule
    wrap = _CSS[_CSS.index(".msm-crumbs {"):]
    wrap = wrap[:wrap.index("}")]
    assert "position: fixed;" in wrap and "pointer-events: none;" in wrap
    # the "reduce motion" safety net: the wrapper is hidden in one of the
    # blocks of this media query
    opener = "@media (prefers-reduced-motion: reduce)"
    starts = [i for i in range(len(_CSS)) if _CSS.startswith(opener, i)]
    assert starts and any(".msm-crumbs { display: none; }" in _CSS[i:_CSS.index("\n}\n", i)] for i in starts)
