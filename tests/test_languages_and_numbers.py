"""Regression cases for multilingual inputs, numbers and report weights."""
import json

import pytest

from palochka import (
    DEFAULT_CONFUSABLES, EXTENDED_CONFUSABLES, PalochkaNormalizer,
    main, normalize_palochka, normalize_with_report,
)

EXTENDED = DEFAULT_CONFUSABLES | EXTENDED_CONFUSABLES


@pytest.mark.parametrize("language,text", [
    ("uk-UA", "Іван і Київ"), ("be", "Мінск"), ("kk", "Қазақстан тілі"),
    ("ba", "тыу1ан"), ("alt", "Ончогорго1аан 1етпес"),
    ("und", "к1ант Ӏ ӏ"),
])
def test_other_languages_bypass_all_edits(language, text):
    options = dict(language=language, confusables=EXTENDED, case="upper")
    assert normalize_palochka(text, **options) == text
    assert normalize_with_report(text, **options) == (text, [])


def test_mixed_conservative_with_extended():
    n = PalochkaNormalizer(language="mixed", confusables=EXTENDED)
    keep = "Іван Мінск тілі тыу1ан Ончогорго1аан 1етпес 1у мостаг1 бӀешо"
    text = keep + " к1ант дIа хlорд"
    expected = keep + " кӏант дӏа хӏорд"
    result, changes = n.normalize_with_report(text)
    assert result == n(text) == n(result) == expected
    assert [c.index for c in changes] == [
        i for i, (a, b) in enumerate(zip(text, expected)) if a != b
    ]


@pytest.mark.parametrize("tag", ["ce", "CHE", "ce-RU"])
def test_chechen_keeps_edge_rules(tag):
    assert normalize_palochka("1у мостаг1", language=tag) == "Ӏу мостагӏ"


@pytest.mark.parametrize("one", "1１١۱")
def test_unicode_ones(one):
    n = PalochkaNormalizer(confusables=EXTENDED)
    numbers = " ".join(one + s for s in [
        "кг", "Ом", "Ач", "А·ч", "января", "октября", "евро", "этаж", "ед.",
        "единица", "а)", "А", "2кг", "２кг", "١кг", "۱кг", one + "кг",
    ])
    numbers += f" № {one}а §\u00a0{one}а ٢,{one}у ２{one}у д. {one}а"
    assert n.normalize_with_report(numbers) == (numbers, [])
    source = f"к{one}ант {one}аьржа {one}омала мостаг{one}"
    result, changes = n.normalize_with_report(source)
    assert result == n(source) == "кӏант ӏаьржа ӏомала мостагӏ"
    assert [c.old for c in changes] == [one] * 4


def test_numeric_marker_does_not_cross_lines():
    assert normalize_palochka("№\n1у") == "№\nӀу"


def test_cli_and_report(tmp_path):
    src, dst, report = [tmp_path / name for name in ("in", "out", "changes")]
    src.write_text("Іван 1етпес к1ант", encoding="utf-8")
    assert main([str(src), "-o", str(dst), "--extended", "--language", "mixed",
                 "--report", str(report)]) == 0
    assert dst.read_text(encoding="utf-8") == "Іван 1етпес кӏант"
    record = json.loads(report.read_text(encoding="utf-8"))
    _, (change,) = normalize_with_report("к1ант")
    assert record["rule_score"] == record["confidence"] == change.rule_score
    assert change.confidence == change.rule_score
    assert record["reason"] == "medial"
