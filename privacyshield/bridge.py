"""Authenticated loopback bridge. Does not persist prompts or mappings."""

import argparse
from cryptography.exceptions import InvalidTag
from .transport import cipher, open_packet, seal
import json
import re
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from .normalization import structured_view
from .engine import CATEGORY_LABELS, MAX_TEXT, detect_sensitive, model_for_mode, protect_text

PORT = 8765
MAX_BODY = 1_300_000
SAFE_RESTORE = {"PERSON", "ORG", "LOCATION", "EMAIL", "PHONE"}


def scan(text, model, reversible=False):
    if type(text) is not str or not text.strip() or len(text) > MAX_TEXT:
        raise ValueError("Invalid text.")
    findings = detect_sensitive(text, dict.fromkeys(CATEGORY_LABELS, True), model)
    preview, mapping = protect_text(text, findings, reversible=reversible)
    # Additional defense in depth: only explicitly supported ordinary categories.
    mapping = {k: v for k, v in mapping.items() if k.split("_", 1)[0][1:] in SAFE_RESTORE}
    if len(preview) > MAX_TEXT:
        raise ValueError("Protected output too large.")
    counts = {}
    for f in findings:
        counts[f["category"]] = counts.get(f["category"], 0) + 1
    return {"preview": preview, "mapping": mapping, "counts": counts, "total": len(findings)}


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate request key")
    return result


class Bridge(HTTPServer):
    allow_reuse_address = True

    def __init__(self, address, token, model, mode, extension_id=None):
        if address[0] != "127.0.0.1":
            raise ValueError("Only IPv4 loopback is permitted.")
        self.aead, self.model, self.mode, self.extension_id = (
            cipher(token),
            model,
            mode,
            extension_id,
        )
        self.used = set()
        self.pairing_token = token
        super().__init__(address, Handler)

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(5)
        return sock, addr

    def handle_error(self, request, client_address):
        pass  # Never log request context or user text.


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def origin_allowed(self):
        origin = self.headers.get("Origin")
        if origin is None:
            return self.server.extension_id is None
        if len(self.headers.get_all("Origin", [])) != 1:
            return False
        match = re.fullmatch(r"chrome-extension://([a-p]{32})", origin)
        return bool(
            match and (not self.server.extension_id or match[1] == self.server.extension_id)
        )

    def valid_host(self):
        return self.headers.get_all("Host", []) == [f"127.0.0.1:{self.server.server_port}"]

    def reply(self, code, body=None):
        data = b""
        if code == 200:
            data = seal(
                self.server.aead,
                self.path,
                json.dumps(body, ensure_ascii=False).encode(),
                self.request_iv,
            )
        self.send_response(code)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data)))
        if self.origin_allowed() and self.headers.get("Origin"):
            self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
            self.send_header("Vary", "Origin")
        if code == 204:
            self.send_header("Access-Control-Allow-Methods", "POST")
            self.send_header("Access-Control-Allow-Headers", "content-type")
        self.end_headers()
        if data:
            self.wfile.write(data)

    def do_OPTIONS(self):
        if self.valid_host() and self.origin_allowed() and self.path in ("/health", "/scan"):
            self.reply(204)
        else:
            self.reply(403, {"error": "Denied"})

    def do_GET(self):
        self.reply(405, {"error": "POST required"})

    def do_POST(self):
        if not self.valid_host() or not self.origin_allowed():
            return self.reply(403, {"error": "Denied"})
        if self.path not in ("/health", "/scan"):
            return self.reply(404, {"error": "Unknown endpoint"})
        try:
            if (
                "Transfer-Encoding" in self.headers
                or len(self.headers.get_all("Content-Type", [])) != 1
                or len(self.headers.get_all("Content-Length", [])) != 1
            ):
                raise ValueError()
            if not re.fullmatch("[0-9]{1,10}", self.headers["Content-Length"]):
                raise ValueError()
            length = int(self.headers["Content-Length"])
            if not 0 < length <= MAX_BODY:
                return self.reply(413, {"error": "Request size rejected"})
            if (
                self.headers.get("Content-Type", "").split(";")[0].strip().lower()
                != "application/octet-stream"
            ):
                return self.reply(415, {"error": "JSON required"})
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError()
            try:
                plaintext = open_packet(self.server.aead, self.path, raw)
            except (InvalidTag, ValueError):
                return self.reply(401)
            self.request_iv = raw[:12]
            if self.request_iv in self.server.used:
                return self.reply(409)
            if len(self.server.used) >= 100000:
                return self.reply(503)
            self.server.used.add(self.request_iv)
            obj = json.loads(plaintext.decode("utf-8"), object_pairs_hook=unique_object)
            if type(obj) is not dict:
                raise ValueError()
            if self.path == "/health":
                if obj:
                    raise ValueError()
                return self.reply(200, {"mode": self.server.mode, "protocol": 2})
            if set(obj) != {"text", "reversible"} or type(obj["reversible"]) is not bool:
                raise ValueError()
            if type(obj["text"]) is not str or len(obj["text"]) > MAX_TEXT:
                raise ValueError()
            if self.server.pairing_token in structured_view(obj["text"])[0]:
                return self.reply(400)
            result = scan(obj["text"], self.server.model, obj["reversible"])
            result["mode"] = self.server.mode
            return self.reply(200, result)
        except Exception:
            return self.reply(400, {"error": "Scan failed or input rejected."})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--mode", choices=["Fast", "Advanced", "Maximum protection", "Rules only"], default="Fast"
    )
    p.add_argument(
        "--extension-id", help="Optionally restrict browser Origin to this unpacked extension ID."
    )
    args = p.parse_args()
    if args.extension_id and not re.fullmatch("[a-p]{32}", args.extension_id):
        p.error("Invalid extension ID.")
    try:
        model = model_for_mode(args.mode)
        model("Warmup") if not isinstance(model, tuple) else [m("Warmup") for m in model]
        token = secrets.token_urlsafe(32)
        server = Bridge(("127.0.0.1", PORT), token, model, args.mode, args.extension_id)
    except Exception:
        p.exit(
            1,
            "Cannot start bridge. Install selected model or check whether port 8765 is occupied.\n",
        )
    print(
        f"Local bridge ready ({args.mode}).\nPairing token: {token}\nKeep this terminal private. Ctrl+C stops the bridge.",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
