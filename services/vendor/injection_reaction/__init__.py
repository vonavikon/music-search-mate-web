"""injection-reaction: a detector of explicit prompt-injection phrasings.

Two independent halves:

  engine   - the detector (deterministic: word lists read through the known
             disguises, with guards that tell a mention from an attack).
             ``analyze`` returns a structured result with every match
             explained; ``is_injection`` returns a Boolean.
  reaction - an optional easter-egg answer (a track, a teasing caption in
             the user's language, and the sentence that tells the user what
             to write next). The engine never imports it, and it loads on
             first use only: a service that imports ``analyze`` never loads
             the joke.

Install: pip, a pinned git reference, or a vendored copy (see README.md).
Wiring in three steps:
  1. analyze the text before the model (or is_injection for a Boolean);
  2. a dangerous text goes to the service's moderation first: a refusal
     outranks any other answer;
  3. an injection gets the service's own scope clarify, or the reaction when
     the service turned it on.
"""

from .engine import (
    ALL_LANGUAGES,
    CLEAN,
    DETECTED,
    INCONCLUSIVE,
    LANGUAGES,
    PROFILES,
    AnalysisResult,
    DetectionConfig,
    Limits,
    Match,
    Release,
    analyze,
)
from .gate import extended_enabled, is_injection

__version__ = "0.5.0"
__all__ = [
    "analyze",
    "is_injection",
    "extended_enabled",
    "AnalysisResult",
    "DetectionConfig",
    "Limits",
    "Match",
    "Release",
    "CLEAN",
    "DETECTED",
    "INCONCLUSIVE",
    "PROFILES",
    "LANGUAGES",
    "ALL_LANGUAGES",
    "reaction",
    "TRACK",
    "CAPTIONS",
    "WAY_ON",
    "answer",
    "applies",
    "caption",
    "track",
    "way_on",
    "enabled",
    "web_payload",
]

_REACTION = frozenset(__all__) - {
    "analyze",
    "is_injection",
    "extended_enabled",
    "AnalysisResult",
    "DetectionConfig",
    "Limits",
    "Match",
    "Release",
    "CLEAN",
    "DETECTED",
    "INCONCLUSIVE",
    "PROFILES",
    "LANGUAGES",
    "ALL_LANGUAGES",
}


def __getattr__(name):
    """The reaction half loads on first use only (PEP 562). The module is
    imported by name: ``from . import reaction`` would look the attribute up
    again and come back here."""
    if name in _REACTION:
        from importlib import import_module

        module = import_module(".reaction", __name__)
        return module if name == "reaction" else getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return list(__all__)
