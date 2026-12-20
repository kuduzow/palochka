"""Compare palochka restoration and unwanted edits. See docs/benchmark.md."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from palochka import PalochkaNormalizer  # noqa: E402
from tools.compare import DIRTY, MASK, compare, controls, footnotes, rows, sources, verify  # noqa: E402


# Umishov & Grigorian, WMT26, Appendix F (automatic steps only).
INITIAL = re.compile(r"^1(?=[а-яА-ЯёЁӀӏ])")
ADJACENT = re.compile(r"(?<=[а-яА-ЯёЁӀӏ])1|1(?=[а-яА-ЯёЁӀӏ])")


def wmt26(text):
    return ADJACENT.sub("ӏ", INITIAL.sub("Ӏ", text))


def external_models(root):
    """Use only the three source files specified in the reproduction guide."""
    files = {
        "normalize_ce.py": "77e901a9f936613893817e6c49add9bc9b5f70aedc75d48f1b88712b2c81c694",
        "ingush_text/_text.py": "78e8016cb72dc2933f3e68565ccd94b584df2995fa1c6eecd6b020942f6d51f4",
        "ingush_text/palochka.py": "f4f4e98482199be745381816e4c059205238abd48da1af0d48c5267cf224fe53",
    }
    for path, checksum in files.items():
        verify(root / "baselines" / path, checksum)

    sys.path.insert(0, str(root.resolve()))
    try:
        from baselines.normalize_ce import normalize_ce
        from baselines.ingush_text.palochka import fix_palochka_text, normalize_palochka_display
    finally:
        sys.path.pop(0)

    return {
        # Avoid changing the number of code points through accent folding.
        "normalize_ce": lambda s: normalize_ce(s, eliminate_nonchechen_diacritics=False),
        "ingush_display": normalize_palochka_display,
        "ingush_ocr": fix_palochka_text,
    }


def records(path):
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            yield json.loads(line)


def restoration(models, texts, symbols):
    return {
        symbol: compare(models, ((MASK.sub(symbol, s), s) for s in texts))
        for symbol in symbols
    }


def collection_suite(models, chechen, control_texts):
    """Score two local iterables of strings and return only aggregate counts."""
    texts = {s.strip() for s in chechen if MASK.search(s) and not DIRTY.search(s)}
    negatives = {s.strip() for s in control_texts} - {""}
    symbols = "1IliІ"
    candidates = frozenset(symbols)
    return {
        "restoration": restoration(models, texts, symbols),
        "footnotes": footnotes(models, texts),
        "digits": controls(models, texts, gaps=True),
        "controls": controls(models, negatives),
        "controls_with_candidates": controls(
            models, (s for s in negatives if not candidates.isdisjoint(s))
        ),
    }


def public_suite(root, download, external):
    files = [f"hold_{key}.parquet" for key in ("t", "g", "p", "gd", "s")]
    sources(root, download, ["eval.jsonl", *files])
    models = {"palochka": PalochkaNormalizer(), "wmt26": wmt26}
    if external:
        models.update(external_models(root))
    wmt = [r for r in records(root / "eval.jsonl") if not r["is_bad_source"]]
    texts = [r["target"] for r in wmt]
    russian = {text for file in files for text in rows(root / file)}
    return {
        "wmt24pp": restoration(models, texts, "1Ili"),
        "footnotes": footnotes(models, texts),
        "ud_ru": controls(models, russian, gaps=True),
        "english": controls(models, {r["source"] for r in wmt}),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"), help="Public data cache")
    parser.add_argument("--download", action="store_true", help="Download missing public data")
    parser.add_argument("--external", action="store_true",
                        help="Run trusted third-party Python files in DATA/baselines")
    args = parser.parse_args()
    results = public_suite(args.data, args.download, args.external)
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
