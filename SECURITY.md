# Security model and known limitations

**Scope** — Single-user, trusted workstation. Experimental redaction assistance for text. Do not use it as the sole control protecting regulated, confidential or production material. No independent security audit, compliance certification or real-world accuracy threshold has been established.

## Data handling

- Drafts are scanned after a short pause inside the extension workflow. A loopback service receives the draft and restoration preference. The bridge has no application prompt logging or remote inference call. Use a trusted Python installation, extension folder, profile and machine.
- The bridge binds to 127.0.0.1 on port 8765. Requests and successful responses use AES-GCM via Web Crypto and Python cryptography with fresh random nonces. Associated data binds direction and path, and replies also bind the request nonce. The server rejects replayed request nonces and requires restart at 100,000 authenticated requests. Standard primitives do not establish that the protocol is independently audited.
- A fresh terminal key is generated for each bridge process. The panel uses an in-memory, non-exportable key. Do not paste it in a draft, send it to others, include it in logs or share terminal screenshots. Stop the process to revoke the key. Reopen and pair with a new key after suspected exposure. Clear clipboard history if applicable.
- Host and origin checks supplement authentication. By default, extension origins and authenticated clients without an Origin header are accepted. To require a particular extension origin, pass `--extension-id` followed by the 32-letter ID shown in Chrome. Local programs can forge headers. The protocol does not prevent denial of service, a compromised endpoint, traffic analysis, terminal snooping, clipboard managers or memory inspection.
- The only named browser API permission is `sidePanel`. The three HTTPS provider host permissions make matching tab URLs available for target checks. Their static content scripts access the page to locate the composer and read replies. Chromium host grants for 127.0.0.1 are broader than one port. Extension page network policy and code restrict fetch to port 8765. No blanket tabs, storage, scripting, clipboard, cookie, history, debugger or all-sites permission is requested.
- Only a reviewed preview and routing metadata go to the send handler. The website can record every inserted character. A failed send may leave text in its composer. Review any existing draft and attachments manually. Native typing, browser autofill, voice, files, other extensions and provider-side features are outside the panel's controls.

## Restoration policy

Local restoration is off by default. Both Python and JavaScript allow only PERSON, EMAIL, PHONE, ORG and LOCATION tokens. Recognized passwords, OTPs, API tokens, private keys, cards, SSNs, IP addresses, dates of birth, labeled addresses, manual masks and merged restricted ranges do not receive restoration entries. Lookups are exact and single-pass. Detected credentials are locked in the dashboard review.

**Detection can fail.** Arbitrary unlabelled secrets, unsupported languages, unusual punctuation, obfuscation and fragmented or multiline credentials may escape recognition or be misclassified. Repeated values and unquoted passphrases can also cause over-redaction. Do not include real credentials. Remove them before drafting. If one is shared, revoke or rotate it.

The panel displays restored content as text and has no automatic path to put that output into the site. Copying it is an explicit user action that may expose it to clipboard history or synchronization. The panel keeps one active restoration mapping for up to 15 minutes after send or copy. A pending preview can retain data while open. Clear the draft and forget the mapping when done. The content script temporarily retains the reviewed prompt and matching context for up to 15 minutes or until navigation or replacement. Clearing panel data cannot erase browser history, web drafts, OS memory, the clipboard or the website. Restart the bridge and close the panel and provider tab to end the session.

## Optional dashboard

Streamlit brings in Pillow. The audited dashboard environment had Pillow 13.0.0 with [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9), rated moderate. No fixed version was listed during review. The project does not call ImageMath directly. Keep the dashboard out of the default extension install and re-audit before using it. Document support extracts text from trusted UTF-8, CSV, DOCX or text-based PDF inputs. It cannot sanitize source files, metadata, images or hidden content. The parser subprocess has time and size bounds. On macOS its address-space limit may be unavailable. It is not an OS sandbox.

Report security issues privately to the repository owner with a minimal synthetic example and versions. Exclude keys, actual documents, chat histories and personal data.
