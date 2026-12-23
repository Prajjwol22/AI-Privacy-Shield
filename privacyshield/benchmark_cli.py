import argparse
import json
from pathlib import Path
from .engine import model_for_mode
from .evaluation import EVALUATION_CASES, VALIDATION_CASES, CREDENTIAL_CASES, evaluate_model

ROOT = Path(__file__).resolve().parents[1]


def suites():
    return {
        "Development": EVALUATION_CASES,
        "Previously tuned validation": VALIDATION_CASES,
        "Credentials": CREDENTIAL_CASES,
        "New challenge (synthetic)": json.loads((ROOT / "benchmarks/challenge.json").read_text(encoding="utf-8")),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=["Rules only", "Fast", "Advanced", "Maximum protection"],
        default="Rules only",
    )
    parser.add_argument("--output", default="benchmark-results.json")
    args = parser.parse_args()
    model = model_for_mode(args.mode)
    reports = [evaluate_model(model, args.mode, cases, name) for name, cases in suites().items()]
    Path(args.output).write_text(json.dumps(reports, indent=2))
    for report in reports:
        print(json.dumps(report["metrics"]))


if __name__ == "__main__":
    main()
