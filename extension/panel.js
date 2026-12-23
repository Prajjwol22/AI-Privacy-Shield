"use strict";
const $ = (id) => document.getElementById(id);

let refreshId = 0,
  displayId = 0,
  copyPending = false,
  key = null,
  connected = false,
  revision = 0,
  timer = null,
  controller = null,
  current = null,
  target = null,
  sending = false,
  saved = null;
const connection = (message, error = false) => {
  $("connection").textContent = message;
  $("connection").dataset.error = String(error);
};
const status = (id, text) => {
  $(id).textContent = text;
};
function hideOutput() {
  displayId++;
  $("restored").textContent = "";
  $("restored").hidden = true;
  $("copy").hidden = true;
  status("restoreStatus", "");
}
function forget() {
  hideOutput();
  saved = null;
  $("manualResponse").value = "";
  $("restoreManual").disabled = true;
  $("restore").disabled = true;
}
function keepMapping(approved, sendId) {
  if (!Object.keys(approved.mapping).length) return;
  saved = {
    sendId,
    tabId: approved.target.id,
    origin: ShieldLogic.site(approved.target.url),
    mapping: approved.mapping,
    expires: Date.now() + 15 * 60 * 1000,
  };
  $("restore").disabled = !sendId;
  $("restoreManual").disabled = false;
  const expiry = saved.expires;
  setTimeout(
    () => {
      if (saved?.expires === expiry) forget();
    },
    15 * 60 * 1000,
  );
}
function updateSend() {
  const enabled = !!(
    connected &&
    current &&
    current.rev === revision &&
    $("approve").checked &&
    ShieldLogic.sameTarget(current.target, target) &&
    !sending &&
    !copyPending
  );
  $("send").disabled = !enabled;
  $("copyProtected").disabled = !enabled;
}
function resetPreview() {
  current = null;
  $("approve").checked = false;
  $("approve").disabled = true;
  $("preview").textContent = "Your protected text appears here.";
  $("findings").replaceChildren();
  updateSend();
}
async function active() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab && ShieldLogic.site(tab.url) ? { id: tab.id, url: tab.url } : null;
}
async function refresh() {
  const id = ++refreshId;
  const next = await active().catch(() => null);
  if (id !== refreshId) return;
  const previous = target;
  target = next;
  status(
    "target",
    target
      ? new URL(target.url).hostname + " · active conversation"
      : "Open ChatGPT, Gemini or Claude in this window.",
  );
  if ((previous || target) && !ShieldLogic.sameTarget(previous, target)) {
    hideOutput();
    $("manualResponse").value = "";
    schedule();
  }
  updateSend();
}
const request = (path, body, signal) =>
  ShieldTransport.request(key, path, body, signal);
async function connect() {
  if (sending || copyPending || $("connect").disabled) return;
  $("connect").disabled = true;
  connected = false;
  key = null;
  forget();
  schedule();
  try {
    const pending = ShieldTransport.pair($("token").value.trim());
    $("token").value = "";
    key = await pending;
    const info = await request("/health", {}, AbortSignal.timeout(5000));
    if (info.protocol !== 2) throw Error("Wrong protocol");
    connected = true;
    connection("Local engine connected · " + info.mode);
    $("pairing").open = false;
    schedule();
  } catch {
    key = null;
    connection(
      "Cannot connect. Start the 2.3 bridge and enter its new token.",
      true,
    );
  } finally {
    $("connect").disabled = false;
  }
}
function schedule() {
  revision++;
  clearTimeout(timer);
  controller?.abort();
  resetPreview();
  if (!connected || !$("draft").value.trim()) {
    status(
      "scanStatus",
      connected ? "Waiting for a draft" : "Connect the local engine first.",
    );
    return;
  }
  if (!target) {
    status("scanStatus", "Open a supported AI conversation.");
    return;
  }
  status("scanStatus", "Scanning locally…");
  const rev = revision,
    text = $("draft").value,
    revTarget = { ...target },
    reversible = $("reversible").checked;
  if (text.length > 100000 || /[\u202a-\u202e\u2066-\u2069]/u.test(text)) {
    status(
      "scanStatus",
      "Draft too long or contains bidirectional text controls. Shorten or remove controls to review.",
    );
    return;
  }
  timer = setTimeout(async () => {
    const abort = new AbortController();
    controller = abort;
    try {
      const data = ShieldLogic.validateScan(
        await request(
          "/scan",
          { text, reversible },
          AbortSignal.any([abort.signal, AbortSignal.timeout(20000)]),
        ),
      );
      if (
        rev !== revision ||
        !ShieldLogic.sameTarget(revTarget, target) ||
        text !== $("draft").value
      )
        return;
      if (!reversible && Object.keys(data.mapping).length)
        throw Error("Unexpected mapping");
      current = { ...data, rev, target: revTarget, source: text };
      $("preview").textContent = data.preview;
      for (const [category, n] of Object.entries(data.counts)) {
        const chip = document.createElement("span");
        chip.className = "chip";
        chip.textContent = category + " · " + n;
        $("findings").append(chip);
      }
      status(
        "scanStatus",
        data.total
          ? data.total + " findings · review required"
          : "No findings · missed information is possible",
      );
      $("approve").disabled = false;
      updateSend();
    } catch {
      if (rev !== revision) return;
      resetPreview();
      status(
        "scanStatus",
        "Scan failed. Nothing will be sent. Check the local engine.",
      );
    }
  }, 350);
}
$("connect").onclick = connect;
$("draft").addEventListener("input", schedule);
$("reversible").onchange = () => {
  forget();
  schedule();
};
$("approve").onchange = updateSend;
$("clear").onclick = () => {
  forget();
  $("draft").value = "";
  status("sendStatus", "");
  schedule();
};
$("copyProtected").onclick = async () => {
  if (
    $("copyProtected").disabled ||
    !current ||
    current.source !== $("draft").value
  )
    return;
  const approved = current;
  copyPending = true;
  updateSend();
  try {
    if (
      !ShieldLogic.sameTarget(await active(), approved.target) ||
      current !== approved ||
      !$("approve").checked
    )
      throw Error("Target changed.");
    await navigator.clipboard.writeText(approved.preview);
    if (current === approved && !sending && $("approve").checked) {
      forget();
      keepMapping(approved, null);
    }
    status(
      "sendStatus",
      "Reviewed text copied. Paste and send manually. Use pasted-response restoration if enabled.",
    );
  } catch {
    status(
      "sendStatus",
      "Copy unavailable. Select the reviewed preview manually.",
    );
  } finally {
    copyPending = false;
    updateSend();
  }
};
$("send").onclick = async () => {
  if (
    copyPending ||
    sending ||
    !current ||
    !$("approve").checked ||
    current.rev !== revision ||
    current.source !== $("draft").value
  )
    return;
  if ($("send").disabled) return;
  const approved = current,
    sendId = crypto.randomUUID();
  forget();
  sending = true;
  $("forget").disabled = true;
  updateSend();
  $("draft").disabled = true;
  $("reversible").disabled = true;
  $("clear").disabled = true;
  $("approve").disabled = true;
  status("sendStatus", "Checking conversation…");
  let dispatched = false;
  try {
    // Require live bridge confirmation immediately before sending.
    const live = await request("/health", {}, AbortSignal.timeout(5000));
    if (
      live.protocol !== 2 ||
      live.mode !== approved.mode ||
      revision !== approved.rev ||
      !$("approve").checked ||
      !ShieldLogic.sameTarget(await active(), approved.target)
    )
      throw Error("Conversation or engine changed.");
    if (
      current !== approved ||
      !$("approve").checked ||
      approved.source !== $("draft").value
    )
      throw Error("Review changed.");
    dispatched = true;
    const result = await chrome.tabs.sendMessage(
      approved.target.id,
      {
        type: "ps.send",
        expectedUrl: approved.target.url,
        text: approved.preview,
        sendId,
      },
      { frameId: 0 },
    );
    if (!result?.ok || result.triggered !== true)
      throw Error(result?.error || "Website did not confirm action.");
    forget();
    keepMapping(approved, sendId);
    $("draft").value = "";
    schedule();
    status(
      "sendStatus",
      "Send action triggered. Verify the protected message in the AI conversation.",
    );
  } catch (e) {
    if (dispatched) keepMapping(approved, null);
    status(
      "sendStatus",
      "Send stopped or unconfirmed. Inspect the website before retrying. " +
        (e?.message || "") +
        (String(e?.message).includes("Receiving end")
          ? " Reload the AI website tab after reloading the extension."
          : ""),
    );
    resetPreview();
    schedule();
  } finally {
    sending = false;
    $("forget").disabled = false;
    $("draft").disabled = false;
    $("reversible").disabled = false;
    $("clear").disabled = false;
    updateSend();
  }
};
$("restore").onclick = async () => {
  hideOutput();
  const snapshot = saved,
    id = displayId;
  try {
    const tab = await active();
    if (
      !snapshot ||
      !snapshot.sendId ||
      id !== displayId ||
      Date.now() > snapshot.expires ||
      !tab ||
      tab.id !== snapshot.tabId ||
      ShieldLogic.site(tab.url) !== snapshot.origin
    )
      throw Error("Return to the same AI tab within 15 minutes.");
    const response = await chrome.tabs.sendMessage(
      tab.id,
      { type: "ps.read", expectedUrl: tab.url, sendId: snapshot.sendId },
      { frameId: 0 },
    );
    if (!response?.ok) throw Error(response?.error || "No response.");
    if (
      !ShieldLogic.sameTarget(await active(), tab) ||
      saved !== snapshot ||
      id !== displayId ||
      Date.now() > snapshot.expires
    )
      throw Error("Mapping expired or conversation changed.");
    const restored = ShieldLogic.restore(response.text, snapshot.mapping);
    if (!restored.count)
      throw Error(
        "No exact approved placeholders found. Try manual restoration.",
      );
    $("restored").textContent = restored.text;
    $("restored").hidden = false;
    $("copy").hidden = false;
    status(
      "restoreStatus",
      restored.count +
        " exact placeholders restored locally. Review before use.",
    );
  } catch (e) {
    if (id !== displayId) return;
    status(
      "restoreStatus",
      (e.message || "Restoration stopped.") +
        " You can paste the response locally below.",
    );
    $("manual").open = true;
  }
};
$("restoreManual").onclick = async () => {
  hideOutput();
  const snapshot = saved,
    id = displayId;
  try {
    const tab = await active();
    if (
      !snapshot ||
      saved !== snapshot ||
      id !== displayId ||
      Date.now() > snapshot.expires ||
      !tab ||
      tab.id !== snapshot.tabId ||
      ShieldLogic.site(tab.url) !== snapshot.origin
    )
      throw Error("Return to the original AI tab within 15 minutes.");
    const restored = ShieldLogic.restore(
      $("manualResponse").value,
      snapshot.mapping,
    );
    if (!restored.count) throw Error("No exact approved placeholders found.");
    $("restored").textContent = restored.text;
    $("restored").hidden = false;
    $("copy").hidden = false;
    status(
      "restoreStatus",
      restored.count +
        " exact placeholders restored from pasted text. Review before use.",
    );
  } catch (e) {
    if (id !== displayId) return;
    status("restoreStatus", e.message || "Manual restoration stopped.");
  }
};
$("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("restored").textContent);
    status(
      "restoreStatus",
      "Copied. Clipboard may contain sensitive information.",
    );
  } catch {
    status("restoreStatus", "Copy unavailable; select text manually.");
  }
};
$("manualResponse").addEventListener("input", hideOutput);
$("forget").onclick = () => {
  forget();
  if ($("reversible").checked) {
    $("reversible").checked = false;
    schedule();
  }
  status("restoreStatus", "Local restoration cleared.");
};
window.addEventListener("pagehide", () => {
  connected = false;
  key = null;
  forget();
  $("token").value = "";
  $("draft").value = "";
  schedule();
});
chrome.tabs.onActivated.addListener(refresh);
chrome.tabs.onUpdated.addListener((_id, change) => {
  if (change.url || change.status === "complete") refresh();
});
refresh();
