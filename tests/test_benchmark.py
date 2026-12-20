"""Small fixtures for the offline benchmark, without corpus downloads."""
import pytest

from tools.benchmark import collection_suite, restoration, wmt26
from tools.compare import controls, footnotes


def test_separate_missed_letters_case_and_collateral_edits():
    models = {"wmt26": wmt26, "identity": lambda text: text}
    row = restoration(models, ["кӀант 1кг"], "1")["1"]
    assert row["positions"] == 1
    assert row["wmt26"] == {"misses": 0, "case_differences": 1, "other_edits": 1}
    assert row["identity"]["misses"] == 1
    with pytest.raises(ValueError, match="offsets"):
        restoration({"drops_text": lambda text: ""}, ["кӏант"], "1")


def test_probe_digits_are_scored_individually():
    result = controls({"wmt26": wmt26}, ["1 кг и том 1"], gaps=True)
    assert result["probes"] == 2
    assert result["wmt26"] == {"lines_changed": 0, "digits_changed": 2}


def test_footnotes_skip_ineligible_lines_and_score_only_inserted_digits():
    models = {"wmt26": wmt26, "identity": lambda text: text}
    result = footnotes(models, ["кӏант", "2001", "тхо", "I like it."])
    assert result == {"probes": 1, "wmt26": 1, "identity": 0}


def test_collection_uses_unique_clean_texts_and_separate_controls():
    chechen = iter(["кӏант 1 кг", " кӏант 1 кг ", "кӏант к1ант", "тхо"])
    negatives = iter(["I like it", " I like it ", "Іван", "том 1", "текст", " "])
    result = collection_suite({"wmt26": wmt26}, chechen, negatives)
    assert set(result["restoration"]) == set("1IliІ")
    for symbol, row in result["restoration"].items():
        assert row["lines"] == row["positions"] == 1
        assert row["wmt26"]["misses"] == (0 if symbol == "1" else 1)
    assert result["footnotes"] == {"probes": 1, "wmt26": 1}
    # The same digit is tested once against each neighbouring word.
    assert result["digits"]["probes"] == result["digits"]["wmt26"]["digits_changed"] == 2
    assert result["controls"]["lines"] == 4
    assert result["controls_with_candidates"]["lines"] == 3
    assert result["controls"]["wmt26"]["lines_changed"] == 0
