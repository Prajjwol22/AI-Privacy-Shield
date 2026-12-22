"use strict";
// Paired panel and bridge use Web Crypto and Python cryptography AES-GCM.
const ShieldTransport = (() => {
  const enc = new TextEncoder();
  const bytes = (a, b) => {
    const result = new Uint8Array(a.length + b.length);
    result.set(a);
    result.set(b, a.length);
    return result;
  };
  async function pair(token) {
    if (!/^[A-Za-z0-9_-]{43}$/.test(token)) throw Error("Invalid pairing key.");
    const base64 = token.replaceAll("-", "+").replaceAll("_", "/") + "=";
    const binary = atob(base64);
    if (btoa(binary) !== base64) throw Error("Noncanonical pairing key.");
    return crypto.subtle.importKey(
      "raw",
      Uint8Array.from(binary, (c) => c.charCodeAt(0)),
      "AES-GCM",
      false,
      ["encrypt", "decrypt"],
    );
  }
  async function request(key, path, body, signal) {
    if (!key || !["/scan", "/health"].includes(path))
      throw Error("Not paired.");
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const encrypted = await crypto.subtle.encrypt(
      {
        name: "AES-GCM",
        iv,
        additionalData: enc.encode("ps2:request:" + path),
      },
      key,
      enc.encode(JSON.stringify(body)),
    );
    const response = await fetch("http://127.0.0.1:8765" + path, {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: bytes(iv, new Uint8Array(encrypted)),
      signal,
      cache: "no-store",
      credentials: "omit",
      redirect: "error",
      referrerPolicy: "no-referrer",
    });
    const size = Number(response.headers.get("Content-Length"));
    if (
      !response.ok ||
      response.headers.get("Content-Type") !== "application/octet-stream" ||
      !Number.isSafeInteger(size) ||
      size < 28 ||
      size > 2600000 ||
      response.headers.has("Content-Encoding")
    )
      throw Error("Invalid bridge response.");
    const reader = response.body.getReader(),
      packet = new Uint8Array(size);
    let offset = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      if (offset + value.length > size) {
        await reader.cancel();
        throw Error("Oversized response.");
      }
      packet.set(value, offset);
      offset += value.length;
    }
    if (offset !== size) throw Error("Incomplete response.");
    const plaintext = await crypto.subtle.decrypt(
      {
        name: "AES-GCM",
        iv: packet.slice(0, 12),
        additionalData: bytes(enc.encode("ps2:reply:" + path), iv),
      },
      key,
      packet.slice(12),
    );
    return JSON.parse(
      new TextDecoder("utf-8", { fatal: true }).decode(plaintext),
    );
  }
  return { pair, request };
})();
if (typeof module !== "undefined") module.exports = ShieldTransport;
