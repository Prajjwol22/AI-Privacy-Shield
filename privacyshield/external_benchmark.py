"""Evaluate local, separately annotated JSONL; reports contain aggregate metrics only."""

import argparse
import hashlib
import json
from pathlib import Path
from collections import Counter
from .engine import CATEGORY_LABELS, detect_sensitive, model_for_mode, validate_text, model_version
from .evaluation import score_counts

MAX_LINE_BYTES = 2_000_000


def coverage(spans):
    return {i for a, b, _ in spans for i in range(a, b)}


def score_external(rows, model):
    totals = Counter()
    categories = {cat: Counter() for cat in CATEGORY_LABELS}
    cases = passes = gold_chars = covered_chars = pred_chars = 0
    for row in rows:
        text = row["text"]
        validate_text(text)
        gold = set()
        for entity in row["entities"]:
            a, b, c = entity["start"], entity["end"], entity["category"]
            if (
                type(a) is not int
                or type(b) is not int
                or not 0 <= a < b <= len(text)
                or c not in CATEGORY_LABELS
            ):
                raise ValueError("Invalid benchmark annotation.")
            if "value" in entity and entity["value"] != text[a:b]:
                raise ValueError("Annotation text mismatch.")
            if (a, b, c) in gold:
                raise ValueError("Duplicate annotation.")
            gold.add((a, b, c))
        actual = {
            (e["start"], e["end"], e["category"])
            for e in detect_sensitive(text, dict.fromkeys(CATEGORY_LABELS, True), model)
        }
        for tag, spans in (("TP", gold & actual), ("FP", actual - gold), ("FN", gold - actual)):
            totals[tag] += len(spans)
            for a, b, c in spans:
                categories[c][tag] += 1
        g, p = coverage(gold), coverage(actual)
        gold_chars += len(g)
        pred_chars += len(p)
        covered_chars += len(g & p)
        cases += 1
        passes += gold == actual
    if not cases:
        raise ValueError("Empty benchmark.")
    return {
        "cases": cases,
        "exact_passes": passes,
        "model_version": model_version(model),
        **score_counts(totals["TP"], totals["FP"], totals["FN"]),
        "character_recall": covered_chars / gold_chars if gold_chars else None,
        "character_precision": covered_chars / pred_chars if pred_chars else None,
        "gold_characters": gold_chars,
        "covered_characters": covered_chars,
        "categories": {c: score_counts(v["TP"], v["FP"], v["FN"]) for c, v in categories.items()},
    }


def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def jsonl_rows(path):
    with path.open("rb") as f:
        while True:
            line = f.readline(MAX_LINE_BYTES + 1)
            if not line:
                break
            if len(line) > MAX_LINE_BYTES:
                raise ValueError("Benchmark line too large.")
            if line.strip():
                yield json.loads(line)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("jsonl", type=Path)
    p.add_argument(
        "--mode", default="Fast", choices=["Rules only", "Fast", "Advanced", "Maximum protection"]
    )
    p.add_argument(
        "--source", required=True, help="Public dataset name and revision, not source text."
    )
    p.add_argument("--sha256", required=True, help="Frozen SHA-256 of the evaluation input.")
    p.add_argument("--output", type=Path, default=Path("benchmark-external.json"))
    args = p.parse_args()
    try:
        digest = sha256(args.jsonl)
        if digest != args.sha256.lower() or args.output.resolve() == args.jsonl.resolve():
            raise ValueError("Input hash or output path invalid.")
        result = score_external(jsonl_rows(args.jsonl), model_for_mode(args.mode))
        if sha256(args.jsonl) != digest:
            raise ValueError("Input changed during scoring.")
        result.update(dataset_source=args.source, dataset_sha256=digest, mode=args.mode)
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
    except Exception:
        p.exit(1, "Benchmark failed: check format, frozen hash, unused output path and model.\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
