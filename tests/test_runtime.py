import importlib.util
import unittest
from unittest.mock import patch
from pathlib import Path
import tomllib
from privacyshield.engine import (
    detect_sensitive,
    CATEGORY_LABELS,
    RulesOnly,
    model_for_mode,
    protect_text,
)

ROOT = Path(__file__).resolve().parents[1]


class Runtime(unittest.TestCase):
    def test_local_config(self):
        c = tomllib.loads((ROOT / ".streamlit/config.toml").read_text())
        self.assertEqual(c["server"]["address"], "127.0.0.1")
        self.assertTrue(c["server"]["enableXsrfProtection"])
        self.assertTrue(c["server"]["enableCORS"])
        self.assertFalse(c["browser"]["gatherUsageStats"])

    def test_rules_without_network(self):
        with patch("socket.socket.connect", side_effect=AssertionError("network forbidden")):
            text = "Name: Jane Poe\npassword=secret-demo"
            spans = detect_sensitive(text, dict.fromkeys(CATEGORY_LABELS, True), RulesOnly())
            self.assertNotIn("secret-demo", protect_text(text, spans)[0])

    @unittest.skipUnless(
        importlib.util.find_spec("en_core_web_sm"), "small spaCy model unavailable"
    )
    def test_real_small_model(self):
        self._check_model("Fast")

    @unittest.skipUnless(
        importlib.util.find_spec("en_core_web_lg"), "large spaCy model unavailable"
    )
    def test_real_large_model(self):
        self._check_model("Advanced")

    @unittest.skipUnless(
        importlib.util.find_spec("en_core_web_sm") and importlib.util.find_spec("en_core_web_lg"),
        "both spaCy models required",
    )
    def test_real_combined(self):
        self._check_model("Maximum protection")

    def _check_model(self, mode):
        text = "Name: Jane Doe\nEmail: jane@example.org"
        spans = detect_sensitive(text, dict.fromkeys(CATEGORY_LABELS, True), model_for_mode(mode))
        out, _ = protect_text(text, spans)
        self.assertNotIn("Jane Doe", out)
        self.assertNotIn("jane@example.org", out)

    @unittest.skipUnless(importlib.util.find_spec("streamlit"), "Streamlit unavailable")
    def test_streamlit_workflow(self):
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        self.assertFalse(at.exception)
        at.sidebar.radio[0].set_value("Rules only").run()
        at.sidebar.checkbox(key="allow_restore").set_value(True).run()
        at.text_area(key="source").set_value("Email: test@example.org").run()
        at.button(key="scan_button").click().run()
        self.assertFalse(at.exception)
        next(w for w in at.checkbox if w.key and w.key.startswith("review_ack_")).set_value(
            True
        ).run()
        at.button(key="confirm_button").click().run()
        self.assertFalse(at.exception)
        out, mapping = at.session_state["confirmed"]
        self.assertNotIn("test@example.org", out)
        self.assertEqual(len(mapping), 1)
        at.text_area(key="restore_input").set_value(out).run()
        at.button(key="restore_button").click().run()
        self.assertEqual(at.session_state["restored_output"], "Email: test@example.org")
        at.checkbox(key="review_0").set_value(False).run()
        self.assertNotIn("confirmed", at.session_state)
        self.assertFalse(
            next(w for w in at.checkbox if w.key and w.key.startswith("review_ack_")).value
        )
        at.text_area(key="source").set_value("changed").run()
        self.assertNotIn("confirmed", at.session_state)
        self.assertFalse(at.exception)
