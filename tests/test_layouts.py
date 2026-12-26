"""The layouts in engine/layouts.py: spec validation, prompts, samples and the topic picker."""

import json
import re
import tempfile
import unittest
from pathlib import Path

import main
from engine import cheatsheet_writer, narration, timing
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

    def test_quiz_needs_a_real_answer(self):
        for bad in ({"answer": None}, {"answer": 5}, {"options": ["a", "b", "c"]}, {"options": ["a", "a", "b", "c"]}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                clean("quiz", {**sample("quiz"), **bad})

    def test_quiz_countdown_gets_five_seconds(self):
        spec = clean("quiz", sample("quiz"))
        plan = timing.plan(spec)
        think, answer = plan["steps"][1], plan["steps"][2]
        self.assertGreaterEqual(answer["start"] - think["start"], 5)
        self.assertEqual(plan["outro_start"], plan["steps"][-1]["end"])
        self.assertEqual(len(plan["steps"][0]["cues"]), 4)
        with tempfile.TemporaryDirectory() as tmp:  # the voiced path waits too
            voiced = narration._plan(spec, {"name": "x"}, Path(tmp), lambda **kw: {"duration_seconds": 1.0})
        starts = voiced["timing"]["steps"]
        self.assertGreaterEqual(starts[2] - starts[1], 5)

    def test_generated_figures_are_never_shown_as_sourced(self):
        spec = clean("stats", {**sample("stats"), "real": True, "source": "A survey"})
        self.assertNotIn("source", spec)
        self.assertNotIn("real", spec)
        self.assertIn("Illustrative numbers", (ROOT / "templates" / "layouts" / "stats.html").read_text(encoding="utf-8"))

    def test_batch_two_long_and_missing_text(self):
        long = "bahut lambi Hinglish baat " * 20
        spec = sample("mythfact")
        spec["cards"][0] = {"myth": long, "fact": long}
        for step in spec["steps"]:
            del step["card"]
        spec = clean("mythfact", spec)
        self.assertLessEqual(len(spec["cards"][0]["fact"]), 70)
        self.assertEqual([s["card"] for s in spec["steps"]], [1, 2, 3, 4])
        spec = sample("timeline")
        for step in spec["steps"]:
            del step["show"]
        self.assertEqual([s["show"] for s in clean("timeline", spec)["steps"]], [1, 2, 3, 4, 5])
        spec = sample("stats")
        spec["chart"]["points"].append({"label": "bad", "value": "lots"})
        for step in spec["steps"]:
            del step["show"]
        spec = clean("stats", spec)
        self.assertEqual([s["show"] for s in spec["steps"]], [[1], [2], [3]])
        spec = sample("mindmap")
        spec["steps"][0]["branch"] = 9
        self.assertEqual([s["branch"] for s in clean("mindmap", spec)["steps"]], [1, 2, 3, 4, 0])

    def test_batch_three_long_and_missing_text(self):
        long = "bahut lambi Hinglish baat " * 20
        spec = sample("mobile")
        spec["screens"][0] = {"title": long, "items": [{"label": long, "note": long}] * 5, "button": long, "toast": long}
        for step in spec["steps"]:
            del step["screen"]
        spec["steps"][1]["tap"] = 9
        spec = clean("mobile", spec)
        self.assertEqual(len(spec["screens"][0]["items"]), 3)
        self.assertLessEqual(len(spec["screens"][0]["items"][0]["label"]), 18)
        self.assertEqual([s["screen"] for s in spec["steps"]], [1, 1, 2, 3])
        self.assertEqual(spec["steps"][1]["tap"], 0)
        with self.assertRaises(ValueError):
            clean("mobile", {**sample("mobile"), "screens": sample("mobile")["screens"][:1]})

        spec = sample("devtools")
        spec["requests"][0] = {"name": long, "status": "blocked", "ms": "slow"}
        for step in spec["steps"]:
            del step["tab"], step["row"]
        spec = clean("devtools", spec)
        self.assertLessEqual(len(spec["requests"][0]["name"]), 24)
        self.assertEqual((spec["requests"][0]["status"], spec["requests"][0]["ms"]), (0, 0))
        self.assertEqual([(s["tab"], s["row"]) for s in spec["steps"]][:2], [("network", 1), ("network", 2)])
        self.assertEqual(spec["steps"][-1]["tab"], "console")
        with self.assertRaises(ValueError):
            clean("devtools", {**sample("devtools"), "requests": [], "logs": []})

        spec = sample("datatable")
        spec["tables"][0]["rows"] = [[1, long, None]] * 8
        spec["join"] = {"from": "orders.nope", "to": "users.id"}
        for step in spec["steps"]:
            del step["show"]
        spec = clean("datatable", spec)
        self.assertEqual(len(spec["tables"][0]["rows"]), 3)
        self.assertLessEqual(len(spec["tables"][0]["rows"][0][1]), 11)
        self.assertEqual(spec["tables"][0]["rows"][0][2], "NULL")
        self.assertNotIn("join", spec)
        self.assertFalse(any(s["join"] for s in spec["steps"]))
        self.assertEqual([s["show"] for s in spec["steps"]][:2], [1, 2])
        with self.assertRaises(ValueError):
            clean("datatable", {**sample("datatable"), "tables": []})

    def test_batch_four_long_and_missing_text(self):
        long = "bahut lambi Hinglish baat " * 20
        spec = sample("layers")
        spec["layers"][0] = {"label": long, "note": long}
        for step in spec["steps"]:
            del step["layer"]
        spec = clean("layers", spec)
        self.assertLessEqual(len(spec["layers"][0]["label"]), 18)
        self.assertEqual([s["layer"] for s in spec["steps"]], [1, 2, 3, 4, 5])

        spec = sample("packet")
        spec["hops"][0] = {"label": long, "kind": "satellite"}
        for step in spec["steps"]:
            del step["hop"]
        spec = clean("packet", spec)
        self.assertLessEqual(len(spec["hops"][0]["label"]), 12)
        self.assertEqual(spec["hops"][0]["kind"], "server")
        self.assertEqual((spec["steps"][0]["hop"], spec["steps"][-1]["hop"]), (1, 6))

        spec = sample("memory")
        spec["steps"][0]["ops"] = [{"do": "value", "name": long, "value": long}, {"do": "explode"}, "junk"]
        spec = clean("memory", spec)
        self.assertEqual([o["do"] for o in spec["steps"][0]["ops"]], ["value"])
        self.assertLessEqual(len(spec["steps"][0]["ops"][0]["name"]), 7)
        self.assertLessEqual(len(spec["steps"][0]["ops"][0]["value"]), 4)

        spec = sample("pods")
        for step in spec["steps"]:
            del step["action"]
        spec.update(nodes=9, app=long)
        spec = clean("pods", spec)
        self.assertEqual((spec["nodes"], [s["action"] for s in spec["steps"]][:4]), (2, ["deploy", "traffic", "crash", "update"]))
        self.assertLessEqual(len(spec["app"]), 12)

        spec = clean("datastruct", {**sample("datastruct"), "structure": "tree", "items": [50, "x", 30, 70, 12345]})
        self.assertEqual(spec["items"], ["50", "30", "70"])
        with self.assertRaises(ValueError):
            clean("datastruct", {**sample("datastruct"), "structure": "graph"})

        spec = sample("cloudcity")
        spec["services"][0].update(label=long, kind="volcano")
        for step in spec["steps"]:
            del step["path"]
        spec = clean("cloudcity", spec)
        self.assertEqual(spec["services"][0]["kind"], "app")
        self.assertLessEqual(len(spec["services"][0]["label"]), 13)
        self.assertTrue(all(s["path"] for s in spec["steps"]))

    def test_three_d_layouts_load_nothing_from_the_network(self):
        files = [ROOT / "templates" / "shared" / "scene3d.js", ROOT / "templates" / "shared" / "three-base.js"]
        files += [p for p in (ROOT / "templates" / "layouts").glob("*.html") if "scene3d.js" in p.read_text(encoding="utf-8")]
        self.assertEqual(len(files), 8)
        for path in files:
            with self.subTest(file=path.name):
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"(from|src=|href=)\s*[\"']https?:")

    def test_safety_check_sees_the_screen(self):
        self.assertIn("N+1", json.dumps(cheatsheet_writer.as_scenes(sample("chat"))))

    def test_topic_picker(self):
        for topic, want in [("Fix NullReferenceException in C#", "bugfix"), ("Why is your EF Core query slow", "beforeafter"),
                            ("Better prompts for Copilot", "chat"), ("Redis caching in .NET", "archmap"),
                            ("How does DNS work", "flowchart"), ("How garbage collection works", "memory"),
                            ("SQL vs NoSQL", "versus"), ("LINQ GroupBy in C#", "editor"),
                            ("C# output quiz", "quiz"), ("5 async await myths", "mythfact"), ("History of .NET", "timeline"),
                            ("Big O notation", "stats"), ("Azure DevOps roadmap", "mindmap"),
                            ("SQL inner join explained", "datatable"), ("CORS error in Angular", "devtools"),
                            ("Flutter app screen navigation", "mobile"),
                            ("OSI model layers", "layers"), ("Clean architecture in .NET", "layers"),
                            ("What happens when you hit a URL", "packet"), ("Stack vs heap in C#", "memory"),
                            ("Kubernetes pods explained", "pods"), ("Binary search tree insert", "datastruct"),
                            ("Azure architecture for an order app", "cloudcity"), ("kubectl commands", "grid"),
                            ("Docker vs Kubernetes", "versus"), ("API outage under load", "breakfix"), ("Git cheat sheet", "countdown")]:
            with self.subTest(topic=topic):
                self.assertEqual(main.format_for_topic(topic), want)

    def test_suggestion_has_a_reason(self):
        # The board shows these on each idea and on Make videos, so every rule needs a known layout and a reason.
        rules = json.loads((Path(main.__file__).parent / "config" / "layout_rules.json").read_text(encoding="utf-8"))
        known = set(cheatsheet_writer.FORMATS)
        for rule in [*rules["rules"], rules["fallback"]]:
            with self.subTest(layout=rule["layout"]):
                self.assertIn(rule["layout"], known)
                self.assertTrue(rule["why"].strip())
        self.assertEqual(main.layout_suggestion("Fix NullReferenceException in C#")["layout"], "bugfix")
        self.assertIn("red", main.layout_suggestion("Fix NullReferenceException in C#")["why"])


if __name__ == "__main__":
    unittest.main()
