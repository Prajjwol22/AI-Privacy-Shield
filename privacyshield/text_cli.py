"""Offline, dependency-light, irreversible plain-text redaction."""

import argparse
import sys
from .engine import CATEGORY_LABELS, MAX_TEXT, detect_sensitive, model_for_mode, protect_text


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=["Rules only", "Fast", "Advanced", "Maximum protection"],
        default="Rules only",
    )
    parser.add_argument(
        "--review-required",
        action="store_true",
        required=True,
        help="Acknowledge output is unreviewed and must be manually inspected.",
    )
    args = parser.parse_args(argv)
    try:
        raw = sys.stdin.buffer.read(MAX_TEXT * 4 + 1)
        if len(raw) > MAX_TEXT * 4:
            raise ValueError("Input too large")
        text = raw.decode("utf-8")
        findings = detect_sensitive(
            text, dict.fromkeys(CATEGORY_LABELS, True), model_for_mode(args.mode)
        )
        output, _ = protect_text(text, findings)
        sys.stdout.buffer.write(output.encode("utf-8"))
    except Exception:
        print("Redaction failed; check UTF-8 input size and model installation.", file=sys.stderr)
        return 1
    print("Unreviewed output; manually check for missed sensitive information.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
