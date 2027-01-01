#!/usr/bin/env python3
"""Check a JSONL file of short OCR lines with "raw" and "reference" fields.

Align the two original strings before scoring each profile. A character
is scored only if all optimal edit paths agree on its counterpart, including
the reverse mapping. The tool prints counts, never the lines themselves.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from palochka import (  # noqa: E402
    DEFAULT_CONFUSABLES,
    EXTENDED_CONFUSABLES,
    PALOCHKA_CHARS,
    PalochkaNormalizer,
)

EXTENDED = DEFAULT_CONFUSABLES | EXTENDED_CONFUSABLES


def _costs(a: str, b: str) -> list[list[int]]:
    """Levenshtein distance between each pair of prefixes."""
    rows = [list(range(len(b) + 1))]
    for i, x in enumerate(a):
        prev = rows[-1]
        row = [i + 1]
        for j, y in enumerate(b):
            row.append(min(prev[j] + (x != y), prev[j + 1] + 1, row[-1] + 1))
        rows.append(row)
    return rows


def alignment(raw: str, reference: str) -> dict[int, int | None]:
    """Map unambiguous input positions to reference positions or gaps."""
    if raw == reference:
        return {i: i for i in range(len(raw))}
    costs = _costs(raw, reference)
    suffix = [row[::-1] for row in reversed(_costs(raw[::-1], reference[::-1]))]
    distance = costs[-1][-1]
    targets = [[] for _ in raw]
    sources = [[] for _ in reference]
    for i, row in enumerate(costs):
        for j, cost in enumerate(row):
            # Keep exactly the edges on a shortest path.
            if cost + suffix[i][j] != distance:
                continue
            if i < len(raw) and cost + 1 + suffix[i + 1][j] == distance:
                targets[i].append(None)
            if j < len(reference) and cost + 1 + suffix[i][j + 1] == distance:
                sources[j].append(None)
            if i < len(raw) and j < len(reference):
                edit = int(raw[i] != reference[j])
                if cost + edit + suffix[i + 1][j + 1] == distance:
                    targets[i].append(j)
                    sources[j].append(i)
    return {
        i: js[0] for i, js in enumerate(targets)
        if len(js) == 1 and (js[0] is None or sources[js[0]] == [i])
    }


def evaluate(records) -> dict:
    normalizers = {
        "default": PalochkaNormalizer(case="keep"),
        "extended": PalochkaNormalizer(case="keep", confusables=EXTENDED),
        "book_ocr": PalochkaNormalizer(case="keep", book_ocr=True),
    }
    counts = {p: Counter(restored=0, missed=0, changed_correct=0,
                         changed_ocr_error=0, ambiguous=0) for p in normalizers}
    lines = 0
    for record in records:
        lines += 1
        raw, ref = record["raw"], record["reference"]
        candidates = [i for i, c in enumerate(raw) if c in EXTENDED]
        if not candidates:
            continue
        # Some sources transcribe both shapes as Ӏ. Never alter the input
        # passed to the normalizer, even when case is unspecified.
        if record.get("visual_only"):
            pairs = alignment(raw.replace("ӏ", "Ӏ"), ref.replace("ӏ", "Ӏ"))
        else:
            pairs = alignment(raw, ref)
        for profile, norm in normalizers.items():
            out = norm(raw)
            if len(raw) != len(out) or any(
                x != y and (x in PALOCHKA_CHARS or x not in norm.confusables or y not in PALOCHKA_CHARS)
                for x, y in zip(raw, out)
            ):
                raise ValueError(f"Invalid substitution on line {lines}, profile {profile}")
            counter = counts[profile]
            for i in candidates:
                if raw[i] not in norm.confusables:
                    continue
                if i not in pairs:
                    counter["ambiguous"] += 1
                    continue
                j = pairs[i]
                expected = None if j is None else ref[j]
                if expected in PALOCHKA_CHARS:
                    counter["restored" if out[i] in PALOCHKA_CHARS else "missed"] += 1
                elif out[i] != raw[i]:
                    key = "changed_correct" if raw[i] == expected else "changed_ocr_error"
                    counter[key] += 1
    return {"lines": lines, **counts}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pairs", type=Path, help="one OCR line and its transcription per JSON record")
    args = parser.parse_args()
    with args.pairs.open(encoding="utf-8") as records:
        print(json.dumps(evaluate(json.loads(s) for s in records if s.strip()), indent=2))


if __name__ == "__main__":
    main()
