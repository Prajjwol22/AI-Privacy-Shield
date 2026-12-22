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


class PresidioSelection(unittest.TestCase):
    def test_deduplicate_retain_negatives_and_exclude_mixed_labels(self):
        from privacyshield.presidio_eval import select_rows

        label = dict(entity_type="GPE", entity_value="Dallas", start_position=0, end_position=6)
        valid = {"full_text": "Dallas", "spans": [label]}
        negative = {"full_text": "Nothing", "spans": []}
        mixed = {"full_text": "Dallas May", "spans": [label, {"entity_type": "DATE_TIME"}]}
        rows, summary = select_rows([valid, valid, negative, mixed])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["entities"][0]["category"], "LOCATION")
        self.assertEqual(summary, {"duplicates": 1, "unsupported": 1, "negatives": 1})
        self.assertFalse(rows[1]["entities"])

    def test_conflicting_duplicate_fails(self):
        from privacyshield.presidio_eval import select_rows

        with self.assertRaises(ValueError):
            select_rows([dict(full_text="A", spans=[]),
                         dict(full_text="A", spans=[{"entity_type": "AGE"}])])

    def test_wrong_dataset_fails_before_scoring(self):
        from pathlib import Path
        from privacyshield.presidio_eval import load_dataset

        with self.assertRaises(ValueError):
            load_dataset(Path(__file__))
