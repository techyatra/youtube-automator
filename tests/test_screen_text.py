"""Hinglish voice, English screen."""

import unittest
from unittest import mock

from engine import screen_text


class ScreenTextTest(unittest.TestCase):
    def test_only_hindi_text_on_screen_is_translated(self):
        spec = {"title": "Docker kya hai", "hook": "Ye kya hai?", "cta": "Save for later",
                "steps": [{"say": "Docker ek host par chalta hai.", "left": "Manual scaling ek node par",
                           "right": "Auto scaling"}]}
        with mock.patch("engine.gemini_client.generate_json",
                        lambda *a, **k: {"english": ["Manual scaling on one node"]}):
            screen_text.to_english(spec)
        self.assertEqual(spec["steps"][0]["left"], "Manual scaling on one node")
        self.assertEqual(spec["steps"][0]["say"], "Docker ek host par chalta hai.")
        self.assertEqual((spec["title"], spec["hook"], spec["cta"]), ("Docker kya hai", "Ye kya hai?", "Save for later"))


if __name__ == "__main__":
    unittest.main()
