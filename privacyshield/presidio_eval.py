"""Offline external benchmark. Read a frozen public synthetic corpus, emit only totals."""

import argparse
import hashlib
import json
import time
from pathlib import Path

from .engine import model_for_mode
from .external_benchmark import score_external

REVISION = "2431f15b73607b0018f1dd13b1c03c6432e830d4"
EXPECTED = "ec08a771ba8135314cafb60752b2295212222ba3a4cd75d73811839c699e0012"
LABELS = {
    "STREET_ADDRESS": "ADDRESS",
    "ORGANIZATION": "ORG",
    "PERSON": "PERSON",
    "GPE": "LOCATION",
    "CREDIT_CARD": "CARD",
    "US_SSN": "SSN",
    "EMAIL_ADDRESS": "EMAIL",
    "PHONE_NUMBER": "PHONE",
    "IP_ADDRESS": "IP_ADDRESS",
}
MODES = ("Rules only", "Fast", "Advanced", "Maximum protection")


def select_rows(samples):
    # Freeze the cohort before model selection. No prediction-based exclusions.
    seen, rows = {}, []
    excluded = duplicates = negatives = 0
    for sample in samples:
        text, spans = sample["full_text"], sample["spans"]
        if text in seen:
            if seen[text] != spans:
                raise ValueError("Conflicting annotations.")
            duplicates += 1
            continue
        seen[text] = spans
        if any(s["entity_type"] not in LABELS for s in spans):
            excluded += 1
            continue
        entities = [
            dict(start=s["start_position"], end=s["end_position"],
                 category=LABELS[s["entity_type"]], value=s["entity_value"])
            for s in spans
        ]
        rows.append({"text": text, "entities": entities})
        negatives += not entities
    return rows, dict(duplicates=duplicates, unsupported=excluded, negatives=negatives)


def load_dataset(path):
    with path.open("rb") as f:
        raw = f.read(2_000_001)
    if len(raw) > 2_000_000 or hashlib.sha256(raw).hexdigest() != EXPECTED:
        raise ValueError("Expected the pinned Presidio Research synth_dataset_v2.json.")
    return select_rows(json.loads(raw))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--mode", choices=MODES)
    args = parser.parse_args()
    rows, summary = load_dataset(args.dataset)
    print(json.dumps(dict(revision=REVISION, sha256=EXPECTED, included=len(rows), **summary)))
    for mode in (args.mode,) if args.mode else MODES:
        model = model_for_mode(mode)
        start = time.perf_counter()
        results = score_external(rows, model)
        print(json.dumps(dict(mode=mode, seconds=round(time.perf_counter()-start, 3), **results)))


if __name__ == "__main__":
    main()
