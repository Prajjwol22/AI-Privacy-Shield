import random
import re
import time
import unittest
from types import SimpleNamespace
from privacyshield.engine import *
from privacyshield.evaluation import decode_case, evaluate_model, CREDENTIAL_CASES

SETTINGS = dict.fromkeys(CATEGORY_LABELS, True)


def detect(text):
    return detect_sensitive(text, SETTINGS, RulesOnly())


def span(text, a, b, cat="PERSON", source="AI / NLP"):
    return dict(start=a, end=b, value=text[a:b], category=cat, source=source)


class Engine(unittest.TestCase):
    def test_contact(self):
        text = "Name: Ada Chen\nMail: a@example.org\nPhone: (202) 555-0101"
        self.assertEqual({x["category"] for x in detect(text)}, {"PERSON", "EMAIL", "PHONE"})

    def test_credentials_regression(self):
        metrics = evaluate_model(RulesOnly(), "Rules only", CREDENTIAL_CASES, "credentials")[
            "metrics"
        ]
        self.assertEqual((metrics["FP"], metrics["FN"]), (0, 0))

    def test_private_key(self):
        text = "-----BEGIN OPENSSH PRIVATE KEY-----\nFAKE\n-----END OPENSSH PRIVATE KEY-----"
        self.assertEqual(
            [(x["category"], x["value"]) for x in detect(text)], [("PRIVATE_KEY", text)]
        )

    def test_incomplete_private_key(self):
        text = "-----BEGIN PRIVATE KEY-----\nFAKE"
        self.assertEqual(detect(text)[0]["value"], text)

    def test_escaped_password(self):
        text = 'password: "fake\\" long"'
        self.assertEqual(detect(text)[0]["value"], 'fake\\" long')

    def test_unterminated_password(self):
        self.assertEqual(detect('password: "demo pass')[0]["value"], "demo pass")

    def test_angular_password(self):
        self.assertEqual(detect("password: <example>")[0]["value"], "<example>")

    def test_password_full_whitespace(self):
        self.assertEqual(detect('password: "  demo  "')[0]["value"], "  demo  ")

    def test_repeat_secret_outside_label(self):
        text = "password: demo-secret; again demo-secret"
        out, mapping = protect_text(text, detect(text), reversible=True)
        self.assertNotIn("demo-secret", out)
        self.assertEqual(mapping, {})

    def test_private_not_mapped(self):
        text = "password: test@example.org"
        redacted, mapping = protect_text(text, detect(text), reversible=True)
        self.assertNotIn("test@example.org", redacted)
        self.assertEqual(mapping, {})

    def test_ip(self):
        text = "IP ::1 and 2001:db8::8 and 192.0.2.1."
        self.assertEqual([x["value"] for x in detect(text)], ["::1", "2001:db8::8", "192.0.2.1"])

    def test_invalid_card_ip(self):
        self.assertEqual(detect("4111111111111112 999.1.2.3"), [])

    def test_luhn(self):
        self.assertTrue(is_luhn_card("5555-5555-5555-4444"))
        self.assertFalse(is_luhn_card("0000000000000000"))

    def test_dates_addresses(self):
        self.assertEqual(
            {x["category"] for x in detect("DOB: 04/21/1980\nAddress: 42 Fictional Lane")},
            {"DOB", "ADDRESS"},
        )

    def test_disabled(self):
        self.assertEqual(detect_sensitive("a@example.org", {}, RulesOnly()), [])

    def test_overlap_union(self):
        text = "abcdefghij"
        spans = [span(text, 0, 5), span(text, 3, 8)]
        self.assertEqual(merge_detections(text, [spans])[0]["value"], "abcdefgh")
        self.assertEqual(
            protect_text(text, spans, namespace="0" * 16)[0], "[PERSON_0000000000000000_1]ij"
        )

    def test_manual_overlap(self):
        text = "abcde"
        a = [span(text, 0, 3)] + manual_spans(text, ["cde"])
        self.assertEqual(
            protect_text(text, a, reversible=True, namespace="0" * 16)[0],
            "[PERSON_0000000000000000_1]",
        )
        self.assertEqual(protect_text(text, a, reversible=True)[1], {})

    def test_repeated_overlapping_manual(self):
        self.assertEqual(len(manual_spans("ababa", ["aba"])), 2)
        self.assertEqual(len(validated_spans("ababa", manual_spans("ababa", ["aba"]))), 1)

    def test_roundtrip(self):
        text = "a@example.org met a@example.org"
        out, mapping = protect_text(text, detect(text), reversible=True)
        self.assertEqual(len(mapping), 1)
        self.assertEqual(restore_text(out, mapping), text)

    def test_irreversible_default(self):
        self.assertEqual(protect_text("a@example.org", detect("a@example.org"))[1], {})

    def test_collision(self):
        text = "[EMAIL_aaaaaaaaaaaaaaaa_1] a@example.org"
        out, mapping = protect_text(text, detect(text), reversible=True, namespace="a" * 16)
        self.assertIn("[EMAIL_aaaaaaaaaaaaaaaa_1]", out)
        self.assertEqual(restore_text(out, mapping), text)

    def test_cross_session_tokens(self):
        text = "a@example.org"
        a, am = protect_text(text, detect(text), reversible=True)
        b, bm = protect_text(text, detect(text), reversible=True)
        self.assertNotEqual(a, b)
        self.assertEqual(restore_text(a, bm), a)

    def test_non_recursive_restore(self):
        a = "[EMAIL_aaaaaaaaaaaaaaaa_1]"
        b = "[EMAIL_aaaaaaaaaaaaaaaa_2]"
        self.assertEqual(restore_text(a, {a: b, b: "secret"}), b)

    def test_stale_span(self):
        with self.assertRaises(ValueError):
            protect_text("xyz", [span("abc", 0, 3)])

    def test_invalid_span(self):
        for a, b in [(-1, 2), (0, 4), (2, 1)]:
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                protect_text("abc", [span("abc", a, b)])

    def test_over_limit(self):
        with self.assertRaises(ValueError):
            detect("x" * (MAX_TEXT + 1))
        with self.assertRaises(ValueError):
            manual_spans("a" * 1001, ["a"])

    def test_random_roundtrip(self):
        rng = random.Random(1907)
        for _ in range(100):
            text = " ".join(
                rng.choice(["abc", "hello", "a@example.org", "b@example.net", "界"])
                for i in range(30)
            )
            out, mapping = protect_text(text, detect(text), reversible=True)
            self.assertEqual(restore_text(out, mapping), text)
            self.assertNotIn("@example", out)

    def test_random_span_coverage(self):
        rng = random.Random(1984)
        text = "0123456789" * 10
        for _ in range(100):
            spans = [
                span(text, a, b) for a, b in [sorted(rng.sample(range(101), 2)) for i in range(12)]
            ]
            merged = validated_spans(text, spans)
            chars = lambda xs: {i for x in xs for i in range(x["start"], x["end"])}
            self.assertEqual(chars(spans), chars(merged))

    def test_perf_adversarial(self):
        start = time.perf_counter()
        for text in [
            "a" * MAX_TEXT,
            ":" * MAX_TEXT,
            "." * MAX_TEXT,
            "1" * MAX_TEXT,
            "x " * (MAX_TEXT // 2),
        ]:
            detect(text)
        self.assertLess(time.perf_counter() - start, 10)

    def test_model_integration_mock(self):
        class Model:
            meta = {"version": "mock"}

            def __call__(self, text):
                return SimpleNamespace(
                    ents=[SimpleNamespace(label_="PERSON", start_char=0, end_char=5)]
                )

        r = detect_sensitive("Alice", SETTINGS, Model())
        self.assertEqual(r[0]["value"], "Alice")

    def test_union_model_disagreement(self):
        class Model:
            meta = {}

            def __init__(self, start, end):
                self.start, self.end = start, end

            def __call__(self, text):
                return SimpleNamespace(
                    ents=[
                        SimpleNamespace(label_="PERSON", start_char=self.start, end_char=self.end)
                    ]
                )

        r = detect_sensitive("Alexandra", SETTINGS, (Model(0, 6), Model(3, 9)))
        self.assertEqual(r[0]["value"], "Alexandra")

    def test_decode(self):
        self.assertEqual(decode_case("x [[EMAIL|a@b.org]]"), ("x a@b.org", {(2, 9, "EMAIL")}))
