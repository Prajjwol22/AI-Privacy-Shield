#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
python_bin=python3.12
if ! command -v "$python_bin" >/dev/null; then python_bin=python3; fi
if ! "$python_bin" -c 'import sys; sys.exit(sys.version_info[:2] != (3,12))'; then
  echo "Activate a Python 3.12 environment and try again."
  exit 1
fi
if [[ -e .venv || -L .venv ]]; then
  echo "This folder already contains .venv. Use a fresh extract to install, or bash run_extension.sh to start."
  exit 1
fi
"$python_bin" -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: --upgrade pip==26.3.1
.venv/bin/python -m pip install --only-binary=:all: -r requirements.txt -r requirements-fast.txt
.venv/bin/python -m pip check
.venv/bin/python - <<'PY'
from privacyshield.bridge import scan
from privacyshield.engine import model_for_mode
out=scan("Name: Taylor Young\nPassword: dummy-test-only",model_for_mode("Fast"),True)
if "dummy-test-only" in str(out) or "Taylor Young" in out["preview"]:
    raise SystemExit("Local self-check failed.")
print("Fast mode ready. Start with bash run_extension.sh")
PY
