"""The layouts in engine/layouts.py: spec validation, prompts, samples and the topic picker."""

import json
import re
import unittest
from pathlib import Path

import main
from engine import cheatsheet_writer
from engine.layouts import LAYOUTS

ROOT = Path(__file__).resolve().parent.parent


def sample(name: str) -> dict:
    spec = json.loads((ROOT / "scripts" / "samples" / f"design_{name}.json").read_text(encoding="utf-8"))
    if name == "bugfix":
        spec["bad_line"] = 4
    return spec


def clean(name: str, spec: dict) -> dict:
    return LAYOUTS[name][2](spec)


class LayoutsTest(unittest.TestCase):
    def test_every_layout_is_wired_up(self):
        workflow = (ROOT / ".github" / "workflows" / "make-videos.yml").read_text(encoding="utf-8")
        board = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        for name in LAYOUTS:
            with self.subTest(layout=name):
                self.assertIn(name, cheatsheet_writer.FORMATS)
                self.assertTrue((ROOT / "templates" / "layouts" / f"{name}.html").is_file())
                self.assertRegex(workflow, rf"options:.*\b{name}\b")
                self.assertIn(f'<option value="{name}">', board)

    def test_prompts_format(self):
        keys = ("channel", "audience", "subject", "topic", "angle", "lang_name", "title_top_ex", "cta_ex",
                "hashtags", "hook_ex", "voice_rule", "owner_notes")
        for name, (prompt, _, _) in LAYOUTS.items():
            with self.subTest(layout=name):
                text = prompt.format(**{k: k for k in keys})
                self.assertIsNone(re.search(r"\{(channel|audience|topic|lang_name)\}", text))

    def test_samples_pass_their_own_cleaner(self):
        for name in LAYOUTS:
            with self.subTest(layout=name):
                spec = clean(name, sample(name))
                self.assertGreaterEqual(len(spec["steps"]), 3)

    def test_too_few_steps_is_rejected(self):
        for name in LAYOUTS:
            spec = sample(name)
            spec["steps"] = spec["steps"][:2]
            with self.subTest(layout=name), self.assertRaises(ValueError):
                clean(name, spec)

    def test_long_text_is_trimmed_to_fit(self):
        long = "bahut lambi Hinglish baat " * 20
        spec = sample("archmap")
        spec["nodes"][0]["label"] = long
        spec["steps"][0]["caption"] = long
        spec = clean("archmap", spec)
        self.assertLessEqual(len(spec["nodes"][0]["label"]), 14)
        self.assertLessEqual(len(spec["steps"][0]["caption"]), 34)
        spec = sample("chat")
        spec["reply"] = long
        self.assertLessEqual(len(clean("chat", spec)["reply"]), 230)

    def test_bad_values_fall_back(self):
        spec = sample("archmap")
        spec["nodes"][0]["icon"] = "spaceship"
        spec["steps"][0]["path"] = ["web", "nowhere", "api"]
        spec = clean("archmap", spec)
        self.assertEqual(spec["nodes"][0]["icon"], "server")
        self.assertEqual(spec["steps"][0]["path"], ["web", "api"])
        spec = sample("whiteboard")
        del spec["draw"]
        self.assertEqual(len(clean("whiteboard", spec)["draw"]["shapes"]), 4)

    def test_phases_are_filled_in(self):
        spec = sample("bugfix")
        for step in spec["steps"]:
            del step["phase"]
        self.assertEqual([s["phase"] for s in clean("bugfix", spec)["steps"]], ["show", "error", "fix", "output"])
        spec = sample("chat")
        spec["steps"] = spec["steps"] + spec["steps"][:1]
        phases = [s["phase"] for s in clean("chat", spec)["steps"]]
        self.assertEqual((phases[0], phases[-1]), ("prompt", "highlight"))

    def test_bug_line_is_followed_through_wrapping(self):
        spec = sample("bugfix")
        spec["bad"] = ["var result = await db.Orders.Where(o => o.Paid).ToListAsync();", "var x = 1;", "Use(result);"]
        spec["bad_line"] = 2
        spec = clean("bugfix", spec)
        self.assertTrue(all(len(line) <= 32 for line in spec["bad"]))
        self.assertEqual([spec["bad"][i - 1] for i in spec["bad_lines"]], ["var x = 1;"])

    def test_slower_after_code_is_rejected(self):
        spec = sample("beforeafter")
        spec["after"]["ms"] = spec["before"]["ms"] + 1
        with self.assertRaises(ValueError):
            clean("beforeafter", spec)

    def test_safety_check_sees_the_screen(self):
        self.assertIn("N+1", json.dumps(cheatsheet_writer.as_scenes(sample("chat"))))

    def test_topic_picker(self):
        for topic, want in [("Fix NullReferenceException in C#", "bugfix"), ("Why is your EF Core query slow", "beforeafter"),
                            ("Better prompts for Copilot", "chat"), ("Redis caching in .NET", "archmap"),
                            ("How does DNS work", "flowchart"), ("How garbage collection works", "whiteboard"),
                            ("SQL vs NoSQL", "versus"), ("LINQ GroupBy in C#", "editor")]:
            with self.subTest(topic=topic):
                self.assertEqual(main.format_for_topic(topic), want)


if __name__ == "__main__":
    unittest.main()
