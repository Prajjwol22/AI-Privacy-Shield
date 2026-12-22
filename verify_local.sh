#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
bash verify_extension.sh
reports=$(mktemp -d)
trap 'rm -rf "$reports"' EXIT
for mode in "Rules only" Fast Advanced "Maximum protection"; do
  python -m privacyshield.benchmark_cli --mode "$mode" --output "$reports/$mode.json"
done
