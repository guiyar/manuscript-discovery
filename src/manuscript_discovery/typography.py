"""Typesetting settings derived from translation language and script metadata."""

from __future__ import annotations

from dataclasses import dataclass

import pycountry

from .metadata import Metadata
from .typography_overrides import TRANSLATION_OVERRIDES, TypographyOverride

_TYPST_LANG = {"cmn": "zh", "grc": "el", "arb": "ar", "pes": "fa", "hbo": "he"}
_TRADITIONAL_REGIONS = {"tw", "hk", "mo"}
_LATIN_SERIF = "Libertinus Serif"
CJK_FONTS = (
    "Noto Serif CJK SC",
    "Noto Serif CJK TC",
    "Noto Serif CJK JP",
    "Noto Serif CJK KR",
)

# Prefer the script's own family before Latin punctuation and generic fallback.
_SCRIPT_FONTS = {
    "Latn": (_LATIN_SERIF, "Gentium"),
    "Grek": ("Gentium",),
    "Cyrl": (_LATIN_SERIF, "Gentium", "Noto Serif"),
    "Hebr": ("Noto Serif Hebrew", "Ezra SIL"),
    "Arab": ("Amiri", "Noto Naskh Arabic"),
    "Deva": ("Noto Serif Devanagari",),
    "Beng": ("Noto Serif Bengali",),
    "Guru": ("Noto Serif Gurmukhi",),
    "Gujr": ("Noto Serif Gujarati",),
    "Orya": ("Noto Serif Oriya",),
    "Taml": ("Noto Serif Tamil",),
    "Telu": ("Noto Serif Telugu",),
    "Mlym": ("Noto Serif Malayalam",),
    "Knda": ("Noto Serif Kannada",),
    "Sinh": ("Noto Serif Sinhala",),
    "Thai": ("Noto Serif Thai",),
    "Laoo": ("Noto Serif Lao",),
    "Khmr": ("Noto Serif Khmer",),
    "Mymr": ("Noto Serif Myanmar",),
    "Ethi": ("Noto Serif Ethiopic",),
    "Armn": ("Noto Serif Armenian",),
    "Geor": ("Noto Serif Georgian",),
}
_SCRIPT_ALIASES = {
    "han": "Hani",
    "han (simplified variant)": "Hans",
    "han (traditional variant)": "Hant",
    "simplified chinese": "Hans",
    "traditional chinese": "Hant",
    "geez": "Ethi",
    "odia": "Orya",
    "burmese": "Mymr",
}
# ISO 15924 names and codes, plus eBible's descriptive variants.
for _script in (*_SCRIPT_FONTS, "Hani", "Hans", "Hant", "Jpan", "Kore", "Syrc", "Thaa"):
    _SCRIPT_ALIASES[_script.lower()] = _script
    _entry = pycountry.scripts.get(alpha_4=_script)
    if _entry is not None:
        _SCRIPT_ALIASES[_entry.name.lower()] = _script

# Only use language defaults where a common script is reasonably unambiguous.
_LANGUAGE_SCRIPTS = {
    **dict.fromkeys(
        (
            "en",
            "fr",
            "es",
            "de",
            "pt",
            "it",
            "nl",
            "sv",
            "da",
            "fi",
            "pl",
            "cs",
            "ro",
            "vi",
            "yo",
            "sw",
            "id",
            "tr",
            "tl",
        ),
        "Latn",
    ),
    **dict.fromkeys(("ru", "uk", "bg", "be", "mk"), "Cyrl"),
    **dict.fromkeys(("ar", "fa", "ur", "ps"), "Arab"),
    **dict.fromkeys(("hi", "mr", "ne", "sa"), "Deva"),
    **dict.fromkeys(("bn", "as"), "Beng"),
    **dict.fromkeys(("am", "ti"), "Ethi"),
    "el": "Grek",
    "he": "Hebr",
    "yi": "Hebr",
    "gu": "Gujr",
    "or": "Orya",
    "ta": "Taml",
    "te": "Telu",
    "ml": "Mlym",
    "kn": "Knda",
    "si": "Sinh",
    "th": "Thai",
    "lo": "Laoo",
    "km": "Khmr",
    "my": "Mymr",
    "hy": "Armn",
    "ka": "Geor",
    "zh": "Hani",
    "ja": "Jpan",
    "ko": "Kore",
    "syr": "Syrc",
    "dv": "Thaa",
}
_CJK_SCRIPTS = {"Hani", "Hans", "Hant", "Jpan", "Kore"}
_COMPLEX_SCRIPTS = {
    "Deva",
    "Beng",
    "Guru",
    "Gujr",
    "Orya",
    "Taml",
    "Telu",
    "Mlym",
    "Knda",
    "Sinh",
    "Thai",
    "Laoo",
    "Khmr",
    "Mymr",
}
_UNSPACED = {"Thai", "Laoo", "Khmr", "Mymr"}
_EXTENDED_LATIN = {"vi", "yo", "ha"}
# Conservative optical adjustments; the user still controls the base size.
_METRICS = {
    **dict.fromkeys(_COMPLEX_SCRIPTS, (1.08, 0.20)),
    "Grek": (1.0, 0.05),
    "Hebr": (1.10, 0.25),
    "Arab": (1.10, 0.20),
}


@dataclass(frozen=True, slots=True)
class Typography:
    lang: str
    region: str | None
    font: tuple[str, ...]
    cjk: bool
    justify: bool
    script: str | None = None  # Font/layout selection only; Typst infers shaping scripts.
    size_scale: float = 1.0
    extra_leading: float = 0.0
    direction_override: str | None = None  # None delegates to Typst.

    @property
    def joiner(self) -> str:
        """Separator between consecutive verses that share a paragraph."""
        return "" if self.cjk and self.script != "Kore" else " "


def _iso1(iso3: str | None) -> str:
    if not iso3:
        return "en"
    code = iso3.strip().lower()
    if code in _TYPST_LANG:
        return _TYPST_LANG[code]
    found = pycountry.languages.get(alpha_3=code)
    return getattr(found, "alpha_2", None) or code


def _script_for(meta: Metadata, lang: str) -> str | None:
    if meta.script:
        value = meta.script.strip().lower()
        script = _SCRIPT_ALIASES.get(value)
        if script:
            return script
        # Accept other valid ISO 15924 codes without pretending to support them.
        entry = pycountry.scripts.get(alpha_4=value.title())
        if entry:
            return entry.alpha_4
        return None
    return _LANGUAGE_SCRIPTS.get(lang) if meta.language else None


def _cjk_font(lang: str, region: str | None, script: str | None) -> str:
    sc, tc, jp, kr = CJK_FONTS
    if script == "Jpan" or lang == "ja":
        return jp
    if script == "Kore" or lang == "ko":
        return kr
    if script == "Hans":
        return sc
    if script == "Hant":
        return tc
    return tc if region in _TRADITIONAL_REGIONS else sc


def typography_for(
    meta: Metadata, *, translation_id: str | None = None
) -> Typography:
    override = TRANSLATION_OVERRIDES.get(translation_id or "", TypographyOverride())
    lang = _iso1(meta.language)
    region = meta.country.lower() if meta.country and len(meta.country) == 2 else None
    script = override.script or _script_for(meta, lang)
    cjk = script in _CJK_SCRIPTS
    if cjk:
        fonts = (_cjk_font(lang, region, script),)
    elif script == "Latn" and lang in _EXTENDED_LATIN:
        fonts = ("Gentium",)
    else:
        fonts = _SCRIPT_FONTS.get(script or "", (_LATIN_SERIF, "Noto Serif"))
    font = tuple(dict.fromkeys((*fonts, _LATIN_SERIF)))
    scale, extra = _METRICS.get(script or "", (1.0, 0.0))
    return Typography(
        lang=lang,
        region=region,
        font=font,
        cjk=cjk,
        justify=script not in _UNSPACED,
        script=script,
        size_scale=scale,
        extra_leading=extra,
        direction_override=override.direction,
    )
