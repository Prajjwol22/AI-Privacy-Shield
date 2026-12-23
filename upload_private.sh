#!/bin/bash
# Optional private staging only. Never upload the user's working directory.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
python3 - "$stage" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

root = Path.cwd()
dest = Path(sys.argv[1])
manifest = Path("RELEASE.json")
if manifest.is_symlink() or not manifest.is_file():
    raise SystemExit("Use a fresh copy of the packaged candidate.")
for name, digest in json.loads(manifest.read_text()).items():
    source = root / name
    if not source.is_relative_to(root) or source.resolve() != source or ".git" in source.parts:
        raise SystemExit("Unexpected path in manifest.")
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit("A release file changed. No upload attempted.")
    out = dest / name
    out.parent.mkdir(exist_ok=True,parents=True)
    out.write_bytes(data)
    out.chmod(0o755 if out.suffix in {".sh",".command"} else 0o644)
(dest / manifest).write_bytes(manifest.read_bytes())
PY
(
  cd "$stage"
  git init -q -b main
  git add --force -- .
  git -c user.name="AI Privacy Shield" -c user.email="release@example.invalid" commit -q -m "Prepare AI Privacy Shield 2.3 release candidate 1"
  if [[ "${1:-}" = "--check" ]]; then
    git ls-files
    exit 0
  fi
  if [[ "$#" != 0 ]]; then echo "Use no arguments to upload or --check to review the file list."; exit 1; fi
  command -v gh >/dev/null || { echo "Install GitHub CLI and sign in first."; exit 1; }
  export GH_HOST=github.com
  gh auth status --active --hostname github.com
  gh repo create AI-Privacy-Shield --private --source=. --remote=origin --push
  gh repo view --json url,visibility
)
