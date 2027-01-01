#!/usr/bin/env python3
"""Restore Chechen Ӏ/ӏ with length-preserving substitutions.

The default assumes Chechen prose. Use language="mixed" when only clear
medial substitutions are wanted. Other language tags disable editing.
Set book_ocr=False to disable the OCR rules and stem and name lists.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Optional, Sequence

__all__ = [
    "PALOCHKA_LOWER", "PALOCHKA_UPPER", "PalochkaNormalizer", "Change",
    "normalize_palochka", "normalize_with_report",
]

PALOCHKA_LOWER = "ӏ"  # U+04CF
PALOCHKA_UPPER = "Ӏ"  # U+04C0
PALOCHKA_CHARS = frozenset({PALOCHKA_LOWER, PALOCHKA_UPPER})
BASIC_CONFUSABLES = frozenset("1Ili")
# Ukrainian/Belarusian І/і and table bars are real characters in mixed text.
EXTENDED_CONFUSABLES = frozenset("ІіΙιı１١۱ǀ|")
DEFAULT_CONFUSABLES = BASIC_CONFUSABLES | EXTENDED_CONFUSABLES
_CASE_MODES = ("preserve", "lower", "upper", "keep", "keep-initial")
_INITIAL_VOWELS = frozenset("аеиоу")
_LATIN_TWINS = dict(zip("acekmoptxy", "асекмортху"))
_CONSONANTS = "бвгджзйклмнпрстфхцчшщ"
_COMMON_ONSETS = "бгдзкптхцч"
_SONORANTS = "йлмнр"
_VOWEL = re.compile("[аеиоуыэюяё]")
# These patterns supply evidence only. None of them identifies a language.
_ORTHOGRAPHY = re.compile(
    r"[аоуяю]ь|хь|кх|къ|тх|й[иауе]|[гдкптхцчб]ӏ[а-я]|[аиоуе]х[ауои]|[аиоуе]ӏ[аиоуе]", re.I
)
_BREAK = re.compile(r"[.!?…\n\r;:—]")
# In unmarked text a simple vowel-initial syllable is weak evidence.
# A glide, gemination or a further syllable can supply a second cue.
_SYLLABLE = re.compile(
    r"ӏ[аеиоу](?:й|([бвгджзклмнпрстхцчш])\1|[лмнрй][бвгджзклмнпрстхцчш][аеиоу]|"
    r"[бвгджзклмнпрстхцчш][ао][бвгджзклмнпрстхцчш])"
)
_ROMAN = re.compile(r"[ХX]{1,3}[l1１١۱і]{1,3}[ХX]?|[IVXLCDMХМСУІΙ]+")
_ORDINAL = re.compile(r"(?:гӏа[а-яё]*|чу|га|й|го|му|м|ый|ой|ая|ое|ые|ого|ому)")
_MARKERS = "№§#$€£₽¥%‰°"
_HYPHENS = "-‐‑"
_DASHES = _HYPHENS + "—–"
_NUM_SEP = ".,:/" + _DASHES
_TECH = re.compile(r"(?:://|www\.|@|[\\_])")

_TRANSPARENT = re.compile("[\u0300-\u036f\u00ad\u200b-\u200d\ufeff]")
_SPACED_LEFT = re.compile(r"(?<!\w)([а-яё])[ \u00a0\u202f]+$", re.I)
_SPACED_RIGHT = re.compile(r"(?:[ \u00a0\u202f]+[а-яё](?!\w)){3}", re.I)
_LABEL_SUFFIX = re.compile(r"(?:й|я|го|му|ый|ой|ая|ое|ые|ого|ому)\b", re.I)
_LINE_BREAK = re.compile(r"[-‐‑][ \t]*(?:\r\n?|\n)[ \t]*[а-яё]", re.I)
# OCR of бӏаьрг, бӏаьсте, чӏегӏаг etc. A plain 51/61 followed by a
# letter, a unit or a date is insufficient evidence.
_OCR_STEM = re.compile(r"[56]ӏ(?:аь[рсх]|ар(?:ах|аш|г)|ег[ӏі]а[гр])")
# A stand-alone digraph in a discussion of the alphabet, not a label such
# as A1. All spellings of adjacent marks provide the same evidence.
_LETTER_NAME = r"(?:[гкптхцч]ӏ|к?к[хъ]|[аоуяхю]ь)"
_LETTER_LEFT = re.compile(rf"(?<!\w){_LETTER_NAME}\s*,\s*$")
_LETTER_RIGHT = re.compile(rf"\s*,\s*(?:{_LETTER_NAME}(?!\w)|ӏ(?=\)))")
_LETTER_INTRO = re.compile(r"(?<!\w)элп(?:аш|ийн)?\s*[(«„\u0022]?\s*$", re.I)

# Book OCR only. Standalone forms are ambiguous in numbered documents.
# Stems before a final palochka. A single last letter is a poor predictor:
# йо1 and не1 are frequent, whereas дом1, стаг1 and нах1 can be footnotes.
_FINAL_STEMS = frozenset({
    "йо", "не", "маь", "ӏа", "ца", "цхьа", "во", "я", "йа", "да", "ба", "дела",
    "та", "таь", "наь", "шепа", "юша", "руку", "шар", "лут", "хат", "хьат",
    "мут", "тӏут", "тӏит", "гӏарч", "чӏич", "тӏак", "лемак", "хинк", "хурт",
    "жам", "ах", "эх", "ох", "ух", "пух", "хӏах", "варх", "борх", "салих",
    "аг", "раг", "рог", "лаг", "хьаг", "чӏаг", "чӏог", "гӏаг", "гӏог",
    "гӏуг", "гӏиг", "гӏуммаг", "томмаг", "вог", "ӏиндаг", "пхьег", "гӏарг",
    "хьаштаг", "гӏач", "гӏич", "пӏап", "палаг", "цакхелаг", "дамаг",
    "ӏанц", "ӏаьнц", "хант", "хинт", "эйт", "къарч", "их", "йих",
})
_FINAL_SUFFIXES = ("йо", "дег", "доттаг", "мостаг", "астаг", "уьстаг",
                   "ворх", "барх", "ллах", "ллох", "лилах", "лайлах", "ирлах",
                   "таь", "тӏут", "тӏит")
_NAME = re.compile(
    r"ӏ(?:умар|усман|имран|айшат|абдурахьман|абдул(?:ла)?|иса|али)"
    r"(?:а|е|на|ан|н|с|га|ца|нна|нга)?"
)
_NUMERIC_SUFFIXES = frozenset({
    "я", "ое", "ая", "ый", "ой", "ого", "ому", "ую", "ые", "ым", "ых",
    "ед", "единица", "евро", "юань", "этаж", "янв", "января", "апр", "апреля",
    "июня", "июля", "авг", "августа", "окт", "октября", "уп", "ученик",
})
_WORD_BEFORE = re.compile(r"(?<!\w)([а-яёa-z]+)\.?[ \t\u00a0\u202f]*$", re.I)
_NUMERIC_ABBREV = frozenset(
    {"кв", "д", "дом", "доме", "корп", "стр", "с", "лит", "рис", "табл", "прил",
     "пом", "каб", "оф", "уч", "зд", "гл", "т", "ч", "п", "пп", "n", "к",
     "класс", "класса", "пункт", "подпункт", "раздел", "задание", "вариант",
     "маршрут", "группа", "группы", "см", "таблица", "рисунок", "код",
     "пример", "форма", "приложение", "упр", "упражнение", "схема"}
)


def is_cyrillic_letter(ch: str) -> bool:
    return len(ch) == 1 and ch.isalpha() and "CYRILLIC" in unicodedata.name(ch, "")


def is_latin_letter(ch: str) -> bool:
    return len(ch) == 1 and ch.isalpha() and "LATIN" in unicodedata.name(ch, "")


def is_letter(ch: str) -> bool:
    return is_cyrillic_letter(ch) or is_latin_letter(ch)


def is_digit(ch: str) -> bool:
    return len(ch) == 1 and ch.isdecimal()


def is_vowel(ch: str) -> bool:
    return ch.lower() in "аеёиоуыэюя" if ch else False


@dataclass(frozen=True)
class Change:
    """One substitution. Unicode offsets, zero based. Weights are heuristic."""
    index: int
    old: str
    new: str
    reason: str
    word: str = ""
    rule_score: float = 1.0

    @property
    def confidence(self) -> float:
        return self.rule_score

    def to_dict(self) -> dict:
        return {**asdict(self), "confidence": self.rule_score}


def _sentence_start(text: str, i: int) -> bool:
    # Skip quotes and dialogue punctuation. A line following a hyphen
    # may continue the same word, including across a CRLF.
    j = i
    while j and text[j - 1] in " \t\u00a0\u202f«»\"'“”„‘’([{•\ufeff" + _DASHES:
        j -= 1
    if j and text[j - 1] in "\r\n\u2028\u2029":
        j -= 2 if text.endswith("\r\n", 0, j) else 1
        return not j or text[j - 1] not in _HYPHENS + "\u00ad"
    return not j or text[j - 1] in ".!?…"


def _number_boundary(text: str, i: int) -> bool:
    """Recognise numeric evidence *outside* a token, including spaced №."""
    for direction in (-1, 1):
        j = i + direction
        if not 0 <= j < len(text):
            continue
        ch = text[j]
        if ch in _NUM_SEP:
            # Both sides of a separator must see the same numeric context,
            # even if OCR inserted an invisible mark on just one side.
            k = j + direction
            while 0 <= k < len(text) and _TRANSPARENT.match(text[k]):
                k += direction
            if 0 <= k < len(text) and text[k].isdecimal():
                return True
        # Keep typographic spaces within the same line, on either side.
        while 0 <= j < len(text) and text[j] in " \t\u00a0\u202f":
            j += direction
        if 0 <= j < len(text) and text[j] in _MARKERS:
            return True
    return False


@dataclass(frozen=True)
class _Token:
    text: str
    start: int
    end: int
    word: str
    shape: str
    caps: bool
    has_vowel: bool

    @property
    def before(self) -> str:
        return self.text[max(0, self.start - 64):self.start]

    @property
    def after(self) -> str:
        return self.text[self.end:self.end + 64]


def _spaced_case(token: _Token) -> Optional[bool]:
    """Require three more letters on the same line, as in Г 1 а р б а ш."""
    match = _SPACED_RIGHT.match(token.after)
    if not match:
        return None
    tail = "".join(match[0].split())
    if not is_vowel(tail[0]) or tail.lower() == "абв":
        return None
    left = _SPACED_LEFT.search(token.before)
    if left:
        if left[1].lower() not in _COMMON_ONSETS:
            return None
        return left[1].isupper() and tail.isupper()
    return tail.isupper() or _sentence_start(token.text, token.start)


def _letter_name(token: _Token, fold: dict) -> bool:
    """A single letter named in a primer, or a list of digraphs."""
    if token.shape not in {"ӏ", "гӏ", "кӏ", "пӏ", "тӏ", "хӏ", "цӏ", "чӏ", "чкӏ"}:
        return False
    if token.after.startswith(tuple(_HYPHENS)):
        return False
    if _LETTER_INTRO.search(token.before):
        return True
    before = token.before.translate(fold)
    if token.shape == "ӏ":
        return (bool(re.search(r"[гкптхцч]ӏ\s*,\s*$", before))
                and (not token.after or token.after[0] in "),.:…»\r\n"))
    return not token.caps and bool(_LETTER_LEFT.search(before)
                                   or before.endswith(token.shape + "-")
                                   or _LETTER_RIGHT.match(token.after.translate(fold)))


def _after_number_label(token: _Token) -> bool:
    prefix = _WORD_BEFORE.search(token.before)
    return bool(prefix and prefix[1].lower() in _NUMERIC_ABBREV)


def _book_label(token: _Token) -> bool:
    """Protect dates, units, addresses and list markers in OCR text."""
    tail = token.shape[1:]
    if tail in _NUMERIC_SUFFIXES:
        return True
    if len(tail) != 1:
        return False
    if re.search(r"\bадрес\b", token.before, re.I):
        return True
    if re.match(r"\s+(?:класс|групп|курс|этаж|ряд|кабинет|вариант)", token.after, re.I):
        return True
    if _after_number_label(token):
        return True
    return token.after.startswith(")") or (
        tail in "ае" and token.after.startswith(".") and _sentence_start(token.text, token.start)
    )


def _book_final(token: _Token) -> bool:
    stem = token.shape[:-1]
    if stem in {"я", "йа", "дела"}:
        return not re.match(r"[ \t]+(?!хьо\b|шу\b)[а-яё]", token.after, re.I)
    return stem in _FINAL_STEMS or stem.endswith(_FINAL_SUFFIXES)


def _book_shape(shape: str) -> str:
    """Interpret Latin look-alikes in OCR only with a Cyrillic anchor."""
    if not re.search("[а-яё]", shape) or not re.search("[a-zA-ZÀ-ž]", shape):
        return shape
    chars = []
    for ch in shape:
        if is_latin_letter(ch):
            base = unicodedata.normalize("NFD", ch)[0].lower()
            if base not in _LATIN_TWINS:
                return shape
            ch = _LATIN_TWINS[base]
        chars.append(ch)
    return "".join(chars)


def _roman_prefix(word: str, shape: str) -> int:
    """Protect ХХI in ХХIг1а but allow the suffix and words like ХIара."""
    match = _ROMAN.match(word)
    if match and (match.end() == len(word) or _ORDINAL.fullmatch(shape[match.end():])):
        return match.end()
    return 0


def _damaged_neighbour(token: _Token) -> bool:
    """OCR can read б as 6, Ч as 5, or т as 1. Leave that glyph alone."""
    word = token.word
    if re.fullmatch(r"[гкптхцч][Іі]0", word):
        return token.after.startswith(tuple(_HYPHENS))
    return bool(_OCR_STEM.match(token.shape) or re.match(r"6бӏаь[рсх]", token.shape)
                or re.match(r"1[Іі](?:ом|ем)", word))


def _nearby(token: _Token, fold: dict, *, adjacent=False) -> bool:
    """Look for independent spelling evidence, excluding the token itself."""
    left = _BREAK.split(token.before)[-1].translate(fold)
    right = _BREAK.split(token.after, 1)[0].translate(fold)
    if not adjacent:
        return bool(_ORTHOGRAPHY.search(left + " " + right))
    # A short label like 1а needs a nearby cue or multiple cues in its clause.
    left = left.rsplit(",", 1)[-1]
    right = right.split(",", 1)[0]
    neighbours = left.split()[-1:] + right.split()[:1]
    return (bool(_ORTHOGRAPHY.search(" ".join(neighbours)))
            or len(_ORTHOGRAPHY.findall(left + " " + right)) >= 2)


def _doubled(shape: str, i: int, j: int) -> bool:
    # Intervocalic gemination, including a vowel written as a digraph.
    # A numeric string, an identifier or a long OCR streak is insufficient.
    return (j - i == 2 and i >= 2 and j < len(shape)
            and (shape[i - 1] in _INITIAL_VOWELS or shape[i - 2:i] in {"аь", "уь", "оь"})
            and shape[j] in _INITIAL_VOWELS)


_CYR_LOWER = str.maketrans({ord(c): c.lower() for c in "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"})


class PalochkaNormalizer:
    """Reusable normaliser. The report and plain API use the same decisions."""

    def __init__(
        self, *, case: str = "keep-initial", confusables: Optional[Iterable[str]] = None,
        keep_roman_numerals: bool = True, language: str = "ce", book_ocr: bool = True,
    ) -> None:
        if case not in _CASE_MODES:
            raise ValueError("case must be one of: " + ", ".join(_CASE_MODES))
        self.language = language.lower().split("-", 1)[0]
        self.book_ocr = book_ocr and self.language in {"ce", "che"}
        self.case = case
        self.keep_roman_numerals = keep_roman_numerals
        # Without OCR, the original small alphabet treats Cyrillic І
        # specially. An explicit alphabet always takes precedence.
        self._auto_i = confusables is None and not self.book_ocr
        if confusables is None:
            confusables = DEFAULT_CONFUSABLES if self.book_ocr else BASIC_CONFUSABLES | {"І"}
        self.confusables = PALOCHKA_CHARS.union(confusables)
        if not all(isinstance(ch, str) and len(ch) == 1 and not ch.isspace()
                   for ch in self.confusables):
            raise ValueError("confusables must contain single non-space characters")
        chars = re.escape("".join(sorted(self.confusables)))
        self._run = re.compile(f"[{chars}]+")
        # Superscript footnote numbers are word characters in Python.
        self._token = re.compile(rf"(?:[^\W⁰¹²³⁴-⁹]|[{chars}]|{_TRANSPARENT.pattern})+")
        # A replacement cannot change the shape used as context for neighbours.
        self._strip = str.maketrans(dict.fromkeys(self.confusables))
        self._fold = str.maketrans(dict.fromkeys(self.confusables, PALOCHKA_LOWER))

    def __call__(self, text: str) -> str:
        return self.normalize(text)

    def normalize(self, text: str) -> str:
        return self._apply(text, None)

    def normalize_with_report(self, text: str):
        changes = []
        return self._apply(text, changes), changes

    def normalize_file(self, src: str, dst: Optional[str] = None) -> str:
        text = Path(src).read_bytes().decode("utf-8")
        result = self.normalize(text)
        if dst:
            Path(dst).write_bytes(result.encode("utf-8"))
        return result

    def _apply(self, text: str, report) -> str:
        if not text or self.language not in {"ce", "che", "mixed"}:
            return text
        chunks = []
        last = 0
        for part in re.finditer(r"\S+", text):
            raw = part.group()
            if not self._run.search(raw) or _TECH.search(raw):
                continue
            for match in self._token.finditer(text, part.start(), part.end()):
                original = match.group()
                if not self._run.search(original):
                    continue
                # Ignore stress and soft breaks for decisions only. Keep the
                # source spelling and offsets for both output and report.
                word = _TRANSPARENT.sub("", original)
                if not word:
                    continue
                edits = self._edits(text, match.start(), match.end(), word)
                if not edits:
                    continue
                if word != original:
                    positions = [i for i, c in enumerate(original) if not _TRANSPARENT.match(c)]
                    edits = [(positions[k], new, why, w) for k, new, why, w in edits]
                chars = list(original)
                for k, new, _, _ in edits:
                    chars[k] = new
                result = "".join(chars)
                chunks.extend((text[last:match.start()], result))
                last = match.end()
                if report is not None:
                    report.extend(Change(match.start() + k, original[k], new, reason,
                                         result, score) for k, new, reason, score in edits)
        if not chunks:
            return text
        chunks.append(text[last:])
        return "".join(chunks)

    def _edits(self, text: str, a: int, b: int, word: str):
        shape = word.translate(self._fold)
        # Fold only the Russian/Chechen alphabet in positional comparisons.
        # str.lower() can expand other Unicode letters and invalidate indices.
        shape = shape.translate(_CYR_LOWER)
        if self.book_ocr:
            shape = _book_shape(shape)
        caps = word.translate(self._strip).isupper()
        # Context is frozen for the entire token, including repeated candidates.
        token = _Token(text, a, b, word, shape, caps, bool(_VOWEL.search(shape)))
        roman = _roman_prefix(word, shape) if self.keep_roman_numerals and len(word) > 1 else 0
        damaged = self.book_ocr and _damaged_neighbour(token)
        technical = bool(
            any(c.isdecimal() for c in shape) and not damaged
            or len(word) > 1 and word.startswith("|") and word.endswith("|")
            or self.book_ocr and word[0].isdecimal() and (
                _number_boundary(text, a) or re.fullmatch(r"\d[А-ЯЁ]\d", word)
            )
        )
        spaced = None
        letter = False
        if (not technical and len(word) <= 3 and self.language != "mixed" and not word.endswith("i")
                and not (self._auto_i and "І" in word)
                and not _number_boundary(text, b - 1)):
            if len(word) == 1:
                spaced = _spaced_case(token)
            letter = _letter_name(token, self._fold)
        edits = []
        for match in self._run.finditer(word):
            i, j = match.span()
            if technical or i < roman:
                reason, score = None, 0
            elif spaced is not None:
                reason, score = "letter-spaced", 0.9
            elif letter:
                reason, score = "letter-name", 0.94
            elif damaged and i <= 1 < j:
                reason, score = "adjacent-ocr", 0.75
            else:
                reason, score = self._classify(token, i, j)
            for k in range(i, j):
                old = word[k]
                if old in PALOCHKA_CHARS:
                    if self.language == "mixed" or self.case == "keep":
                        continue
                    if self.case == "keep-initial" and k == 0 and old == PALOCHKA_UPPER:
                        continue
                    rule, weight = "existing-case-normalised", 0.9
                elif reason and (reason != "adjacent-ocr" or k == 1):
                    rule, weight = reason, score
                else:
                    continue
                capital = caps
                if k == 0:
                    capital = spaced if spaced is not None else (
                        caps or _sentence_start(text, a)
                        or self.book_ocr and self.case != "preserve" and bool(_NAME.fullmatch(shape))
                    )
                upper = self.case == "upper" or self.case != "lower" and capital
                new = PALOCHKA_UPPER if upper else PALOCHKA_LOWER
                if old != new:
                    edits.append((k, new, rule, weight))
        return edits

    def _classify(self, token: _Token, i: int, j: int):
        """Classify a run using only the original token. None means abstention."""
        word, shape = token.word, token.shape
        run = word[i:j]
        if all(c in PALOCHKA_CHARS for c in run):
            return None, 0
        left = shape[i - 1] if i else ""
        right = shape[j:j + 1]
        medial = bool(left and right)
        digit = any(c.isdecimal() for c in run)
        if self.language == "mixed":
            if not (medial and len(run) == 1 and run in BASIC_CONFUSABLES
                    and left in "гдкптхцч" and is_vowel(right)):
                return None, 0
        if not (is_cyrillic_letter(left) or is_cyrillic_letter(right)):
            return None, 0
        if self._auto_i and "І" in run:
            # Uppercase І inside a lower-case Cyrillic word is anomalous.
            # Initial І, capitalised abbreviations and lowercase і are real.
            if not (medial and len(run) == 1 and word[j].islower()
                    and is_cyrillic_letter(left) and is_cyrillic_letter(right)
                    and (word[i - 1].islower() or left in _COMMON_ONSETS)):
                return None, 0
        if self.book_ocr and run in {"І", "і"}:
            # Ukrainian endings (Марія) and capitals (МІСТО, ОБЛАСТІ)
            # give no evidence of a glottal stop. КІАНТ and ЙОІ do.
            if run == "і" and right in {"я", "ї", "є", "ю"}:
                return None, 0
            if (token.caps and left and (right or not _book_final(token))
                    and not _ORTHOGRAPHY.search(shape, max(0, i - 6), j + 6)):
                return None, 0
        if len(run) > 1:
            if _doubled(shape, i, j) and not token.caps and "i" not in run:
                if (run.isdecimal() and j + 1 == len(word) and left != "ь"
                        and not _nearby(token, self._fold)):
                    return None, 0
                return "intervocalic-double", 0.95
            return None, 0
        if digit and not medial and _number_boundary(
            token.text, token.end - 1 if left else token.start
        ):
            return None, 0
        # Lowercase i is a weak signal, useful only inside a Cyrillic word.
        if run == "i" and not (medial and left in _COMMON_ONSETS and is_vowel(right)):
            return None, 0
        if medial:
            if (is_latin_letter(word[i - 1]) or is_latin_letter(word[j])) and not digit:
                if not self.book_ocr or left not in _COMMON_ONSETS or not is_vowel(right):
                    return None, 0
            if left == "п" and not is_vowel(right):
                return None, 0  # e.g. П1хи, an extra OCR stroke in пхи
            if run == "|" and (word[j].isupper() or not (
                left in _COMMON_ONSETS or is_vowel(right) or left == "ь"
                or self.book_ocr and i <= 12 and shape[:i] in _FINAL_STEMS
            )):
                return None, 0
            return self._medial(token, i, digit)
        if right:
            return self._initial(token, run, digit)
        return self._final(token, run, digit)

    def _medial(self, token: _Token, i: int, digit: bool):
        word, shape = token.word, token.shape
        left, right = shape[i - 1], shape[i + 1]
        if (digit and left in _CONSONANTS and right in _CONSONANTS
                and not token.has_vowel and not (self.book_ocr and "хь" in shape)):
            return None, 0
        # Only a digit may touch an isolated Latin homoglyph (k1ант).
        # Reject a Latin run in glued words such as сайтInstagram.
        if not (is_cyrillic_letter(left) and is_cyrillic_letter(right)):
            twin = left if is_latin_letter(left) else right
            if not digit or twin.lower() not in _LATIN_TWINS:
                return None, 0
            if ((is_latin_letter(left) and i > 1 and is_latin_letter(shape[i - 2]))
                    or (is_latin_letter(right) and is_latin_letter(shape[i + 2:i + 3]))):
                return None, 0
        if digit and len(word) == 3:
            # Very short alphanumeric labels and open syllables overlap.
            if left not in _COMMON_ONSETS or right not in _INITIAL_VOWELS:
                return None, 0
            if token.caps and (_after_number_label(token)
                               or not _nearby(token, self._fold, adjacent=not self.book_ocr)):
                return None, 0
        return "medial", 0.999

    def _initial(self, token: _Token, run: str, digit: bool):
        word, shape, caps = token.word, token.shape, token.caps
        right = shape[1]
        # Iгӏа is an ordinal. I before a consonant can also be a numeral.
        if run == "I" and not self.keep_roman_numerals and right == "г":
            return "initial-ordinal", 0.95
        if right not in _INITIAL_VOWELS:
            if self.book_ocr and run in {"І", "і"} and (
                re.match("ӏн[йніӣ]", shape) or re.search(r"[а-яё][!\[]$", token.before, re.I)
            ):
                return "initial-ocr", 0.75
            return None, 0
        if caps and len(word) <= 3:
            return None, 0
        if digit:
            if word[1].isupper() and not caps:
                return None, 0
            if self.book_ocr:
                if _book_label(token) or (shape == "ӏома" and not _nearby(token, self._fold)):
                    return None, 0
                return "initial-vowel", 0.9
            if len(word) == 2:
                # A list marker is possible even before a Chechen sentence.
                if token.text[token.end:token.end + 1] == ")":
                    return None, 0
                if right != "у" and not _nearby(token, self._fold, adjacent=True):
                    return None, 0
            elif not _ORTHOGRAPHY.search(shape):
                # Evidence elsewhere cannot by itself license arbitrary units
                # or dates glued to 1. Require compatible spelling here too.
                if re.search("[ыэщяюё]", shape):
                    return None, 0
                # For a vowel-final group after two consonants rely on a
                # close cue, since this also fits compact amounts and units.
                cluster = (shape[-1] in _INITIAL_VOWELS
                           and shape[-2] in _CONSONANTS and shape[-3] in _CONSONANTS)
                if not _SYLLABLE.match(shape) and not _nearby(
                    token, self._fold, adjacent=cluster
                ):
                    return None, 0
        return "initial-vowel", 0.99

    def _hyphenated(self, token: _Token) -> bool:
        after = token.after
        if token.text[token.end - 1] == "\u00ad":
            return after.startswith(("\r", "\n"))
        if not after.startswith(tuple(_HYPHENS)):
            return False
        if _LINE_BREAK.match(after):
            return True
        if self.book_ocr and len(after) == 1 and "ӏ" in token.shape[:-1]:
            return True
        # In a repetition require the second mark too (г1-г1 vs тайп1-тайпана).
        return after[1:].translate(self._fold).translate(_CYR_LOWER).startswith(token.shape)

    def _final(self, token: _Token, run: str, digit: bool):
        shape = token.shape
        left = shape[-2]
        if run in {"і", "І"} and (left in "бдп" and len(shape) > 2
                                 or left == "з" and token.after.startswith("-чу")):
            return None, 0
        if digit:
            after = token.after
            if shape == "неӏ" and re.match(r"\s*,?\s*а\s*\d+\b", after, re.I):
                return None, 0  # не 1, а 2
            if after.startswith(tuple(_HYPHENS)) and _LABEL_SUFFIX.match(after[1:].lstrip()):
                return None, 0
            if left in _COMMON_ONSETS:
                if self._hyphenated(token):
                    return "medial-hyphen", 0.94
                if re.match(r"\[[аеёиоуыэюя][а-яё]", after, re.I):
                    return "medial-ocr", 0.8
            if self.book_ocr:
                if _book_final(token):
                    return "book-final", 0.94
                if shape == "дӏ" and re.match(r"\.\s*кх\b", after, re.I):
                    return "abbreviation", 0.9
                return None, 0
        if not digit and run != "|" and not (len(shape) == 2 and token.caps):
            if is_vowel(left) or left in "ь" + _COMMON_ONSETS:
                return "final-letter", 0.9
        if len(shape) < 3:
            return None, 0
        # Attested productive codas. After a vowel the full rhyme matters:
        # -амӏ is productive, while -ом1 and -ех1 often end numbered labels.
        if (left == "г" and token.has_vowel
                or left == "х" and shape[-3] in "аиоуэр"
                or left == "м" and shape[-3] == "а"):
            return "final-productive", 0.9
        # Short words with a sonorant + mid vowel often end in a glottal
        # stop. Other CV syllables are much more likely to precede footnotes.
        if (digit and not token.caps and len(shape) == 3 and shape[0] in _SONORANTS
                and left in "ео" and _nearby(token, self._fold)):
            following = token.text[token.end:token.end + 16]
            if not re.match(r"\s*[,=+\-]?\s*(?:\w{1,2}\s+)?\d+\b", following):
                return "final-context", 0.8
        return None, 0


def normalize_palochka(
    text: str,
    *,
    case: str = "keep-initial",
    language: str = "ce",
    confusables: Optional[Iterable[str]] = None,
    book_ocr: bool = True,
) -> str:
    """Normalise palochka look-alikes in ``text``.

    ``normalize_palochka("к1ант Iу 1999 шарахь 1,5 км")``
    -> ``"кӏант ӏу 1999 шарахь 1,5 км"``
    """
    return PalochkaNormalizer(
        case=case, language=language, confusables=confusables, book_ocr=book_ocr
    ).normalize(text)


def normalize_with_report(
    text: str,
    *,
    case: str = "keep-initial",
    language: str = "ce",
    confusables: Optional[Iterable[str]] = None,
    book_ocr: bool = True,
):
    """Like :func:`normalize_palochka` but returns ``(text, [Change])``."""
    return PalochkaNormalizer(
        case=case, language=language, confusables=confusables, book_ocr=book_ocr
    ).normalize_with_report(text)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="palochka",
        description="Normalise Chechen palochka look-alikes (1, I, l, ...) "
                    "without destroying numbers, Roman numerals or Latin text.",
    )
    p.add_argument("--language", default="ce",
                   help="ce/che (default), mixed (conservative), other tags bypass edits")
    p.add_argument("input", help="input file (UTF-8), or '-' for stdin")
    p.add_argument("-o", "--output", help="output file (default: stdout)")
    p.add_argument(
        "--case", default="keep-initial",
        choices=_CASE_MODES,
        help="palochka case handling (default: keep-initial)",
    )
    p.add_argument(
        "--extended", action="store_true",
        help="use the full OCR alphabet even with --no-book-ocr",
    )
    p.add_argument("--book-ocr", action=argparse.BooleanOptionalAction, default=True,
                   help="use Chechen book OCR rules and the full alphabet (on for ce/che)")
    p.add_argument(
        "--report", help="write per-change JSONL report to this file",
    )
    p.add_argument("--stats", action="store_true", help="print change statistics")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.input == "-":
        # Bypass universal newline translation, including on Windows.
        if hasattr(sys.stdin, "buffer"):
            text = sys.stdin.buffer.read().decode("utf-8")
        else:
            text = sys.stdin.read()
    else:
        text = Path(args.input).read_bytes().decode("utf-8")

    confusables = DEFAULT_CONFUSABLES if args.extended else None

    norm = PalochkaNormalizer(case=args.case, language=args.language,
                              confusables=confusables, book_ocr=args.book_ocr)
    result, changes = norm.normalize_with_report(text)

    if args.output:
        Path(args.output).write_bytes(result.encode("utf-8"))
    elif hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write(result.encode("utf-8"))
    else:
        sys.stdout.write(result)

    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            for change in changes:
                fh.write(json.dumps(change.to_dict(), ensure_ascii=False) + "\n")

    if args.stats:
        from collections import Counter

        counter = Counter(c.reason for c in changes)
        total = len(text)
        print(
            f"\n{len(changes)} changes / {total} chars "
            f"({100.0 * len(changes) / max(total, 1):.3f}%)",
            file=sys.stderr,
        )
        for reason, count in counter.most_common():
            print(f"  {count:8d}  {reason}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
