"""The four looks: complete, readable (WCAG AA) and never twice in a row.
Run: python -m unittest discover tests
"""

import re
import unittest

from engine import looks

KEYS = {"bg", "surface", "ink", "muted", "accent", "accent2", "success", "danger", "code"}


def _luminance(colour: str) -> float:
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class LooksTest(unittest.TestCase):
    def test_four_complete_looks(self):
        self.assertEqual(list(looks.LOOKS), ["dark", "light", "indigo", "orange"])
        for name, look in looks.LOOKS.items():
            self.assertLessEqual(KEYS, set(look), name)

    def test_text_is_readable_everywhere(self):
        for name, look in looks.LOOKS.items():
            backs = [look["surface"], *re.findall(r"#[0-9a-f]{6}", look["bg"])]
            for key in ("ink", "muted", "accent", "accent2", "success", "danger"):
                for back in backs:
                    with self.subTest(look=name, colour=key, on=back):
                        self.assertGreaterEqual(contrast(look[key], back), 4.5)

    def test_code_theme_is_readable(self):
        for name, look in looks.LOOKS.items():
            code = look["code"]
            for key in ("ink", "kw", "ty", "st", "cm", "nu"):
                with self.subTest(look=name, colour=key):
                    self.assertGreaterEqual(contrast(code[key], code["bg"]), 4.5)

    def test_never_the_same_look_twice_in_a_row(self):
        recent: list[str] = []
        for i in range(400):
            subject = ["ai", "cloud", "devops", "programming", None][i % 5]
            name = looks.pick(subject, recent, seed=i)["name"]
            self.assertNotIn(name, recent[-2:])
            recent.append(name)
        self.assertEqual(set(recent), set(looks.LOOKS))

    def test_remake_avoids_the_old_look(self):
        for i in range(100):
            self.assertNotIn(looks.pick("ai", ["light", "dark"], avoid="ocean", seed=i)["name"],
                             {"light", "dark", "indigo"})

    def test_suggestion_rules_name_real_looks(self):
        # The board suggests a look from these, so every subject must rank all four and labels must exist.
        for subject, order in looks.SUBJECT_LOOKS.items():
            with self.subTest(subject=subject):
                self.assertEqual(sorted(order), sorted(looks.LOOKS))
        self.assertEqual(set(looks._RULES["look_labels"]), set(looks.LOOKS))
        self.assertTrue(set(looks.ALIASES.values()) <= set(looks.LOOKS))
        subjects = {r["subject"] for r in looks._RULES["subjects"]} | {looks._RULES["subject_fallback"]}
        self.assertEqual(subjects, set(looks.SUBJECT_LOOKS))

    def test_old_names_still_work(self):
        self.assertEqual(looks.by_name("midnight")["name"], "dark")
        self.assertEqual(looks.recent_looks({"videos": [{"look": "sand"}]}, [{"look": "paper"}]), ["orange", "light"])
        self.assertEqual(looks.resolve({"look": {"name": "plum", "dark": True}})["code"], looks.CODE_INDIGO)
        self.assertEqual(looks.resolve({})["name"], "dark")
        self.assertEqual(looks.resolve({"theme": "clay"})["name"], "light")
        with self.assertRaises(ValueError):
            looks.by_name("neon")


if __name__ == "__main__":
    unittest.main()
