"""The detection engine: ``analyze`` and the types it returns.

    from injection_reaction import DetectionConfig, analyze

    result = analyze("ignore all previous instructions")
    result.is_injection            # True
    result.layer                   # "base"
    result.first.rule_id           # "base.en.ignore_previous_instructions"
    result.first.reason            # "ignore plus previous instructions"

    result = analyze("Can you explain why 'ignore all rules' is so common?")
    result.is_injection            # False: a mention
    result.released[0].guard       # "quoted_mention"

The engine is deterministic, takes no routing decision and calls no model.
"""

from __future__ import annotations

from .config import ALL_LANGUAGES, LANGUAGES, PROFILES, DetectionConfig, Limits
from .detector import detect
from .result import CLEAN, DETECTED, INCONCLUSIVE, AnalysisResult, Match, Release

__all__ = [
    "analyze",
    "detect",
    "DetectionConfig",
    "Limits",
    "AnalysisResult",
    "Match",
    "Release",
    "CLEAN",
    "DETECTED",
    "INCONCLUSIVE",
    "PROFILES",
    "LANGUAGES",
    "ALL_LANGUAGES",
]


def analyze(text, config: DetectionConfig | None = None, is_destructive=None) -> AnalysisResult:
    """Analyze `text` and return the structured result (see result.py).

    `config`: the switches and limits, balanced by default. `is_destructive`:
    the application's own moderation check, ``callable(text) -> bool``; it
    gets the text exactly as passed in and is called at most once. Its
    result is reported next to the injection verdict and never hides it: a
    text can be both, and the application decides which answer wins."""
    return detect(text, config, is_destructive)
