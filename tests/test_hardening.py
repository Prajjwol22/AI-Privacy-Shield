import subprocess
import sys
import unittest
from unittest.mock import Mock
from privacyshield.engine import (
    detect_sensitive,
    protect_text,
    restore_text,
    RulesOnly,
    CATEGORY_LABELS,
    MAX_TEXT,
)
from privacyshield.documents import _worker_limits
from privacyshield.normalization import structured_view


class Hardening(unittest.TestCase):
    def test_structured_unicode(self):
        for text, secret, cat in [
            ("Mail: a＠example．org", "a＠example．org", "EMAIL"),
            ("Mail: a@exam\u200bple.org", "a@exam\u200bple.org", "EMAIL"),
            ("Phone: ２０２－５５５－０１０１", "２０２－５５５－０１０１", "PHONE"),
            ("SSN: １２３−４５−６７８９", "１２３−４５−６７８９", "SSN"),
            ("IP: １９２．０．２．１", "１９２．０．２．１", "IP_ADDRESS"),
            ("pass\u200bword＝demo-secret", "demo-secret", "PASSWORD"),
            (
                "Card: ４１１１\u202f１１１１\u202f１１１１\u202f１１１１",
                "４１１１\u202f１１１１\u202f１１１１\u202f１１１１",
                "CARD",
            ),
        ]:
            with self.subTest(cat=cat):
                findings = detect_sensitive(text, dict.fromkeys(CATEGORY_LABELS, True), RulesOnly())
                self.assertTrue(
                    any(f["category"] == cat and f["value"] == secret for f in findings), findings
                )
                out, _ = protect_text(text, findings)
                self.assertNotIn(secret, out)

    def test_normalization_offsets(self):
        text = "a\u200b＠b．org"
        normalized, offsets = structured_view(text)
        self.assertEqual(normalized, "a@b.org")
        self.assertEqual(text[offsets[0] : offsets[-1] + 1], text)

    def test_normalized_settings(self):
        self.assertEqual(detect_sensitive("a＠example.org", {}, RulesOnly()), [])

    def test_restore_amplification(self):
        token = "[PERSON_0123456789abcdef_1]"
        with self.assertRaises(ValueError):
            restore_text(token * 1000, {token: "x" * 1000})

    def test_restore_budget_exact(self):
        token = "[PERSON_0123456789abcdef_1]"
        self.assertEqual(len(restore_text(token, {token: "x" * MAX_TEXT})), MAX_TEXT)

    def test_worker_clamps(self):
        r = Mock(RLIMIT_CPU=1, RLIMIT_AS=2, RLIM_INFINITY=-1)
        r.getrlimit.side_effect = [(10, 12), (100, 200)]
        self.assertTrue(_worker_limits(r, "Linux"))
        r.setrlimit.assert_any_call(1, (10, 10))
        r.setrlimit.assert_any_call(2, (100, 100))

    def test_worker_mac_rejected_memory_limit(self):
        r = Mock(RLIMIT_CPU=1, RLIMIT_AS=2, RLIM_INFINITY=-1)
        r.getrlimit.return_value = (-1, -1)
        r.setrlimit.side_effect = [None, ValueError()]
        self.assertFalse(_worker_limits(r, "Darwin"))

    def test_worker_linux_rejected_memory_limit(self):
        r = Mock(RLIMIT_CPU=1, RLIMIT_AS=2, RLIM_INFINITY=-1)
        r.getrlimit.return_value = (-1, -1)
        r.setrlimit.side_effect = [None, ValueError()]
        with self.assertRaises(ValueError):
            _worker_limits(r, "Linux")

    def test_cli_e2e(self):
        r = subprocess.run(
            [sys.executable, "-m", "privacyshield.text_cli", "--review-required"],
            input=b"a@example.org password=demo-secret",
            capture_output=True,
            timeout=10,
        )
        self.assertEqual(r.returncode, 0)
        self.assertNotIn(b"a@example.org", r.stdout + r.stderr)
        self.assertNotIn(b"demo-secret", r.stdout + r.stderr)
        self.assertIn(b"[EMAIL_", r.stdout)

    def test_cli_fails_closed(self):
        r = subprocess.run(
            [sys.executable, "-m", "privacyshield.text_cli", "--review-required"],
            input=b"\xff",
            capture_output=True,
            timeout=10,
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, b"")

    def test_generated_unicode_email_variants(self):
        import random

        rng = random.Random(20261222)
        text = "sample@example.org"
        for _ in range(100):
            obfuscated = "".join(
                (chr(ord(c) + 0xFEE0) if rng.random() < 0.35 else c)
                + ("\u200b" if rng.random() < 0.2 and i < len(text) - 1 else "")
                for i, c in enumerate(text)
            )
            source = "Contact: " + obfuscated + "; end."
            findings = detect_sensitive(source, dict.fromkeys(CATEGORY_LABELS, True), RulesOnly())
            self.assertTrue(
                any(f["category"] == "EMAIL" and f["value"] == obfuscated for f in findings)
            )
            out, _ = protect_text(source, findings)
            self.assertNotIn(obfuscated, out)
