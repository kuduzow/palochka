# -*- coding: utf-8 -*-
"""Regression tests on real sentences from Chechen books.

The fixtures in ``data/real_sentences.jsonl`` were extracted from PDFs in the
NEB Chechen library (ABBYY FineReader text layers).  Every palochka in the
reference sentence was randomly replaced with ``1``, ``I`` or ``l``; the
normaliser must restore the reference exactly, without touching the real
numbers, Latin numerals or punctuation around it.

Run with:  python3 -m pytest tests/ -q
"""
import json
from pathlib import Path

import pytest

from palochka import PalochkaNormalizer

DATA = Path(__file__).resolve().parent / "data" / "real_sentences.jsonl"
CASES = [
    json.loads(line)
    for line in DATA.read_text(encoding="utf-8").splitlines()
    if line.strip()
]


@pytest.fixture(scope="module")
def norm():
    return PalochkaNormalizer(case="preserve")


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_real_book_sentence(norm, case):
    # The reference must already be a fixed point...
    assert norm(case["gold"]) == case["gold"]
    # ...and the corrupted version must come back to it exactly.
    assert norm(case["corrupted"]) == case["gold"]
    assert len(case["corrupted"]) == len(case["gold"])
