#!/usr/bin/env python3
"""Finds comments in the static files of the site and removes them.

The module finds comments without mistaking the content of strings, template
literals and regular expressions for comments; tests/web/test_static_no_comments.py
runs on it. It removes them while keeping line numbers where possible, because
tests refer to lines of the static files.

    python3 scripts/static_comments.py --check <file>...   # where the comments are
    python3 scripts/static_comments.py --strip <file>...   # remove them (the header stays)

JS: a comment is a space for the parser, so a single-line comment is replaced
by a space and a multi-line comment by its own newlines. CSS: a comment
disappears without a trace (that is how the browser reads it); only its
newlines stay. HTML: a comment disappears together with its newlines (a
newline inside a comment is not rendered, and outside it would become a space
between inline blocks).
"""

from __future__ import annotations

import argparse
import re
import string
import sys
from pathlib import Path


class CommentError(ValueError):
    """The text cannot be parsed: an unterminated comment, string or regex."""


_WS = " \t\r\n\f\v\u00a0\ufeff"
_JS_VALUE_END_KEYWORDS = frozenset(
    "return typeof instanceof in of new delete void throw case do else yield await".split())
_JS_IDENT_START = set(string.ascii_letters + "_$")
_JS_IDENT = set(string.ascii_letters + string.digits + "_$")


def _fail(what: str, pos: int) -> None:
    raise CommentError(f"{what} at offset {pos}")


# ---------- JavaScript ----------

def _js_string_end(src: str, i: int) -> int:
    quote = src[i]
    i += 1
    n = len(src)
    while i < n:
        c = src[i]
        if c == "\\":
            i += 2
            continue
        if c == quote:
            return i + 1
        if c == "\n":
            _fail("string spans a line", i)
        i += 1
    _fail("unterminated string", n)
    raise AssertionError  # unreachable


def _js_regex_end(src: str, i: int) -> int:
    """i is at the opening slash; return the position after the closing one."""
    i += 1
    in_class = False
    n = len(src)
    while i < n:
        c = src[i]
        if c == "\\":
            i += 2
            continue
        if c == "\n":
            _fail("regex literal spans a line", i)
        if in_class:
            if c == "]":
                in_class = False
        elif c == "[":
            in_class = True
        elif c == "/":
            return i + 1
        i += 1
    _fail("unterminated regex", n)
    raise AssertionError


def _js_template(src: str, i: int, depth: list) -> tuple[int, bool]:
    """Template literal, starting after the opening backquote (or after the "}"
    of a nested expression). Returns (position after the literal or after "${",
    whether the position ends a value)."""
    n = len(src)
    while i < n:
        c = src[i]
        if c == "\\":
            i += 2
            continue
        if c == "`":
            return i + 1, True
        if c == "$" and src.startswith("${", i):
            depth.append(True)
            return i + 2, False
        i += 1
    _fail("unterminated template literal", n)
    raise AssertionError


def js_comment_spans(src: str) -> list[tuple[int, int]]:
    """[start, end) spans of the comments in JS."""
    spans: list[tuple[int, int]] = []
    i, n = 0, len(src)
    prev_value = False   # the previous significant token ends a value
    templates: list[bool] = []
    while i < n:
        c = src[i]
        if c in _WS:
            i += 1
            continue
        if c == "/" and src.startswith("/*", i):
            end = src.find("*/", i + 2)
            if end < 0:
                _fail("unterminated block comment", i)
            spans.append((i, end + 2))
            i = end + 2
            continue
        if c == "/" and src.startswith("//", i):
            end = src.find("\n", i)
            end = n if end < 0 else end
            spans.append((i, end))
            i = end
            continue
        if c in "\"'":
            i = _js_string_end(src, i)
            prev_value = True
            continue
        if c == "`":
            i, prev_value = _js_template(src, i + 1, templates)
            continue
        if c == "/":
            if prev_value:
                i += 2 if src.startswith("/=", i) else 1
                prev_value = False
                continue
            i = _js_regex_end(src, i)
            prev_value = True
            continue
        if c in _JS_IDENT_START:
            j = i + 1
            while j < n and src[j] in _JS_IDENT:
                j += 1
            prev_value = src[i:j] not in _JS_VALUE_END_KEYWORDS
            i = j
            continue
        if c.isdigit() or (c == "." and i + 1 < n and src[i + 1].isdigit()):
            j = i + 1
            while j < n and (src[j] in _JS_IDENT or src[j] == "."):
                j += 1
            prev_value = True
            i = j
            continue
        if c == "}" and templates:
            templates.pop()
            i, prev_value = _js_template(src, i + 1, templates)
            continue
        prev_value = c in ")]}"
        i += 1
    return spans


# ---------- CSS and HTML ----------

def css_comment_spans(src: str) -> list[tuple[int, int]]:
    """/* ... */ spans outside strings (content:, url("..."))."""
    spans: list[tuple[int, int]] = []
    i, n = 0, len(src)
    quote = ""
    while i < n:
        c = src[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = ""
            i += 1
            continue
        if c in "\"'":
            quote = c
        elif src.startswith("/*", i):
            end = src.find("*/", i + 2)
            if end < 0:
                _fail("unterminated CSS comment", i)
            spans.append((i, end + 2))
            i = end + 2
            continue
        i += 1
    return spans


def html_comment_spans(src: str) -> list[tuple[int, int]]:
    """<!-- ... --> spans, plus /* ... */ spans inside inline <style> blocks;
    the content of <script> is not touched."""
    spans: list[tuple[int, int]] = []
    i = 0
    while True:
        i = src.find("<!--", i)
        if i < 0:
            break
        end = src.find("-->", i + 4)
        if end < 0:
            _fail("unterminated HTML comment", i)
        spans.append((i, end + 3))
        i = end + 3
    for m in re.finditer(r"<style\b[^>]*>(.*?)</style>", src, re.S | re.I):
        spans.extend((a + m.start(1), b + m.start(1)) for a, b in css_comment_spans(m.group(1)))
    return sorted(spans)


# ---------- shared interface ----------

def _kind(path: str) -> str:
    lower = str(path).lower()
    if lower.endswith(".js") or lower.endswith(".cjs") or lower.endswith(".mjs"):
        return "js"
    if lower.endswith(".css"):
        return "css"
    if lower.endswith(".html") or lower.endswith(".htm"):
        return "html"
    raise ValueError(f"не статика: {path}")


def comment_spans(src: str, kind: str) -> list[tuple[int, int]]:
    return {"js": js_comment_spans, "css": css_comment_spans, "html": html_comment_spans}[kind](src)


def extra_comment_spans(src: str, kind: str) -> list[tuple[int, int]]:
    """Comments beyond the header. The first comment is the header when only
    whitespace precedes it in the file; the header stays."""
    spans = comment_spans(src, kind)
    if spans and not src[:spans[0][0]].strip():
        return spans[1:]
    return spans


def strip(src: str, kind: str) -> str:
    """Remove all comments beyond the header."""
    spans = extra_comment_spans(src, kind)
    out: list[str] = []
    last = 0
    for a, b in spans:
        seg = src[a:b]
        # whitespace before a comment is not significant: a comment on its own
        # line leaves an empty line, a comment at the end of a code line leaves
        # no trailing spaces
        while a > last and src[a - 1] in " \t":
            a -= 1
        newlines = seg.count("\n")
        if kind == "js":
            # a comment is a space: its newlines stay, code later on the same
            # line needs a space as separator, the end of a line needs nothing
            ends_line = b == len(src) or src[b] == "\n"
            if newlines:
                repl = "\n" * newlines
            elif ends_line:
                repl = ""
            else:
                repl = " "
        elif kind == "css":
            repl = "\n" * newlines
        else:
            repl = ""
        out.append(src[last:a])
        out.append(repl)
        last = b
    out.append(src[last:])
    return "".join(out)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", nargs="+", metavar="FILE", help="показать комментарии сверх шапки")
    ap.add_argument("--strip", nargs="+", metavar="FILE", help="убрать комментарии сверх шапки")
    args = ap.parse_args(argv)
    if bool(args.check) == bool(args.strip):
        ap.error("нужен ровно один режим: --check или --strip")
    dirty = 0
    for name in args.check or args.strip:
        path = Path(name)
        src = path.read_text(encoding="utf-8")
        kind = _kind(name)
        spans = extra_comment_spans(src, kind)
        if args.strip:
            stripped = strip(src, kind)
            if stripped != src:
                path.write_text(stripped, encoding="utf-8")
            print(f"{name}: убрано {len(spans)}, строк {src.count(chr(10))} -> {stripped.count(chr(10))}, байт {len(src)} -> {len(stripped)}")
        elif spans:
            dirty += 1
            for a, _ in spans:
                print(f"{name}:{src.count(chr(10), 0, a) + 1}: {src[a:a + 90].splitlines()[0]}")
    if args.check:
        total = len(args.check)
        print(f"комментарии сверх шапки: {dirty} из {total} файлов")
        return 1 if dirty else 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
