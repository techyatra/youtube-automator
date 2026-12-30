import copy
import unittest
from unittest import mock

from engine import long_video, long_writer
from engine.elevenlabs_voice import spoken_text

HOOK = {"type": "hook", "beats": [{"say": "पहली line", "words": [{"text": "STUCK?"}]}, {"say": "दूसरी line", "words": [{"text": "FIX"}]}]}
JOURNEY = {"type": "journey", "carrier": "money", "stops": [{"name": "a", "icon": "📱"}, {"name": "b", "icon": "bank"}, {"name": "c"}],
           "beats": [{"say": "एक", "show": 1}, {"say": "दो", "show": 3, "lit": 2}]}
PLAN = {"title": "T", "thumbnail_text": "T", "thumbnail_icons": ["📡", "cable"], "description": "d", "tags": [], "next_video": "n",
        "chapters": [{"title": f"C{i}", "type": "journey"} for i in range(3)]}


def fake_ask(prompt, fields):
    if "thumbnail_text" in fields:
        return copy.deepcopy(PLAN)
    if "cards" in fields:
        return {"cards": [{"icon": "nope", "text": "a"}] * 3, "says": ["a", "b", "c"]}
    if "problems" in fields:
        return {"problems": []}
    return copy.deepcopy(HOOK if "first 15 seconds" in prompt else JOURNEY)


class LongWriter(unittest.TestCase):
    def test_writes_hook_chapters_and_recap(self):
        with mock.patch.object(long_writer, "_ask", fake_ask):
            script, concerns = long_writer.write("x", 3)
        self.assertEqual([s["type"] for s in script["scenes"]], ["hook", "journey", "journey", "journey", "recap", "end"])
        self.assertEqual(concerns, [])
        # A word where an emoji belongs is replaced, so it is never drawn as huge text.
        self.assertEqual([x["icon"] for x in script["scenes"][1]["stops"]], ["📱", "💡", "💡"])
        self.assertEqual(script["scenes"][1]["carrier"], "●")
        self.assertEqual(script["thumbnail_icons"], ["📡", "💡"])
        self.assertEqual(script["scenes"][-2]["cards"][0]["icon"], "💡")

    def test_a_scene_that_cannot_be_written_becomes_a_flow(self):
        flow = {"type": "flow", "nodes": [{"name": "a"}, {"name": "b"}],
                "beats": [{"say": "x", "show": 1}, {"say": "y", "show": 2}]}

        def ask(prompt, fields):
            if "type" in fields and "first 15 seconds" not in prompt:
                return copy.deepcopy(flow) if "A diagram of" in prompt else {"type": "journey", "beats": []}
            return fake_ask(prompt, fields)

        with mock.patch.object(long_writer, "_ask", ask):
            script, concerns = long_writer.write("x", 3)
        self.assertEqual([s["type"] for s in script["scenes"]], ["hook", "flow", "flow", "flow", "recap", "end"])

    def test_nothing_asks_for_program_code(self):
        self.assertNotIn("code", long_writer.SHAPES)
        self.assertNotIn("term", long_writer.SHAPES)
        prompts = []
        with mock.patch.object(long_writer, "_ask", lambda p, f: (prompts.append(p), fake_ask(p, f))[1]):
            long_writer.write("x", 3)
        for word in ("C#", ".NET", "PowerShell"):
            self.assertFalse(any(word in p for p in prompts), word)

    def test_new_diagrams_are_checked(self):
        beats = [{"say": "a", "show": 1, "lit": 0}, {"say": "b", "show": 3, "lit": 2}]
        good = {
            "journey": {"stops": [{"name": "a"}] * 3},
            "timeline": {"items": [{"when": "2016", "what": "x"}] * 3},
            "numbers": {"items": [{"value": "2 sec", "label": "x"}] * 3},
            "cycle": {"items": ["a", "b", "c"]},
            "layers": {"items": [{"name": "a"}] * 3},
            "sequence": {"actors": ["a", "b"], "messages": [{"from": 0, "to": 1, "text": "x"}] * 3},
            "table": {"columns": ["a", "b"], "rows": [["1", "2"]] * 3},
        }
        for kind, parts in good.items():
            self.assertEqual(long_writer.problems_in({"type": kind, "beats": beats, **parts}, kind), [], kind)
            self.assertTrue(long_writer.problems_in({"type": kind, "beats": beats}, kind), kind)
        bad = {"type": "sequence", "actors": ["a", "b"], "messages": [{"from": 0, "to": 5, "text": "x"}] * 3, "beats": beats}
        self.assertTrue(long_writer.problems_in(bad, "sequence"))
        side = {"title": "a", "verdict": "v", "points": ["x", "y"]}
        self.assertEqual(long_writer.problems_in({"type": "versus", "left": side, "right": side, "beats": beats}, "versus"), [])
        self.assertTrue(long_writer.problems_in({"type": "versus", "left": side, "beats": beats}, "versus"))

    def test_label_without_words_is_dropped(self):
        bad = [{}, {"tone": "red"}, {"text": None}, {"text": " "}, "Done", {"text": "0:45"}]
        empty = {"type": "cycle", "items": ["a", "b", "c"], "beats": [{"say": "a", "show": 1, "stamp": {"tone": "red"}}] * 2}
        self.assertEqual(long_writer.problems_in(empty, "cycle"), [])
        scene = long_writer.tidy({"type": "flow", "beats": [{"say": "a", "stamp": s} for s in bad] + [{"say": "b", "stamp": {"text": "OK"}}]})
        self.assertEqual([b.get("stamp") for b in scene["beats"]], [None] * len(bad) + [{"text": "OK"}])

    def test_chapters_grow_with_the_length_asked_for(self):
        self.assertLess(long_writer.beats_for(3, 3), long_writer.beats_for(6, 6) + 1)
        for minutes in (3, 6, 9):
            total = long_writer.beats_for(minutes, minutes) * minutes * long_writer.LINE_CHARS + long_writer.FRAME_CHARS
            self.assertAlmostEqual(total / long_writer.CHARS_PER_SECOND / 60, minutes, delta=minutes * 0.15)

    def test_a_short_scene_is_asked_again_and_the_longest_is_kept(self):
        def scene(n):
            return {"type": "cycle", "items": ["a", "b", "c"], "beats": [{"say": "x" * 50, "show": 1}] * n}
        replies = iter([scene(2), scene(4), scene(3)])
        with mock.patch.object(long_writer, "_ask", lambda prompt, fields: next(replies)):
            self.assertEqual(len(long_writer._scene("p", "cycle", least=1000)["beats"]), 4)

    def test_code_names_are_spoken_as_words(self):
        for shown, said in {
            "app.Use() aur next() call karo": "app dot Use aur next call karo",
            "GroupBy se IEnumerable milta hai": "Group By se I Enumerable milta hai",
            "ReadAllTextAsync non-blocking I/O hai": "Read All Text Async non-blocking I O hai",
            "List<Order> me user_id": "List of Order me user id",
            "ASP.NET aur .NET me WebAPI": "A S P dot net aur dot net me Web A P I",
            "IDs aur URLs, e.g. NuGet": "IDs aur URLs, e.g. new get",
        }.items():
            self.assertEqual(spoken_text(shown), said)

    def test_captions_keep_the_written_words(self):
        said = long_video._shown_words("next C# video", [{"text": t, "start": i} for i, t in enumerate(("next", "C", "#", "video"))])
        self.assertEqual([w["text"] for w in said], ["next", "C#", "video"])

    def test_intro_keeps_the_first_chapter_at_zero(self):
        script = {"intro": True, "scenes": [dict(HOOK, chapter="Start")]}
        timeline = long_video.build_timeline(long_video.with_intro(script), {})
        self.assertEqual([s["type"] for s in timeline["scenes"]], ["intro", "hook"])
        self.assertEqual(timeline["chapters"][0], {"title": "Start", "start": 0.0, "end": timeline["seconds"]})

    def test_short_chapters_are_merged(self):
        chapters = [{"title": str(i), "start": s} for i, s in enumerate((0, 6, 20, 40, 60))]
        self.assertEqual([c["start"] for c in long_video.merge_short(chapters, 80)], [0, 20, 40, 60])


if __name__ == "__main__":
    unittest.main()
