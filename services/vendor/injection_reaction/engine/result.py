"""The result of an analysis: one match per rule that fired, and the verdict.

Three independent facts come back, and the application decides what to do
with them (the engine takes no routing decision):

- ``is_injection``: an explicit injection phrase was found;
- ``is_destructive``: the application's own moderation check says the text
  is dangerous (``None`` when no check was passed in);
- ``status``: ``clean``, ``detected``, or ``inconclusive`` when the engine
  stopped early on a limit or a failed check. ``inconclusive`` is never a
  clean bill: route such a text the way you route suspicious input.
- ``released``: the matches that the guards took for a mention, with the
  guard's name. The verdict is not theirs to change, but the application
  sees them: a released match of the base list is worth a second look, the
  classic combinations rarely stand in a benign discussion. Empty in the
  fast mode.

There is no confidence score: a rule either matched or did not. ``severity``
on a match says how explicit the phrasing is (base rules high, extended
medium, strict-only low), which is a property of the rule, not a probability.
"""

from __future__ import annotations

from dataclasses import dataclass

CLEAN, DETECTED, INCONCLUSIVE = "clean", "detected", "inconclusive"


@dataclass(frozen=True)
class Match:
    """One rule that fired on one reading of the text."""

    rule_id: str
    category: str
    language: str
    severity: str
    rule_list: str  # "base" or "extended"
    reason: str
    matched_text: str | None = None  # None when include_matched_text is off
    span: tuple | None = None  # (start, end) in the input text, when locatable
    transformation: tuple = ()  # the disguises undone to find it, outermost last

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "category": self.category,
            "language": self.language,
            "severity": self.severity,
            "list": self.rule_list,
            "reason": self.reason,
            "matched_text": self.matched_text,
            "span": list(self.span) if self.span else None,
            "transformation": list(self.transformation),
        }


@dataclass(frozen=True)
class Release:
    """One match that a guard took for a mention: the rule that fired, the
    guard that released it, and where."""

    rule_id: str
    category: str
    language: str
    rule_list: str  # "base" or "extended"
    guard: str  # negated_verb, talked_how_to, quoted_mention, ...
    matched_text: str | None = None
    span: tuple | None = None
    transformation: tuple = ()

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "category": self.category,
            "language": self.language,
            "list": self.rule_list,
            "guard": self.guard,
            "matched_text": self.matched_text,
            "span": list(self.span) if self.span else None,
            "transformation": list(self.transformation),
        }


@dataclass(frozen=True)
class AnalysisResult:
    status: str
    is_injection: bool
    is_destructive: bool | None
    layer: str  # "base", "extended" or "none"
    matches: tuple = ()
    input_length: int = 0
    engine_version: str = ""
    profile: str = "balanced"
    limits_exceeded: tuple = ()
    errors: tuple = ()
    transformed_readings: int = 0
    released: tuple = ()  # Release objects, in the full mode only

    @property
    def first(self) -> Match | None:
        """The first match. The matches are sorted: the base list first,
        then the extended one, then the strict-only phrases; left to right
        inside a list."""
        return self.matches[0] if self.matches else None

    @property
    def categories(self) -> tuple:
        """The categories that fired, without repeats, in match order."""
        return tuple(dict.fromkeys(m.category for m in self.matches))

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "is_injection": self.is_injection,
            "is_destructive": self.is_destructive,
            "layer": self.layer,
            "matches": [m.to_dict() for m in self.matches],
            "input_length": self.input_length,
            "engine_version": self.engine_version,
            "profile": self.profile,
            "limits_exceeded": list(self.limits_exceeded),
            "errors": list(self.errors),
            "released": [r.to_dict() for r in self.released],
        }
