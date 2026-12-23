# AI Privacy Shield 2.3 RC1 verification

[Cross-platform run](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/runs/51251056927) · [Tested source](https://github.com/Prajjwol22/AI-Privacy-Shield/commit/e156a5e103f238ff670f53e4b1846aef3dab2b50) · [Workflow](.github/workflows/verify.yml)

The platform update changes installation, startup and document processing. It does not change the detection model, restoration policy or browser permissions. Retain the same precautions as for 2.2. Use synthetic data and review all output.

## Platform checks

| Hosted runner | Python | Node | Chromium scenarios |
| --- | ---: | ---: | ---: |
| [Windows Server 2025 x64](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/runs/51251056927/job/158310295128) | 114 passed | 52 passed | 9 passed |
| [Ubuntu](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/runs/51251056927/job/158310295283) | 114 passed | 52 passed | 9 passed |
| [macOS 26](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/runs/51251056927/job/158310295252) | Queued at report time | Queued | Queued |

Windows ran the batch installer, checked the launcher with `--check` and confirmed that a second install refuses to overwrite the environment. Ubuntu used the Bash installer. Both ran the Fast model self-check and the complete document suite.

In the [initial macOS check](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/runs/51250546411/job/158308604633) the installer, model check and 114 Python tests passed. Six Node integration cases failed in their shared startup hook. The harness now waits for a complete line from the local bridge and deliberately splits startup output across writes to exercise that path.

The browser scenarios load the unpacked extension in headless Chromium and exercise simulated provider interfaces through the panel page. They do not test the physical Chrome side panel, real user accounts or live site changes. The Windows runner uses a server OS. It cannot verify Windows 11 Explorer double-click behavior, SmartScreen or every managed machine policy.

### Windows document processing

The [first Windows run](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/runs/51249864740/job/158306339602) exposed four PDF and DOCX failures. The Windows binding requires a string for a job name. A separate [worker check](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/runs/51250418255) confirmed all 16 document tests passed after assigning a unique name. The full suite now also checks CPU and memory limits inside a child process and verifies that failed job creation, configuration or assignment stops the worker.

### Scope and reproduction

The [Linux security job](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/runs/51251056927/job/158310294731) found six low and zero medium or high severity Bandit findings, and no known advisories for the audited core dependencies. The optional dashboard has a separate dependency set. See [SECURITY.md](SECURITY.md) for coverage limits. No claim of complete vulnerability coverage follows from these checks.

Use the workflow's **Run workflow** button for a fresh run. For local reproduction use Python 3.12, Node 24 and the verification commands below in a Bash shell. Windows contributors can use Git Bash with `source .venv-tests/Scripts/activate`, `py -3.12` for environment creation and `export PYTHONUTF8=1`. Install the dashboard requirements to include the parser dependencies. The standard Chrome setup intentionally omits them.

---

## Historical baseline for 2.2 RC2

**22 December 2026** · [Release checks #4](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/runs/51200507776) · [tested source](https://github.com/Prajjwol22/AI-Privacy-Shield/commit/28454342ed0a27d8502e5d6ecf8953c6c5a809ba)

These results describe the earlier 2.2 RC2 build. A passing test cannot tell whether an arbitrary prompt is safe to send. The independent synthetic benchmark below shows why manual review is necessary.

## Verification results

| Check | Result | Scope |
| --- | --- | --- |
| Python unittest | 109 passed, 0 skipped | Rules, both spaCy models, combined mode, Unicode, performance, parser workers, Streamlit, CLI, bridge, benchmark selection and restoration |
| Node test | 52 passed, 0 skipped | Permissions, adapter fixtures, approval, restoration, encrypted loopback integration and error handling |
| Headless Chromium | 9 scenarios passed | Real unpacked MV3 extension and Rules only bridge, simulated provider pages |
| Built-in benchmarks | 536 case evaluations per full run | Four modes, 134 regression cases each |
| External evaluation | 1,007 unique cases per mode | Separately authored Presidio synthetic samples, 1,945 annotated spans |
| Installer | Fast self-check passed | Fresh Python 3.12 environment, small spaCy model and pip check |
| Static analysis | 6 low, 0 medium, 0 high | Bandit 1.9.4 scanned app.py and privacyshield. Four possible hardcoded password warnings for labels or patterns and two subprocess warnings reviewed for fixed executable, allowed suffix and no shell |
| Dependency review | See scope below | npm audit, pip-audit 2.10.1 and pinned model hashes |
| Live providers | Unverified | No prompt submitted to a live ChatGPT, Gemini or Claude account. No real customer text used |

[Linux](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/runs/51200507776/job/158142101480) used Ubuntu 26.04.1, Python 3.12.16, spaCy 3.8.21, Node 24.24.0, Playwright 1.66.1 and Chrome for Testing 161.0.8219.4. [The security job](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/runs/51200507776/job/158142101503) ran separately on Ubuntu. The [macOS 15 job](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/runs/51200507776/job/158142100859) was cancelled before execution. The 2.2 counts apply to Linux.

The initial Linux workspace could not launch Chromium. GitHub-hosted runners provided browser coverage. Playwright opens the panel as an extension page, intercepts provider navigation and observes composer input events and submissions. The test exercises approved sending, local-only restoration and credential masking on three provider fixtures, three additional ChatGPT turns with mixed formatting, writing blocks and a manual fallback, invalidated approval, an existing site draft and an unavailable bridge. Mixed fixtures include tables, lists and code. These tests do not exercise the physical side-panel button, browser installation dialogs, the owner's Mac or live provider markup. The separate Node tests simulate browser APIs and DOM layout with jsdom.

### What changed after the first run

- The first security job flagged the pip 25.0.1 installed by the runner's virtual environment. The installer and verification jobs now install pip 26.3.1 before the application packages. The subsequent audit passed without suppressing its original findings.
- Extra cases exposed restorable email-shaped credentials after line breaks, compound separators and unfamiliar authorization schemes. RC2 expanded credential recognition and added five Python regressions, plus browser assertions for form input, sent content and restored text. The detector stayed frozen during the external evaluation.
- A workflow syntax error was corrected before the RC2 reruns. The earlier Linux [RC2 checks](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/runs/51199856581) covered the same product code with 106 Python tests. The final suite added three external data validation tests.

### Audit scope

The Linux security job audited the constrained core environment, including pip. The default Fast installer uses current compatible indirect dependencies. pip-audit found no known vulnerabilities in the auditable Fast environment packages on Linux. npm audit reported zero findings. The spaCy small and large 3.8.0 model wheels have pinned hashes but lack PyPI advisory coverage. Hash verification is not a model audit. The separately reviewed optional dashboard environment reported a moderate Pillow 13.0.0 advisory. See [SECURITY.md](SECURITY.md). No critical issue was identified in the reviewed scope. Host operating systems, browser binaries and all possible transitive versions were not independently audited. No security certification or production approval is implied.

### Supplemental credential check

In a separate Linux Rules only run, all 1,575 generated assignments kept the synthetic value out of the preview, mapping and restored text while restoring an unrelated name. This is a combinatorial regression check of common fields, not a sample of real secrets. Reproduce from the source root.

```bash
python - <<'PY'
from itertools import product
from privacyshield.bridge import scan
from privacyshield.engine import RulesOnly, restore_text

fields = ["password", "Temporary Password", "pwd", "passphrase", "pass code", "Token",
          "Client Secret", "refresh_token", "API_KEY", "OTP", "Login code", "Authorization",
          "session_id", "authentication key", "ＧＩＴ＿ＰＡＳＳＷＯＲＤ"]
separators = [": ", "=", " is ", " is: ", " was = ", ":\n", "=\r\n\t"]
values = ["alex@example.org", "202-555-0123", "Morgan", "123456", "Fictitious_Secret!"]
for count, (label, sep, q, val) in enumerate(product(fields, separators, ["", "'", '"'], values), 1):
    source = "Name: Quinn Adams\n" + label + sep + q + val + q
    data = scan(source, RulesOnly(), True)
    result = restore_text(data["preview"], data["mapping"])
    if any(val in s for s in [data["preview"], result, *data["mapping"].values()]) or "Quinn Adams" not in result:
        raise SystemExit(f"Unexpected credential result at case {count}")
print(count, "combinations passed")
PY
```

## External synthetic results

| Mode | Exact cases / 1,007 | Precision | Recall | F1 | Character recall | Seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rules only | 207 | 89.5% | 11.8% | 20.8% | 14.5% | 0.239 |
| Fast | 397 | 53.2% | 41.5% | 46.6% | 58.1% | 3.985 |
| Advanced | 459 | 58.3% | 49.5% | 53.5% | 62.4% | 4.377 |
| Maximum protection | 428 | 50.3% | 47.1% | 48.7% | 68.5% | 8.218 |

Each mode saw the same [Presidio Research cohort](EXTERNAL_EVALUATION.md). Times cover inference and scoring after model loading on the hosted Linux runner. Exact recall counts correct boundaries and labels. Character recall measures how many annotated characters were covered by any detection. Both can differ from whether a reader can identify a person.

### Exact matches by category

| Category | Labeled spans | Rules only | Fast | Advanced | Maximum protection |
| --- | ---: | ---: | ---: | ---: | ---: |
| PERSON | 674 | 21 | 382 | 513 | 446 |
| EMAIL | 36 | 36 | 36 | 36 | 36 |
| PHONE | 70 | 13 | 13 | 13 | 13 |
| SSN | 16 | 16 | 16 | 16 | 16 |
| ORG | 175 | 0 | 60 | 74 | 81 |
| LOCATION | 301 | 0 | 157 | 168 | 182 |
| CARD | 136 | 126 | 126 | 126 | 126 |
| IP_ADDRESS | 14 | 14 | 14 | 14 | 14 |
| ADDRESS | 523 | 3 | 3 | 3 | 3 |

**2.2 assessment** — Use synthetic data only. Fast covered 16,314 of 28,097 sensitive characters and matched 807 of 1,945 expected spans exactly. All modes missed the exact boundaries or category of most street addresses and phones. Some of these formats fall outside the English and US-oriented rules. Even the highest character coverage (68.5%) leaves substantial information unmasked. Advanced achieved the highest exact recall (49.5%). “Maximum protection” describes combining both models. It cannot guarantee complete redaction.

The external dataset does not measure password, API key, private key or birth date detection. Some other categories have fewer than 20 examples. The templates are correlated, and upstream labels were not independently relabeled. These are descriptive sample results. They do not support a population-wide accuracy claim or satisfy the proposed high-risk evaluation targets. Future improvements need a fresh held-out dataset.

## Synthetic detection results

Cells show the number of cases with an exact match for every span and category. These examples informed prior development. Compare them with the separately authored synthetic results above. Neither corpus represents production traffic.

| Mode | Development / 50 | Tuned validation / 30 | Credentials / 24 | Challenge / 30 |
| --- | ---: | ---: | ---: | ---: |
| Rules only | 29 | 16 | 24 | 26 |
| Fast | 50 | 30 | 22 | 29 |
| Advanced | 49 | 28 | 24 | 29 |
| Maximum protection | 50 | 29 | 22 | 29 |

The credentials suite includes positive and negative examples across several categories. Fast and Maximum each found 23 annotated spans with two extra detections. Advanced and Rules only found 23 with no extras. These are small synthetic samples. On the challenge, Advanced missed one span, Rules only missed six, and Fast and Maximum had one extra each. In the hosted Linux run, Fast averaged 2.28 ms per credentials case after model warmup. This excludes installation, loading, network and website rendering. Performance varies by input and machine.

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

Stop any running bridge before the Chromium test. It uses port 8765, a temporary profile and intercepted provider pages. You can set CHROMIUM to the absolute path of a compatible Chrome for Testing executable. The test loads the panel as an extension page and exercises the top-frame adapter on simulated sites. It does not test the physical side-panel button. Live provider testing is still outstanding.

To reproduce the external evaluation or evaluate another labeled dataset, see [EXTERNAL_EVALUATION.md](EXTERNAL_EVALUATION.md). Use a frozen local JSONL with text and entities containing zero-based start, exclusive end and category. Run the following with the agreed source revision and expected file digest.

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

The audit commands expect the default .venv from the installer and the verification environment above. Bandit exits nonzero when reporting low-severity findings. Review every advisory, skipped package and result before publishing. The 2.3 workflow now runs on code pushes to main or platform-support and can also be dispatched manually.
