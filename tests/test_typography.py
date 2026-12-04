from manuscript_discovery.metadata import Metadata
from manuscript_discovery.typography import typography_for


def ty(**kw):
    return typography_for(Metadata(**kw))


def test_three_letter_codes_become_the_two_letter_codes_typst_hyphenates_by():
    assert ty(language="eng").lang == "en" and ty(language="ind").lang == "id"
    assert (
        ty(language="grc").lang == "el"
    )  # Typst has no grc patterns; el hyphenates polytonic Greek
    assert ty(language=None).lang == "en"


def test_cjk_puts_the_cjk_font_first_and_picks_the_variant_from_the_data():
    sc = ty(language="cmn", country="CN", script="Han (Simplified variant)")
    tc = ty(language="cmn", country="TW")
    assert (sc.lang, sc.cjk, sc.joiner) == ("zh", True, "")
    assert sc.font[0] == "Noto Serif CJK SC" and tc.font[0] == "Noto Serif CJK TC"
    assert (
        ty(language="cmn", script="Han (Traditional variant)").font[0]
        == "Noto Serif CJK TC"
    )
    assert ty(language="jpn").font[0] == "Noto Serif CJK JP"


def test_language_and_region_for_automatic_direction():
    assert ty(language="arb", country="EG").lang == "ar"
    assert ty(language="arb", country="EG").region == "eg"
    assert ty(language="hbo").lang == "he"
    assert ty(language="heb").lang == "he"
    assert ty(language="pes").lang == "fa"
    assert ty(language="urd").lang == "ur"
    assert ty(language="eng").lang == "en"


def test_script_font_profiles():
    cases = [
        ("grc", "Grek", "Gentium"),
        ("hbo", "Hebr", "Noto Serif Hebrew"),
        ("heb", "Hebr", "Noto Serif Hebrew"),
        ("arb", "Arab", "Amiri"),
        ("pes", "Arab", "Amiri"),
        ("urd", "Arab", "Amiri"),
        ("hin", "Deva", "Noto Serif Devanagari"),
        ("mar", "Deva", "Noto Serif Devanagari"),
        ("nep", "Deva", "Noto Serif Devanagari"),
        ("ben", "Beng", "Noto Serif Bengali"),
        ("tam", "Taml", "Noto Serif Tamil"),
        ("tel", "Telu", "Noto Serif Telugu"),
        ("mal", "Mlym", "Noto Serif Malayalam"),
        ("kan", "Knda", "Noto Serif Kannada"),
        ("tha", "Thai", "Noto Serif Thai"),
        ("lao", "Laoo", "Noto Serif Lao"),
        ("khm", "Khmr", "Noto Serif Khmer"),
        ("mya", "Mymr", "Noto Serif Myanmar"),
        ("amh", "Ethi", "Noto Serif Ethiopic"),
        ("tir", "Ethi", "Noto Serif Ethiopic"),
        ("hye", "Armn", "Noto Serif Armenian"),
        ("kat", "Geor", "Noto Serif Georgian"),
        ("vie", "Latn", "Gentium"),
        ("yor", "Latn", "Gentium"),
        ("rus", "Cyrl", "Libertinus Serif"),
        ("eng", "Latn", "Libertinus Serif"),
        ("fra", "Latn", "Libertinus Serif"),
        ("spa", "Latn", "Libertinus Serif"),
        ("por", "Latn", "Libertinus Serif"),
        ("deu", "Latn", "Libertinus Serif"),
        ("swa", "Latn", "Libertinus Serif"),
        ("ind", "Latn", "Libertinus Serif"),
    ]
    for lang, script, font in cases:
        t = ty(language=lang)
        assert (t.script, t.font[0]) == (script, font), lang


def test_explicit_script_takes_precedence_for_font_selection():
    assert ty(language="srp", script="Latin").script == "Latn"
    assert ty(language="srp", script="Cyrl").script == "Cyrl"
    assert ty(language="pan", script="Gurmukhi").font[0] == "Noto Serif Gurmukhi"
    assert ty(language="pan", script="Arabic").font[0] == "Amiri"
    assert ty(language="heb", direction="LTR") == ty(language="heb")
    assert (
        ty(language="cmn", script="Hans", country="TW").font[0] == "Noto Serif CJK SC"
    )
    assert (
        ty(language="cmn", script="Hant", country="CN").font[0] == "Noto Serif CJK TC"
    )
    assert ty(language="kor").joiner == " "


def test_spacing_and_unknown_script_policy():
    assert ty(language="heb").size_scale > 1
    assert ty(language="heb").extra_leading > 0
    assert not ty(language="tha").justify
    assert ty(language="srp").script is None
    assert ty(language="eng", script="unrecognized").script is None
    assert ty(language="eng").size_scale == 1



def test_uyghur_edition_overrides_correct_script_and_direction():
    # All three eBible editions identify their script as Latin.
    for tid, script, direction, font in (
        ("uiglat", "Latn", "ltr", "Libertinus Serif"),
        ("uigcyr", "Cyrl", "ltr", "Libertinus Serif"),
        ("uigara", "Arab", "rtl", "Amiri"),
    ):
        meta = Metadata(language="uig", script="Latin", direction=direction.upper())
        t = typography_for(meta, translation_id=tid)
        assert (t.lang, t.script, t.direction_override, t.font[0]) == (
            "ug",
            script,
            direction,
            font,
        )
        assert meta.script == "Latin"


def test_overrides_are_scoped_to_translation_id():
    meta = Metadata(language="uig", script="Latin", direction="LTR")
    assert typography_for(meta, translation_id="other-uyghur").script == "Latn"
    assert typography_for(meta, translation_id="other-uyghur").direction_override is None
    assert typography_for(Metadata(language="heb")).direction_override is None
    assert typography_for(Metadata(language="eng")).direction_override is None
