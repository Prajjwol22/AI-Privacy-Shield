#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
for file in *.sh *.command; do bash -n "$file"; done
for file in extension/*.js browser_tests/*.cjs; do node --check "$file"; done
python -m compileall -q privacyshield tests app.py browser_tests
python - <<'PY'
import unittest
suite = unittest.defaultTestLoader.discover("tests")
result = unittest.TextTestRunner(verbosity=2).run(suite)
if not result.wasSuccessful() or result.skipped or not result.testsRun:
    raise SystemExit("Tests failed, skipped or missing. Check the full verification dependencies.")
PY
npm test
python -m pip check
echo "Local tests completed. Chromium has a separate required check in browser_tests/e2e.py."
