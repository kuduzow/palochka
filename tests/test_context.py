"""Adversarial cases for numbers, script boundaries and adjacent edits."""
import random

import pytest

from palochka import PalochkaNormalizer, normalize_palochka, normalize_with_report


@pytest.mark.parametrize("source", [
    "в пределах1 %", "в пределах1\u202f%", "в пределах1\u00a0₽",
    "Я учусь в 1а классе", "Класс 1е", "Я живу в доме 1а", "Секция 1Е", "Маршрут 1Э",
    "Адрес: Ленина, 1а", "1янв.", "1окт.", "1уп.", "1ед.", "1этаж", "1евро",
    "1яблоко", "1ученик", "1ый день", "1я смена", "1А·ч", "дом1", "цех1",
    "Трасса М1", "Код К1А", "Индекс А1Б2", "Марка стали Ст1пс", "Модель А1в",
    "Резистор R1", "глава11а", "а1б", "х1 + х2 = 10", "х1 = 2", "а1, а2", "Рис. 1а",
    "ПётрI", "Iвек", "Iэтап", "Iквартал", "ХIХ век", "XXIвек", "Аэропорт (IАН)",
    "I love it. i like Linux.", "iPhone 11", "ITсектор", "текстillustrator",
    "test1@example.org", "https://пример.рф/к1ант?x=1", "к1ант@почта.рф",
    "дом1_тест", "к1ант_тест", "C:\\к1ант", "Ігор і Київ, МІСТО, Іван",
])
def test_leave_unchanged(source):
    assert normalize_with_report(source) == (source, [])


@pytest.mark.parametrize(("source", "expected"), [
    ("Код К1А и к1ант", "Код К1А и кӏант"),
    ("В 1а классе написали «к1ант»", "В 1а классе написали «кӏант»"),
    ("1-г1а к1ант, 1а класс", "1-гӏа кӏант, 1а класс"),
    ("к1ант, 1евро", "кӏант, 1евро"),
    ("к1ант, 1янв.", "кӏант, 1янв."),
    ("к1ант, I think I like it. 1-г1а.", "кӏант, I think I like it. 1-гӏа."),
    ("Пётр I, 1999, кIант", "Пётр I, 1999, кӏант"),
    ("к1ант кIант кlант кiант кІант", "кӏант кӏант кӏант кӏант кӏант"),
    ("Паччахьан йо1", "Паччахьан йоӏ"),
    ("Не1 туху.", "Неӏ туху."),
    ("к1ант ца1 ду1 со1 цо1 ши1", "кӏант ца1 ду1 со1 цо1 ши1"),
    ("«к1ант» — не1, а 2 раза", "«кӏант» — не1, а 2 раза"),
    ("Сопротивление 1ома", "Сопротивление 1ома"),
    ("тезачу 1ома чохь", "тезачу ӏома чохь"),
    ("— 1уьйре дика хуьлда!", "— Ӏуьйре дика хуьлда!"),
    ("тхо Ӏумар", "тхо Ӏумар"),
    ("🙂 т1етаь11ина", "🙂 тӏетаьӏӏина"),
    ("маь1Iера", "маьӏӏера"),
    ("маьӏ1ера", "маьӏӏера"),
    ("йо11ий", "йоӏӏий"),
    ("г1о ц1е д1а", "гӏо цӏе дӏа"),
    ("https://тест.рф/к1ант к1ант", "https://тест.рф/к1ант кӏант"),
    ("к1ант, 1октября", "кӏант, 1октября"),
])
def test_context_and_report(source, expected):
    out, changes = normalize_with_report(source)
    assert out == expected == normalize_palochka(source) == normalize_palochka(out)
    assert len(source) == len(out)
    assert [(c.index, c.old, c.new) for c in changes] == [
        (i, a, b) for i, (a, b) in enumerate(zip(source, out)) if a != b
    ]


def test_multiple_edits_refer_to_the_same_final_word():
    _, changes = normalize_with_report("🙂 т1етаь11ина")
    assert [c.index for c in changes] == [3, 8, 9]
    assert all(c.word == "тӏетаьӏӏина" for c in changes)


def test_no_cascade_in_long_input():
    source = "а" + "l" * 10000 + " к1ант"
    assert normalize_palochka(source) == source[:-5] + "кӏант"


@pytest.mark.parametrize("options", [{}, {"language": "mixed"}, {"case": "keep"}])
def test_neighbouring_decisions_are_stable(options):
    randomizer = random.Random(321)
    n = PalochkaNormalizer(**options)
    words = "тхо к1ант кІант кiант маь11ера Т1Е 1а 1у Ӏаш не1 х1 йо1 11 1 2 а1 Iг1а Іван і".split()
    for _ in range(500):
        source = "".join(randomizer.choice(words) + randomizer.choice("  ,/+-№)\n")
                         for _ in range(6))
        once = n(source)
        assert len(once) == len(source)
        assert n.normalize_with_report(once) == (once, [])
