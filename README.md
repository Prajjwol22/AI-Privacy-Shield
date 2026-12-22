# AI Privacy Shield

**2.2 release candidate 2** · Chrome Manifest V3 · Local Python engine · English text

Prepare prompts in a Chrome side panel. Review a version with sensitive spans replaced by placeholders. If an assistant echoes those placeholders, restore selected types of information in the panel.

For example, a recruiter can draft a message for a fictional applicant. The assistant sees a placeholder for the applicant's email. The recruiter can insert the email into the finished draft locally without giving that value to the assistant, provided the prompt was correctly redacted.

**Use synthetic data while evaluating.** A missed identifier can reach the provider. The extension only handles its own panel. It cannot protect a website's native input, uploads or other tabs. Review every preview, even when the panel reports zero findings.

### What the checks found

On [1,007 examples from a separate synthetic dataset](TEST_REPORT.md#external-synthetic-results), the default Fast mode matched 807 of 1,945 annotated spans exactly (41.5% recall). It covered 58.1% of annotated characters. Street addresses and phone numbers were frequent misses. No passwords or authentication tokens were labeled in this dataset. The browser checks used simulated provider pages. Live compatibility remains unverified.

**Use this build for evaluation.** Keep real credentials, client records and sensitive documents out of prompts. Even a successful scan can leave identifying text visible.

## Install on macOS

Use a fresh folder and Python 3.12. Keep older project folders intact. Stop any older running bridge with Control+C and disable previous copies of the extension. Do not reuse old pairing keys.

```bash
cd ~/Downloads/AI-Privacy-Shield-2.2
bash install_on_mac.command
bash run_extension.sh
```

The installer creates a separate virtual environment, updates its pip to 26.3.1, installs the bridge and small English model, runs a synthetic self-check and refuses to overwrite an existing environment. Initial installation requires internet access. Runtime scanning uses local inference. The assistant websites still need their usual internet connections.

1. Open `chrome://extensions`, enable Developer mode and click **Load unpacked**. Select this project's **extension** directory.
2. Refresh already-open ChatGPT, Gemini or Claude tabs. Open the side panel from the extension icon.
3. Paste the fresh terminal key into **Connect local engine**. Keep the key private. Leave the terminal open. On later launches run only `bash run_extension.sh` and pair again.
4. Type a fictional prompt in **Private draft**. To test restoration, enable it before reviewing. Inspect the entire preview and the active conversation, then approve. Clicking **Protect & send** can immediately expose the preview to the site.
5. Wait for the assistant to finish. Choose **Restore latest response** or paste its reply into the panel's manual fallback. Restored text stays in the panel unless you explicitly copy it. Click **Forget restoration mapping** afterward.

[Browser guide](BROWSER_EXTENSION.md) · [Security and limitations](SECURITY.md) · [Test evidence](TEST_REPORT.md)

## Detection modes

The default Fast mode uses rules and the small spaCy English model. Advanced uses the large model. Maximum protection combines the proposals and can mask more legitimate text. Install both models with `.venv/bin/python -m pip install -r requirements-models.txt` before using either additional mode. The model wheels have pinned SHA-256 hashes. Rules only runs without a language model and misses many contextual identifiers.

```bash
bash run_extension.sh --mode "Rules only"
bash run_extension.sh --mode Advanced
```

Run one bridge at a time. The optional Streamlit document dashboard has separate dependencies and a known dependency advisory. Review [SECURITY.md](SECURITY.md) before installing it. The browser extension does not process documents.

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

Follow [TEST_REPORT.md](TEST_REPORT.md) for the exact test commands. GitHub Actions can run the workflow manually on Linux and macOS. Check account minutes before starting hosted jobs. No build step imports Node dependencies into the extension.

The private repository already contains the project. No upload command is needed for installation. To check the contents of a fresh ZIP, `bash upload_private.sh --check` lists the files staged from the release manifest. With Git and an authenticated GitHub CLI, `bash upload_private.sh` creates a **new private** AI-Privacy-Shield repository in the active account. Check the account with `gh auth status` first. The helper excludes extra local files and will stop if a listed file has changed. It does not update existing repositories. The manifest detects accidental changes and is not a signature.

Keep the repository private pending improvements to detection, fresh validation, a security review, live provider checks and the owner’s publication decision.
