"""engine/timing.py: when each step starts, ends and shows its picture."""

import unittest

from engine import timing

STEPS = [{"say": "Browser sends a request", "cue": "request"}, {"say": "Then the API checks Redis", "cue": "Redis"},
         {"say": "Done"}]


class TimingTest(unittest.TestCase):
    def test_without_narration(self):
        plan = timing.plan({"hook": "Why?", "outro": "Follow", "seconds_per_step": 4, "steps": STEPS})
        self.assertEqual([s["start"] for s in plan["steps"]], [2.4, 6.4, 10.4])
        self.assertEqual(plan["steps"][-1]["end"], plan["outro_start"])
        self.assertEqual(plan["end"], 15.4)
        for s in plan["steps"]:
            self.assertTrue(s["start"] <= s["cue"] < s["end"])

    def test_follows_the_voice(self):
        said = [{"words": [0.0, 0.4, 0.9, 1.3], "texts": ["Browser", "sends", "a", "request"], "end": 2.0}, None, None]
        spec = {"steps": STEPS, "_timing": {"hook_end": 2.0, "steps": [2.0, 5.0, 9.0], "outro_start": 11.0,
                                            "end": 13.0, "steps_said": said}}
        first = timing.plan(spec)["steps"][0]
        self.assertEqual((first["start"], first["end"]), (2.0, 5.0))
        self.assertAlmostEqual(first["cue"], 2.0 + 1.3 - timing.CUE_LEAD, places=3)

    def test_cue_in_a_devanagari_voice(self):
        # The voice reads Hindi; the tech word stays in English letters and is found there.
        said = {"words": [0.0, 0.5, 1.1, 1.8, 2.4], "texts": ["फिर", "API", "Redis", "में", "देखती"]}
        self.assertAlmostEqual(timing.cue_offset({"say": "Then the API checks Redis", "cue": "Redis"}, said, 3), 1.1)

    def test_cue_placed_by_position_when_the_word_is_not_heard(self):
        said = {"words": [0.0, 1.0, 2.0, 3.0], "texts": ["एक", "दो", "तीन", "चार"]}
        self.assertEqual(timing.cue_offset({"say": "one two three four", "cue": "three"}, said, 4), 2.0)

    def test_missing_fields(self):
        self.assertEqual(timing.plan({})["steps"], [])
        self.assertEqual(timing.cue_offset({"cue": "nothing"}, None, 3), 0.0)
        self.assertEqual(len(timing.plan({"steps": [{}, {}]})["steps"]), 2)


class SecondSentenceTest(unittest.TestCase):
    def test_screen_moves_when_the_second_sentence_starts(self):
        steps = [{"say": "Docker ek host par. Kubernetes cluster par."}, {"say": "Sirf ek vakya."}]
        out = timing.plan({"steps": steps, "seconds_per_step": 6})["steps"]
        self.assertTrue(out[0]["start"] < out[0]["mid"] < out[0]["end"], out[0])
        self.assertNotIn("mid", out[1])


if __name__ == "__main__":
    unittest.main()
