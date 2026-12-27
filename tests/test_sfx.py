"""engine/sfx.py: which sounds play when, and that they can be made and mixed."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from engine import narration, sfx, timing

STEPS = [{"say": "Browser sends a request", "cue": "request"}, {"say": "Then the API checks Redis", "cue": "Redis"},
         {"say": "Done"}]


class SfxTest(unittest.TestCase):
    def test_events_follow_the_plan(self):
        spec = {"hook": "Why?", "outro": "Follow", "steps": STEPS}
        plan = timing.plan(spec)
        ev = sfx.events(spec, plan, plan["end"])
        self.assertEqual([t for _, t in ev], sorted(t for _, t in ev))
        names = [n for n, _ in ev]
        self.assertEqual(names.count("whoosh"), len(STEPS))
        self.assertEqual(names[0], "hit")
        self.assertIn("riser", names)
        self.assertIn("chime", names)
        whooshes = [t for n, t in ev if n == "whoosh"]
        for s, w in zip(plan["steps"], whooshes):
            self.assertAlmostEqual(w, s["start"] - sfx.WHOOSH_LEAD, places=3)
        pops = [t for n, t in ev if n == "pop"]
        self.assertTrue(all(b - a >= sfx.POP_GAP for a, b in zip(pops, pops[1:])))

    def test_no_hook_no_outro(self):
        spec = {"outro": "", "steps": STEPS}
        names = [n for n, _ in sfx.events(spec, timing.plan(spec), 20)]
        self.assertNotIn("hit", names)
        self.assertNotIn("chime", names)

    def test_can_be_turned_off(self):
        spec = {"sound_effects": False, "steps": STEPS}
        self.assertEqual(sfx.build(spec, timing.plan(spec), 20, Path(tempfile.mkdtemp())), [])

    def test_sounds_are_short_and_not_clipped(self):
        for name, make in sfx.SOUNDS.items():
            s = make()
            self.assertTrue(0 < len(s) < 1.0 * sfx.RATE, name)

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_mix_with_effects(self):
        work = Path(tempfile.mkdtemp())
        voice = work / "v.wav"
        subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=f=220:d=2", str(voice)], check=True, capture_output=True)
        spec = {"hook": "Why?", "steps": STEPS}
        plan = timing.plan(spec)
        fx = sfx.build(spec, plan, plan["end"], work)
        music = work / "m.wav"
        subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=f=330:d=3", str(music)], check=True, capture_output=True)
        for clips in ([{"path": voice, "start": 2.4}], []):
            out = narration.mix(clips=clips, music=music, seconds=plan["end"], out_audio=work / "mix.m4a", sfx=fx)
            got = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                                 capture_output=True, text=True).stdout
            self.assertAlmostEqual(float(got), plan["end"], delta=0.1)


if __name__ == "__main__":
    unittest.main()
