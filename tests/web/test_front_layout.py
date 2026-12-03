"""Format B is the main (and the only) layout of the search card.

B (?layout=b, a horizontal row "cover on the left + a meta stack") is
unconditional: the URL parameter ?layout=b is not read (old links with it
work as ordinary ones: the parameter is ignored), there is no A branch (a
vertical column) in app.js. The test is a static analysis of the source
(the pattern of test_front_no_dynamic_innerhtml in test_abuse.py): the
front-end DOM is not raised in pytest, the contract is checked by the code.
"""
import re
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "web" / "static" / "app.js"


def _src():
    return _SRC.read_text(encoding="utf-8")


def test_layout_url_param_not_read():
    """?layout=b (and any layout=) is not read: B is unconditional, old
    links with the parameter work as ordinary ones (it is ignored)."""
    src = _src()
    assert "get('layout')" not in src
    assert "get(\"layout\")" not in src
    assert "state.layB" not in src


def test_card_built_as_b_unconditionally():
    """renderCard builds ONLY the horizontal row B: the class msm-card_layb is
    put on unconditionally, the A assembly (msm-card__body) is not built."""
    src = _src()
    assert "card.classList.add('msm-card_layb')" in src
    assert "main.appendChild(layRow)" in src
    # no A branch: the body of the vertical assembly is not created
    assert "el('div', 'msm-card__body')" not in src
    # no branching by the format
    assert not re.search(r"state\.layB\s*\?", src)


def test_skeleton_built_as_b():
    """The card skeleton repeats the top of format B without conditions."""
    src = _src()
    assert "sk.classList.add('msm-card_layb')" in src


def test_history_minicards_b():
    """The mini cards of "Recent" are the horizontal B assembly: the class
    msm-history_layb is put on the history block unconditionally (not toggle)."""
    src = _src()
    assert "historySection.classList.add('msm-history_layb')" in src
    assert "historySection.classList.toggle('msm-history_layb'" not in src
