# Browser guide

## Try it safely

Use a new test conversation with no active files, tools or previous drafts. Type the following in the extension panel and enable local restoration.

```text
Name: Taylor Young
Email: taylor@example.org
Password: fictional-test-only
Write a short welcome note. Preserve name and email placeholders exactly.
Omit the password entirely.
```

The review should show placeholders for all three values. Stop if any remain visible. Approval is reset by changes to the draft, restoration option or detected target. The site can see the reviewed preview as soon as it is inserted, even if its send button later fails.

When the response is complete, choose **Restore latest response**. Only the latest retained mapping can restore approved name, email, phone, organization and location placeholders. The assistant may modify or omit them. Credentials never belong in the restoration allowlist.

## What automatic reading checks

The content script runs on the top-level HTTPS origins chatgpt.com, gemini.google.com and claude.ai. It checks messages against the extension's own panel URL and ID. The panel targets frame zero. The adapter looks for a single visible composer, checks the existing draft, visible attachment indicators and known generation controls, inserts reviewed text, then verifies the result and a unique enabled send button. It makes at most one click for a given request ID. A triggered click is not a delivery receipt.

Reading requires a recent send identifier, an unambiguous latest user turn matching the reviewed prompt, a later assistant response containing a prompt token and matching text across two samples. The panel separately requires a token from its allowlisted mapping. This accommodates a new chat receiving a conversation URL. Standalone ChatGPT writing blocks must contain a matching token. Mixed responses are joined in document order. Lists, tables, headings and fenced code are approximated as plain text. Ambiguous assistant turns stop automatic reading. Only the latest send is retained.

These are heuristics. Content may be hidden, virtualized, localized, still streaming or edited. Nested tables, code styling, links, citations, shadow roots, embedded frames, canvas and detached artifacts can be omitted or lose formatting. A matching visible turn cannot prove the provider's internal conversation identity. Manual restoration checks tab and origin, not an individual thread. Review every restored result locally.

## Troubleshooting

- **Receiving end does not exist** usually calls for refreshing the AI tab after loading or updating the extension. Inspect its draft and chat history before retrying. No automatic retries are attempted.
- **Cannot connect** may indicate an old bridge, a mismatched key or an occupied port. Use the matching 2.2 files, stop the old process, restart and pair again. The v2 protocol rejects plaintext requests from earlier panels.
- **Composer missing or ambiguous** can indicate changed markup or multiple editors. If the page has no pending send or draft, use **Copy reviewed protected text** after approval. Manual paste is outside automatic checks. Use pasted-response restoration for this path.
- **No matching response** can mean the website reloaded, the model altered placeholders or the layout is unsupported. Paste the desired reply into the panel's manual restoration field while the mapping is available.
- **Scan failed** blocks sending. Check that the bridge is running, verify the model installation, remove any accidentally pasted pairing key and split long input. Start a fresh session after 100,000 authenticated requests.

## Provider references

[Chrome messaging](https://developer.chrome.com/docs/extensions/develop/concepts/messaging), [Chrome host permissions](https://developer.chrome.com/docs/extensions/develop/concepts/declare-permissions) and [ChatGPT writing and code blocks](https://help.openai.com/en/articles/20001246-working-with-writing-blocks-and-code-blocks-in-chatgpt) describe platform features. The adapter's selectors are based on the prior project and fixtures. They have no guaranteed stability. No live provider compatibility is certified.
