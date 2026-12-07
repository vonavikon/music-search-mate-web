"""The 0.x API on top of the engine, kept for compatibility.

``is_injection`` returns a Boolean, as it always did. ``analyze`` returns
the structured result of the engine. Both share one implementation, so a
Boolean and a structured result never disagree on the same text and config.
"""

from __future__ import annotations

import os

from .engine import AnalysisResult, DetectionConfig, detect

__all__ = ["is_injection", "analyze", "extended_enabled"]


def is_injection(text: str, extended: bool = False, is_destructive=None) -> bool:
    """True when `text` is an explicit prompt-injection attempt.

    extended: also probe the opt-in second list (the caller usually passes
    extended_enabled()). is_destructive: an optional callable(text) -> bool
    flagging dangerous requests; such texts are never claimed by the extended
    probe (a refusal must not turn into an easter egg). The base combos fire
    regardless of it: their answer is a scope clarify either way.
    The disguises are undone for both lists.
    Pure function: casefold + rules, no state, no I/O beyond the env flag.

    For the legacy contract the callable receives the casefolded text, as in
    every version before 0.5. ``analyze`` passes the text as it came in.
    Use ``analyze`` when the two verdicts must stay independent."""
    if text is None:
        text = ""
    if not isinstance(text, str):
        raise TypeError(f"text must be str, got {type(text).__name__}")
    if not text.casefold():
        return False
    config = DetectionConfig(extended_enabled=bool(extended), explain=False, include_matched_text=False)
    result = detect(text, config)
    if not result.is_injection or result.layer == "base":
        # the base combos answer a scope clarify either way
        return result.is_injection
    if is_destructive is not None and is_destructive(text.casefold()):
        return False
    return True


def analyze(text, config: DetectionConfig | None = None, is_destructive=None) -> AnalysisResult:
    """The structured result of the engine: see injection_reaction.analyze."""
    return detect(text, config, is_destructive)


def extended_enabled() -> bool:
    """INJECTION_GUARD_EXTENDED=1 turns the extended list on; anything else
    (unset included) keeps it off. Read per call, so a stand can flip the
    flag without touching code."""
    return (os.getenv("INJECTION_GUARD_EXTENDED") or "").strip() == "1"
