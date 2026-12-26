import os
import unittest
from unittest import mock

from engine import cheatsheet_renderer as cr


class SplitFramesTest(unittest.TestCase):
    def test_covers_every_frame_once_in_order(self):
        for frames in (1, 7, 90, 737, 900):
            for workers in (1, 2, 3, 4):
                parts = cr.split_frames(frames, workers)
                joined = [i for p in parts for i in p]
                self.assertEqual(joined, list(range(frames)))
                sizes = [len(p) for p in parts]
                self.assertLessEqual(max(sizes) - min(sizes), 1)

    def test_never_more_parts_than_frames(self):
        self.assertEqual(len(cr.split_frames(2, 4)), 2)


class RenderWorkersTest(unittest.TestCase):
    def test_short_clips_use_one_browser(self):
        with mock.patch.dict(os.environ, {"RENDER_WORKERS": ""}), mock.patch("os.cpu_count", return_value=4):
            self.assertEqual(cr.render_workers(30), 1)
            self.assertEqual(cr.render_workers(200), 2)
            self.assertEqual(cr.render_workers(900), 4)

    def test_env_override(self):
        with mock.patch.dict(os.environ, {"RENDER_WORKERS": "1"}):
            self.assertEqual(cr.render_workers(900), 1)
        with mock.patch.dict(os.environ, {"RENDER_WORKERS": "3"}), mock.patch("os.cpu_count", return_value=4):
            self.assertEqual(cr.render_workers(900), 3)


if __name__ == "__main__":
    unittest.main()
