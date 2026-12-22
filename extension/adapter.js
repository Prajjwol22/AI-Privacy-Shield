(() => {
  "use strict";
  // Provider DOM contracts are best-effort, never an authorization boundary.
  if (window.top !== window) return;
  const sites = {
    "chatgpt.com": {
      editors: [
        "#prompt-textarea",
        'form[data-chatgpt-composer] [data-composer-markdown][contenteditable="true"][role="textbox"]',
        'div.ProseMirror[contenteditable="true"][aria-label="Ask ChatGPT"]',
      ],
      sends: [
        'button[data-testid="send-button"]',
        'button[data-composer-primary-action][aria-label="Send"]',
        'button[aria-label="Send prompt"]',
        'button[aria-label="Send message"]',
      ],
      users:
        '[data-message-author-role="user"], section[data-turn="user"], [data-chatgpt-search-unit-key$=":user"], [data-turn-key$=":user"]',
      responses:
        '[data-message-author-role="assistant"], section[data-turn="assistant"], [data-chatgpt-search-unit-key$=":assistant"], [data-turn-key$=":assistant"], [data-markdown-text-style="assistant-message"]',
      writing:
        '[data-writing-block], [aria-label="Start writing"][contenteditable="true"]',
    },
    "gemini.google.com": {
      editors: [
        'rich-textarea [contenteditable="true"]',
        '.ql-editor[contenteditable="true"][role="textbox"]',
        '.ql-editor[contenteditable="true"]',
      ],
      sends: [
        'button[aria-label="Send message"]',
        'button[data-test-id="send-button"]',
      ],
      users: 'user-query, [data-test-id="user-query"], .user-query',
      responses:
        'model-response, [data-test-id="model-response"], .model-response',
      writing: "",
    },
    "claude.ai": {
      editors: [
        '[data-testid="chat-input"][contenteditable="true"], [data-testid="chat-input"] [contenteditable="true"]',
        'div.ProseMirror[contenteditable="true"]',
      ],
      sends: [
        'button[data-testid="send-button"]',
        'button[aria-label="Send message"]',
      ],
      users: '[data-testid="user-message"], [data-message-author-role="user"]',
      responses:
        '[data-testid="assistant-message"], .font-claude-response, .font-claude-message, [data-message-author-role="assistant"]',
      writing: "",
    },
  };
  const c = sites[location.hostname];
  if (!c || location.protocol !== "https:" || location.port) return;
  const MAX = 100000,
    TTL = 15 * 60 * 1000;
  const tokenPattern = /\[[A-Z_]+_[a-f0-9]{16}_\d+\]/g;
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const fail = (error) => ({ ok: false, error });
  const visible = (el) =>
    el.isConnected &&
    el.getClientRects().length > 0 &&
    !el.closest('[hidden],[inert],[aria-hidden="true"]') &&
    getComputedStyle(el).visibility === "visible";
  const query = (s, root = document) =>
    s ? [...root.querySelectorAll(s)].filter(visible) : [];
  const outer = (nodes) => {
    const set = new Set(nodes);
    return nodes.filter((n) => {
      for (let p = n.parentElement; p; p = p.parentElement)
        if (set.has(p)) return false;
      return true;
    });
  };
  const order = (a, b) =>
    a === b
      ? 0
      : a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING
        ? -1
        : 1;
  const all = (selectors, root = document) =>
    outer([...new Set(selectors.flatMap((s) => query(s, root)))]);
  const normal = (s) => s.replace(/\r\n?/g, "\n").trim();
  const raw = (el) =>
    el instanceof HTMLTextAreaElement ? el.value : el.innerText || "";
  function verifiedText(ed, approved) {
    const lf = (s) => s.replace(/\r\n?/g, "\n");
    if (lf(raw(ed)) === lf(approved)) return true;
    if (ed instanceof HTMLTextAreaElement || !ed.childNodes?.length)
      return false;
    // Chromium innerText adds paragraph separators to ProseMirror content.
    // Only tolerate this when plain per-paragraph text matches exactly.
    const lines = [...ed.childNodes];
    if (
      !lines.every(
        (n) =>
          n.tagName === "P" &&
          [...n.childNodes].every(
            (child) =>
              child.nodeType === 3 ||
              (child.tagName === "BR" && n.childNodes.length === 1),
          ),
      )
    )
      return false;
    return lines.map((n) => n.textContent).join("\n") === lf(approved);
  }
  const tokens = (s) => [...new Set(s.match(tokenPattern) || [])];
  const containsToken = (s, keys) => keys.some((k) => s.includes(k));
  function unique(selectors, root = document, filter = () => true) {
    // A competing visible candidate is ambiguity, not a reason to pick the first.
    const nodes = [...new Set(selectors.flatMap((s) => query(s, root)))].filter(
      filter,
    );
    return nodes.length === 1 ? nodes[0] : null;
  }
  const users = () => outer(query(c.users)).sort(order);
  const responses = () =>
    outer(query(c.responses).filter((n) => !n.closest(c.users))).sort(order);
  const editor = () =>
    unique(
      c.editors,
      document,
      (n) =>
        (n instanceof HTMLTextAreaElement || n.isContentEditable) &&
        !n.closest(c.responses) &&
        !n.closest(c.users) &&
        !n.closest('[data-writing-block],[aria-label="Start writing"]'),
    );
  function sendButton(ed) {
    const form = ed.closest("form,[data-chatgpt-composer]");
    if (form) {
      const local = all(c.sends, form);
      return local.length === 1 ? local[0] : null;
    }
    return unique(c.sends);
  }
  const attachment = () =>
    [...document.querySelectorAll('input[type="file"]')].some(
      (n) => n.files?.length,
    ) ||
    query(
      '[data-testid*="attachment"],[data-testid*="file-chip"],button[aria-label^="Remove file"],button[aria-label^="Remove attachment"],button[aria-label^="Remove uploaded"]',
    ).length > 0;
  const busy = () =>
    query(
      'button[data-testid="stop-button"],button[aria-label="Stop generating"],button[aria-label="Stop response"],button[aria-label="Stop"],[data-is-streaming="true"],[aria-busy="true"][data-message-author-role="assistant"]',
    ).length > 0;
  // Read only inert text. Preserve structural markers without copying any
  // website-provided HTML, link destinations or event handlers to the panel.
  function formatted(root) {
    if (!root.childNodes) return raw(root);
    let budget = MAX,
      count = 0;
    const skip =
      'button,script,style,svg,canvas,input,textarea,select,iframe,[role="button"],[role="toolbar"],[hidden],[aria-hidden="true"],.sr-only,.cdk-visually-hidden,.code-block-decoration';
    const omit = (n) =>
      n.matches(skip) ||
      getComputedStyle(n).display === "none" ||
      getComputedStyle(n).visibility === "hidden";
    function walk(n, depth = 0, pre = false) {
      if (++count > 25000 || depth > 80 || budget < 0)
        throw Error("Response is too large.");
      if (n.nodeType === 3) {
        budget -= n.data.length;
        if (budget < 0) throw Error("Response is too large.");
        return pre ? n.data : n.data.replace(/[ \t\r\n]+/g, " ");
      }
      if (n.nodeType !== 1 || omit(n)) return "";
      const tag = n.tagName;
      if (tag === "BR") return "\n";
      const children = (isCode = false) =>
        Array.from(n.childNodes, (x) => walk(x, depth + 1, isCode)).join("");
      if (pre) return children(true);
      if (tag === "PRE") {
        const block = n.querySelector("code") || n;
        const code =
          block === n ? children(true) : walk(block, depth + 1, true);
        const lang = block.className.match(/\blanguage-([\w+-]+)/)?.[1] || "";
        let length = 3;
        for (const run of code.matchAll(/`+/g))
          length = Math.max(length, run[0].length + 1);
        const fence = "`".repeat(length);
        return (
          "\n" +
          fence +
          lang +
          "\n" +
          code +
          (code.endsWith("\n") ? "" : "\n") +
          fence +
          "\n"
        );
      }
      if (tag === "TABLE") {
        const rows = [...n.rows]
          .filter((r) => !omit(r))
          .map((r) =>
            [...r.cells]
              .filter((cell) => !omit(cell))
              .map((cell) =>
                walk(cell, depth + 1)
                  .trim()
                  .replace(/\s*\n\s*/g, " ")
                  .replaceAll("|", "\\|"),
              ),
          );
        if (!rows.length) return "";
        const line = (row) => "| " + row.join(" | ") + " |";
        const lines = rows.map(line);
        if (n.querySelector("th"))
          lines.splice(1, 0, line(rows[0].map(() => "---")));
        return "\n" + lines.join("\n") + "\n";
      }
      if (tag === "UL" || tag === "OL") {
        let index = tag === "OL" ? n.start : 0;
        return (
          "\n" +
          [...n.children]
            .filter((li) => li.tagName === "LI" && !omit(li))
            .map((li) => {
              if (li.hasAttribute("value")) index = li.value;
              const marker = tag === "UL" ? "- " : String(index++) + ". ";
              return (
                marker +
                walk(li, depth + 1)
                  .trim()
                  .replaceAll("\n", "\n  ")
              );
            })
            .join("\n") +
          "\n"
        );
      }
      const value = children();
      if (/^H[1-6]$/.test(tag))
        return "\n" + "#".repeat(+tag[1]) + " " + value.trim() + "\n";
      if (tag === "CODE") return "`" + value + "`";
      if (["DIV", "SECTION", "P", "ARTICLE", "BLOCKQUOTE"].includes(tag))
        return value.trim() ? "\n" + value.trim() + "\n" : "";
      return value;
    }
    return walk(root).trim();
  }
  function body(n) {
    // An outer role wrapper can include text before and after a writing block.
    // When no distinct body exists, preserve all non-control text in the turn.
    return formatted(n);
  }
  function fragments(anchorNode) {
    const roots = responses();
    const outside = query(c.writing).filter(
      (n) =>
        !roots.some((r) => r.contains(n) || n.contains(r)) &&
        !n.closest(c.users),
    );
    return [...roots, ...outer(outside)]
      .filter((n) => order(anchorNode, n) < 0 && !n.contains(anchorNode))
      .sort(order)
      .map((n) => ({ n, text: body(n), writing: outside.includes(n) }))
      .filter((x) => x.text.trim());
  }
  let inFlight = false,
    last = null,
    expiryTimer = null;
  const attempted = new Set();
  function discard() {
    last = null;
    if (expiryTimer !== null) clearTimeout(expiryTimer);
    expiryTimer = null;
  }
  window.addEventListener?.("pagehide", discard);
  function sameUrl(m) {
    return m.expectedUrl === location.href;
  }
  function anchor(s) {
    const list = users();
    const matches = list.filter((n) => {
      const userBody =
        n.querySelector?.(
          '[data-message-author-role="user"],[data-testid="collapsible-user-message-content"],.query-text',
        ) || n;
      return normal(raw(userBody)) === normal(s.prompt);
    });
    // A newer turn, duplicated or unknown anchor cannot authorize a read.
    return matches.length === 1 && matches[0] === list.at(-1)
      ? matches[0]
      : null;
  }
  function collect(s) {
    const a = anchor(s);
    if (!a) return null;
    const fresh = fragments(a).filter(
      (x) =>
        !s.before.has(raw(x.n)) &&
        (x.writing
          ? containsToken(x.text, s.keys)
          : order(a, x.n) < 0 && !x.n.contains(a)),
    );
    // Only one semantic assistant turn, plus associated standalone writing.
    // Multiple unrelated roots are ambiguous; adjacent modern text fragments
    // can be combined if they share the same explicit turn container.
    const normalParts = fresh.filter((x) => !x.writing);
    const turn = (n) =>
      n.closest(
        'section[data-turn="assistant"],article[data-testid^="conversation-turn"],[data-turn-key],[data-chatgpt-search-unit-key]',
      ) || n;
    if (new Set(normalParts.map((x) => turn(x.n))).size > 1) return null;
    const text = fresh.map((x) => x.text).join("\n\n");
    return text && text.length <= MAX && containsToken(text, s.keys)
      ? text
      : null;
  }
  async function read(m) {
    if (!last || last.id !== m.sendId || Date.now() > last.expires)
      return fail(
        "No matching recent send in this page. Use manual restoration.",
      );
    if (busy()) return fail("Wait until generation finishes.");
    const snap = last,
      url = location.href,
      first = collect(snap);
    if (!first)
      return fail(
        "Cannot confidently identify the latest matching response. Use manual restoration.",
      );
    await wait(550);
    if (
      last !== snap ||
      Date.now() >= snap.expires ||
      location.href !== url ||
      busy() ||
      collect(snap) !== first
    )
      return fail(
        "Response still changing or conversation changed. Try again after completion.",
      );
    return { ok: true, text: first };
  }
  async function send(m) {
    if (
      typeof m.text !== "string" ||
      !m.text.trim() ||
      m.text.length > MAX ||
      typeof m.sendId !== "string" ||
      !/^[a-f0-9-]{36}$/.test(m.sendId)
    )
      return fail("Invalid request.");
    if (document.visibilityState === "hidden")
      return fail("Return to the active conversation.");
    if (inFlight || attempted.has(m.sendId))
      return fail("Already attempted. Check the conversation.");
    if (attempted.size >= 2048)
      return fail("Refresh this tab and review again.");
    attempted.add(m.sendId);
    inFlight = true;
    discard();
    try {
      const ed = editor();
      if (
        !ed ||
        ed.disabled ||
        ed.readOnly ||
        ed.getAttribute("aria-disabled") === "true"
      )
        return fail("Composer missing or ambiguous. No text sent.");
      if (raw(ed).trim() || attachment() || busy())
        return fail(
          "Clear the website draft and attachments; wait for generation.",
        );
      // Keep only recent matching text for the re-render check.
      const keys = tokens(m.text);
      const previous = new Set();
      for (const n of [...responses(), ...query(c.writing)].slice(-8)) {
        const prior = raw(n);
        if (prior.length <= MAX && containsToken(prior, keys))
          previous.add(prior);
      }
      ed.focus();
      if (
        !sameUrl(m) ||
        editor() !== ed ||
        raw(ed).trim() ||
        busy() ||
        attachment() ||
        document.visibilityState === "hidden" ||
        (document.activeElement && document.activeElement !== ed)
      )
        return fail("Composer focus changed. Review again.");
      if (ed instanceof HTMLTextAreaElement) {
        Object.getOwnPropertyDescriptor(
          HTMLTextAreaElement.prototype,
          "value",
        ).set.call(ed, m.text);
        ed.dispatchEvent(new Event("input", { bubbles: true }));
      } else {
        // Never insert HTML; preserve the site's normal editing events.
        if (!document.execCommand("insertText", false, m.text))
          return fail(
            "Composer insertion failed. Inspect the draft; no automatic retry.",
          );
      }
      const until = Date.now() + 2500;
      while (Date.now() < until) {
        await wait(100);
        if (
          document.visibilityState === "hidden" ||
          !sameUrl(m) ||
          editor() !== ed ||
          ed.disabled ||
          ed.readOnly ||
          ed.getAttribute("aria-disabled") === "true" ||
          (document.activeElement && document.activeElement !== ed) ||
          attachment() ||
          busy()
        )
          return fail(
            "Composer or conversation changed. Inspect the website draft.",
          );
        const equal = verifiedText(ed, m.text);
        const b = sendButton(ed);
        if (
          equal &&
          b &&
          !b.disabled &&
          b.getAttribute("aria-disabled") !== "true"
        ) {
          if (keys.length) {
            last = {
              id: m.sendId,
              prompt: m.text,
              keys,
              before: previous,
              expires: Date.now() + TTL,
            };
            expiryTimer = window.setTimeout?.(discard, TTL) ?? null;
          }
          b.click();
          return { ok: true, triggered: true };
        }
      }
      return fail(
        "Text verification or unique enabled send button failed. Inspect the protected draft; no automatic retry.",
      );
    } finally {
      inFlight = false;
    }
  }
  chrome.runtime.onMessage.addListener((m, sender, reply) => {
    if (
      sender?.id !== chrome.runtime.id ||
      sender.url !== chrome.runtime.getURL("panel.html") ||
      !["ps.send", "ps.read"].includes(m?.type)
    )
      return false;
    if (!sameUrl(m)) {
      reply(fail("Conversation changed. Review again."));
      return false;
    }
    (m.type === "ps.read" ? read(m) : send(m)).then(reply, () =>
      reply(
        fail(
          "Website integration failed. Inspect the draft; no automatic retry.",
        ),
      ),
    );
    return true;
  });
})();
