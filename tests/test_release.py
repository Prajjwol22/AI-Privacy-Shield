"""Release invariants. All input strings are synthetic."""

import json
import secrets
import unittest
from unittest.mock import patch
from privacyshield.bridge import Bridge, scan, unique_object
from privacyshield.engine import (
    RulesOnly,
    protect_text,
    restore_text,
    manual_spans,
    RESTORABLE,
    CATEGORY_LABELS,
    model_for_mode,
    validate_text,
)
from privacyshield.transport import cipher


class Release(unittest.TestCase):
    def test_forged_mapping_never_restores_restricted_categories(self):
        for category in (CATEGORY_LABELS.keys() - RESTORABLE) | {"CUSTOM", "TOKEN", "SESSION"}:
            with self.subTest(category=category):
                token = f"[{category}_abcdef1234567890_1]"
                self.assertEqual(restore_text(token, {token: "synthetic"}), token)

    def test_short_password_repeated_as_name(self):
        for cue in ("password", "pa\u200bssword", "ｐａｓｓｗｏｒｄ"):
            data = scan("Name: Amy\n" + cue + ": Amy", RulesOnly(), True)
            self.assertNotIn("Amy", json.dumps(data))
            self.assertFalse(data["mapping"])

    def test_partial_overlap_even_when_category_disabled(self):
        for prefix in ("password:", "pass\u200bword:", "ＡＰＩ＿ＫＥＹ＝"):
            text = prefix + " Amy@example.org#!"
            spans = manual_spans(text, ["Amy@example.org"], "EMAIL")
            self.assertFalse(protect_text(text, spans, reversible=True)[1])

    def test_config_and_natural_language(self):
        examples = [
            ("DB_PASSWORD=several test words", "test words"),
            ("His password was 'test example'", "test example"),
            ('{"password":"test@example.org"}', "test@example.org"),
            ("Verification code is 321654", "321654"),
            ("Authorization: Basic ZHVtbXk6ZHVtbXk=", "ZHVtbXk6ZHVtbXk="),
            ("postgres://sample:demoOnly@localhost", "demoOnly"),
            ("Cookie: sid=Fictional; demo=OtherSample", "OtherSample"),
            ("AWS_SECRET_ACCESS_KEY=exampleOnly", "exampleOnly"),
            ("X-API-Key: samplefake", "samplefake"),
            ("MFA code: 123456", "123456"),
            ("Pairing token: example-only", "example-only"),
            ("MY_APP_CLIENT_SECRET=fictional", "fictional"),
            ("eyJdemoFake.abcde.abcdef", "eyJdemoFake"),
            ("Your passcode is 0000", "0000"),
            ("Your PIN is 1234", "1234"),
            ("sessionid=benign-test", "benign-test"),
        ]
        for example, value in examples:
            with self.subTest(example=example):
                result = scan(example, RulesOnly(), True)
                self.assertNotIn(value, json.dumps(result))
                self.assertFalse(result["mapping"])
                self.assertGreater(result["total"], 0)

    def test_email_shaped_auth_values(self):
        for cue in [
            "Password:\n", "pass word = ", "Your temporary password is: ",
            "token was = ", "Authorization: Digest ", "passcode is\n",
            '"api_key":\r\n  ', "Authentication key is: ", "ＭＦＡ：\n",
        ]:
            with self.subTest(cue=cue):
                for quoted in [True, False]:
                    secret = "synthetic@example.org"
                    value = f'"{secret}"' if quoted else secret
                    result = scan(cue + value, RulesOnly(), True)
                    self.assertNotIn(secret, json.dumps(result))
                    self.assertFalse(result["mapping"])
                    self.assertTrue({"PASSWORD", "API_KEY"} & result["counts"].keys())

    def test_code_shorthand_and_login_codes(self):
        for label in ["Your login code is", "OTP", "MFA:", "2fa", "sign-in code:", "PIN"]:
            with self.subTest(label=label):
                data = scan(label + " 765432", RulesOnly(), True)
                self.assertNotIn("765432", json.dumps(data))
                self.assertEqual(data["counts"], {"PASSWORD": 1})

    def test_repeated_wrapped_secret(self):
        text = 'Email: fictional@example.org\n"password":\n  "fictional@example.org"'
        result = scan(text, RulesOnly(), True)
        self.assertNotIn("fictional@example.org", json.dumps(result))

    def test_truncated_assignment_normalization(self):
        data = scan('pass\u200bword: "', RulesOnly(), True)
        self.assertEqual(data["mapping"], {})

    def test_multiple_auth_parameters(self):
        data = scan("Authorization: Digest realm=demo, response=synthetic@example.org", RulesOnly(), True)
        self.assertNotIn("synthetic@example.org", json.dumps(data))
        self.assertFalse(data["mapping"])

    def test_models_keep_password_email_out_of_map(self):
        for mode in ["Rules only", "Fast", "Advanced", "Maximum protection"]:
            with self.subTest(mode=mode):
                data = scan(
                    "Name: Taylor Young\nPassword: sample@example.org\nMail: sample@example.org",
                    model_for_mode(mode),
                    True,
                )
                self.assertNotIn("sample@example.org", json.dumps(data))
                self.assertIn("Taylor Young", data["mapping"].values())

    def test_no_contextual_model_network_during_scan(self):
        with patch("socket.socket.connect", side_effect=AssertionError("network")):
            data = scan("Email: test@example.org", model_for_mode("Fast"), True)
            self.assertNotIn("test@example.org", data["preview"])

    def test_loopback_only(self):
        with self.assertRaises(ValueError):
            Bridge(("example.invalid", 0), secrets.token_urlsafe(32), RulesOnly(), "Rules only")

    def test_invalid_unicode(self):
        for text in ("\udfff", "a\x00b"):
            with self.assertRaises(ValueError):
                validate_text(text)

    def test_duplicate_keys_rejected(self):
        with self.assertRaises(ValueError):
            json.loads('{"text":"a","text":"b"}', object_pairs_hook=unique_object)

    def test_invalid_pairing_keys(self):
        for value in ["", "abc", "A" * 42 + "B", "A" * 44]:
            with self.assertRaises(ValueError):
                cipher(value)
