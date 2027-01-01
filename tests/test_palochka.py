# -*- coding: utf-8 -*-
"""Tests for the Chechen palochka normaliser.

In the test sources below, "|" is a placeholder for the lowercase palochka;
``P(...)`` turns it into U+04CF, ``PUP(...)`` into U+04C0.  This keeps the
tests readable and independent of which code point an editor typed.

Run with:  python3 -m pytest tests/ -q
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from palochka import (  # noqa: E402
    PALOCHKA_LOWER as L,
    PALOCHKA_UPPER as U,
    PalochkaNormalizer,
)


def P(s: str) -> str:
    """Lowercase palochka from '|' placeholders."""
    return s.replace("|", L)


def PU(s: str) -> str:
    """Uppercase palochka from '|' placeholders."""
    return s.replace("|", U)


@pytest.fixture(scope="module")
def norm():
    return PalochkaNormalizer()


@pytest.fixture(scope="module")
def norm_lower():
    return PalochkaNormalizer(case="lower")


@pytest.fixture(scope="module")
def norm_keep():
    return PalochkaNormalizer(case="keep")


# ---------------------------------------------------------------------------
# 1. Substitutions inside a word
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "src,expected",
    [
        ("к1ант", P("к|ант")),
        ("кIант", P("к|ант")),
        ("кlант", P("к|ант")),
        ("т1е", P("т|е")),
        ("д1а", P("д|а")),
        ("х1орд", P("х|орд")),
        ("ц1е", P("ц|е")),
        ("ч1ог1а", P("ч|ог|а")),
        ("Зог1урт1е", P("Зог|урт|е")),
        (P("г|урт"), P("г|урт")),
    ],
)
def test_medial(norm_lower, src, expected):
    assert norm_lower(src) == expected


def test_medial_with_latin_homoglyph(norm_lower):
    # A Chechen word typed with a Latin k (WMT explicitly warns about this).
    assert norm_lower("k1ант") == "k" + P("|ант")


# ---------------------------------------------------------------------------
# 2. Word-initial
# ---------------------------------------------------------------------------

def test_initial_mid_sentence(norm):
    assert norm("тхо 1у") == "тхо " + P("|у")
    assert norm("тхо Iу") == "тхо " + P("|у")
    assert norm("тхо 1а") == "тхо " + P("|а")
    assert norm("тхо 1илма") == "тхо " + P("|илма")


def test_initial_sentence_start_is_capitalised(norm):
    assert norm("1у, хьа") == PU("|у") + ", хьа"
    assert norm("Iу, хьа") == PU("|у") + ", хьа"
    assert norm("1аьржа бу") == PU("|аьржа") + " бу"
    assert norm("«1у»") == "«" + PU("|у") + "»"


def test_initial_after_sentence_punctuation(norm):
    assert norm("Аьлла. 1у.") == "Аьлла. " + PU("|у") + "."
    assert norm("Аьлла!\n1у.") == "Аьлла!\n" + PU("|у") + "."


def test_initial_all_caps(norm):
    assert norm("1АЬРЖА") == PU("|АЬРЖА")
    assert norm("МОСТАГ1") == PU("МОСТАГ|")


def test_initial_codes_are_kept(norm):
    # "1А" as a class/code, and list sub-items.
    assert norm("1А") == "1А"
    assert norm("1А)") == "1А)"
    assert norm("1а)") == "1а)"
    assert norm("1а.") == "1а."


# ---------------------------------------------------------------------------
# 3. Word-final (productive endings)
# ---------------------------------------------------------------------------

def test_final_productive_endings(norm):
    # -хӀ, -гӀ and -мӀ are the productive word-final palochka endings.
    assert norm("мостаг1") == P("мостаг|")
    assert norm("Аллах1") == P("Аллах|")
    assert norm("жам1") == P("жам|")


def test_final_glottal_stops_are_restored_by_default(norm):
    assert norm("йо1") == P("йо|")
    assert norm("не1") == P("не|")
    assert norm("маь1") == P("маь|")


def test_final_footnote_is_kept(norm):
    # "гӀурт" + footnote 1 must not become a non-word.
    assert norm("гӀурт1") == norm("гӀурт") + "1"
    assert norm("гӀурт1.") == norm("гӀурт") + "1."


def test_final_at_end_of_text(norm):
    assert norm("мостаг1") == P("мостаг|")


# ---------------------------------------------------------------------------
# 4. Numbers must survive
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "src",
    [
        "1999",
        "1",
        "1,5",
        "1.5",
        "1-2",
        "1-й",
        "1:30",
        "1/2",
        "1%",
        "1 %",
        "№1",
        "1 кг",
        "1кг",
        "1м",
        "1млн",
        "1тыс.",
        "1шт",
        "10-19",
        "в 1999 шарахь",
        "1 500 000",
        "12.05.1999",
        "(1)",
        "1.",
        "1)",
        "1:",
        "1,",
    ],
)
def test_numbers_untouched(norm_keep, src):
    assert norm_keep(src) == src


def test_ordinals_untouched(norm_keep):
    assert norm_keep(P("1-г|а")) == P("1-г|а")
    assert norm_keep(P("21-г|а")) == P("21-г|а")
    assert norm_keep(P("1-2-г|а")) == P("1-2-г|а")


def test_number_in_chechen_sentence(norm):
    src = "1944-чу шарахь 1 500 стаг махках бехира."
    assert norm(src) == src


def test_digit_after_digit_is_kept(norm):
    assert norm("къоларг12-17 де") == "къоларг12-17 де"


# ---------------------------------------------------------------------------
# 5. Roman numerals and Latin text
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "src",
    ["XXI", "XIX", "IV", "VII", "XII—XIV", "I", "II", "III"],
)
def test_roman_numerals(norm, src):
    assert norm(src) == src


def test_roman_numeral_in_chechen_sentence(norm):
    out = norm("IV " + P("б|ешарахь"))
    assert out.startswith("IV ")
    assert "б" + L + "ешарахь" in out


def test_roman_numeral_with_ordinal_suffix(norm):
    assert norm(P("I-г|а")) == P("I-г|а")
    # Glued suffix without a hyphen must not produce "|г|а".
    assert norm(P("Iг|а")) == P("Iг|а")


@pytest.mark.parametrize(
    "src",
    ["Internet", "I think", "level", "l", "mail", "Wikipedia", "I", "lorem ipsum"],
)
def test_latin_untouched(norm, src):
    assert norm(src) == src


def test_latin_word_near_cyrillic(norm):
    # A Latin word next to Chechen text must not be touched.
    assert norm("Internet чохь") == "Internet чохь"
    assert norm("Windows а, Linux а") == "Windows а, Linux а"


# ---------------------------------------------------------------------------
# 6. Case handling
# ---------------------------------------------------------------------------

def test_sentence_initial_palochka_is_uppercase(norm):
    assert norm(P("|у")) == U + "у"
    assert norm("тхо " + P("|у")) == "тхо " + L + "у"
    # A word made of palochka + one uppercase letter is an all-caps word.
    assert norm("тхо " + P("|У")) == "тхо " + U + "У"


def test_all_caps_word(norm):
    assert norm(P("К|АНТ")) == "К" + U + "АНТ"
    assert norm(P("к|ант")) == "к" + L + "ант"
    assert norm(P("К|ант")) == "К" + L + "ант"


def test_case_lower():
    n = PalochkaNormalizer(case="lower")
    assert n(P("|у")) == L + "у"
    assert n(P("К|АНТ")) == "К" + L + "АНТ"
    assert n("тхо " + P("|У")) == "тхо " + L + "У"


def test_case_upper():
    n = PalochkaNormalizer(case="upper")
    assert n(P("к|ант")) == "к" + U + "ант"
    assert n(P("|у")) == U + "у"


def test_case_keep_does_not_touch_existing_palochka():
    n = PalochkaNormalizer(case="keep")
    # Existing uppercase palochka stays as typed...
    assert n("б" + U + "ешо") == "б" + U + "ешо"
    # ...but a substitution still gets a sensible case.
    assert n("тхо 1у") == "тхо " + L + "у"


def test_existing_palochka_case_is_normalised(norm):
    # Wikipedia-style "all uppercase palochka" is fixed mid-word.
    assert norm("б" + U + "ешо") == "б" + L + "ешо"
    assert norm("Б" + U + "ешо") == "Б" + L + "ешо"


# ---------------------------------------------------------------------------
# 7. Report and invariants
# ---------------------------------------------------------------------------

def test_report_records_changes():
    text = "к1ант 1999 шарахь"
    out, changes = PalochkaNormalizer(case="lower").normalize_with_report(text)
    assert out == P("к|ант") + " 1999 шарахь"
    assert len(changes) == 1
    c = changes[0]
    assert c.old == "1" and c.new == L and c.index == 1
    assert c.reason == "medial"
    assert c.word == P("к|ант")


def test_length_is_preserved(norm):
    for text in ["к1ант 1у 1999", "Iу, хьа!", "мостаг1", P("1-г|а")]:
        assert len(norm(text)) == len(text)


def test_idempotent(norm):
    for text in [
        "к1ант 1у 1999 шарахь 1,5 км",
        "Iу, хьа. Мостаг1 в1еш ву.",
        "XXI " + P("б|ешо"),
        "1А)",
    ]:
        once = norm(text)
        assert norm(once) == once


def test_empty_and_plain(norm):
    assert norm("") == ""
    assert norm(P("г|урт")) == P("г|урт")
    assert norm("Hello, world! 123") == "Hello, world! 123"


# ---------------------------------------------------------------------------
# 8. OCR characters and restricted alphabets
# ---------------------------------------------------------------------------

def test_pipe_is_enabled_by_default(norm):
    assert norm("к|ант") == P("к|ант")
    assert norm("|у") == PU("|у")
    basic = PalochkaNormalizer(book_ocr=False)
    assert basic("к|ант |у") == "к|ант |у"


def test_pipe_can_be_enabled():
    n = PalochkaNormalizer(confusables={"1", "I", "l", "|"})
    assert n("к|ант") == P("к|ант")


def test_pipe_word_edges_with_extended():
    n = PalochkaNormalizer(confusables={"1", "I", "l", "|"})
    # Word-initial before a vowel: "|у" -> "ӏу" (capitalised at sentence start).
    assert n("тхо |у") == "тхо " + P("|у")
    assert n("|у, хьа") == PU("|у") + ", хьа"
    assert n("тхо |овхой") == "тхо " + P("|овхой")
    # Word-final productive endings -хӀ, -гӀ, -мӀ.
    assert n("мостаг|") == P("мостаг|")
    assert n("книгах|") == P("книгах|")
    # Conservative cases stay untouched.
    assert n("|б") == "|б"
    assert n("моста|") == "моста|"
    assert n("|") == "|"
    # A table separator between digits is numeric context, not a palochka.
    assert n("1|2") == "1|2"


def test_cyrillic_i_in_chechen_and_ukrainian(norm):
    assert norm("кІант") == "кӏант"
    assert norm("КІАНТ ЙОІ ІУМАР") == "КӀАНТ ЙОӀ ӀУМАР"
    assert norm("МІСТО") == "МІСТО"
    assert norm("Іван і Марія з КИЇВСЬКОЇ ОБЛАСТІ") == "Іван і Марія з КИЇВСЬКОЇ ОБЛАСТІ"
    assert PalochkaNormalizer(confusables={"1", "I", "l"})("кІант") == "кІант"


def test_cyrillic_ukrainian_i_can_be_enabled():
    n = PalochkaNormalizer(confusables={"1", "I", "l", "\u0406", "\u0456"})
    assert n("к\u0406ант") == P("к|ант")


# ---------------------------------------------------------------------------
# 9. A realistic mixed paragraph
# ---------------------------------------------------------------------------

def test_realistic_paragraph():
    n = PalochkaNormalizer(case="preserve")
    src = (
        "1944-чу шарахь 1овхой махках бехира. "
        "Цхьацца 1аьржачу деношкахь 1 500 стаг х1аллакьхира, "
        "ткъа 21-гӀа сурт т1ехь — мостаг1."
    )
    expected = (
        "1944-чу шарахь " + P("|овхой") + " махках бехира. "
        "Цхьацца " + P("|аьржачу") + " деношкахь 1 500 стаг "
        + P("х|аллакьхира") + ", "
        "ткъа " + P("21-г|а") + " сурт " + P("т|ехь") + " — " + P("мостаг|") + "."
    )
    assert n(src) == expected


# ---------------------------------------------------------------------------
# 10. Fuzz: length and idempotence must hold for arbitrary input
# ---------------------------------------------------------------------------

def test_fuzz_invariants(norm):
    import random

    rng = random.Random(0)
    alphabet = (
        "абвгдежзийклмнопрстуфхцчшщъыьэюяЁё"
        "ABIKLMNXYZ"
        "0123456789"
        " .,;:!?-—()«»\n\t"
        + L + U + "|l"
    )
    for _ in range(1000):
        s = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 80)))
        # Include long look-alike runs, rare in the random alphabet.
        if rng.random() < 0.2:
            at = rng.randint(0, len(s))
            run = rng.choice("lI" + L + U + "|") * rng.randint(9, 30)
            s = s[:at] + run + s[at:]
        out = norm(s)
        assert len(out) == len(s)
        assert norm(out) == out


# ---------------------------------------------------------------------------
# 11. An ambiguous run must not trigger a cascade of substitutions
# ---------------------------------------------------------------------------

def test_long_run_of_lookalikes_converges(norm):
    text = "а" + "l" * 20
    out = norm(text)
    assert out == text
    assert norm(out) == out


def test_report_covers_long_run():
    n = PalochkaNormalizer()
    text = "а" + "l" * 20
    out, changes = n.normalize_with_report(text)
    assert out == text
    assert changes == []


def test_long_run_with_extended_confusables():
    n = PalochkaNormalizer(confusables={"1", "I", "l", "\u0131"})
    text = "а" + "\u0131" * 15
    out = n(text)
    assert out == text
    assert n(out) == out
