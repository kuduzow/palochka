"""Minimal reproductions of book OCR and controls with the same glyphs."""

import itertools
import json
import random

import pytest

from palochka import (
    DEFAULT_CONFUSABLES,
    EXTENDED_CONFUSABLES,
    PALOCHKA_CHARS,
    PalochkaNormalizer,
    main,
    normalize_palochka,
    normalize_with_report,
)


EXTENDED = DEFAULT_CONFUSABLES | EXTENDED_CONFUSABLES


@pytest.mark.parametrize("raw, expected", [
    ("йо1, не1. Маь1-маь11ехь", "йоӏ, неӏ. Маьӏ-маьӏӏехь"),
    ("Ца1 ю.", "Цаӏ ю."),
    ("Та1-\nзар", "Таӏ-\nзар"),
    ("к1-\nант", "кӏ-\nант"),
    ("к1\u00ad\r\nант", "кӏ\u00ad\r\nант"),
    ("йо1¹", "йоӏ¹"),
    ("Ӏа1, 1а1", "Ӏаӏ, ӏаӏ"),
    ("дог1-дог1учу", "догӏ-догӏучу"),
    ("г1-г1!", "гӏ-гӏ!"),
    ("ч1, 1)", "чӏ, ӏ)"),
    ("т1еч1аг1-", "тӏечӏагӏ-"),
    ("(къ, к1, п1, т1, х1, хь, ц1, ч1, 1)", "(къ, кӏ, пӏ, тӏ, хӏ, хь, цӏ, чӏ, ӏ)"),
    ("Элп 1.", "Элп ӏ."),
    ("элп I.", "элп ӏ."),
    ("маь1. 61аьргаш", "маьӏ. 6ӏаьргаш"),
    ("51егіаго", "5ӏегӏаго"),
    ("х1[усам", "хӏ[усам"),
    ("т1етаь1 ина", "тӏетаьӏ ина"),  # partial OCR, do not add a second letter
    ("и д1. кх.", "и дӏ. кх."),
    ("и.д1.кх.", "и.дӏ.кх."),
    ("ма 1а.", "ма ӏа."),
    ("тхо 1а.", "тхо ӏа."),
    ("йо1, 1а.", "йоӏ, ӏа."),
    ("д. 1илма", "д. Ӏилма"),
    ("1аьржа, 1у", "Ӏаьржа, ӏу"),
    ("1г1а 21-г1а", "1гӏа 21-гӏа"),
    ("к\u03011ант, не\u03011", "к\u0301ӏант, не\u0301ӏ"),
    ("к1\u00adант", "кӏ\u00adант"),
    ("к\u200b1ант", "к\u200bӏант"),
    ("Г 1 а р б а ш", "Г ӏ а р б а ш"),
    ("1 е л а.", "Ӏ е л а."),
    ("К I А Н Т", "К Ӏ А Н Т"),
    ("— 1у, хьа!", "— Ӏу, хьа!"),
    ("«Сан!» — Iу.", "«Сан!» — Ӏу."),
    ("\ufeff«\xa01у»", "\ufeff«\xa0Ӏу»"),
    ("Со 1умар, Ӏимран, Iусман.", "Со Ӏумар, Ӏимран, Ӏусман."),
    ("со Ӏуьйранна", "со Ӏуьйранна"),
    ("к1арула-\n1аьржа", "кӏарула-\nӏаьржа"),
    ("к1арула-\r\n1аьржа", "кӏарула-\r\nӏаьржа"),
    ("Iа, Iaш, laш, Iéдал", "Ӏа, ӏaш, ӏaш, ӏéдал"),
    ("XIара ХIара xIopaн", "Xӏара Хӏара xӏopaн"),
    ("k1aнт xloаш гlo дōг1а", "kӏaнт xӏoаш гӏo дōгӏа"),
    ("ХIХ. Iг1а Iчу ХХIгIа", "ХIХ. Iгӏа Iчу ХХIгӏа"),
    ("XXIг1а VIгIа XVIг1ачу", "XXIгӏа VIгӏа XVIгӏачу"),
])
def test_context(raw, expected):
    result, changes = normalize_with_report(raw, book_ocr=True)
    assert result == expected == normalize_palochka(raw, book_ocr=True)
    assert normalize_with_report(result, book_ocr=True) == (result, [])
    assert len(raw) == len(result)
    assert [(c.index, c.old, c.new) for c in changes] == [
        (i, x, y) for i, (x, y) in enumerate(zip(raw, result)) if x != y
    ]


@pytest.mark.parametrize("stem, ending", [
    ("маь", "ехь"), ("тӏетаь", "ина"), ("Та", "ийна"), ("йо", "ий"),
    ("не", "аргара"), ("Ӏа", "алц"), ("садо", "уш"),
])
def test_doubled_marks_strong_candidates(stem, ending):
    norm = PalochkaNormalizer(book_ocr=True)
    for x, y in itertools.product((EXTENDED | PALOCHKA_CHARS) - {"i"}, repeat=2):
        dirty = stem + x + y + ending
        clean = stem + "ӏӏ" + ending
        assert norm(dirty) == clean
        assert norm(clean) == clean


@pytest.mark.parametrize("raw", [
    "1а. Пункт", "1а) слово", "см. 1а", "кв. 1а", "1А", "дом 1а",
    "Заголовок\n  1а. Пункт", "Пример 1а.", "Упр. 1а",
    "пункт 1а.", "№ 1а", "рис.\xa01а", "№\u202f1а", "§ 1а",
    "1 кг", "1кг", "1м", "1А)", "1я", "1ое", "1-й", "1,1а", "1/1а",
    "11а", "11кг", "15:11", "11:00", "ст. 11а", "1–2", "а1.5",
    "А1Б", "М1А", "А1-Б2", "А11Б", "к11ант", "к1-2", "к1-й",
    "А1Б2", "1А1", "№ 1а1", "А1, Б1, В1", "1а класс",
    "61а", "61кг", "51ег", "51а", "61-я", "61.1а", "6І", "№ 61аьрг",
    "1евро", "1этаж", "1января", "1октября", "1ед.",
    "кх, 1,5 кг", "хь, 1-2", "кх, 1 кг", "къ, 1 января", "кх, 1-гӏа",
    "П1хи", "ЗІ-чу", "Х1Х", "ХlХ", "стаг1-го",
    "Р1", "М1", "х1", "дом1", "лист1", "многих1", "флаг1",
    "ХIХ", "ХІХ.", "ХХI-чу", "ІУ.", "УІ.", "ХIX", "XXІ", "Iчу", "IIгӏа",
    "май 1 2000", "1 2 3 4", "1 а б в", "1 а", "I а", "I. Глава",
    "APIключ", "тестIntel", "Intelвнутри", "emailадрес", "mailпочта",
    "Internet", "Signal", "Wikipedia", "k1ant", "Hello, world!",
    "книга¹", "1|2", "мини|Попан", "|Имя|Автор|", "слово|слово",
])
def test_numbers_codes_latin_and_tables(raw):
    norm = PalochkaNormalizer(case="keep", book_ocr=True)
    assert norm.normalize_with_report(raw) == (raw, [])


@pytest.mark.parametrize("one", "1１١۱")
def test_decimal_ones_are_equivalent(one):
    norm = PalochkaNormalizer(book_ocr=True)
    for pattern in ["№{}а", "№ {}а", "{}кг", "{}А", "{}а)", "{}мл", "٣{}а",
                    "５{}а", "к{}٢", "к{}-٢", "₹{}кг", "€{}а", "дом{}"]:
        value = pattern.format(one)
        assert norm.normalize_with_report(value) == (value, [])
    assert norm(f"к{one}ант не{one} {one}у") == "кӏант неӏ ӏу"


@pytest.mark.parametrize("raw, expected", [
    ("6Іаьрг", "6ӏаьрг"),
    ("6Іарах", "6ӏарах"),
    ("чі0-", "чӏ0-"),
    ("1Іом", "1ӏом"),
    ("Інйр", "Ӏнйр"),
    ("Інн", "Ӏнн"),
    ("не|арш", "неӏарш"),
    ("та|зар", "таӏзар"),
    ("х|, ч|, |", "хӏ, чӏ, ӏ"),
    ("г|, тι, пІ, ǀ", "гӏ, тӏ, пӏ, ӏ"),
])
def test_book_ocr(raw, expected):
    norm = PalochkaNormalizer(book_ocr=True)
    assert norm(raw) == norm(expected) == expected
    # An OCR error next to the palochka is outside the scope of a substitution.
    for a, b in zip(raw, expected):
        assert a == b or (a in EXTENDED and b in PALOCHKA_CHARS)


def test_default_and_custom_alphabets():
    assert normalize_palochka("к１ант кІант к|ант") == "кӏант кӏант кӏант"
    assert normalize_palochka("к１ант кІант к|ант", book_ocr=False) == "к１ант кӏант к|ант"
    assert normalize_palochka("к1ант не1 кIант", confusables={"I"}) == "к1ант не1 кӏант"
    assert normalize_palochka("к!ант", confusables={"!"}) == "кӏант"


def test_report_with_stress_and_mixed_scripts():
    raw = "№ 1а, k\u03011ант, Iг1а, маь1Iе"
    output, changes = normalize_with_report(raw)
    assert output == "№ 1а, k\u0301ӏант, Iгӏа, маьӏӏе"
    assert [c.word for c in changes] == ["k\u0301ӏант", "Iгӏа", "маьӏӏе", "маьӏӏе"]
    assert [c.reason for c in changes[-2:]] == ["intervocalic-double", "intervocalic-double"]
    assert [c.index for c in changes] == [i for i, c in enumerate(output) if c == "ӏ"]


@pytest.mark.parametrize("case", ["keep-initial", "preserve", "lower", "upper", "keep"])
def test_report_and_idempotence_across_profiles(case):
    rng = random.Random(31)
    for options in ({}, {"book_ocr": False}, {"book_ocr": False, "confusables": EXTENDED}):
        norm = PalochkaNormalizer(case=case, **options)
        alphabet = "КХХаьантяІI1lаУеХ- .)\n!—|\u0301\u00ad2V5xjiӏӀ"
        for _ in range(300):
            raw = "".join(rng.choices(alphabet, k=50))
            clean, report = norm.normalize_with_report(raw)
            assert norm(raw) == clean
            assert len(raw) == len(clean)
            assert norm.normalize_with_report(clean) == (clean, [])
            assert [c.index for c in report] == [
                i for i, (a, b) in enumerate(zip(raw, clean)) if a != b
            ]
            for change in report:
                assert change.old in norm.confusables
                assert change.new in PALOCHKA_CHARS
                if case == "keep":
                    assert change.old not in PALOCHKA_CHARS


def test_file_and_cli_preserve_offsets(tmp_path):
    src = tmp_path / "source.txt"
    dst = tmp_path / "clean.txt"
    report = tmp_path / "edits.jsonl"
    text = "№１а\r\nК1АНТ\r\nмаьIIе, не1"
    clean = "№１а\r\nКӀАНТ\r\nмаьӏӏе, неӏ"
    src.write_bytes(text.encode())
    assert PalochkaNormalizer().normalize_file(src, dst) == clean
    assert dst.read_bytes() == clean.encode()
    assert main([str(src), "-o", str(dst), "--report", str(report)]) == 0
    assert dst.read_bytes() == clean.encode()
    edits = [json.loads(s) for s in report.read_text(encoding="utf8").splitlines()]
    assert [e["index"] for e in edits] == [i for i, ch in enumerate(clean) if ch in "Ӏӏ"]


@pytest.mark.parametrize("flags, expected", [
    ([], "йоӏ, неӏ, маьӏ. кӏант"),
    (["--book-ocr"], "йоӏ, неӏ, маьӏ. кӏант"),
    (["--no-book-ocr"], "йоӏ, неӏ, маь1. к|ант"),
    (["--no-book-ocr", "--extended"], "йоӏ, неӏ, маь1. кӏант"),
    (["--language", "mixed"], "йо1, не1, маь1. к|ант"),
])
def test_cli_profile_selection(tmp_path, flags, expected):
    src, dst = tmp_path / "in", tmp_path / "out"
    src.write_text("йо1, не1, маь1. к|ант", encoding="utf-8")
    assert main([*flags, str(src), "-o", str(dst)]) == 0
    assert dst.read_text(encoding="utf-8") == expected


@pytest.mark.parametrize("raw, expected", [
    ("йо1", "йоӏ"),
    ("не1", "неӏ"),
    ("маь1", "маьӏ"),
    ("ца1 ю.", "цаӏ ю."),
    ("ма 1а.", "ма ӏа."),
    ("61аьрг", "6ӏаьрг"),
])
def test_chechen_defaults_and_opt_out(raw, expected):
    assert normalize_palochka(raw) == normalize_palochka(raw, book_ocr=True) == expected
    assert normalize_with_report(raw)[0] == expected
    assert normalize_palochka(raw, book_ocr=False) == raw
    assert normalize_palochka(raw, confusables=EXTENDED, book_ocr=False) == raw
    for language in ("mixed", "uk", "und"):
        assert normalize_with_report(raw, book_ocr=True, language=language) == (raw, [])


@pytest.mark.parametrize("raw, expected", [
    ("Элп 1.", "Элп ӏ."),
    ("Г 1 а р б а ш", "Г ӏ а р б а ш"),
    ("к1-\r\nант", "кӏ-\r\nант"),
    ("к1\u00adант", "кӏ\u00adант"),
    ("к\u200b1ант", "к\u200bӏант"),
    ("ХХIгIа ХIара", "ХХIгӏа Хӏара"),
    ("тайп1-тайпана", "тайп1-тайпана"),
    ("кест1-кеста", "кест1-кеста"),
    ("П1хи", "П1хи"),
])
def test_shared_rules(raw, expected):
    assert normalize_palochka(raw) == normalize_palochka(raw, book_ocr=False) == expected


def test_neighbouring_tokens_do_not_trigger_a_second_pass():
    norm = PalochkaNormalizer(book_ocr=True)
    result = norm("дела1,\u200b1а.")
    assert norm.normalize_with_report(result) == (result, [])


def test_book_profile_respects_language_and_technical_boundaries():
    source = "ма 1а. к1ант https://тест.рф/к1ант к1ант@почта.рф"
    mixed = "ма 1а. кӏант https://тест.рф/к1ант к1ант@почта.рф"
    assert normalize_palochka(source, book_ocr=True, language="mixed") == mixed
    assert normalize_palochka(source, book_ocr=True, language="ru") == source
    assert normalize_palochka(source, book_ocr=True, language="che") == mixed.replace("1а.", "ӏа.")


@pytest.mark.parametrize("language", ["ce", "CHE", "ce-RU"])
def test_chechen_tags_enable_ocr(language):
    norm = PalochkaNormalizer(language=language)
    assert norm.confusables == DEFAULT_CONFUSABLES | PALOCHKA_CHARS
    assert norm("йо1, не1, маь1. к|ант") == "йоӏ, неӏ, маьӏ. кӏант"
