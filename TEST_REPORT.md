# AI Privacy Shield 2.2 RC2 verification

RC2 verification is in progress. The results below were recorded for RC1. The first hosted Linux run passed the Chromium scenarios and found advisories in the Python environment's bundled pip 25.0.1 in a separate security job. RC2 updates pip before dependency installation and adds credential regression cases.

**22 December 2026 · Linux x86-64 · Python 3.12.16 · Node 24.24.0**

The release candidate uses the 2.1 workspace copy as its baseline. The original project folders remain separate. The owner's Mac, browser profile and live conversations were not part of this validation.

## Results

| Check | Result | Scope |
| --- | --- | --- |
| Python unittest | 101 passed, 0 skipped | Rules, spaCy small and large, merged mode, Unicode, malformed and repeated inputs, performance, parser worker, dashboard, CLI, bridge and restore policy |
| Node test | 52 passed, 0 skipped | Logic, permissions, adapter fixtures, encrypted integration, negative paths and dependency boundary |
| Synthetic measurements | 536 executions | 134 cases in each of four modes. Errors recorded below |
| Syntax and dependencies | Passed | Python compile, JavaScript and shell syntax, pip check and fresh Fast installation |
| Static analysis | 6 low, 0 medium or high | Bandit 1.9.4 on app.py and privacyshield. Four labels or regex patterns flagged as possible passwords. Two subprocess warnings reviewed for fixed Python executable, allowed suffix and no shell |
| Dependency review | No critical findings identified in checked scope | npm audit returned zero findings. pip-audit 2.10.1 found none for the auditable Fast install. Full environment reported one moderate Pillow advisory |
| Chromium fixture test | **Blocked at launch** | Chrome for Testing 151.0.7922.34 could not open its process singleton socket in this workspace. No browser assertions completed |
| Live sites and macOS | **Unverified** | No protected send or response read validated against real ChatGPT, Gemini or Claude. No macOS installation or browser permission prompts verified |

The integration tests execute the actual panel, adapter, Web Crypto and Python loopback service. They simulate browser tab APIs, editor commands and DOM layout with jsdom. They verify approval invalidation, single-click handling, offline and missing receiver behavior, ordinary text, writing blocks, tables, lists, code, manual fallback and the absence of the test name and password in website-bound messages. These checks do not establish that a real provider accepts those events, that all secret formats are detected, or that a chat was delivered.

The two spaCy model wheels, version 3.8.0, are absent from the PyPI advisory index. Their hashes are pinned in the requirements files. A hash check does not audit model contents. The dashboard's Pillow 13.0.0 advisory is documented in [SECURITY.md](SECURITY.md). No critical vulnerability was identified in the reviewed scope. This is a limited review, without independent penetration testing or security certification.

## Synthetic detection results

Cells show the number of cases with an exact match for every span and category. These development and regression examples have informed previous changes. There is no independent production dataset in this distribution.

| Mode | Development / 50 | Tuned validation / 30 | Credentials / 24 | Challenge / 30 |
| --- | ---: | ---: | ---: | ---: |
| Rules only | 29 | 16 | 24 | 26 |
| Fast | 50 | 30 | 22 | 29 |
| Advanced | 49 | 28 | 24 | 29 |
| Maximum protection | 50 | 29 | 22 | 29 |

The credentials suite includes positive and negative examples across several categories. Fast and Maximum each found 23 annotated spans with two extra detections. Advanced and Rules only found 23 with no extras. These are small synthetic samples. On the challenge, Advanced missed one span, Rules only missed six, and Fast and Maximum had one extra each. In one run, Fast averaged 3.66 ms per credentials case after model warmup. This excludes installation, loading, network and website rendering. Performance varies by input and machine.

## Reproduce

From a fresh source directory with Python 3.12 and Node 24, use a separate verification environment. This includes the optional dashboard for its tests. Keep local data out of the test environment.

```bash
python3.12 -m venv .venv-tests
source .venv-tests/bin/activate
python -m pip install --only-binary=:all: --upgrade pip==26.3.1
python -m pip install -r requirements-dashboard.txt -r requirements-models.txt playwright==1.66.1
npm ci --ignore-scripts
bash verify_local.sh
npm audit
python -m playwright install chromium
python browser_tests/e2e.py
```

Stop any running bridge before the Chromium test. It uses port 8765, a temporary profile and intercepted provider pages. You can set CHROMIUM to the absolute path of a compatible Chrome for Testing executable. The test loads the panel as an extension page and exercises the top-frame adapter on simulated sites. It does not test the physical side-panel button. A successful browser run is still required before a stable release.

For an additional offline benchmark with independently labeled data, see [EXTERNAL_EVALUATION.md](EXTERNAL_EVALUATION.md). Use a frozen local JSONL with text and entities containing zero-based start, exclusive end and category. Run the following with the agreed source revision and expected file digest.

```bash
python -m privacyshield.external_benchmark external-data/holdout.jsonl --mode Fast --source "$SOURCE_REVISION" --sha256 "$EXPECTED_SHA256"
```

For the dashboard, activate the verification environment and run `bash run_local.sh` with synthetic inputs only. Use the independent audit environment below to inspect the default install. Dependency audits query public package metadata and require network access. They need no prompts or documents.

```bash
python3.12 -m venv .venv-audit
.venv-audit/bin/python -m pip install --only-binary=:all: --upgrade pip==26.3.1
.venv-audit/bin/python -m pip install pip-audit==2.10.1 bandit==1.9.4
.venv-audit/bin/pip-audit --path .venv/lib/python3.12/site-packages
.venv-audit/bin/pip-audit --path .venv-tests/lib/python3.12/site-packages
.venv-audit/bin/bandit -r privacyshield app.py
```

The audit commands expect the default .venv from the installer and the verification environment above. Bandit exits nonzero when reporting low-severity findings. Review every advisory, skipped package and result before publishing. The optional workflow runs only when started manually.
