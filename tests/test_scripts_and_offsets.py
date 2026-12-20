"""Regression cases for script boundaries, case and source offsets."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from palochka import (
    DEFAULT_CONFUSABLES, EXTENDED_CONFUSABLES, PalochkaNormalizer,
    main, normalize_palochka, normalize_with_report,
)


@pytest.mark.parametrize("text", [
    "сайтInstagram", "emailадрес", "онлайнIT", "сайтIllustrator",
    "мойGmailадрес", "текстlorem", "HTMLкод", "разделII", "словоÉlтекст",
])
def test_latin_runs_are_preserved(text):
    assert normalize_with_report(text) == (text, [])


def test_latin_and_chechen_in_same_text():
    assert normalize_palochka("сайтInstagram кIант кlант Iу") == "сайтInstagram кӏант кӏант ӏу"


@pytest.mark.parametrize("symbol", "1IlӀӏІ|１")
def test_ordinal_changes_only_suffix(symbol):
    norm = PalochkaNormalizer(confusables=DEFAULT_CONFUSABLES | EXTENDED_CONFUSABLES)
    source = f"Iг{symbol}а"
    out, changes = norm.normalize_with_report(source)
    assert out == norm(source) == norm(out) == "Iгӏа"
    assert [c.index for c in changes] == ([] if symbol == "ӏ" else [2])


def test_roman_guard_requires_boundary_and_respects_setting():
    assert normalize_palochka("кIг1а") == "кӏгӏа"
    assert PalochkaNormalizer(keep_roman_numerals=False)("Iг1а") == "Ӏгӏа"
    assert normalize_palochka("IIг1а I-г1а") == "IIгӏа I-гӏа"


def test_keep_initial_only_preserves_existing_word_initial_capitals():
    text = "тхо «Ӏумар» бӀешо тхо 1у. ӏу К1АНТ"
    norm = PalochkaNormalizer(case="keep-initial")
    result, changes = norm.normalize_with_report(text)
    assert result == norm(result) == norm(text) == "тхо «Ӏумар» бӏешо тхо ӏу. Ӏу КӀАНТ"
    assert text.index("Ӏ") not in [c.index for c in changes]
    assert normalize_palochka("тхо Ӏумар") == "тхо Ӏумар"
    assert normalize_palochka("тхо Ӏумар", case="preserve") == "тхо ӏумар"


SOURCE = "🙂abc\r\nк1ант\rӏу\nтхо Ӏумар\r\n"
EXPECTED = "🙂abc\r\nкӏант\rӀу\nтхо Ӏумар\r\n"


def test_file_api_preserves_line_endings(tmp_path):
    src, dst = tmp_path / "in", tmp_path / "out"
    src.write_bytes(SOURCE.encode())
    assert PalochkaNormalizer(case="keep-initial").normalize_file(src, dst) == EXPECTED
    assert dst.read_bytes() == EXPECTED.encode()


def test_cli_report_offsets(tmp_path):
    src, dst, report = (tmp_path / name for name in ("in", "out", "report"))
    src.write_bytes(SOURCE.encode())
    assert main([str(src), "-o", str(dst), "--report", str(report),
                 "--case", "keep-initial"]) == 0
    assert dst.read_bytes() == EXPECTED.encode()
    records = [json.loads(line) for line in report.read_text(encoding="utf-8").splitlines()]
    assert [r["index"] for r in records] == [SOURCE.index("1"), SOURCE.index("ӏ")]
    for record in records:
        assert SOURCE[record["index"]] == record["old"]
        assert EXPECTED[record["index"]] == record["new"]


def test_cli_pipes_preserve_line_endings():
    script = Path(__file__).resolve().parents[1] / "palochka.py"
    proc = subprocess.run([sys.executable, str(script), "-", "--case", "keep-initial"],
                          input=SOURCE.encode(), capture_output=True, check=True)
    assert proc.stdout == EXPECTED.encode()
