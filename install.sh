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
"$python_bin" -m venv .venv || { echo "Check Python 3.12 venv support (on Ubuntu, python3.12-venv)."; exit 1; }
.venv/bin/python -m pip install --only-binary=:all: --upgrade pip==26.3.1
.venv/bin/python -m pip install --only-binary=:all: -r requirements.txt -r requirements-fast.txt
.venv/bin/python -m pip check
.venv/bin/python -m privacyshield.selfcheck
echo "Start with bash run_extension.sh"
