"""Reference alignment must be independent of the normalizer's decisions."""

from tools.evaluate_ocr import alignment, evaluate


def test_alignment_around_missing_and_spurious_characters():
    assert alignment("к1ант", "кӏант") == dict(enumerate(range(5)))
    assert alignment("а1б", "аб") == {0: 0, 1: None, 2: 1}
    assert alignment("аб", "аӏб") == {0: 0, 1: 2}
    # No unique mapping between a single slot and two identical strokes.
    assert alignment("а11б", "аӏб") == {0: 0, 3: 2}
    assert alignment("а1б", "аӏӏб") == {0: 0, 2: 3}


def test_ocr_metrics_separate_misses_false_changes_and_ambiguity():
    scores = evaluate([
        {"raw": "йо1", "reference": "йоӀ"},
        {"raw": "кІант", "reference": "кӏант"},
        {"raw": "к|ант", "reference": "кӏант"},
        {"raw": "кiант", "reference": "кӏант"},
        {"raw": "1", "reference": "Ӏ"},
        {"raw": "не1", "reference": "не1"},
        {"raw": "не1", "reference": "не"},
        {"raw": "маь11е", "reference": "маьӀе"},
        {"raw": "1 кг", "reference": "1 кг"},
    ])
    assert scores["lines"] == 9
    assert scores["default"] == dict(restored=2, missed=2, changed_correct=0,
                                     changed_ocr_error=0, ambiguous=2)
    assert scores["extended"] == dict(scores["default"], restored=3)
    assert scores["book_ocr"] == dict(restored=4, missed=1, changed_correct=1,
                                      changed_ocr_error=1, ambiguous=2)
