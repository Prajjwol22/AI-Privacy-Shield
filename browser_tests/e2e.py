"""Real unpacked Chromium extension + local HTTP bridge; simulated provider DOM, no provider requests."""

import os
import sys
import tempfile
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from privacyshield.bridge import Bridge
from privacyshield.engine import RulesOnly

ROOT = Path(__file__).resolve().parents[1]
import secrets

TOKEN = secrets.token_urlsafe(32)
FIXTURES = {
    "chatgpt.com": (
        '<form data-chatgpt-composer><div id="prompt-textarea" contenteditable="true" role="textbox" data-composer-markdown></div><button type="button" data-composer-primary-action aria-label="Send">Send</button></form>',
        '<section data-turn="user"></section>',
        '<section data-turn="assistant"><div data-markdown-text-style="assistant-message"></div></section>',
    ),
    "gemini.google.com": (
        '<rich-textarea><div class="ql-editor" contenteditable="true"></div></rich-textarea><button aria-label="Send message">Send</button>',
        "<user-query></user-query>",
        '<model-response><div class="markdown"></div></model-response>',
    ),
    "claude.ai": (
        '<div class="ProseMirror" contenteditable="true"></div><button aria-label="Send message">Send</button>',
        '<div data-testid="user-message"></div>',
        '<div class="font-claude-response"></div>',
    ),
}


def fixture(host):
    composer, user, response = FIXTURES[host]
    return f"""<!doctype html><title>Test provider fixture</title><main><div id="history"></div>{composer}</main><script>
 window.sent=[];window.edits=[];window.variant='mixed';const editor=document.querySelector('textarea,[contenteditable=true]');const val=()=>editor.value??editor.innerText;
 editor.addEventListener('input',()=>window.edits.push(val()));
 const append=(html)=>{{const t=document.createElement('template');t.innerHTML=html;const n=t.content.firstElementChild;document.querySelector('#history').append(n);return n;}};
 document.querySelector('button').onclick=()=>{{
   const prompt=val();window.sent.push(prompt);
   const u=append({user!r});u.innerText=prompt;
   if(window.variant!=='unknown'){{
     const r=append({response!r});
     const body=r.querySelector('[data-markdown-text-style],.markdown')||r;
     const token=prompt.match(/\\[PERSON_[a-f0-9]+_\\d+\\]/)?.[0]||prompt;
     if(window.variant==='writing'){{r.remove();const w=append('<div data-writing-block><div class="ProseMirror" contenteditable="true" aria-label="Start writing"></div></div>');w.firstElementChild.innerText=prompt;}}
     else {{const p=document.createElement('p');p.innerText=prompt;body.append(p);
      const list=document.createElement('ul');const li=document.createElement('li');li.textContent='List '+token;list.append(li);body.append(list);
      const table=document.createElement('table');const tr=table.insertRow();tr.insertCell().textContent='Table';tr.insertCell().textContent=token;body.append(table);
      const pre=document.createElement('pre');pre.textContent='code '+token;body.append(pre);
      if(window.variant==='mixed'&&location.hostname==='chatgpt.com'){{const w=append('<div data-writing-block><div class="ProseMirror" contenteditable="true" aria-label="Start writing"></div></div>');w.firstElementChild.innerText='Writing '+token;}}
     }}
   }}
   if(editor.tagName==='TEXTAREA')editor.value='';else editor.textContent='';
 }};
 </script>"""


def main():
    server = Bridge(("127.0.0.1", 8765), TOKEN, RulesOnly(), "Rules only")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    ext = str(ROOT / "extension")
    try:
        with sync_playwright() as p, tempfile.TemporaryDirectory() as profile:
            context = p.chromium.launch_persistent_context(
                profile,
                executable_path=os.environ.get("CHROMIUM") or p.chromium.executable_path,
                headless=True,
                ignore_default_args=["--disable-extensions"],
                args=[
                    "--disable-extensions-except=" + ext,
                    "--load-extension=" + ext,
                    "--no-sandbox",
                ],
            )
            worker = (
                context.service_workers[0]
                if context.service_workers
                else context.wait_for_event("serviceworker")
            )
            eid = worker.url.split("/")[2]
            context.route(
                "https://**/*",
                lambda r: (
                    r.fulfill(
                        status=200,
                        content_type="text/html",
                        body=fixture(r.request.url.split("/")[2]),
                    )
                    if r.request.is_navigation_request() and r.request.url.split("/")[2] in FIXTURES
                    else r.abort()
                ),
            )
            panel = context.new_page()
            panel.goto(f"chrome-extension://{eid}/panel.html")
            site = context.new_page()
            site.goto("https://chatgpt.com/c/test")
            site.bring_to_front()
            panel.locator("#token").fill(TOKEN)
            panel.locator("#connect").click()
            expect(panel.locator("#connection")).to_contain_text("connected", timeout=12000)
            for host in FIXTURES:
                site.goto(f"https://{host}/c/test")
                site.bring_to_front()
                expect(panel.locator("#target")).to_contain_text(host, timeout=8000)
                panel.locator("#reversible").check()
                raw = (
                    "Name: Jane Doe\nPassword: fake-secret-777\n"
                    "My temporary password is:\nsynthetic@example.org\nOTP 765432"
                )
                panel.locator("#draft").fill(raw)
                expect(panel.locator("#preview")).to_contain_text("[PERSON_", timeout=12000)
                expect(panel.locator("#preview")).not_to_contain_text("Jane Doe")
                expect(panel.locator("#preview")).not_to_contain_text("fake-secret-777")
                for value in ("synthetic@example.org", "765432"):
                    expect(panel.locator("#preview")).not_to_contain_text(value)
                assert site.evaluate("window.edits") == []
                expect(panel.locator("#send")).to_be_disabled()
                panel.locator("#approve").check()
                expect(panel.locator("#send")).to_be_enabled()
                panel.locator("#send").click()
                expect(panel.locator("#sendStatus")).to_contain_text(
                    "Send action triggered", timeout=12000
                )
                sent = site.evaluate("window.sent")
                assert (
                    len(sent) == 1
                    and "Jane Doe" not in sent[0]
                    and "fake-secret-777" not in sent[0]
                ), sent
                panel.locator("#restore").click()
                expect(panel.locator("#restored")).to_contain_text("Jane Doe", timeout=8000)
                expect(panel.locator("#restored")).not_to_contain_text("fake-secret-777")
                for fragment in ("List Jane Doe", "Table", "code Jane Doe"):
                    expect(panel.locator("#restored")).to_contain_text(fragment)
                if host == "chatgpt.com":
                    expect(panel.locator("#restored")).to_contain_text("Writing Jane Doe")
                edits = site.evaluate("window.edits")
                assert edits, "Composer input was not observed"
                for value in ("Jane Doe", "fake-secret-777", "synthetic@example.org", "765432"):
                    assert all(value not in event for event in edits + sent)
                    assert value not in site.locator("main").inner_text()
                    if value != "Jane Doe":
                        assert value not in panel.locator("#restored").inner_text()
                print(
                    "PASS",
                    host,
                    "private compose, approval, protected send, local restoration",
                    flush=True,
                )
            # New ChatGPT turns, standalone writing and unrecognized response fallback.
            site.goto("https://chatgpt.com/c/test")
            site.bring_to_front()
            expect(panel.locator("#target")).to_contain_text("chatgpt.com")
            for variant, name in [
                ("mixed", "First Person"),
                ("writing", "Second Person"),
                ("unknown", "Third Person"),
            ]:
                site.evaluate("(v)=>window.variant=v", variant)
                panel.locator("#draft").fill("Name: " + name)
                expect(panel.locator("#preview")).to_contain_text("[PERSON_", timeout=10000)
                panel.locator("#approve").check()
                preview = panel.locator("#preview").inner_text()
                panel.locator("#send").click()
                expect(panel.locator("#sendStatus")).to_contain_text(
                    "Send action triggered", timeout=12000
                )
                panel.locator("#restore").click()
                if variant == "unknown":
                    expect(panel.locator("#restoreStatus")).to_contain_text("manual restoration")
                    panel.locator("#manual").evaluate("(el)=>el.open=true")
                    panel.locator("#manualResponse").fill("Copied " + preview)
                    panel.locator("#restoreManual").click()
                expect(panel.locator("#restored")).to_contain_text(name)
                assert (
                    "First Person" not in panel.locator("#restored").inner_text()
                    or variant == "mixed"
                )
                print(
                    "PASS ChatGPT",
                    variant,
                    "latest turn isolation and local restoration",
                    flush=True,
                )
            panel.locator("#forget").click()
            expect(panel.locator("#restore")).to_be_disabled()
            expect(panel.locator("#manualResponse")).to_have_value("")
            site.goto("https://claude.ai/c/test")
            site.bring_to_front()
            expect(panel.locator("#target")).to_contain_text("claude.ai")
            # Draft change invalidates approval.
            panel.locator("#draft").fill("Email: a@example.org")
            expect(panel.locator("#preview")).to_contain_text("[EMAIL_", timeout=12000)
            panel.locator("#approve").check()
            panel.locator("#draft").fill("Email: b@example.org")
            expect(panel.locator("#send")).to_be_disabled()
            expect(panel.locator("#preview")).to_contain_text("[EMAIL_", timeout=12000)
            expect(panel.locator("#approve")).not_to_be_checked()
            print("PASS stale approval invalidated", flush=True)
            # Existing website draft blocks integration.
            site.locator("main > [contenteditable=true]").fill("existing draft")
            panel.locator("#approve").check()
            panel.locator("#send").click()
            expect(panel.locator("#sendStatus")).to_contain_text("Send stopped", timeout=12000)
            assert len(site.evaluate("window.sent")) == 0
            print("PASS existing draft blocks send", flush=True)
            # Connection failure blocks scanning or sending.
            site.locator("main > [contenteditable=true]").fill("")
            panel.locator("#draft").fill("Email: c@example.org")
            expect(panel.locator("#preview")).to_contain_text("[EMAIL_", timeout=12000)
            server.shutdown()
            panel.locator("#approve").check()
            panel.locator("#send").click()
            expect(panel.locator("#sendStatus")).to_contain_text("Send stopped", timeout=12000)
            assert len(site.evaluate("window.sent")) == 0
            print("PASS bridge unavailable blocks send", flush=True)
            context.close()
    finally:
        if thread.is_alive():
            server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    main()
