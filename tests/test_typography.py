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
    assert (sc.lang, sc.cjk, sc.hyphenate, sc.joiner) == ("zh", True, False, "")
    assert sc.font[0] == "Noto Serif CJK SC" and tc.font[0] == "Noto Serif CJK TC"
    assert (
        ty(language="cmn", script="Han (Traditional variant)").font[0]
        == "Noto Serif CJK TC"
    )
    assert ty(language="jpn").font[0] == "Noto Serif CJK JP"


def test_direction_and_region_come_from_metadata():
    t = ty(language="arb", direction="RTL", country="EG")
    assert (t.dir, t.region) == ("rtl", "eg") and ty(language="eng").dir == "ltr"


def test_script_profiles_and_direction():
    cases = [
        ("grc", "Grek", "Gentium Plus", "ltr"),
        ("hbo", "Hebr", "Noto Serif Hebrew", "rtl"),
        ("heb", "Hebr", "Noto Serif Hebrew", "rtl"),
        ("arb", "Arab", "Amiri", "rtl"),
        ("pes", "Arab", "Amiri", "rtl"),
        ("urd", "Arab", "Amiri", "rtl"),
        ("hin", "Deva", "Noto Serif Devanagari", "ltr"),
        ("mar", "Deva", "Noto Serif Devanagari", "ltr"),
        ("nep", "Deva", "Noto Serif Devanagari", "ltr"),
        ("ben", "Beng", "Noto Serif Bengali", "ltr"),
        ("tam", "Taml", "Noto Serif Tamil", "ltr"),
        ("tel", "Telu", "Noto Serif Telugu", "ltr"),
        ("mal", "Mlym", "Noto Serif Malayalam", "ltr"),
        ("kan", "Knda", "Noto Serif Kannada", "ltr"),
        ("tha", "Thai", "Noto Serif Thai", "ltr"),
        ("lao", "Laoo", "Noto Serif Lao", "ltr"),
        ("khm", "Khmr", "Noto Serif Khmer", "ltr"),
        ("mya", "Mymr", "Noto Serif Myanmar", "ltr"),
        ("amh", "Ethi", "Noto Serif Ethiopic", "ltr"),
        ("tir", "Ethi", "Noto Serif Ethiopic", "ltr"),
        ("hye", "Armn", "Noto Serif Armenian", "ltr"),
        ("kat", "Geor", "Noto Serif Georgian", "ltr"),
        ("vie", "Latn", "Gentium Plus", "ltr"),
        ("yor", "Latn", "Gentium Plus", "ltr"),
        ("rus", "Cyrl", "Libertinus Serif", "ltr"),
        ("eng", "Latn", "Libertinus Serif", "ltr"),
        ("fra", "Latn", "Libertinus Serif", "ltr"),
        ("spa", "Latn", "Libertinus Serif", "ltr"),
        ("por", "Latn", "Libertinus Serif", "ltr"),
        ("deu", "Latn", "Libertinus Serif", "ltr"),
        ("swa", "Latn", "Libertinus Serif", "ltr"),
        ("ind", "Latn", "Libertinus Serif", "ltr"),
    ]
    for lang, script, font, direction in cases:
        t = ty(language=lang)
        assert (t.script, t.font[0], t.dir) == (script, font, direction), lang


def test_explicit_script_and_direction_take_precedence():
    assert ty(language="srp", script="Latin").script == "Latn"
    assert ty(language="srp", script="Cyrl").script == "Cyrl"
    assert ty(language="pan", script="Gurmukhi").font[0] == "Noto Serif Gurmukhi"
    assert ty(language="pan", script="Arabic").dir == "rtl"
    assert ty(language="heb", direction="LTR").dir == "ltr"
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
    assert not ty(language="hin").hyphenate
    assert not ty(language=None).hyphenate
    assert ty(language="srp").script is None
    assert ty(language="eng", script="unrecognized").script is None
    assert ty(language="eng").size_scale == 1
