# AI Privacy Shield

**2.3 release candidate 1** · [Windows](#windows-11-x64) · [macOS](#macos) · [Linux](#linux-ubuntu-x86-64)

**Extension** · Chrome Manifest V3 · Local Python engine · English text

Prepare prompts in a Chrome side panel. Review a version with sensitive spans replaced by placeholders. If an assistant echoes those placeholders, restore selected types of information in the panel.

For example, a recruiter can draft a message for a fictional applicant. The assistant sees a placeholder for the applicant's email. The recruiter can insert the email into the finished draft locally without giving that value to the assistant, provided the prompt was correctly redacted.

**Use synthetic data while evaluating.** A missed identifier can reach the provider. The extension only handles its own panel. It cannot protect a website's native input, uploads or other tabs. Review every preview, even when the panel reports zero findings.

### What the checks found

In the 2.2 evaluation on [1,007 examples from a separate synthetic dataset](TEST_REPORT.md#external-synthetic-results), the default Fast mode matched 807 of 1,945 annotated spans exactly (41.5% recall). It covered 58.1% of annotated characters. Street addresses and phone numbers were frequent misses. No passwords or authentication tokens were labeled in this dataset. The browser checks used simulated provider pages. Live compatibility remains unverified.

**Use this build for evaluation.** Keep real credentials, client records and sensitive documents out of prompts. Even a successful scan can leave identifying text visible.

## Install the Chrome extension and local engine

Use desktop Chrome 116 or newer and **64-bit Python 3.12**. Get a [fresh ZIP](https://github.com/Prajjwol22/AI-Privacy-Shield/archive/refs/heads/main.zip) or clone the repository. Extract the entire folder to a local, writable directory. Keep older copies separate. Stop any old bridge with Ctrl+C and disable previous copies of the extension.

Setup downloads packages and an English model, creates a project-only `.venv`, checks dependencies and tests masking and restoration on a fictional example. It refuses to overwrite an existing environment. Use a new folder after an interrupted setup. A working internet connection is needed for installation and for the provider websites. Scanning runs locally.

### Windows 11 (x64)

1. Install [Python 3.12 for Windows](https://www.python.org/downloads/windows/) with the Python launcher or put its executable on PATH. Extract the ZIP first, for example to `C:\Shield`.
2. Double-click **install_on_windows.bat** once. Wait for the self-check to pass. No administrator rights are needed.
3. Double-click **run_extension.bat** each time you want to use the extension. Keep the window open. The default mode is Fast.

For troubleshooting, open PowerShell in the extracted directory. Run `.\run_extension.bat --check` to test the model without starting a server. If installation cannot find Python, confirm `py -3.12 --version` or `python --version` shows Python 3.12. Use a short local path if package installation hits path-length errors.

### macOS

Open Terminal in the extracted directory. Activate your Python 3.12 environment first if necessary. Run the first command once and the second on each launch.

```bash
bash install_on_mac.command
bash run_extension.sh
```

### Linux (Ubuntu, x86-64)

Install Python 3.12 with venv support. On Ubuntu 24.04 the packages are `python3.12` and `python3.12-venv`. From the extracted directory run the first command once and the second on each launch.

```bash
bash install.sh
bash run_extension.sh
```

### Connect Chrome on any platform

1. Open `chrome://extensions`, enable Developer mode and click **Load unpacked**. Select this project's **extension** directory.
2. Refresh already-open ChatGPT, Gemini or Claude tabs. Open the side panel from the extension icon.
3. Paste the fresh terminal key into **Connect local engine**. Keep the key private. Leave the terminal open. Pair again whenever you restart the bridge. Stop it with Ctrl+C.
4. Type a fictional prompt in **Private draft**. To test restoration, enable it before reviewing. Inspect the entire preview and the active conversation, then approve. Clicking **Protect & send** can immediately expose the preview to the site.
5. Wait for the assistant to finish. Choose **Restore latest response** or paste its reply into the panel's manual fallback. Restored text stays in the panel unless you explicitly copy it. Click **Forget restoration mapping** afterward.

[Browser guide](BROWSER_EXTENSION.md) · [Security and limitations](SECURITY.md) · [Test evidence](TEST_REPORT.md)

## Detection modes

The default Fast mode uses rules and the small spaCy English model. Advanced uses the large model. Maximum protection combines the proposals and can mask more legitimate text. Install both models before using Advanced or Maximum protection. Choose the commands for your platform. The model wheels have pinned SHA-256 hashes. Rules only runs without a language model and misses many contextual identifiers.

```bash
# macOS or Linux
.venv/bin/python -m pip install -r requirements-models.txt
bash run_extension.sh --mode Advanced
```

For Windows PowerShell, use the local Python executable directly.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-models.txt
.\.venv\Scripts\python.exe -m privacyshield.bridge --mode Advanced
```

To use the rule engine alone, replace `Advanced` with `"Rules only"`. Run one bridge at a time. The optional Streamlit document dashboard has separate dependencies and a known dependency advisory. Review [SECURITY.md](SECURITY.md) before installing it. The browser extension does not process documents.

## Code map

| Component | Responsibility |
| --- | --- |
| extension/panel.js and logic.js | Scan lifecycle, explicit review, target checks and local restoration |
| extension/adapter.js | Top-frame composer integration and conservative latest-turn extraction |
| extension/transport.js and privacyshield/transport.py | Authenticated, encrypted local messages |
| privacyshield/bridge.py | Loopback service, request validation and scanning |
| privacyshield/engine.py and normalization.py | Rules, optional NER, overlap handling and placeholders |
| app.py and privacyshield/documents.py | Optional local dashboard and trusted-file text extraction |
| tests and browser_tests | Python, Node, simulated DOM and Chromium fixture tests |

## Verification and distribution

[Release checks](https://github.com/Prajjwol22/AI-Privacy-Shield/actions/workflows/verify.yml) target Windows Server 2025, Ubuntu and macOS. See [test results and limitations](TEST_REPORT.md). Hosted checks do not establish compatibility with every desktop configuration or live AI site.

The optional document dashboard requires [additional dependencies](SECURITY.md#optional-dashboard). Use only trusted synthetic documents. Install it separately from the default extension environment using Python 3.12.

```powershell
# Windows PowerShell
py -3.12 -m venv .venv-dashboard
.\.venv-dashboard\Scripts\python.exe -m pip install -r requirements-dashboard.txt -r requirements-fast.txt
.\.venv-dashboard\Scripts\python.exe -m streamlit run app.py --server.address=127.0.0.1 --browser.gatherUsageStats=false
```

```bash
# macOS or Linux
python3.12 -m venv .venv-dashboard
source .venv-dashboard/bin/activate
python -m pip install -r requirements-dashboard.txt -r requirements-fast.txt
bash run_local.sh
```

[MIT license](LICENSE). Dependencies and model weights have their own licenses. No upload script is needed to use this project. The optional Bash helper `bash upload_private.sh --check` checks packaged file hashes against RELEASE.json. That manifest detects accidental changes and is not a signature.
