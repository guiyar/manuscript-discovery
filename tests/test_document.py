import re
from contextlib import closing

import pytest

from conftest import EN, dbl, make_zip, usfx

from manuscript_discovery.document import (
    Request,
    SelectionError,
    build_document,
    reference,
)
from manuscript_discovery.ingest import ingest_paths
from manuscript_discovery.library import Library


def build(lib, translations=("eng-kjv2006",), book="EPH", c1=1, **kw):
    return build_document(lib, Request(list(translations), book, c1, **kw), 1000)


def blocks(doc, i=0):
    return doc.sections[i].blocks


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ((1, 1, 1, 4), "Ephesians 1"),
        ((1, 2, 1, 3), "Ephesians 1:2–3"),
        ((1, 2, 1, 2), "Ephesians 1:2"),
        ((1, 3, 2, 2), "Ephesians 1:3–2:2"),
        ((1, 1, 2, 3), "Ephesians 1–2"),
    ],
)
def test_reference_title(args, expected):
    assert reference("Ephesians", *args, last_verse=lambda c: [4, 3][c - 1]) == expected


def test_title_uses_the_translations_own_book_name(lib):
    assert build(lib, ("grctr",), c1=1).title == "Ἐφεσίους 1"


def test_default_is_continuous_prose(lib):
    b = blocks(build(lib, c1=1, v1=1, c2=2, v2=3))
    assert [x["type"] for x in b] == ["prose"]
    assert b[0]["text"] == (
        "Paul, an apostle of Jesus Christ Grace be to you Blessed be the God According as he "
        "hath chosen us And you hath he quickened Wherein in time past ye walked"
    )


def test_paragraph_toggle_on_follows_the_sources_own_breaks(lib):
    b = blocks(build(lib, c1=1, v1=1, c2=2, v2=3, paragraphs=True))
    assert (
        [x["text"] for x in b]
        == [
            "Paul, an apostle of Jesus Christ Grace be to you",  # verses 1-2: one source paragraph
            "Blessed be the God According as he hath chosen us",  # verses 3-4: another
            "And you hath he quickened",
            "Wherein in time past ye walked",
        ]
    )


def test_poetry_lines_keep_levels_without_stanza_gaps(lib):
    b = blocks(build(lib, book="PSA", c1=23, v1=1, v2=3))
    assert [x["type"] for x in b] == [
        "poetry",
        "prose",
    ]  # <b/> adds no gap; prose resumes after
    assert b[0]["lines"] == [
        {"level": 1, "text": "The LORD is my shepherd;"},
        {"level": 2, "text": "I shall not want."},
        {"level": 1, "text": "He maketh me to lie down"},
    ]


def test_poetry_toggle_off_turns_lines_into_prose(lib):
    b = blocks(build(lib, book="PSA", c1=23, poetry=False, paragraphs=True))
    assert [x["type"] for x in b] == ["prose", "prose"]
    assert (
        b[0]["text"]
        == "The LORD is my shepherd; I shall not want. He maketh me to lie down"
    )
    assert (
        len(blocks(build(lib, book="PSA", c1=23, poetry=False))) == 1
    )  # default: all one flow


def test_both_toggles_off_gives_one_continuous_block(lib):
    assert (
        len(blocks(build(lib, book="PSA", c1=23, paragraphs=False, poetry=False))) == 1
    )


def test_poetry_stays_lines_even_when_paragraphs_are_off(lib):
    b = blocks(build(lib, book="PSA", c1=23))
    assert [x["type"] for x in b] == ["poetry", "prose"]


def test_plain_text_has_a_title_but_no_numbers(lib):
    doc = build(lib, c1=1, v1=2, c2=2, v2=1, colophon=False)
    first, *rest = doc.plain_text().splitlines()
    assert first == "Ephesians 1:2–2:1" and not re.search(r"\d", "\n".join(rest))


def test_colophon_has_licence_notice_and_copyright_for_each_text(lib):
    doc = build(lib, ("eng-kjv2006", "grctr"), c1=1)
    kjv, tr = (t["colophon"] for t in doc.typst_data()["texts"])
    assert kjv["notice"] == "Public Domain" and kjv["abbreviation"] == "KJV"
    assert kjv["statement"][-1] == "Courtesy of Crosswire & eBible."
    assert tr["name"] == "Greek Textus Receptus" and tr["statement"] == []
    text = doc.plain_text()
    assert text.count("Public Domain") == 2 and "King James Version (KJV)" in text
    assert all(
        t["colophon"] is None
        for t in build(lib, c1=1, colophon=False).typst_data()["texts"]
    )


def test_no_metadata_means_no_colophon_not_an_error(lib):
    assert build(lib, ("nometa",), c1=1).typst_data()["texts"][0]["colophon"] is None


def test_parallel_headings_use_abbreviations(lib):
    data = build(lib, ("grctr", "eng-kjv2006"), c1=1).typst_data()
    assert [t["heading"] for t in data["texts"]] == ["TR", "KJV"]
    assert build(lib, c1=1).typst_data()["texts"][0]["heading"] is None


def test_cjk_text_gets_no_inserted_spaces(lib):
    b = blocks(build(lib, ("cmn2006",), c1=1, v1=1, v2=2))
    assert b[0]["text"] == "藉着神旨意作基督耶稣使徒的保罗，愿恩惠、平安归与你们。"


# --- the chosen range is never silently changed -------------------------------------------


def err(lib, translations=("eng-kjv2006",), **kw):
    with pytest.raises(SelectionError) as e:
        build(lib, translations, **kw)
    return e.value


def test_translation_too_short_for_the_range_is_named_in_the_error(lib):
    e = err(lib, ("tiny",), c1=2)  # tiny has no chapter 2
    assert (
        e.status == 422
        and e.message == "Tiny Version has 1 chapters of Ephesians, not 2"
    )
    e = err(lib, ("eng-kjv2006",), c1=1, v2=9)
    assert e.message == "King James Version: Ephesians 1 has 4 verses, not 9"


def test_every_translation_in_a_parallel_pair_is_checked(lib):
    assert "Tiny Version" in err(lib, ("eng-kjv2006", "tiny"), c1=1, c2=2).message


def test_missing_book_unknown_translation_and_reversed_range(lib):
    assert (
        err(lib, ("tiny",), book="GEN", c1=1).message
        == "Tiny Version does not contain Genesis"
    )
    assert err(lib, ("nope",), c1=1).status == 404
    assert err(lib, c1=2, v1=2, c2=1, v2=1).status == 422


def test_size_limit(lib):
    with pytest.raises(SelectionError, match="too large"):
        build_document(lib, Request(["eng-kjv2006"], "EPH", 1, c2=2), max_verses=3)


# --- preview truncation ----------------------------------------------------------------------


def test_truncation_cuts_inside_a_block_at_a_word_boundary(lib):
    doc = build(lib, c1=1, c2=2)  # default: one continuous block
    full = doc.sections[0].blocks[0]["text"]
    cut = doc.truncated(30)
    text = cut.sections[0].blocks[0]["text"]
    assert full.startswith(text) and 0 < len(text) <= 30 and full[len(text)] == " "
    assert cut.sections[0].cut and not cut.complete
    assert (
        doc.truncated(10_000).complete
        and doc.truncated(10_000).sections[0].blocks == doc.sections[0].blocks
    )


def test_truncation_stops_poetry_at_a_line_boundary(lib):
    doc = build(lib, book="PSA", c1=23, v2=2).truncated(10)
    assert len(doc.sections[0].blocks[0]["lines"]) == 1 and not doc.complete


def test_a_cut_text_gets_no_colophon_but_a_whole_one_keeps_it(lib):
    doc = build(lib, ("eng-kjv2006", "grctr"), c1=1, c2=2)
    assert [t["colophon"] is None for t in doc.truncated(1).typst_data()["texts"]] == [
        True,
        True,
    ]
    assert (
        doc.truncated(10_000).typst_data()["texts"][0]["colophon"]["notice"]
        == "Public Domain"
    )
    assert (
        doc.typst_data()["texts"][0]["colophon"] is not None
    )  # the original is untouched


def test_preview_size_estimate_scales_with_the_layout(lib):
    base = build(lib, c1=1).preview_chars(6)
    assert (
        build(lib, c1=1, notes=False).preview_chars(6) > base
    )  # no notes: more text per page
    assert build(lib, c1=1, size=16.0).preview_chars(6) < base  # bigger type: less
    assert build(lib, c1=1, paper="a5").preview_chars(6) < base
    assert (
        build(lib, ("eng-kjv2006", "grctr"), c1=1).preview_chars(6) < base
    )  # narrower columns


# --- line spacing and line numbers -------------------------------------------------------------


def test_line_spacing_choices_and_notes_switch(lib):
    def lead(**kw):
        return build(lib, c1=1, **kw).typst_data()["leading"]

    assert lead() == lead(line_spacing="1.5") == 1.15
    assert lead(line_spacing="2") == 1.75 > lead()
    assert (
        lead(notes=False, line_spacing="2") == 0.68
    )  # the choice belongs to "space for notes"


def test_only_the_first_text_is_line_numbered(lib):
    single = build(lib, c1=1).typst_data()["texts"]
    pair = build(lib, ("cmn2006", "eng-kjv2006"), c1=1).typst_data()["texts"]
    assert [t["numbered"] for t in single] == [True] and [
        t["numbered"] for t in pair
    ] == [True, False]
    off = build(lib, ("cmn2006", "eng-kjv2006"), c1=1, line_numbers=False).typst_data()[
        "texts"
    ]
    assert [t["numbered"] for t in off] == [False, False]


def test_each_text_is_cut_for_the_preview_by_its_own_density(lib):
    doc = build(lib, ("eng-kjv2006", "cmn2006"), c1=1, c2=2).truncated(40)
    en, zh = (s.blocks[0]["text"] for s in doc.sections)
    assert len(zh) <= 16 < len(en) <= 40  # full-width characters fill a page sooner


def test_parallel_typography_profiles_are_serialized_independently(lib):
    greek, latin = build(lib, ("grctr", "eng-kjv2006")).typst_data()["texts"]
    assert greek["lang"] == "el" and greek["font"][0] == "Gentium"
    assert latin["lang"] == "en" and latin["font"][0] == "Libertinus Serif"
    assert all(
        not {"dir", "script", "hyphenate"}.intersection(t) for t in (greek, latin)
    )
    assert greek["extra_leading"] > latin["extra_leading"]
    assert greek["size_scale"] == latin["size_scale"] == 1



def test_uyghur_overrides_apply_after_ingestion_and_per_parallel_column(tmp_path):
    source = tmp_path / "sources"
    source.mkdir()
    for tid, direction, sample in (
        ("uiglat", "LTR", "Uyghur tili"),
        ("uigcyr", "LTR", "Уйғур тили"),
        ("uigara", "RTL", "ئۇيغۇر تىلى"),
    ):
        make_zip(
            source,
            tid,
            usfx("uig", {**EN, "1": sample}),
            dbl(tid, tid, "uig", "Uyghur", "Latin", direction, "CN", "Test"),
            None,
        )
    db = tmp_path / "library.sqlite"
    assert ingest_paths([source], db)[:2] == (3, 0)
    with closing(Library(db)) as library:
        for left, right in (("uiglat", "uigara"), ("uigcyr", "uigara")):
            doc = build(library, (left, right), v2=1)
            first, second = doc.typst_data()["texts"]
            assert first["lang"] == second["lang"] == "ug"
            assert (first["dir"], second["dir"]) == ("ltr", "rtl")
            assert first["font"][0] == "Libertinus Serif"
            assert second["font"][0] == "Amiri"
            assert first["blocks"][0]["text"] == (
                "Uyghur tili" if left == "uiglat" else "Уйғур тили"
            )
            assert second["blocks"][0]["text"] == "ئۇيغۇر تىلى"
            assert all("script" not in t and "hyphenate" not in t for t in (first, second))
            assert library.get(left).meta.script == library.get(right).meta.script == "Latin"
