import http.client
import json
import threading
import unittest
from privacyshield.bridge import Bridge, scan
from privacyshield.engine import RulesOnly

import secrets
from privacyshield.transport import seal, open_packet, cipher

TOKEN = secrets.token_urlsafe(32)


class BridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = Bridge(("127.0.0.1", 0), TOKEN, RulesOnly(), "Rules only", "a" * 32)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def req(
        self,
        path="/scan",
        body=None,
        auth=TOKEN,
        origin="chrome-extension://" + "a" * 32,
        host=None,
        method="POST",
        content_type="application/octet-stream",
    ):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=6)
        headers = {"Content-Type": content_type}

        if origin:
            headers["Origin"] = origin
        if host:
            headers["Host"] = host
        data = json.dumps(
            body
            if body is not None
            else {"text": "Name: Jane Doe\nPassword: example-secret", "reversible": True}
        )
        packet = (
            seal(cipher(TOKEN if auth == TOKEN else secrets.token_urlsafe(32)), path, data.encode())
            if auth
            else data.encode()
        )
        conn.request(method, path, packet, headers)
        r = conn.getresponse()
        raw = r.read()
        if r.status == 200:
            raw = open_packet(cipher(TOKEN), path, raw, packet[:12])
        conn.close()
        return r.status, raw, dict(r.getheaders())

    def test_scan(self):
        code, raw, h = self.req(origin="chrome-extension://" + "a" * 32)
        self.assertEqual(code, 200)
        r = json.loads(raw)
        self.assertNotIn("example-secret", raw.decode())
        self.assertNotIn("Jane Doe", r["preview"])
        self.assertIn("Jane Doe", r["mapping"].values())
        self.assertEqual(h["Cache-Control"], "no-store")

    def test_natural_language_secrets(self):
        for text, secret in [
            ("My password is DemoPassword123!", "DemoPassword123!"),
            ('My passphrase is "fake multiword password"', "fake multiword password"),
            ("My API key is demo-key-123", "demo-key-123"),
            ("My access token is Bearer demo-token-123456", "demo-token-123456"),
        ]:
            with self.subTest(text=text):
                code, raw, _ = self.req(body={"text": text, "reversible": True})
                self.assertEqual(code, 200)
                result = json.loads(raw)
                self.assertNotIn(secret, raw.decode())
                self.assertFalse(result["mapping"])
                self.assertNotEqual(result["preview"], text)

    def test_unauthenticated(self):
        self.assertEqual(self.req(auth=None)[0], 401)

    def test_wrong_token(self):
        self.assertEqual(self.req(auth="wrong")[0], 401)

    def test_web_origin(self):
        self.assertEqual(self.req(origin="https://example.org")[0], 403)

    def test_wrong_extension(self):
        self.assertEqual(self.req(origin="chrome-extension://" + "b" * 32)[0], 403)

    def test_host(self):
        self.assertEqual(self.req(host="example.org")[0], 403)

    def test_get(self):
        self.assertEqual(self.req(method="GET")[0], 405)

    def test_no_cors_for_web(self):
        self.assertNotIn("Access-Control-Allow-Origin", self.req(origin="https://example.org")[2])

    def test_preflight(self):
        self.assertEqual(
            self.req(method="OPTIONS", origin="chrome-extension://" + "a" * 32)[0], 204
        )

    def test_invalid_schema(self):
        self.assertEqual(self.req(body={"text": "secret", "reversible": "yes"})[0], 400)

    def test_non_json(self):
        self.assertEqual(self.req(content_type="text/plain")[0], 415)

    def test_extra_fields(self):
        self.assertEqual(
            self.req(body={"text": "x", "reversible": False, "url": "https://example.org"})[0], 400
        )

    def test_limit(self):
        self.assertEqual(self.req(body={"text": "a" * 100001, "reversible": False})[0], 400)

    def test_health(self):
        self.assertEqual(json.loads(self.req("/health", {})[1])["mode"], "Rules only")

    def test_no_mapping_by_default(self):
        self.assertEqual(scan("Name: Jane Doe", RulesOnly())["mapping"], {})

    def test_restore_allowlist(self):
        r = scan(
            "Name: Jane Doe\nAddress: 123 Sample St\nIP: 192.0.2.1\nPassword: demo-12345",
            RulesOnly(),
            True,
        )
        self.assertEqual(set(r["mapping"].values()), {"Jane Doe"})

    def test_pairing_key_is_not_a_prompt(self):
        for text in (TOKEN, "never send " + TOKEN, TOKEN[:10] + "\u200b" + TOKEN[10:]):
            status, body, _ = self.req(body={"text": text, "reversible": True})
            self.assertEqual((status, body), (400, b""))

    def test_pinned_origin_required(self):
        self.assertEqual(self.req(origin=None)[0], 403)

    def test_path_allowlist(self):
        self.assertEqual(self.req("/scan?extra=1")[0], 404)
