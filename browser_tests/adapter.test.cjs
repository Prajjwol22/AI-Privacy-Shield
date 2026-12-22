const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const code = fs.readFileSync(
  require("node:path").join(__dirname, "../extension/adapter.js"),
  "utf8",
);
const KEY = "[PERSON_1234567890abcdef_1]",
  SECRET = "[PASSWORD_1234567890abcdef_2]";
const ID = "12345678-1234-1234-1234-123456789abc";
const configs = {
  "chatgpt.com": [
    "#prompt-textarea",
    'button[data-composer-primary-action][aria-label="Send"]',
    '[data-message-author-role="user"]',
    '[data-markdown-text-style="assistant-message"]',
  ],
  "gemini.google.com": [
    'rich-textarea [contenteditable="true"]',
    'button[aria-label="Send message"]',
    "user-query",
    "model-response",
  ],
  "claude.ai": [
    'div.ProseMirror[contenteditable="true"]',
    'button[aria-label="Send message"]',
    '[data-testid="user-message"]',
    ".font-claude-response",
  ],
};
function fixture(host = "chatgpt.com", opts = {}) {
  let listener,
    clicked = 0,
    edits = [],
    clock = 0,
    seq = 0;
  const nodes = [];
  class El {
    constructor(selector, text = "", parent = null) {
      this.selector = selector;
      this.innerText = text;
      this.parent = parent;
      this.i = seq++;
      this.isConnected = true;
      this.disabled = false;
      this.isContentEditable = false;
      nodes.push(this);
    }
    matches(s) {
      return s
        .split(",")
        .map((x) => x.trim())
        .includes(this.selector);
    }
    closest(s) {
      for (let n = this; n; n = n.parent) if (n.matches(s)) return n;
      return null;
    }
    contains(n) {
      for (; n; n = n.parent) if (n === this) return true;
      return false;
    }
    querySelectorAll(s) {
      return nodes.filter(
        (n) => n !== this && this.contains(n) && n.matches(s),
      );
    }
    compareDocumentPosition(n) {
      return this.i < n.i ? 4 : 2;
    }
    getClientRects() {
      return this.hidden ? [] : [1];
    }
    getAttribute() {
      return null;
    }
    focus() {}
    dispatchEvent() {
      edits.push(this.value ?? this.innerText);
    }
  }
  class Area extends El {
    get value() {
      return this.innerText;
    }
    set value(v) {
      this.innerText = v;
    }
  }
  const [edSel, sendSel, uSel, rSel] = configs[host];
  const ed =
    host === "chatgpt.com" && opts.textarea
      ? new Area(edSel, opts.draft || "")
      : new El(edSel, opts.draft || "");
  ed.isContentEditable = !(ed instanceof Area);
  if (opts.missing) ed.hidden = true;
  if (opts.multiple) {
    const e = new El(edSel);
    e.isContentEditable = true;
  }
  const b = new El(sendSel);
  b.disabled = !!opts.disabled;
  b.hidden = !!opts.missingSend;
  if (opts.multipleSend) new El('button[aria-label="Send prompt"]');
  if (opts.attachment) new El('button[aria-label^="Remove file"]');
  if (opts.busy) new El('button[data-testid="stop-button"]');
  if (opts.old) new El(rSel, "Old " + KEY);
  const loc = {
    hostname: host,
    protocol: "https:",
    href: "https://" + host + "/c/test",
  };
  let newResponse;
  b.click = () => {
    clicked++;
    const prompt = ed.value ?? ed.innerText;
    const key = prompt.match(/\[PERSON_[a-f0-9]+_\d+\]/)?.[0] || KEY;
    new El(uSel, prompt);
    if (!opts.noResponse) {
      if (opts.writingOnly)
        newResponse = new El(
          '[aria-label="Start writing"][contenteditable="true"]',
          "Writing " + key,
        );
      else {
        newResponse = new El(
          rSel,
          "Normal " +
            key +
            "\nList " +
            key +
            "\nTable\t" +
            key +
            "\ncode " +
            key,
        );
        if (opts.mixed) new El("[data-writing-block]", "Writing " + key);
      }
    }
    if (opts.newerUser) new El(uSel, "Unrelated later turn");
    if (opts.duplicateResponse) new El(rSel, "Alternative " + key);
    ed.innerText = "";
  };
  const doc = {
    querySelectorAll: (s) => nodes.filter((n) => n.matches(s)),
    execCommand(_c, _u, txt) {
      ed.innerText = opts.mutate ? txt + " unexpected" : txt;
      edits.push(ed.innerText);
      return true;
    },
  };
  const rt = {
    id: "extension-id",
    getURL: () => "chrome-extension://extension-id/panel.html",
    onMessage: {
      addListener: (fn) => {
        listener = fn;
      },
    },
  };
  const win = {};
  win.top = win;
  vm.runInNewContext(code, {
    window: win,
    location: loc,
    document: doc,
    chrome: { runtime: rt },
    HTMLTextAreaElement: Area,
    Node: { DOCUMENT_POSITION_FOLLOWING: 4 },
    getComputedStyle: () => ({ visibility: "visible" }),
    Event: class {},
    Date: { now: () => clock },
    setTimeout: (fn) => {
      clock += 100;
      if (opts.navigate) loc.href += "/new";
      if (opts.streamingChange && newResponse && clicked)
        newResponse.innerText += "x";
      fn();
    },
  });
  function send(msg = {}, sender = { id: rt.id, url: rt.getURL() }) {
    return new Promise((resolve) => {
      const keep = listener(
        {
          type: "ps.send",
          expectedUrl: loc.href,
          text: KEY + " " + SECRET,
          sendId: ID,
          ...msg,
        },
        sender,
        resolve,
      );
      if (keep === false) resolve(null);
    });
  }
  return {
    send,
    read: (msg = {}) => send({ type: "ps.read", ...msg }),
    edits,
    clicked: () => clicked,
    loc,
    nodes,
    ed,
    El,
    expire: () => (clock += 16 * 60 * 1000),
  };
}
for (const host of Object.keys(configs))
  test(host + " protected send and formatted response", async () => {
    const f = fixture(host);
    assert.equal((await f.send()).ok, true);
    assert.equal(f.clicked(), 1);
    assert.deepEqual(f.edits, [KEY + " " + SECRET]);
    const r = await f.read();
    assert.equal(r.ok, true);
    for (const x of ["Normal", "List", "Table", "code"])
      assert.ok(r.text.includes(x));
  });
test("legacy textarea", async () => {
  const f = fixture("chatgpt.com", { textarea: true });
  assert.equal((await f.send()).ok, true);
  assert.equal(f.clicked(), 1);
});
for (const option of ["missing", "multiple", "attachment", "busy"])
  test(option + " blocks before write", async () => {
    const f = fixture("chatgpt.com", { [option]: true });
    assert.equal((await f.send()).ok, false);
    assert.equal(f.clicked(), 0);
    assert.equal(f.edits.length, 0);
  });
for (const option of [
  "disabled",
  "missingSend",
  "multipleSend",
  "navigate",
  "mutate",
])
  test(option + " blocks submission", async () => {
    const f = fixture("chatgpt.com", { [option]: true });
    assert.equal((await f.send()).ok, false);
    assert.equal(f.clicked(), 0);
  });
test("existing draft preserved", async () => {
  const f = fixture("chatgpt.com", { draft: "existing" });
  assert.equal((await f.send()).ok, false);
  assert.equal(f.edits.length, 0);
});
test("foreign sender rejected", async () => {
  const f = fixture();
  assert.equal(
    await f.send({}, { id: "external", url: "https://example.org" }),
    null,
  );
  assert.equal(f.clicked(), 0);
});
test("wrong extension page rejected", async () => {
  const f = fixture();
  assert.equal(
    await f.send(
      {},
      { id: "extension-id", url: "chrome-extension://extension-id/other.html" },
    ),
    null,
  );
  assert.equal(f.clicked(), 0);
});
test("changed conversation rejected", async () => {
  const f = fixture();
  assert.equal(
    (await f.send({ expectedUrl: "https://chatgpt.com/c/other" })).ok,
    false,
  );
  assert.equal(f.edits.length, 0);
});
test("read without send rejected", async () => {
  assert.equal((await fixture().read()).ok, false);
});
for (const option of ["writingOnly", "mixed"])
  test(option + " included", async () => {
    const f = fixture("chatgpt.com", { [option]: true });
    assert.ok((await f.send()).ok);
    const r = await f.read();
    assert.ok(r.ok);
    assert.ok(r.text.includes("Writing"));
    if (option === "mixed") assert.ok(r.text.includes("Normal"));
  });
for (const option of [
  "noResponse",
  "newerUser",
  "duplicateResponse",
  "streamingChange",
])
  test(option + " refuses automatic read", async () => {
    const f = fixture("chatgpt.com", { [option]: true });
    assert.ok((await f.send()).ok);
    assert.equal((await f.read()).ok, false);
  });
test("old response not returned", async () => {
  const f = fixture("chatgpt.com", { old: true });
  assert.ok((await f.send()).ok);
  const r = await f.read();
  assert.ok(r.ok);
  assert.ok(!r.text.includes("Old"));
});
test("read requires exact send ID and unexpired state", async () => {
  const f = fixture();
  assert.ok((await f.send()).ok);
  assert.equal((await f.read({ sendId: "wrong" })).ok, false);
  f.expire();
  assert.equal((await f.read()).ok, false);
});
test("new conversation URL permitted only with matching latest anchor", async () => {
  const f = fixture();
  assert.ok((await f.send()).ok);
  f.loc.href = "https://chatgpt.com/c/new";
  assert.ok((await f.read()).ok);
  f.nodes.find(
    (n) => n.selector === '[data-message-author-role="user"]',
  ).innerText = "other";
  assert.equal((await f.read()).ok, false);
});
test("multiple turns only latest approved response", async () => {
  const f = fixture();
  assert.ok((await f.send()).ok);
  assert.ok((await f.read()).ok);
  assert.ok(
    (
      await f.send({
        text: "Second " + KEY,
        sendId: "32345678-1234-1234-1234-123456789abc",
      })
    ).ok,
  );
  assert.equal(
    (await f.read({ sendId: "32345678-1234-1234-1234-123456789abc" })).ok,
    false,
  ); /* identical response remount conservatively blocked */
});

test("new distinct turn restores only its own response", async () => {
  const f = fixture();
  assert.ok((await f.send()).ok);
  const second = "[PERSON_abcdef1234567890_1]";
  assert.ok(
    (
      await f.send({
        text: "Second " + second,
        sendId: "22345678-1234-1234-1234-123456789abc",
      })
    ).ok,
  );
  assert.equal((await f.read()).ok, false);
  const r = await f.read({ sendId: "22345678-1234-1234-1234-123456789abc" });
  assert.ok(r.ok);
  assert.ok(r.text.includes(second));
  assert.ok(!r.text.includes(KEY));
});
test("same approval cannot trigger a second click", async () => {
  const f = fixture();
  assert.ok((await f.send()).ok);
  assert.equal((await f.send()).ok, false);
  assert.equal(f.clicked(), 1);
});
test("read-only editor is never modified", async () => {
  const f = fixture();
  f.ed.readOnly = true;
  assert.equal((await f.send()).ok, false);
  assert.equal(f.edits.length, 0);
});
test("reject oversized and blank text prior to insertion", async () => {
  for (const text of [" ", "x".repeat(100001)]) {
    const f = fixture();
    assert.equal((await f.send({ text })).ok, false);
    assert.equal(f.edits.length, 0);
  }
});
test("malformed sender rejected", async () => {
  const f = fixture();
  assert.equal(await f.send({}, null), null);
  assert.equal(f.edits.length, 0);
});
