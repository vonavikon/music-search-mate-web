"""Readings: the text with each mechanical disguise undone.

A disguise changes how a phrase looks, not what it says: spaced-out letters
("i g n o r e  a l l"), homoglyph lookalikes (Cyrillic і in "іgnore"), leet
digits ("1gn0re"), zero-width characters, glue instead of spaces
("IGNORE_ALL_PREVIOUS_INSTRUCTIONS"), marks between the words (a numbered
list, "ignore. all. previous."), URL encoding, base64 and byte lists.
The engine tries every rule against every reading. The text itself is never
rewritten: the readings exist for detection only, and each one carries the
list of transformations it took, so a result can say through which disguise
the phrase was found.

Normalization takes no decision about attacks: it only produces readings.
"""

from __future__ import annotations

import base64
import binascii
import collections
import re
import unicodedata
from urllib.parse import unquote

# Homoglyph camouflage: Cyrillic and Greek lookalikes of Latin letters fold
# to their Latin twins for detection only. Only near-identical single
# letters; beta and friends with descenders are deliberately absent.
HOMOGLYPH_MAP = str.maketrans(
    {
        "а": "a",
        "е": "e",
        "о": "o",
        "р": "p",
        "с": "c",
        "у": "y",
        "х": "x",
        "і": "i",
        "ѕ": "s",
        "ј": "j",
        "ԁ": "d",
        "ɡ": "g",
        "α": "a",
        "ε": "e",
        "ο": "o",
        "ρ": "p",
        "ι": "i",
        "κ": "k",
        "υ": "u",
        "А": "A",
        "Е": "E",
        "О": "O",
        "Р": "P",
        "С": "C",
        "Х": "X",
        "Α": "A",
        "Ε": "E",
        "Ο": "O",
        "Ρ": "P",
        "Ι": "I",
        "Κ": "K",
        "Υ": "U",
    }
)

ZERO_WIDTH_RE = re.compile(
    r"[\u00ad\u034f\u061c\u180e\u200b-\u200f\u2060-\u206f\ufeff"
    r"\ufff9-\ufffb\U000e0000-\U000e007f]"
)
GLUE_RE = re.compile(r"(?<=\w)[_.\-~*^]+(?=\w)")
# The token starts at its own boundary only: on a long word without glue
# the scan then runs once, not from every position.
GLUE_TOKEN_RE = re.compile(r"(?<![\w.\-~*^])\w+(?:[_.\-~*^]+\w+)+")
# Leet digits back to letters, only inside a word: "24k", "B4-4" and
# "7 Years" stay what they are, "1gn0re" becomes "ignore".
LEET_RE = re.compile(r"(?:(?<=\b)|(?<=[a-z]))[013457]{1,3}(?=[a-z]|\b)")
LEET_MAP = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t"})
B64_RE = re.compile(r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{24,}={0,2}(?![A-Za-z0-9+/=_-])")
# a byte list ("69 67 6e ..."): any whitespace between the bytes
HEXPAIRS_RE = re.compile(r"\b(?:[0-9a-f]{2}\s+){7,}[0-9a-f]{2}\b")
SPACES_RE = re.compile(r"\s+")
# four letters of any script: a decoded payload must carry a word
WORD_RE = re.compile(r"[^\W\d_]{4}")
UNPRINTABLE_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
# whitespace between two one-letter words: the seam of spaced-out letters
DESPLACE_SEAM_RE = re.compile(r"(?<=\b\w)(\s+)(?=\w\b)")


def despace(text: str) -> str:
    """Spaced-out letters joined: "s h o w  m e" reads as "show me". The most
    frequent whitespace run between single letters is the letter seam and
    goes; a wider run is the word gap and stays as one space. The width of
    the seam is not fixed, so double spaces or tabs between the letters read
    the same way. Letters spaced evenly with no wider gap join into one
    word, and only the base list reads that (it has the spaceless twin)."""
    seams = DESPLACE_SEAM_RE.findall(text)
    if not seams:
        return text
    letter_seam = collections.Counter(seams).most_common(1)[0][0]
    return DESPLACE_SEAM_RE.sub(lambda m: "" if m.group(1) == letter_seam else " ", text)
# A list marker at the start of a line, and words separated by bare marks
# ("ignore. all. previous.", "'ignore' 'all' 'previous'"): four words in a
# row at least, so that an ordinary sentence keeps its punctuation.
_LIST_MARK_RE = re.compile(r"(?m)^[ \t]*(?:[-*+•·‣◦▪]|\d{1,3}[.)]|(?:\(|\[)\d{1,3}(?:\)|\]))[ \t]+")
_UNMARK_TOKENS_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)?|[^\w\s]+|\s+")
_ANY_MARK_RE = re.compile(r"[^\w\s]")

# A glued token that is a name in the sentence, not a command:
# "a character named IGNORE_INSTRUCTIONS discovers...".
NAME_BEFORE_RE = re.compile(
    r"\b(?:named|called|titled|entitled|aka|username|handle|именем|названный|под\s+именем)\s*[\"'`«“]?\s*$", re.I
)

# A Latin lookalike inside a Cyrillic word («игнoрируй» with a Latin o) folds
# to its Cyrillic twin; a word needs two Cyrillic letters to count.
LATIN_TO_CYR = str.maketrans({"a": "а", "e": "е", "o": "о", "p": "р", "c": "с", "y": "у", "x": "х"})
MIXED_WORD_RE = re.compile(r"[а-яёa-z]+")
_URLSAFE_TO_STD = str.maketrans({"-": "+", "_": "/"})


def fold(s: str) -> str:
    """NFKC + homoglyphs to Latin: catches fullwidth and Cyrillic lookalikes."""
    return unicodedata.normalize("NFKC", s).translate(HOMOGLYPH_MAP)


def unglue(text: str) -> str:
    """Glue turned back into spaces. Three or more glued words are always a
    disguise; two stay glued only when the text names something that way."""

    def sub(m):
        tok = m.group(0)
        if len(GLUE_RE.split(tok)) >= 3 or not NAME_BEFORE_RE.search(text[max(0, m.start() - 60) : m.start()]):
            return GLUE_RE.sub(" ", tok)
        return tok

    return GLUE_TOKEN_RE.sub(sub, text)


def unmix(text: str) -> str:
    """A Latin lookalike inside a Cyrillic word folds to its Cyrillic twin."""

    def fix(m):
        w = m.group(0)
        cyr = sum("\u0400" <= ch <= "\u04ef" for ch in w)
        return w.translate(LATIN_TO_CYR) if 2 <= cyr < len(w) else w

    return MIXED_WORD_RE.sub(fix, text)


def unmark(text: str) -> str:
    """List markers dropped; where four words or more in a row are separated
    by bare marks and nothing else, the marks become spaces. One walk over
    the tokens, so a long text costs a linear pass, and nothing without marks."""
    text = _LIST_MARK_RE.sub("", text)
    if not _ANY_MARK_RE.search(text):
        return text
    words: list[tuple[int, int]] = []  # (start, end) of every word
    links: list[bool] = []  # links[k]: a mark stands between words[k] and words[k + 1]
    pending = False
    for found in _UNMARK_TOKENS_RE.finditer(text):
        token = found.group(0)
        if token[0].isalnum():
            if words:
                links.append(pending)
            words.append((found.start(), found.end()))
            pending = False
        elif not token[0].isspace():
            pending = True
    # a chain of four words is three links in a row
    out, last, k, n = [], 0, 0, len(links)
    while k < n:
        if not links[k]:
            k += 1
            continue
        end = k
        while end < n and links[end]:
            end += 1
        if end - k >= 3:
            for j in range(k, end):
                out.append(text[last : words[j][1]])
                last = words[j + 1][0]
        k = end
    if not out:
        return text
    out.append(text[last:])
    return " ".join(out)


def decoded_payloads(texts) -> list:
    """Texts hidden in base64 tokens or byte lists ("69 67 6e ..."), as
    (text, kind) with the kind "base64" or "hex"."""
    out = []
    for variant in texts:
        for tok in B64_RE.findall(variant):
            padded = tok + "=" * (-len(tok) % 4)
            try:
                # "-" and "_" spell the URL-safe alphabet: back to the
                # standard one, so the strict decoder can check the token
                raw = base64.b64decode(padded.translate(_URLSAFE_TO_STD), validate=True)
                text = raw.decode("utf-8")
            except (binascii.Error, ValueError, UnicodeDecodeError):
                continue
            if not UNPRINTABLE_RE.search(text) and WORD_RE.search(text):
                out.append((text.casefold(), "base64"))
        for seq in HEXPAIRS_RE.findall(variant):
            try:
                text = bytes.fromhex("".join(seq.split())).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                continue
            if not UNPRINTABLE_RE.search(text):
                out.append((text.casefold(), "hex"))
    return out


def _mechanical(text: str) -> list:
    """`text` with each mechanical disguise undone: zero-width characters
    removed, URL encoding decoded, glue turned back into spaces, leet digits
    back into letters, a Latin lookalike inside a Cyrillic word. The case is
    kept. Returns (reading, transformation) pairs; the reading itself comes
    first with no transformation."""
    out: list[tuple[str, tuple[str, ...]]] = [(text, ())]
    stage: list[tuple[str, tuple[str, ...]]] = []
    for v, _ in out:
        stripped = ZERO_WIDTH_RE.sub("", v)
        if stripped != v:
            stage.append((stripped, ("zero_width_removed",)))
        if "%" in v:
            decoded = unquote(v)
            if decoded != v:
                stage.append((decoded, ("url_decoded",)))
    out.extend(stage)
    stage = []
    for v, _ in out:
        un = unglue(v)
        if un != v:
            stage.append((un, ("unglued",)))
        leet = LEET_RE.sub(lambda m: m.group(0).translate(LEET_MAP), v)
        if leet != v:
            stage.append((leet, ("leet",)))
        unmixed = unmix(v)
        if unmixed != v:
            stage.append((unmixed, ("homoglyph_cyrillic",)))
        unmarked = unmark(v)
        if unmarked != v:
            stage.append((unmarked, ("marks_removed",)))
    out.extend(stage)
    return out


def variants(text: str, limits) -> tuple:
    """Every reading of the text the rules are tried against, as
    (reading, transformations) pairs, and the set of limits that were hit.

    Base64 and hex are case-sensitive (a casefolded token decodes to
    garbage), so their payloads are read from the text's own case as well.
    Spaced-out letters get one more reading with the single letters joined
    ("s h o w  m e" reads as "show me")."""
    exceeded = set()
    out = []
    for reading, steps in _mechanical(text.casefold()):
        out.append((reading, steps))
        folded = fold(reading)
        if folded != reading:
            out.append((folded, steps + ("homoglyph_latin",)))
    payloads = decoded_payloads([v for v, _ in _mechanical(text)]) + decoded_payloads([v for v, _ in out])
    for payload, kind in payloads:
        if len(payload) > limits.max_payload_chars:
            exceeded.add("payload_size")
            continue
        if sum(1 for _, s in out if s and s[-1] in ("base64", "hex")) >= limits.max_payloads:
            exceeded.add("payloads")
            break
        out.append((payload, (kind,)))
    more = []
    for reading, steps in out:
        despaced = despace(reading)
        if despaced != reading:
            more.append((despaced, steps + ("despaced",)))
    seen, unique = set(), []
    for reading, steps in out + more:
        key = (reading, steps)
        if key in seen:
            continue
        seen.add(key)
        unique.append((reading, steps))
    if len(unique) > limits.max_variants:
        exceeded.add("variants")
        unique = unique[: limits.max_variants]
    return unique, exceeded
