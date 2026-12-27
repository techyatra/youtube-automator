"""Every spoken line comes out at the same level, and captions stay on their words."""

import math
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from engine import narration, voice_level


def tone(path: Path, volume: float) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=500:duration=1",
                    "-af", f"volume={volume},adelay=500,apad=pad_dur=0.6", "-b:a", "192k", str(path)], check=True)


class LevelTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_quiet_and_loud_lines_match_and_lose_their_silence(self):
        with tempfile.TemporaryDirectory() as tmp:
            gains = []
            for name, volume in (("quiet", 0.4), ("loud", 2.0)):
                path = Path(tmp) / f"{name}.mp3"
                tone(path, volume)
                self.assertAlmostEqual(voice_level.even(path), 0.46, delta=0.05)
                start, end, gain = voice_level.measure(voice_level._samples(path))
                self.assertLess(end - start, 1.3)
                gains.append(gain)
            self.assertLess(abs(gains[0] - gains[1]), 3.0, gains)


class CaptionSyncTest(unittest.TestCase):
    def test_spelled_out_terms_do_not_shift_later_words(self):
        starts, texts = narration._per_shown_word(
            "API fast hai", "API fast hai", [0.0, 0.2, 0.4, 0.9, 1.3], ["A", "P", "I", "fast", "hai"],
            {"API": "A P I"})
        self.assertEqual(starts, [0.0, 0.9, 1.3])
        self.assertEqual(texts[1], "fast")


if __name__ == "__main__":
    unittest.main()
