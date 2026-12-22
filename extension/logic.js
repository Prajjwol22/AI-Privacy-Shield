"use strict";
const ShieldLogic = (() => {
  const allowedOrigins = new Set([
    "https://chatgpt.com",
    "https://gemini.google.com",
    "https://claude.ai",
  ]);
  const safeToken =
    /^\[(?:PERSON|ORG|LOCATION|EMAIL|PHONE)_[a-f0-9]{16}_\d+\]$/;
  function site(url) {
    try {
      const u = new URL(url);
      return u.protocol === "https:" &&
        !u.username &&
        !u.password &&
        allowedOrigins.has(u.origin)
        ? u.origin
        : null;
    } catch {
      return null;
    }
  }
  const types = new Set([
    "PERSON",
    "ORG",
    "LOCATION",
    "EMAIL",
    "PHONE",
    "SSN",
    "DOB",
    "ADDRESS",
    "IP_ADDRESS",
    "CARD",
    "PASSWORD",
    "PRIVATE_KEY",
    "API_KEY",
  ]);
  const modes = new Set([
    "Rules only",
    "Fast",
    "Advanced",
    "Maximum protection",
  ]);
  function validateScan(data) {
    if (
      !data ||
      !modes.has(data.mode) ||
      Object.keys(data).sort().join(",") !==
        "counts,mapping,mode,preview,total" ||
      typeof data.preview !== "string" ||
      !data.preview.trim() ||
      data.preview.length > 100000 ||
      !Number.isInteger(data.total) ||
      data.total < 0 ||
      data.total > 1000 ||
      !data.mapping ||
      Object.getPrototypeOf(data.mapping) !== Object.prototype ||
      !data.counts ||
      Object.getPrototypeOf(data.counts) !== Object.prototype
    )
      throw Error("Invalid bridge response");
    for (const [k, v] of Object.entries(data.mapping))
      if (
        !safeToken.test(k) ||
        !Object.hasOwn(data.counts, k.slice(1, k.indexOf("_"))) ||
        typeof v !== "string" ||
        !v.trim() ||
        v.length > 100000 ||
        !data.preview.includes(k)
      )
        throw Error("Unsafe mapping");
    for (const [k, v] of Object.entries(data.counts))
      if (!types.has(k) || !Number.isInteger(v) || v < 1 || v > 1000)
        throw Error("Invalid counts");
    if (Object.keys(data.mapping).length > data.total)
      throw Error("Too many mappings");
    if (Object.values(data.counts).reduce((a, b) => a + b, 0) !== data.total)
      throw Error("Invalid total");
    return data;
  }
  function restore(text, mapping) {
    if (typeof text !== "string" || text.length > 100000)
      throw Error("Invalid response");
    let output = "",
      last = 0,
      count = 0;
    for (const m of text.matchAll(/\[[A-Z_]+_[a-f0-9]{16}_\d+\]/g)) {
      const v =
        safeToken.test(m[0]) && Object.hasOwn(mapping, m[0])
          ? mapping[m[0]]
          : m[0];
      if (output.length + m.index - last + v.length > 100000)
        throw Error("Output too large");
      output += text.slice(last, m.index) + v;
      if (v !== m[0]) count++;
      last = m.index + m[0].length;
    }
    if (output.length + text.length - last > 100000)
      throw Error("Output too large");
    return { text: output + text.slice(last), count };
  }
  function sameTarget(a, b) {
    return (
      !!a && !!b && a.id === b.id && a.url === b.url && site(a.url) !== null
    );
  }
  return { site, validateScan, restore, sameTarget };
})();
if (typeof module !== "undefined") module.exports = ShieldLogic;
