"""Verified edition-specific typography corrections for eBible archives.

Keys are exact translation IDs, not language codes or display names. Preserve
the original metadata in the library and apply these corrections at render
time so existing databases do not need to be re-ingested.
"""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class TypographyOverride:
    script: str | None = None  # ISO 15924; used for font selection, not shaping.
    direction: Literal["ltr", "rtl"] | None = None  # None leaves Typst on auto.


TRANSLATION_OVERRIDES: dict[str, TypographyOverride] = {
    # These three Uyghur archives all declare Latin script. Their actual texts
    # use different scripts; the same language code cannot determine direction.
    "uiglat": TypographyOverride(script="Latn", direction="ltr"),
    "uigcyr": TypographyOverride(script="Cyrl", direction="ltr"),
    "uigara": TypographyOverride(script="Arab", direction="rtl"),
}
