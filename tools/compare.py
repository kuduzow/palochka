"""Load verified benchmark data and score letter restoration and unwanted edits."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
from tempfile import NamedTemporaryFile
from urllib.request import urlopen


HERE = Path(__file__).resolve().parent
PAL = "Ӏӏ"
MASK = re.compile(f"[{PAL}]")
DIRTY = re.compile("[а-яёА-ЯЁ][1IliІі]|[1IliІі][а-яёА-ЯЁ]")
RU_SPACE = (re.compile(r"(?<!\w)1[ \u00a0]+(?=[А-Яа-яёЁ])"),
            re.compile(r"(?<=[А-Яа-яёЁ])[ \u00a0]+1(?!\w)"))


def verify(path, sha):
    digest = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != sha:
        raise ValueError(f"Unexpected SHA-256 for {path}: {digest.hexdigest()}")


def sources(root, download, names):
    manifest = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    for name in names:
        item = manifest[name]
        path = root / name
        if path.exists() or not download:
            verify(path, item["sha256"])
            continue

        path.parent.mkdir(parents=True, exist_ok=True)
        output = NamedTemporaryFile(dir=path.parent, delete=False)
        temp = Path(output.name)
        try:
            with output, urlopen(item["url"], timeout=120) as src:
                shutil.copyfileobj(src, output)
            verify(temp, item["sha256"])
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def rows(path):
    import duckdb  # Only Parquet input requires this optional dependency.

    for (text,) in duckdb.read_parquet(str(path)).project("text").fetchall():
        yield text


def compare(models, pairs):
    report = {name: dict(misses=0, case_differences=0, other_edits=0) for name in models}
    lines = positions = 0
    for source, gold in pairs:
        lines += 1
        positions += sum(x in PAL and y not in PAL for x, y in zip(gold, source))
        for name, model in models.items():
            pred = model(source)
            if not len(pred) == len(gold) == len(source):
                raise ValueError(f"{name}: character offsets changed on line {lines}")
            if pred == gold:
                continue
            for x, y, z in zip(gold, source, pred):
                if x in PAL and y not in PAL:
                    if z not in PAL:
                        report[name]["misses"] += 1
                    elif x != z:
                        report[name]["case_differences"] += 1
                elif x not in PAL and z != y:
                    report[name]["other_edits"] += 1
    return dict(lines=lines, positions=positions, **report)


def controls(models, texts, gaps=False):
    lines = probes = 0
    edits = {name: dict(lines_changed=0, digits_changed=0) for name in models}
    for s in texts:
        lines += 1
        for name, model in models.items():
            edits[name]["lines_changed"] += model(s) != s
        for pattern in RU_SPACE if gaps else ():
            for match in pattern.finditer(s):
                i = match.start()
                joined = s[:i] + "1" + s[match.end():]
                probes += 1
                for name, model in models.items():
                    edits[name]["digits_changed"] += model(joined)[i] != "1"
    return dict(lines=lines, probes=probes, **edits)


def footnotes(models, texts):
    # One reproducibly chosen insertion per line, excluding words that
    # contain palochka. Score only the inserted marker.
    result = dict(probes=0, **dict.fromkeys(models, 0))
    for text in texts:
        words = list(re.finditer(r"\b[а-яёА-ЯЁ]{2,}\b", text))
        if not words:
            continue
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        i = words[int.from_bytes(digest[:4], "big") % len(words)].end()
        edited = text[:i] + "1" + text[i:]
        result["probes"] += 1
        for name, model in models.items():
            result[name] += model(edited)[i] != "1"
    return result
