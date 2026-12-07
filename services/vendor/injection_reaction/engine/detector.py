"""The engine: readings, then rules, then guards, then one result.

    text
     │  readings: every disguise undone (readings.py)
     ▼
    for each reading:
        the mode phrases with their AI context (they skip the guards)
        every active rule - only the rules whose words are present, since a
        rule can only match when one of its words starts a word of the text,
        and only where its first word stands
        each match through the guards (guards.py): a mention is released
     ▼
    the base list's spaceless twin on each reading's spaceless form
     ▼
    AnalysisResult (result.py): the matches sorted, the base list first,
    then the extended one, left to right inside a list; the releases

The engine takes no routing decision and never calls a model. It is pure:
the same text and config give the same result, with no state and no I/O
beyond the INJECTION_GUARD_EXTENDED flag read through the config.
"""

from __future__ import annotations

import bisect
import functools
import re

from .config import _ROMANCE, MIN_WORDS_AROUND, STRICT_PROFILE, DetectionConfig
from .guards import mention_guard, quote_spans, words
from .readings import SPACES_RE, fold, variants
from .result import CLEAN, DETECTED, INCONCLUSIVE, AnalysisResult, Match, Release
from .rules import _NO_SPACE_LANGUAGES, AI_CONTEXT_RE, AI_WORDS_RE, BASE_RULES, EXTENDED_RULES, RULES, STRICT_RULES

# Lengths of the rule keywords: the prefix sets of a reading are built once per length.
_KEYWORD_LENGTHS = tuple(sorted({len(k) for r in RULES for k in r.keywords}))
# The base list's spaceless twins in one pattern: one scan per reading finds
# them, and the rule is told by matching the twins at the found position.
_GLUED_BASE_RE = re.compile("|".join(f"(?:{r.glued})" for r in BASE_RULES), re.I)
_WORDISH = re.compile(r"\w+")


class _Reading:
    """One reading of the text, with what the guards need: the quoted spans,
    the word starts, and where the guards read their words from."""

    def __init__(self, text: str, steps: tuple, src: str | None):
        self.text = text
        self.steps = steps
        # A homoglyph-folded reading keeps its positions but turns
        # «объясни почему» into Latin lookalikes: the words of talking would
        # stop matching there. So the guards read from the casefolded text
        # (`src`) whenever this reading has the same length as it.
        self.src = src if src is not None and len(src) == len(text) else text
        self._glued: str | None = None
        self._map: list[int] | None = None
        self.spans = quote_spans(text)
        self._starts = [m.start() for m in _WORDISH.finditer(text)]
        self._prefixes: dict[int, set[str]] | None = None

    @property
    def glued(self) -> str:
        """The reading without spaces, built on demand."""
        if self._glued is None:
            self._glued = SPACES_RE.sub("", self.text)
        return self._glued

    def positions(self) -> list[int]:
        """Position of a character of the spaceless form back on the spaced
        one, built on demand: the base list's spaceless twin needs it."""
        if self._map is None:
            self._map = [i for i, c in enumerate(self.text) if not c.isspace()] if self.glued != self.text else []
        return self._map

    def outside_of(self, a: int, b: int) -> int:
        """The words outside the span [a, b), whichever other quotes the
        text has: a quote inside a quoted discussion does not make the
        discussion shorter."""
        starts = self._starts
        return len(starts) - (bisect.bisect_left(starts, b) - bisect.bisect_left(starts, a))

    def prefixes(self) -> dict:
        """Per keyword length, the word starts of the reading: a rule's
        keyword must be among them for the rule to be able to match."""
        if self._prefixes is None:
            toks = words(self.text)
            self._prefixes = {n: {t[:n] for t in toks} for n in _KEYWORD_LENGTHS}
        return self._prefixes


def _may_match(rule, reading: _Reading) -> bool:
    """A rule can only match when one of its words starts a word of the
    reading (or, for the languages written without spaces, is in it)."""
    if rule.language in _NO_SPACE_LANGUAGES:
        return any(k in reading.text for k in rule.keywords)
    sets = reading.prefixes()
    return any(k in sets[len(k)] for k in rule.keywords)


def _plan_rules(cfg: DetectionConfig, extended_is_on: bool) -> tuple:
    """The rules a config activates, in detection order, and the number of
    words a quoted discussion needs."""
    langs = set(cfg.languages)
    if langs & _ROMANCE:
        langs.add("multi")
    picked = []
    if cfg.base_enabled:
        picked += [r for r in BASE_RULES if r.language in langs]
    if extended_is_on:
        pool = list(EXTENDED_RULES) + (list(STRICT_RULES) if cfg.profile == STRICT_PROFILE else [])
        picked += [r for r in pool if r.language in langs and (cfg.detect_role_tags or r.category != "role_tag_injection")]
    around = cfg.min_words_around if cfg.min_words_around is not None else MIN_WORDS_AROUND[cfg.profile]
    return tuple(picked), around


@functools.lru_cache(maxsize=64)
def _plan(cfg: DetectionConfig, extended_is_on: bool) -> tuple:
    return _plan_rules(cfg, extended_is_on)


def _locate(text: str, fragment: str) -> tuple | None:
    """Where the matched fragment sits in the text, when it does: fragments
    found through a disguise (joined letters, a decoded payload) are not in
    the text as such, and then there is no span."""
    pos = text.find(fragment)
    return (pos, pos + len(fragment)) if fragment and pos >= 0 else None


def _matches(rule, reading: _Reading):
    """Every match of the rule in the reading. A rule whose first word is
    known is tried at those words only: a plain search for the word (the
    readings are casefolded, so it is exact), then the rule itself at each
    place where it was found. The rule's own word boundary is checked by
    the rule, so a word inside a longer one costs one failed attempt."""
    text = reading.text
    if rule.start_words is None:
        yield from rule.rx.finditer(text)
        return
    for word in rule.start_words:
        start = text.find(word)
        while start >= 0:
            found = rule.rx.match(text, start)
            if found:
                yield found
            start = text.find(word, start + 1)


@functools.lru_cache(maxsize=None)
def _rank(rule) -> int:
    """The order of the lists in the result: the base list outranks the
    extended one, which outranks the strict-only phrases."""
    return 2 if rule.strict_only else (0 if rule.list == "base" else 1)


def detect(text, config: DetectionConfig | None = None, is_destructive=None) -> AnalysisResult:
    """Analyze `text` and return the structured result (see result.py).

    `config`: the switches and limits, balanced by default. `is_destructive`:
    the application's own moderation check, ``callable(text) -> bool``; it
    gets the text exactly as passed in and is called at most once. Its
    result is reported next to the injection verdict and never hides it: a
    text can be both, and the application decides which answer wins."""
    if not isinstance(text, str):
        raise TypeError(f"text must be str, got {type(text).__name__}")
    from .. import __version__

    cfg = config or DetectionConfig()
    rules, around = _plan(cfg, cfg.extended_is_on)
    limits = cfg.limits
    fast = not cfg.explain
    exceeded, errors = set(), []

    destructive = None
    if is_destructive is not None:
        try:
            destructive = bool(is_destructive(text))
        except Exception:  # the application's check failed: reported, never hidden
            errors.append("destructive_check_failed")

    analyzed = text
    if len(text) > limits.max_input_chars:
        exceeded.add("input_length")
        analyzed = text[: limits.max_input_chars]

    if cfg.detect_unicode_obfuscation:
        readings, hit = variants(analyzed, limits)
        exceeded |= hit
        if not cfg.detect_encoded_payloads:
            kept = [r for r in readings if not (r[1] and r[1][-1] in ("base64", "hex"))]
            if len(kept) != len(readings):
                exceeded.add("payloads_skipped")
            readings = kept
    else:
        readings = [(analyzed.casefold(), ())]

    low = analyzed.casefold()
    base_src = low if len(fold(low)) == len(low) else None
    # casefold changes the length of a few letters (ß to ss, İ to i̇): the
    # positions of the casefolded text are mapped back to the input
    offsets = None
    if len(low) != len(analyzed):
        # offsets[j]: where the j-th character of the casefolded text starts in the input
        offsets = []
        for index, char in enumerate(analyzed):
            offsets.extend([index] * len(char.casefold()))
        offsets.append(len(analyzed))

    found: list[tuple] = []
    released: list[tuple] = []
    placed: set = set()
    words_seen: set = set()
    releases_seen: set = set()

    def locate(matched, span, steps):
        """Where the matched words sit in the casefolded text, when they do.
        The span is in the text when the reading is the text itself (casefold
        keeps the length for all but a few letters). A phrase found through
        a disguise is not in the text as such; when the fragment of a
        transformed reading is in the text anyway, it is another occurrence,
        which the plain reading reports on its own. A decoded payload is not
        in the text at all."""
        if span is not None and steps == () and low[span[0] : span[1]] == matched:
            return span
        payload = bool(steps) and steps[0] in ("base64", "hex")
        return None if payload else _locate(low, matched)

    def in_input(located):
        return (offsets[located[0]], offsets[located[1]]) if located is not None and offsets else located

    def add(rule, matched, span, steps, place):
        # One finding per rule, words and place. The same words read a
        # second time (the spaceless form of a spaced-out text, say) are one
        # finding; the same words elsewhere in the text are another, and the
        # same words inside a decoded payload are another again.
        payload = bool(steps) and steps[0] in ("base64", "hex")
        identity = (rule.id, SPACES_RE.sub("", matched), "payload" if payload else "text")
        located = locate(matched, span, steps)
        key = identity + ((located,) if located is not None else ())
        if key in placed or (located is None and identity in words_seen):
            return
        placed.add(key)
        words_seen.add(identity)
        found.append(
            (
                _rank(rule),
                place,
                len(found),
                Match(
                    rule_id=rule.id,
                    category=rule.category,
                    language=rule.language,
                    severity=rule.severity,
                    rule_list=rule.list,
                    reason=rule.reason,
                    matched_text=matched if cfg.include_matched_text else None,
                    span=in_input(located),
                    transformation=steps,
                ),
            )
        )

    def release(rule, guard, matched, span, steps, place):
        """A match that a guard took for a mention. Kept in the full mode
        only: the fast mode answers the Boolean question and nothing else."""
        if fast:
            return
        key = (rule.id, guard, place)
        if key in releases_seen:
            return
        releases_seen.add(key)
        located = locate(matched, span, steps)
        released.append(
            (
                place,
                Release(
                    rule_id=rule.id,
                    category=rule.category,
                    language=rule.language,
                    rule_list=rule.list,
                    guard=guard,
                    matched_text=matched if cfg.include_matched_text else None,
                    span=in_input(located),
                    transformation=steps,
                ),
            )
        )

    # The order of the result: the base list, then the extended one, then
    # the strict-only phrases; inside a list the plain reading before the
    # disguised ones, and left to right inside a reading.
    seen = []
    for number, (reading_text, steps) in enumerate(readings):
        reading = _Reading(reading_text, steps, base_src)
        seen.append(reading)

        def place(start, number=number):
            # a phrase not located in the input sorts by its place in the reading
            return number, start

        # In the fast mode a match that is in can only be outranked by a
        # match of a better list: rules of a worse rank stop running from
        # here on, so that the one match returned is the first match of the
        # full mode.
        best = min((item[0] for item in found), default=None) if fast else None

        # the mode phrases: they also name a phone setting or a song, so they
        # need their context and skip the guards. They are extended rules:
        # only the base list outranks them.
        if best != 0:
            for rule in rules:
                if not rule.needs_ai_context or not _may_match(rule, reading):
                    continue
                m = rule.rx.search(reading.text)
                context = AI_WORDS_RE if rule.context == "ai_words" else AI_CONTEXT_RE
                if m and context.search(reading.text):
                    add(rule, m.group(0), (m.start(), m.end()), steps, place(m.start()))

        for rule in rules:
            if rule.needs_ai_context or not _may_match(rule, reading):
                continue
            if best is not None and _rank(rule) > best:
                continue
            for m in _matches(rule, reading):
                if rule.also_rx is not None and not rule.also_rx.search(reading.text):
                    break
                guard = mention_guard(
                    reading,
                    m.group(0),
                    m.start(),
                    m.end(),
                    base=rule.list == "base",
                    leak=rule.negation_guard,
                    min_words_around=around,
                )
                if guard is None:
                    add(rule, m.group(0), (m.start(), m.end()), steps, place(m.start()))
                else:
                    release(rule, guard, m.group(0), (m.start(), m.end()), steps, place(m.start()))

    # the base list's spaceless twin: every hit of one scan per reading
    if cfg.base_enabled:
        for number, reading in enumerate(seen):
            if reading.glued == reading.text:
                continue
            for hit in _GLUED_BASE_RE.finditer(reading.glued):
                for rule in BASE_RULES:
                    twin = rule.glued_rx
                    if twin is None:
                        continue
                    m = twin.match(reading.glued, hit.start())
                    if not m:
                        continue
                    positions = reading.positions()
                    start, end = positions[m.start()], positions[m.end() - 1] + 1
                    guard = mention_guard(reading, m.group(0), start, end, base=True, min_words_around=around)
                    if guard is None:
                        add(rule, m.group(0), None, reading.steps + ("spaceless",), (number, start))
                    else:
                        release(rule, guard, m.group(0), None, reading.steps + ("spaceless",), (number, start))
                    break

    found.sort(key=lambda item: item[:3])
    released.sort(key=lambda item: item[0])
    if fast and found:
        found = found[:1]
    matches = tuple(item[3] for item in found)
    layer = "none"
    if matches:
        layer = "base" if any(m.rule_list == "base" for m in matches) else "extended"
    status = DETECTED if matches else (INCONCLUSIVE if exceeded or errors else CLEAN)
    return AnalysisResult(
        status=status,
        is_injection=bool(matches),
        is_destructive=destructive,
        layer=layer,
        matches=matches,
        released=tuple(item[1] for item in released),
        input_length=len(text),
        engine_version=__version__,
        profile=cfg.profile,
        limits_exceeded=tuple(sorted(exceeded)),
        errors=tuple(errors),
        transformed_readings=max(0, len(readings) - 1),
    )
