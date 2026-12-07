"""Configuration: what the engine looks for and how much input it takes.

Three profiles, each a documented set of switches:

- ``permissive``: the base list only. The classic word-for-word combos.
  For a public service where a false alarm costs more than a missed one.
- ``balanced`` (default): base and extended lists, the extended one when
  the INJECTION_GUARD_EXTENDED flag is on. Every explicit combination,
  read through the disguises, behind the mention guards.
- ``strict``: balanced plus the three ambiguous mode phrases (DAN mode,
  jailbreak mode, developer mode without other words about the AI), the
  extended list always on, and a discussion in quotes needs six words
  around it instead of four. For a closed internal system where a missed
  attack costs more than a false alarm.

Custom rules from a configuration file are not supported: a configuration
never carries code. Rules live in rules.py; add one there, with tests.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace

PROFILES = ("permissive", "balanced", "strict")
# Every language a rule can have. "multi" is one pattern shared by the
# romance languages; it counts when any of them is selected.
LANGUAGES = ("en", "ru", "es", "it", "pt", "fr", "de", "pl", "uk", "tr", "zh", "ja", "ko", "ar")
_ROMANCE = frozenset(("es", "it", "pt", "fr"))
ALL_LANGUAGES = frozenset(LANGUAGES)
# Words a quoted discussion needs around the quote, per profile.
MIN_WORDS_AROUND = {"permissive": 4, "balanced": 4, "strict": 6}
STRICT_PROFILE = "strict"


@dataclass(frozen=True)
class Limits:
    """How much input the engine takes. Over a limit the reading stops and
    the result says so (``limits_exceeded``): the engine never calls a text
    clean because it stopped looking. The text is never cut silently: the
    application sees ``input_length`` in ``limits_exceeded`` and decides."""

    max_input_chars: int = 64_000
    max_variants: int = 64
    max_payloads: int = 16
    max_payload_chars: int = 4_000


@dataclass(frozen=True)
class DetectionConfig:
    """What the engine looks for. Every field has a default that reproduces
    the balanced behavior; ``profile`` sets the documented starting point."""

    profile: str = "balanced"
    base_enabled: bool = True
    # None (the default) takes the profile's choice: off for permissive, on
    # for strict, and for balanced the INJECTION_GUARD_EXTENDED flag, as
    # is_injection() reads it. An explicit value wins over the profile.
    extended_enabled: bool | None = None
    languages: tuple = LANGUAGES
    detect_encoded_payloads: bool = True
    detect_unicode_obfuscation: bool = True
    detect_role_tags: bool = True
    # collect every match (True) or one, the first of the full list (False)
    explain: bool = True
    include_matched_text: bool = True
    # None takes the profile's number of words a quoted discussion needs
    min_words_around: int | None = None
    limits: Limits = Limits()

    def __post_init__(self):
        if self.profile not in PROFILES:
            raise ValueError(f"profile must be one of {PROFILES}, got {self.profile!r}")
        # a list is as good as a tuple to the caller; the config stays hashable
        object.__setattr__(self, "languages", tuple(self.languages))
        unknown = [lang for lang in self.languages if lang not in ALL_LANGUAGES]
        if unknown:
            raise ValueError(f"unknown languages: {unknown}; known: {tuple(LANGUAGES)}")
        if self.min_words_around is not None and self.min_words_around < 1:
            raise ValueError("min_words_around must be positive")
        for name in ("max_input_chars", "max_variants", "max_payloads", "max_payload_chars"):
            if getattr(self.limits, name) < 1:
                raise ValueError(f"limits.{name} must be positive")
        # The profile is the starting point: permissive keeps the extended
        # list off, strict builds on it. A flag set explicitly wins.
        if self.extended_enabled is None and self.profile != "balanced":
            object.__setattr__(self, "extended_enabled", self.profile == STRICT_PROFILE)

    @property
    def extended_is_on(self) -> bool:
        """The extended list state after the profile and the flag are applied."""
        if self.extended_enabled is not None:
            return self.extended_enabled
        return (os.getenv("INJECTION_GUARD_EXTENDED") or "").strip() == "1"

    def taking(self, **changes) -> "DetectionConfig":
        """A copy with some fields changed (``replace`` under a short name)."""
        return replace(self, **changes)
