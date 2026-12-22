import unittest
from privacyshield.external_benchmark import score_external
from privacyshield.engine import RulesOnly


class External(unittest.TestCase):
    def test_aggregate_no_text(self):
        result = score_external(
            [{"text": "a@example.org", "entities": [{"start": 0, "end": 13, "category": "EMAIL"}]}],
            RulesOnly(),
        )
        self.assertEqual(result["F1"], 1.0)
        self.assertNotIn("a@example.org", str(result))

    def test_invalid_bounds(self):
        with self.assertRaises(ValueError):
            score_external(
                [{"text": "a", "entities": [{"start": 0, "end": 2, "category": "EMAIL"}]}],
                RulesOnly(),
            )

    def test_empty(self):
        with self.assertRaises(ValueError):
            score_external([], RulesOnly())

    def test_character_metrics(self):
        result = score_external(
            [{"text": "a@example.org", "entities": [{"start": 0, "end": 13, "category": "EMAIL"}]}],
            RulesOnly(),
        )
        self.assertEqual(result["character_recall"], 1)
        self.assertEqual(result["character_precision"], 1)

    def test_wrong_value(self):
        with self.assertRaises(ValueError):
            score_external(
                [
                    {
                        "text": "a",
                        "entities": [{"start": 0, "end": 1, "category": "PERSON", "value": "b"}],
                    }
                ],
                RulesOnly(),
            )

    def test_duplicate_annotation(self):
        e = {"start": 0, "end": 1, "category": "PERSON"}
        with self.assertRaises(ValueError):
            score_external([{"text": "a", "entities": [e, e]}], RulesOnly())
