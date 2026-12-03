"""The static files of the site hold no comments except the file header.

So that DevTools shows no development artifacts: wave numbers, decision
stories, names. All the static files are checked here, block comments and
CSS too.

To remove comments: python3 scripts/static_comments.py --strip <files>.
The comment search does not confuse them with the content of strings,
templates and regular expressions: on these same files its spans agree with
a real parser (acorn). The tokenizer is pinned below on tricky cases."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location("static_comments", ROOT / "scripts" / "static_comments.py")
sc = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sc)

LIVE_STATIC = [
    "web/static/app.js", "web/static/bg.js", "web/static/sounds.js", "web/static/infopage.js",
    "web/static/styles/base.css", "web/static/styles/components.css",
    "web/static/styles/player.css", "web/static/styles/tokens.css",
    "web/static/index.html", "web/static/about/index.html",
    "web/static/contact/index.html", "web/static/privacy/index.html",
]


@pytest.mark.parametrize("rel", LIVE_STATIC)
def test_no_comments_beyond_header(rel):
    src = (ROOT / rel).read_text(encoding="utf-8")
    kind = sc._kind(rel)
    spans = sc.extra_comment_spans(src, kind)
    lines = [src.count("\n", 0, a) + 1 for a, _ in spans]
    assert not spans, f"{rel}: комментарии сверх шапки на строках {lines[:20]}"


@pytest.mark.parametrize("code, expected", [
    ("const a = 1; // хвост\n", 1),
    ("/* блок */ const a = 1;\n", 1),
    ("const s = 'не /* комментарий */'; // а это комментарий\n", 1),
    ("const t = `текст // без комментария ${ x /* внутри */ + 1 } конец`;\n", 1),
    ("const r = /['\"\\/]/g; // регулярка с кавычками\n", 1),
    ("const d = a / b / c; // деление\n", 1),
    ("const q = 'много \\\nстрок'; /* после переноса */\n", 1),
    ("const n = `внешний ${ `внутренний ${ x /* тут */ }` } y / 2`;\n", 1),
    ("const m = `внешний ${ `внутренний ${ x } /* это текст шаблона */` }`;\n", 0),
    ("const k = f(a[0]) / 2; // после скобки деление\n", 1),
    ("const w = x /* между */ = y;\n", 1),
])
def test_js_comment_spans(code, expected):
    assert len(sc.js_comment_spans(code)) == expected


def test_css_and_html_spans():
    assert len(sc.css_comment_spans('a { content: "/* нет */"; } /* да */')) == 1
    assert len(sc.css_comment_spans("a/*x*/b{}")) == 1
    assert len(sc.html_comment_spans("<!-- a\n b --><p>x</p>")) == 1
    assert len(sc.html_comment_spans('<style>/* x */ a{color:red}</style>')) == 1


def test_strip_keeps_lines_and_separators():
    assert sc.strip("a/*c*/b;\n", "js") == "a b;\n"
    assert sc.strip("x = 1; // заметка\ny = 2;\n", "js") == "x = 1;\ny = 2;\n"
    assert sc.strip("a;\n  /* одна\n     вторая */\nb;\n", "js") == "a;\n\n\nb;\n"
    assert sc.strip("// шапка\nx = 1; // заметка\n", "js") == "// шапка\nx = 1;\n"
    assert sc.strip("a{color:red/*x*/}", "css") == "a{color:red}"
    assert sc.strip("a/*x*/b{}", "css") == "ab{}"
    assert sc.strip("<p>a</p>\n<!-- c\n d -->\n<p>b</p>\n", "html") == "<p>a</p>\n\n<p>b</p>\n"


def test_broken_input_is_refused():
    with pytest.raises(sc.CommentError):
        sc.js_comment_spans("const s = 'незакрытая\n")
    with pytest.raises(sc.CommentError):
        sc.css_comment_spans("a { /* незакрытый")
