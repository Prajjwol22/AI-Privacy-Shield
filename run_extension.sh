#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ -x .venv/bin/python ]]; then exec .venv/bin/python -m privacyshield.bridge "$@"; fi
exec python -m privacyshield.bridge "$@"
