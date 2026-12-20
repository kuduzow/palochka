#!/usr/bin/env python3
"""Restore Chechen Ӏ/ӏ without a lexicon or a model. All edits are 1:1.

The default assumes Chechen prose. Use language="mixed" when only clear
medial substitutions are wanted. Other language tags disable editing.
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
DEFAULT_CONFUSABLES = frozenset("1Ili")
# Opt in for OCR. Ukrainian/Belarusian І/і and table bars are real characters.
EXTENDED_CONFUSABLES = frozenset("ІіΙιı１١۱ǀ|")
_CASE_MODES = ("preserve", "lower", "upper", "keep", "keep-initial")
_INITIAL_VOWELS = frozenset("аеиоу")
_LATIN_TWINS = frozenset("acekmoptxy")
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
_ROMAN = re.compile(r"[IVXLCDMХМС]+")
_MARKERS = "№§$€£₽¥%‰°"
_DASHES = "-—–"
_NUM_SEP = ".,:/" + _DASHES
_TECH = re.compile(r"(?:://|www\.|@|[\\_])")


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
    # Closing punctuation, quotes and line-initial dialogue dashes.
    j = i
    while j and text[j - 1] in " \t\u00a0«»\"'“„‘([{":
        j -= 1
    if not j or text[j - 1] in ".!?…\n\r":
        return True
    if text[j - 1] in _DASHES + "•" and j < i:
        j -= 1
        while j and text[j - 1] in " \t\u00a0":
            j -= 1
        return not j or text[j - 1] in "\r\n"
    return False


def _number_boundary(text: str, i: int) -> bool:
    """Recognise numeric evidence *outside* a token, including spaced №."""
    for direction in (-1, 1):
        j = i + direction
        if not 0 <= j < len(text):
            continue
        ch = text[j]
        if (ch in _NUM_SEP and 0 <= j + direction < len(text)
                and text[j + direction].isdecimal()):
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
    word: str
    shape: str
    caps: bool
    has_vowel: bool

    @property
    def end(self) -> int:
        return self.start + len(self.word)


def _nearby(token: _Token, fold: dict, *, adjacent=False) -> bool:
    """Look for independent spelling evidence, excluding the token itself."""
    text, a, b = token.text, token.start, token.end
    left = _BREAK.split(text[max(0, a - 64):a])[-1].translate(fold)
    right = _BREAK.split(text[b:b + 64], 1)[0].translate(fold)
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
        keep_roman_numerals: bool = True, language: str = "ce",
    ) -> None:
        if case not in _CASE_MODES:
            raise ValueError("case must be one of: " + ", ".join(_CASE_MODES))
        self.language = language.lower().split("-", 1)[0]
        self.case = case
        self.keep_roman_numerals = keep_roman_numerals
        # Cyrillic І is meaningful in other languages. An explicit OCR
        # alphabet containing it opts into the full set of positional rules.
        self._auto_i = confusables is None
        extra = DEFAULT_CONFUSABLES | {"І"} if self._auto_i else confusables
        self.confusables = PALOCHKA_CHARS.union(extra)
        if not all(isinstance(ch, str) and len(ch) == 1 and not ch.isspace()
                   for ch in self.confusables):
            raise ValueError("confusables must contain single non-space characters")
        chars = re.escape("".join(sorted(self.confusables)))
        self._run = re.compile(f"[{chars}]+")
        self._token = re.compile(rf"[\w{chars}]+")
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
            for token in self._token.finditer(text, part.start(), part.end()):
                word = token.group()
                if not self._run.search(word):
                    continue
                edits = self._edits(text, token.start(), word)
                if not edits:
                    continue
                chars = list(word)
                for k, new, _, _ in edits:
                    chars[k] = new
                result = "".join(chars)
                chunks.extend((text[last:token.start()], result))
                last = token.end()
                if report is not None:
                    report.extend(Change(token.start() + k, word[k], new, reason,
                                         result, score) for k, new, reason, score in edits)
        if not chunks:
            return text
        chunks.append(text[last:])
        return "".join(chunks)

    def _edits(self, text: str, a: int, word: str):
        shape = word.translate(self._fold)
        # Fold only the Russian/Chechen alphabet in positional comparisons.
        # str.lower() can expand other Unicode letters and invalidate indices.
        shape = shape.translate(_CYR_LOWER)
        caps = word.translate(self._strip).isupper()
        # Context is frozen for the entire token, including repeated candidates.
        token = _Token(text, a, word, shape, caps, bool(_VOWEL.search(shape)))
        technical = any(c.isdecimal() for c in shape) or (
            self.keep_roman_numerals and _ROMAN.fullmatch(word)
        )
        edits = []
        for match in self._run.finditer(word):
            i, j = match.span()
            if technical:
                reason, score = None, 0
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
                elif reason:
                    rule, weight = reason, score
                else:
                    continue
                upper = self.case == "upper" or (
                    self.case != "lower" and (caps or (k == 0 and _sentence_start(text, a)))
                )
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
            if not (medial and len(run) == 1 and run in DEFAULT_CONFUSABLES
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
        if len(run) > 1:
            if _doubled(shape, i, j) and not token.caps and "i" not in run:
                if (run.isdecimal() and j + 1 == len(word) and left != "ь"
                        and not _nearby(token, self._fold)):
                    return None, 0
                return "intervocalic-double", 0.95
            return None, 0
        if digit and _number_boundary(token.text, token.start + i):
            return None, 0
        # Lowercase i is a weak signal, useful only inside a Cyrillic word.
        if run == "i" and not (medial and left in _COMMON_ONSETS and is_vowel(right)):
            return None, 0
        if medial:
            return self._medial(token, i, digit)
        if right:
            return self._initial(token, run, digit)
        return self._final(token, run, digit)

    def _medial(self, token: _Token, i: int, digit: bool):
        word, shape = token.word, token.shape
        left, right = shape[i - 1], shape[i + 1]
        if digit and left in _CONSONANTS and right in _CONSONANTS and not token.has_vowel:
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
            if token.caps and not _nearby(token, self._fold, adjacent=True):
                return None, 0
        return "medial", 0.999

    def _initial(self, token: _Token, run: str, digit: bool):
        word, shape, caps = token.word, token.shape, token.caps
        right = shape[1]
        # Iгӏа is an ordinal. I before a consonant can also be a numeral.
        if run == "I" and not self.keep_roman_numerals and right == "г":
            return "initial-ordinal", 0.95
        if right not in _INITIAL_VOWELS:
            return None, 0
        if caps and len(word) <= 3:
            return None, 0
        if digit:
            if word[1].isupper() and not caps:
                return None, 0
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

    def _final(self, token: _Token, run: str, digit: bool):
        shape = token.shape
        left = shape[-2]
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
) -> str:
    """Normalise palochka look-alikes in ``text``.

    ``normalize_palochka("к1ант Iу 1999 шарахь 1,5 км")``
    -> ``"кӏант ӏу 1999 шарахь 1,5 км"``
    """
    return PalochkaNormalizer(case=case, language=language, confusables=confusables).normalize(text)


def normalize_with_report(
    text: str,
    *,
    case: str = "keep-initial",
    language: str = "ce",
    confusables: Optional[Iterable[str]] = None,
):
    """Like :func:`normalize_palochka` but returns ``(text, [Change])``."""
    return PalochkaNormalizer(
        case=case, language=language, confusables=confusables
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
        help="also treat І/і, Ι/ι, ı, １, ١, ۱, ǀ and | as candidates",
    )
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

    confusables = DEFAULT_CONFUSABLES | EXTENDED_CONFUSABLES if args.extended else None

    norm = PalochkaNormalizer(case=args.case, language=args.language, confusables=confusables)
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
