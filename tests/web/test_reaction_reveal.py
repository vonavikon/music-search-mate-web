"""The animated appearance of the placeholder line in the site card.

In the card of the placeholder the bio is replaced by a block shaped like a
terminal window: the "hacking..." bar fills, the label changes to "file
found: password.txt", the "login: ..." line is typed letter by letter with
a caret, then "password: ...", both lines are filled with a selection, as
if selected for copying, a "Don't lose it" sticker and a "Copy" button
slide out, and an "Access granted" stamp is put on the cover. With
"reduce motion" everything is visible at once.
Here: the parsing of the line, the order of the block and of the scenario,
and that the block is wired into the right places."""

import json
import pathlib
import re
import shutil
import subprocess
import tempfile

import pytest

STATIC = pathlib.Path(__file__).resolve().parents[2] / "web" / "static"
_APP = (STATIC / "app.js").read_text(encoding="utf-8")
_CSS = (STATIC / "styles" / "components.css").read_text(encoding="utf-8")

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not in PATH")

JOKE = "login: your mom, password: is fat"


def _regex_line() -> str:
    m = re.search(r"^  const REACTION_RE = (.*);$", _APP, flags=re.M)
    assert m, "REACTION_RE line not found"
    return m.group(1)


@needs_node
def test_the_line_splits_into_login_and_password():
    script = (
        "const RE = " + _regex_line() + ";"
        "const texts = " + json.dumps([JOKE, "  Login: a , Password: b ", "просто текст", ""]) + ";"
        "process.stdout.write(JSON.stringify(texts.map((t) => { const m = RE.exec((t || '').trim()); return m ? [m[1], m[2]] : null; })));"
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "re.js"
        path.write_text(script, encoding="utf-8")
        proc = subprocess.run(["node", str(path)], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == [["your mom", "is fat"], ["a", "b"], None, None]


def test_card_marked_as_reaction_gets_the_block_instead_of_plain_bio():
    assert "reaction: pickStr(data.injection, data.card && data.card.injection, src.injection)," in _APP
    assert "    if (tr.bio && tr.reaction) {\n      const bio = makeReaction(tr.bio, float);" in _APP
    assert "    } else if (tr.bio) {\n      const bio = el('p', 'msm-card__bio', tr.bio);" in _APP
    assert _APP.index("const makeReaction = (text, host) => {") < _APP.index("  const renderCard = (tr, opts) => {")
    assert "const wrap = el('p', 'msm-card__bio msm-reaction');" in _APP


def test_terminal_window_holds_progress_lines_and_foot_stamp_goes_to_the_cover():
    build = _APP[_APP.index("const makeReaction = (text, host) => {"):_APP.index("  const playReaction = (wrap) => {")]
    for needle in ("const win = el('span', 'msm-reaction__win');",
                   "win.setAttribute('aria-hidden', 'true');",
                   "const bar = el('span', 'msm-reaction__bar');",
                   "bar.appendChild(el('span', 'msm-reaction__wintitle', T.reactionWin));",
                   "const plabel = el('span', 'msm-reaction__plabel');",
                   "plabel.appendChild(el('span', 'msm-reaction__pmax', m ? T.reactionFound : T.reactionDone));",
                   "const pnow = el('span', 'msm-reaction__pnow', T.reactionHack);",
                   "pnow.dataset.found = m ? T.reactionFound : T.reactionDone;",
                   "track.appendChild(el('span', 'msm-reaction__fill'));",
                   "wrap.appendChild(win);",
                   "const stamp = el('span', 'msm-reaction__stamp', T.reactionStamp);",
                   "stamp.setAttribute('aria-hidden', 'true');",
                   "(host || wrap).appendChild(stamp);"):
        assert needle in build, needle
    order = ["win.appendChild(bar);", "win.appendChild(prog);", "win.appendChild(lines);", "win.appendChild(foot);"]
    positions = [build.index(n) for n in order]
    assert positions == sorted(positions), order
    assert build.count("for (let i = 0; i < 3; i += 1) bar.appendChild(el('i', ''));") == 1


def test_scenario_goes_progress_typing_selection_and_stamps_the_card_when_served():
    reveal = _APP[_APP.index("const playReaction = (wrap) => {"):_APP.index("  const renderCard = (tr, opts) => {")]
    start = reveal.index("window.requestAnimationFrame(() => {")
    prog = reveal[start:]
    assert prog.index("fill.style.width = '100%'") < prog.index("window.setTimeout(found, 1100);") < prog.index("}, 1500);")
    # the label reserves the width of its longest text, so the bar does not jump
    # when «hacking…» becomes «file found»
    assert "const plabel = wrap.querySelector('.msm-reaction__pnow');" in reveal
    assert "card.classList.add('is-stamped');" in reveal
    assert "if (fill) fill.style.width = '100%';" in reveal and "found();" in reveal
    assert "const card = wrap.closest('.msm-card');" in reveal


def test_reveal_respects_reduced_motion_and_a_detached_card():
    reveal = _APP[_APP.index("const playReaction = (wrap) => {"):_APP.index("  const renderCard = (tr, opts) => {")]
    assert "if (prefersReducedMotion()) { finish(null); return; }" in reveal
    assert reveal.count("if (!wrap.isConnected) { finish(caret); return; }") == 2
    assert "if (!wrap.isConnected) { finish(null); return; }" in reveal
    assert "wrap.classList.add('is-selecting', 'is-served');" in reveal
    assert reveal.index("wrap.classList.add('is-selecting');") < reveal.index("wrap.classList.add('is-served'); stamp(); play('result');")


def test_strings_exist_in_both_languages():
    for key, ru, en in (("reactionTag", "'Не потеряй'", '"Don\'t lose it"'),
                        ("reactionCopy", "'Скопировать'", "'Copy'"),
                        ("reactionCopied", "'Скопировано'", "'Copied'"),
                        ("reactionHack", "'взлом…'", "'hacking…'"),
                        ("reactionFound", "'файл найден: password.txt'", "'file found: password.txt'"),
                        ("reactionDone", "'файл найден'", "'file found'"),
                        ("reactionWin", "'~/взлом · 80×24'", "'~/hack · 80×24'"),
                        ("reactionStamp", "'Доступ разрешён ✔'", "'Access granted ✔'")):
        assert f"      {key}: {ru}," in _APP, key
        assert f"      {key}: {en}," in _APP, key


def test_styles_cover_the_block_and_reduced_motion():
    for needle in (".msm-card__bio.msm-reaction {", ".msm-reaction__line {", ".msm-reaction__caret {",
                   "@keyframes msm-reaction-select {", "@keyframes msm-reaction-sticker {",
                   "@keyframes msm-reaction-stamp {", ".msm-reaction__copy {",
                   ".msm-reaction__win {", ".msm-reaction__fill {", ".msm-reaction__stamp {",
                   ".msm-card__float > .msm-reaction__stamp {", ".msm-card.is-stamped .msm-reaction__stamp {",
                   ".msm-reaction__pmax { visibility: hidden; }"):
        assert needle in _CSS, needle
    assert "transition: width 1.1s linear;" in _CSS
    assert "pointer-events: none;" in _CSS[_CSS.index(".msm-reaction__stamp {"):_CSS.index(".msm-card__float > .msm-reaction__stamp {")]
    at = _CSS.index(".msm-reaction__caret { display: none; }")
    block = _CSS[at:at + 700]
    for needle in (".msm-reaction__foot,\n  .msm-reaction.is-served .msm-reaction__foot {\n    opacity: 1;",
                   ".msm-reaction__tag,\n  .msm-reaction.is-served .msm-reaction__tag {\n    opacity: 1;",
                   ".msm-reaction.is-selecting .msm-reaction__line { animation: none; }",
                   ".msm-reaction__fill { transition: none; }",
                   ".msm-card.is-stamped .msm-reaction__stamp { opacity: 0.85; animation: none; }"):
        assert needle in block, needle
