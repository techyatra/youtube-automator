"""Faults found by checking the queued videos on 2026-12-30, so they don't come back."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from engine import accuracy, cheatsheet_writer, long_writer, narration, video_queue

ROOT = Path(__file__).resolve().parent.parent


class Labels(unittest.TestCase):
    def test_a_zone_label_is_never_cut_mid_word(self):
        spec = {"zones": [{"id": "a", "kind": "box", "label": "Order Class"}],
                "steps": [{"say": "x", "actions": [{"do": "add", "id": f"i{n}", "zone": "a", "label": "v"}]}
                          for n in range(3)]}
        label = cheatsheet_writer.clean_story(spec)["zones"][0]["label"]
        self.assertIn(label, ("Order Class", "Order"))


class Code(unittest.TestCase):
    def test_await_outside_a_function_is_caught(self):
        lines = ["import asyncio", "async def task():", "    await asyncio.sleep(1)", "await asyncio.gather(task())"]
        self.assertIn("await", accuracy.await_problem(lines) or "")

    def test_await_inside_a_function_passes(self):
        lines = ["async def main():", "    await task()", "asyncio.run(main())"]
        self.assertIsNone(accuracy.await_problem(lines))

    def test_a_short_snippet_is_not_judged_on_other_things(self):
        self.assertIsNone(accuracy.await_problem(["    r = requests.get(url)", "    print(r.json())"]))

    def test_a_long_video_compare_screen_is_checked(self):
        scene = {"type": "compare", "language": "python",
                 "left": {"title": "a", "verdict": "v", "lines": ["await run()"]},
                 "right": {"title": "b", "verdict": "v", "lines": ["run()"]},
                 "beats": [{"say": "एक"}, {"say": "दो"}]}
        self.assertTrue(any("await" in p for p in long_writer.problems_in(scene, "compare")))


class Narration(unittest.TestCase):
    def test_a_chapter_written_in_english_is_noticed(self):
        english = {"beats": [{"say": "The outer layer is like a raincoat."}, {"say": "Next is the steel armor."}]}
        hinglish = {"beats": [{"say": "बाहर की layer raincoat जैसी है।"}, {"say": "उसके अंदर steel armor है।"}]}
        self.assertTrue(long_writer.mostly_english(english))
        self.assertFalse(long_writer.mostly_english(hinglish))

    def test_hinglish_in_english_letters_is_not_english(self):
        scene = {"beats": [{"say": "Dekho kaise ek chota keyword sara game palat deta hai."},
                           {"say": "Python mein default code synchronous hota hai."}]}
        self.assertFalse(long_writer.mostly_english(scene))


class OwnProject(unittest.TestCase):
    def test_a_video_about_the_owners_pipeline_gets_the_real_facts(self):
        from engine import own_facts

        topic = "Maine apna YouTube channel kaise automate kiya"
        self.assertIn("Python", own_facts.about(topic))
        self.assertEqual("", own_facts.about("How YouTube recommends videos"))


class SameTopic(unittest.TestCase):
    def test_a_topic_already_queued_is_found(self):
        queued = [{"title": "Python Async A", "topic": "Python async await: fetch many things at once"}]
        self.assertEqual("Python Async A",
                         video_queue.same_topic("Python async await: fetch many things at once", queued))
        self.assertIsNone(video_queue.same_topic("How DNS works", queued))

    def test_a_duplicate_is_not_advised_to_be_remade(self):
        meta = {"title": "B", "hold": "same topic as the queued video 'A'",
                "voice": {"status": "ok", "provider": "elevenlabs"}}
        self.assertIn("/remove", video_queue._body(meta))
        self.assertNotIn("/redo.", video_queue._body(meta))


class Screens(unittest.TestCase):
    def test_list_text_is_big_enough_and_not_cut_off(self):
        page = (ROOT / "templates" / "cheatsheet.html").read_text(encoding="utf-8")
        self.assertIn(".row .mean { font-size: 32px;", page)
        self.assertNotIn("white-space: nowrap; overflow: hidden; text-overflow: ellipsis", page)

    def test_list_videos_caption_the_spoken_words(self):
        page = (ROOT / "templates" / "cheatsheet.html").read_text(encoding="utf-8")
        self.assertIn('id="said"', page)
        self.assertIn("drawSaid(t, idx)", page)


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Peaks(unittest.TestCase):
    def test_sharp_sounds_stay_under_minus_one_dbtp(self):
        with tempfile.TemporaryDirectory() as tmp:
            voice, out = Path(tmp) / "v.wav", Path(tmp) / "mix.m4a"
            # quiet speech-like tone with sharp clicks, the kind that overshoots after loudness evening
            subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                            "aevalsrc='0.05*sin(2*PI*220*t)+0.9*lt(mod(t,0.7),0.002)':d=8", str(voice)],
                           check=True, capture_output=True)
            narration.mix(clips=[{"path": voice, "start": 0.0}], music=None, seconds=8, out_audio=out)
            log = subprocess.run(["ffmpeg", "-i", str(out), "-af", "ebur128=peak=true", "-f", "null", "-"],
                                 capture_output=True, text=True).stderr
            peak = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", log)[-1])
            self.assertLessEqual(peak, -1.0)


if __name__ == "__main__":
    unittest.main()
