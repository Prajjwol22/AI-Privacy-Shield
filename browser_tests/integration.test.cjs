// Real extension source and loopback service, simulated tab APIs and DOM layout.
const { test, before, after } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs"),
  path = require("node:path");
const { createInterface } = require("node:readline");
const { spawn } = require("node:child_process");
const { JSDOM } = require("jsdom");
const wire = require("../extension/transport.js");
const root = path.resolve(__dirname, "..");
const source = (file) =>
  fs.readFileSync(path.join(root, "extension", file), "utf8");
const fixtures = {
  "chatgpt.com": [
    '<form data-chatgpt-composer><div role="textbox" contenteditable="true" data-composer-markdown></div><button type="button" data-composer-primary-action aria-label="Send">Send</button></form>',
    "section",
    "data-turn",
    "assistant",
  ],
  "gemini.google.com": [
    '<rich-textarea><div contenteditable="true" class="ql-editor"></div></rich-textarea><button aria-label="Send message"></button>',
    "model-response",
  ],
  "claude.ai": [
    '<div data-testid="chat-input" contenteditable="true"></div><button aria-label="Send message"></button>',
    "div",
    "data-testid",
    "assistant-message",
  ],
};
let bridge, token, port;
const delay = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(fn, msg) {
  for (let i = 0; i < 160; i++) {
    if (fn()) return;
    await delay(25);
  }
  throw Error(msg);
}
before(async () => {
  bridge = spawn(
    process.env.PYTHON || "python",
    [
      "-u",
      "-c",
      [
        "from privacyshield.bridge import Bridge",
        "from privacyshield.engine import RulesOnly",
        "import secrets",
        "key=secrets.token_urlsafe(32)",
        'server=Bridge(("127.0.0.1",0),key,RulesOnly(),"Rules only")',
        // Force the startup line across writes, as an unbuffered pipe can do.
        "import time",
        'print(server.server_port, end=" ", flush=True)',
        "time.sleep(0.05)",
        "print(key, flush=True)",
        "server.serve_forever()",
      ].join("\n"),
    ],
    { cwd: root },
  );
  // A pipe chunk need not contain the entire line. Never log a pairing key.
  const reader = createInterface({ input: bridge.stdout, crlfDelay: Infinity });
  try {
    await new Promise((resolve, reject) => {
      const timer = setTimeout(
        () => reject(Error("Bridge startup timed out")),
        20000,
      );
      const done = (error) => {
        clearTimeout(timer);
        if (error) reject(error);
        else resolve();
      };
      bridge.once("error", () => done(Error("Could not launch Python")));
      bridge.once("close", (code) =>
        done(Error(`Bridge exited with code ${code}`)),
      );
      reader.once("line", (line) => {
        const match = /^(\d{1,5}) ([\w-]{43})$/.exec(line);
        if (!match) return done(Error("Invalid bridge startup line"));
        [, port, token] = match;
        done();
      });
    });
  } finally {
    reader.close();
  }
});
after(() => bridge?.kill());
const local = (url, options) =>
  fetch(url.replace(":8765", ":" + port), options);
test("encrypted bridge rejects mismatched keys, tampering and replay", async () => {
  const key = await wire.pair(token);
  const real = global.fetch;
  let req, resp;
  try {
    global.fetch = async (url, options) => {
      req = options;
      const res = await real(url.replace(":8765", ":" + port), options);
      resp = Buffer.from(await res.clone().arrayBuffer());
      return res;
    };
    const out = await wire.request(key, "/scan", {
      text: "Name: Ada Chen",
      reversible: true,
    });
    assert.deepEqual(Object.values(out.mapping), ["Ada Chen"]);
    assert(
      !resp.includes("Ada Chen") && !Buffer.from(req.body).includes("Ada Chen"),
    );
    assert(!JSON.stringify(req.headers).includes(token));
    global.fetch = real;
    const addr = "http://127.0.0.1:" + port + "/scan";
    assert.equal((await real(addr, req)).status, 409);
    req.body[18] ^= 1;
    assert.equal((await real(addr, req)).status, 401);
    global.fetch = async () =>
      new Response(resp, {
        headers: {
          "Content-Type": "application/octet-stream",
          "Content-Length": String(resp.length),
        },
      });
    await assert.rejects(wire.request(key, "/health", {}));
    await assert.rejects(
      wire.request(await wire.pair("A".repeat(43)), "/scan", {}),
    );
  } finally {
    global.fetch = real;
  }
});
for (const [host, [html, tag, attr, role]] of Object.entries(fixtures)) {
  test(
    host + " panel → Python → approved preview → response → local restore",
    async (t) => {
      const create = (html, url) =>
        new JSDOM(html, {
          url,
          runScripts: "outside-only",
          pretendToBeVisual: true,
        }).window;
      const site = create(
        "<main></main>" + html,
        "https://" + host + "/c/fixture",
      );
      const panel = create(
        source("panel.html"),
        "https://shield.invalid/panel.html",
      );
      t.after(() => {
        site.close();
        panel.close();
      });
      const doc = site.document,
        $ = (id) => panel.document.getElementById(id);
      let handler,
        tab = { id: 10, url: site.location.href },
        sent = 0;
      const messages = [],
        runtime = {
          id: "test",
          getURL: () => panel.location.href,
          onMessage: { addListener: (f) => (handler = f) },
        };
      site.chrome = { runtime };
      site.HTMLElement.prototype.getClientRects = function () {
        return this.hidden ? [] : [1];
      };
      Object.defineProperty(site.HTMLElement.prototype, "innerText", {
        get() {
          return this.textContent;
        },
      });
      Object.defineProperty(site.HTMLElement.prototype, "isContentEditable", {
        get() {
          return this.getAttribute("contenteditable") === "true";
        },
      });
      const ed = doc.querySelector("[contenteditable]");
      ed.tabIndex = 0;
      doc.execCommand = (cmd, _, text) => {
        assert.equal(cmd, "insertText");
        ed.textContent = text;
        return true;
      };
      doc.querySelector("button").onclick = () => {
        sent++;
        const prompt = ed.textContent,
          key = prompt.match(/\[PERSON_[a-f0-9]+_\d+\]/)[0];
        const usr = doc.createElement(
          host === "gemini.google.com" ? "user-query" : "div",
        );
        if (host === "chatgpt.com")
          usr.setAttribute("data-message-author-role", "user");
        if (host === "claude.ai")
          usr.setAttribute("data-testid", "user-message");
        usr.textContent = prompt;
        const bot = doc.createElement(tag);
        if (attr) bot.setAttribute(attr, role);
        bot.innerHTML =
          '<div class="markdown"><p>Welcome ' +
          key +
          '</p><ol start="3"><li>' +
          key +
          "</li></ol><ul><li>" +
          key +
          "</li></ul><table><tr><th>Name</th></tr><tr><td>" +
          key +
          '</td></tr></table><pre><code class="language-json">{\n  "name": "' +
          key +
          '"\n}</code></pre><button>Copy me</button><span hidden>Hidden text</span><p>&lt;img src=x&gt;</p></div>';
        if (host === "chatgpt.com")
          bot.innerHTML +=
            '<div data-writing-block><div contenteditable="true" aria-label="Start writing">Letter ' +
            key +
            "</div></div>";
        doc.querySelector("main").append(usr, bot);
        ed.textContent = "";
      };
      site.eval(source("adapter.js"));
      panel.chrome = {
        tabs: {
          onActivated: { addListener() {} },
          onUpdated: { addListener() {} },
          query: async () => [tab],
          sendMessage: (id, msg, opts) => {
            assert.equal(opts.frameId, 0);
            messages.push(msg);
            return new Promise((resolve) =>
              handler(
                msg,
                { id: runtime.id, url: panel.location.href },
                resolve,
              ),
            );
          },
        },
      };
      Object.defineProperty(panel, "crypto", { value: crypto });
      Object.assign(panel, {
        TextEncoder,
        TextDecoder,
        AbortController,
        AbortSignal,
        fetch: local,
      });
      panel.eval(
        ["transport.js", "logic.js", "panel.js"].map(source).join("\n"),
      );
      $("token").value = token;
      $("connect").click();
      await until(
        () => $("connection").textContent.includes("engine connected"),
        "pairing failed",
      );
      assert.equal($("token").value, "");
      $("reversible").click();
      const draft = (v) => {
        $("draft").value = v;
        $("draft").dispatchEvent(new panel.Event("input"));
      };
      draft("unreviewable\u202e");
      assert($("send").disabled && $("approve").disabled);
      assert.match($("scanStatus").textContent, /controls/);
      draft("Name: Ada Chen\nPassword: ExampleSecret");
      await until(() => !$("approve").disabled, "scan failed");
      assert.equal(ed.textContent, "");
      assert($("send").disabled);
      $("approve").click();
      draft("Name: Ada Chen\nPassword: ExampleSecret!\nWrite a letter");
      assert(!$("approve").checked && $("send").disabled);
      await until(() => !$("approve").disabled, "rescan failed");
      $("approve").click();
      $("send").click();
      $("send").click();
      await until(() => !$("restore").disabled, $("sendStatus").textContent);
      assert.equal(sent, 1);
      $("restore").click();
      await until(() => !$("restored").hidden, "automatic restore failed");
      const output = $("restored").textContent;
      for (const fragment of [
        "Welcome Ada Chen",
        "3. Ada Chen",
        "- Ada Chen",
        "| Ada Chen |",
        '  "name": "Ada Chen"',
        "<img src=x>",
      ])
        assert(output.includes(fragment), fragment + " missing");
      if (host === "chatgpt.com") assert(output.includes("Letter Ada Chen"));
      assert(
        !output.includes("Copy me") &&
          !output.includes("Hidden text") &&
          !$("restored").querySelector("img"),
      );
      assert(!JSON.stringify(messages).match(/Ada Chen|ExampleSecret|mapping/));
      assert(!doc.body.textContent.match(/Ada Chen|ExampleSecret/));
      const preview = messages[0].text;
      $("manualResponse").value = preview;
      await $("restoreManual").onclick();
      assert(
        $("restored").textContent.includes("Ada Chen") &&
          $("restored").textContent.includes("[PASSWORD_"),
      );
      assert(!$("restored").textContent.includes("ExampleSecret"));
      tab = { id: 11, url: tab.url };
      await $("restoreManual").onclick();
      assert($("restored").hidden);
      $("forget").click();
      assert.equal($("manualResponse").value, "");
      assert($("restore").disabled);
    },
  );
}
test("tab change, loss of receiver and offline engine all block unsafe retries", async (t) => {
  const panel = new JSDOM(source("panel.html"), {
    url: "https://shield.invalid/panel.html",
    runScripts: "outside-only",
    pretendToBeVisual: true,
  }).window;
  t.after(() => panel.close());
  let tab = { id: 19, url: "https://chatgpt.com/c/demo" },
    offline = false,
    calls = 0;
  const $ = (id) => panel.document.getElementById(id);
  panel.chrome = {
    tabs: {
      query: async () => [tab],
      onActivated: { addListener() {} },
      onUpdated: { addListener() {} },
      sendMessage: async () => {
        calls++;
        throw Error("Receiving end does not exist.");
      },
    },
  };
  Object.defineProperty(panel, "crypto", { value: crypto });
  Object.assign(panel, {
    TextEncoder,
    TextDecoder,
    AbortController,
    AbortSignal,
    fetch: (...args) => {
      if (offline) throw Error("offline");
      return local(...args);
    },
  });
  panel.eval(["transport.js", "logic.js", "panel.js"].map(source).join("\n"));
  $("token").value = token;
  await $("connect").onclick();
  $("draft").value = "Name: Ada Chen";
  $("draft").dispatchEvent(new panel.Event("input"));
  await until(() => !$("approve").disabled, "await initial scan");
  $("approve").click();
  tab.id++;
  await $("send").onclick();
  tab.id--;
  assert.equal(calls, 0);
  assert(!$("approve").checked);
  await until(() => !$("approve").disabled, "await next scan");
  $("approve").click();
  await $("send").onclick();
  assert.equal(calls, 1);
  assert.match($("sendStatus").textContent, /Reload the AI website/);
  await until(() => !$("approve").disabled, "await offline scan");
  $("approve").click();
  offline = true;
  await $("send").onclick();
  assert.equal(calls, 1);
  assert($("send").disabled);
  await until(
    () => $("scanStatus").textContent.includes("failed"),
    "await failure",
  );
  assert($("approve").disabled && $("copyProtected").disabled);
  assert.equal(calls, 1);
});
test("fresh default install never requires the dashboard", () => {
  const deps = fs
    .readFileSync(path.join(root, "requirements.txt"), "utf8")
    .split("\n")
    .filter((l) => l && !l.startsWith("#"))
    .map((l) => l.split("==")[0]);
  assert.deepEqual(deps.sort(), ["cryptography", "spacy"]);
});
