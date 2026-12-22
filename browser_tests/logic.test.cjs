const { test } = require("node:test");
const assert = require("node:assert/strict");
const L = require("../extension/logic.js");
const key = "[PERSON_1234567890abcdef_1]";
test("allowlist exact origins", () => {
  assert.equal(L.site("https://chatgpt.com/c/1"), "https://chatgpt.com");
  assert.equal(L.site("https://chatgpt.com.evil.org"), null);
  assert.equal(L.site("http://chatgpt.com"), null);
});
test("exact restoration", () =>
  assert.deepEqual(L.restore(key + " " + key, { [key]: "Jane Doe" }), {
    text: "Jane Doe Jane Doe",
    count: 2,
  }));
test("no credential restore", () => {
  let p = "[PASSWORD_1234567890abcdef_1]";
  assert.equal(L.restore(p, { [p]: "secret" }).text, p);
});
test("not recursive", () =>
  assert.equal(
    L.restore(key, {
      [key]: "[EMAIL_1234567890abcdef_2]",
      "[EMAIL_1234567890abcdef_2]": "secret",
    }).count,
    1,
  ));
test("output bounded", () =>
  assert.throws(() => L.restore(key.repeat(100), { [key]: "x".repeat(2000) })));
test("reject unexpected mapping", () =>
  assert.throws(() =>
    L.validateScan({
      mode: "Fast",
      preview: "x",
      counts: { PERSON: 1 },
      total: 1,
      mapping: { [key]: "Jane" },
    }),
  ));
test("reject dangerous category", () =>
  assert.throws(() =>
    L.validateScan({
      mode: "Fast",
      preview: "[PASSWORD_1234567890abcdef_1]",
      counts: { PASSWORD: 1 },
      total: 1,
      mapping: { "[PASSWORD_1234567890abcdef_1]": "secret" },
    }),
  ));
test("valid scan", () =>
  assert.equal(
    L.validateScan({
      mode: "Fast",
      preview: key,
      counts: { PERSON: 1 },
      total: 1,
      mapping: { [key]: "Jane" },
    }).total,
    1,
  ));
test("tab and URL binding", () => {
  assert.ok(
    L.sameTarget(
      { id: 1, url: "https://chatgpt.com/c/1" },
      { id: 1, url: "https://chatgpt.com/c/1" },
    ),
  );
  assert.ok(
    !L.sameTarget(
      { id: 1, url: "https://chatgpt.com/c/1" },
      { id: 2, url: "https://chatgpt.com/c/1" },
    ),
  );
  assert.ok(
    !L.sameTarget(
      { id: 1, url: "https://chatgpt.com/c/1" },
      { id: 1, url: "https://chatgpt.com/c/2" },
    ),
  );
});
test("disallow blob origins, userinfo, ports and non-provider tabs", () => {
  for (const url of [
    "blob:https://chatgpt.com/123",
    "https://user@chatgpt.com/",
    "https://chatgpt.com:444/c",
    "https://example.com/",
    "file:///example",
  ])
    assert.equal(L.site(url), null);
});
test("reject mixed or extra fields in scan results", () => {
  const scan = {
    mode: "Fast",
    preview: key,
    counts: { PERSON: 1 },
    total: 1,
    mapping: { [key]: "Jane" },
  };
  for (const delta of [
    { mode: "unknown" },
    { foo: "bar" },
    { counts: { PASSWORD: 1 } },
    { counts: { FUTURE: 1 } },
    { mapping: { [key]: "" } },
    { total: 2 },
    { preview: "" },
  ])
    assert.throws(() => L.validateScan({ ...scan, ...delta }));
});
test("no restored credentials even with a fabricated map", () => {
  for (const category of [
    "API_KEY",
    "IP_ADDRESS",
    "PASSWORD",
    "PRIVATE_KEY",
    "SSN",
    "OTP",
    "SECRET",
    "CARD",
    "CUSTOM",
    "DOB",
    "ADDRESS",
    "UNKNOWN",
  ]) {
    const token = "[" + category + "_abcdef1234567890_1]";
    assert.deepEqual(L.restore(token, { [token]: "not allowed" }), {
      text: token,
      count: 0,
    });
  }
});
test("permission and network boundaries", () => {
  const manifest = require("../extension/manifest.json");
  const hosts = [
    "https://chatgpt.com/*",
    "https://gemini.google.com/*",
    "https://claude.ai/*",
  ];
  assert.equal(manifest.manifest_version, 3);
  assert.deepEqual(manifest.permissions, ["sidePanel"]);
  assert.deepEqual(manifest.host_permissions, ["http://127.0.0.1/*", ...hosts]);
  assert.deepEqual(
    manifest.content_scripts.map((x) => x.matches),
    [hosts],
  );
  assert(
    !manifest.content_scripts[0].all_frames &&
      !manifest.externally_connectable &&
      !manifest.web_accessible_resources,
  );
  assert(!manifest.optional_permissions && !manifest.optional_host_permissions);
  assert.equal(
    manifest.content_security_policy.extension_pages,
    "script-src 'self'; object-src 'none'; connect-src http://127.0.0.1:8765",
  );
});
