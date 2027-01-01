"""Two channels share one engine: neither may read, queue or upload as the other."""

import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from engine import channel, video_queue
from engine import youtube_uploader as yt

ROOT = Path(__file__).resolve().parent.parent


def run(code: str, name: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                          env={**os.environ, "CHANNEL": name})


class PathsTest(unittest.TestCase):
    def test_default_channel_keeps_the_top_level_folders(self):
        self.assertEqual(channel.DATA_DIR, ROOT / "data")
        self.assertEqual(channel.CONFIG_DIR, ROOT / "config")

    def test_another_channel_has_its_own_folders_and_settings(self):
        out = run("import main; print(main.STATE_PATH.as_posix()); print(main.load_settings()['niche'])", "cricket")
        self.assertIn("channels/cricket/data/state.json", out.stdout, out.stderr)
        self.assertIn("cricket", out.stdout.splitlines()[-1])

    def test_unknown_channel_stops(self):
        out = run("import engine.channel", "tech-yatr")
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("Unknown channel", out.stderr)


class ClosingLineTest(unittest.TestCase):
    def test_another_channel_never_says_tech_yatra(self):
        out = run("from engine import narration\n"
                  "for spec in ({'outro': 'Who hits it further?'}, {'outro': 'Comment your pick'}, {}):\n"
                  "    print(ascii(narration.cta_lines({**spec, 'language': 'english'})))", "cricket")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn("Tech Yatra", out.stdout)
        self.assertNotIn(ascii("टैक यात्रा")[1:-1], out.stdout)


class QueueTest(unittest.TestCase):
    def releases(self, *channels):
        body = lambda c: '<!-- conceptreel-queue\n{"id": "%s"%s}\n-->' % (c or "old", f', "channel": "{c}"' if c else "")
        return [{"id": i, "draft": True, "body": body(c)} for i, c in enumerate(channels)]

    def test_queue_lists_only_this_channel_and_untagged_videos_are_tech_yatra(self):
        with mock.patch.object(video_queue.github_api, "list_releases",
                               return_value=self.releases(None, "cricket", "tech-yatra")):
            self.assertEqual([m["id"] for m in video_queue.items()], ["old", "tech-yatra"])


class LoginTest(unittest.TestCase):
    def setUp(self):
        yt._checked.clear()
        self.addCleanup(yt._checked.clear)

    def test_login_of_another_channel_is_refused(self):
        with mock.patch.object(yt, "_login_channel_id", return_value="UCsomebodyelse"):
            with self.assertRaises(yt.WrongChannel):
                yt.check_login(object())

    def test_matching_login_passes(self):
        with mock.patch.object(yt, "_login_channel_id", return_value=channel.INFO["youtube_channel_id"]):
            yt.check_login(object())

    def test_channel_without_an_id_never_reaches_youtube(self):
        with mock.patch.object(yt.channel, "INFO", {"name": "New", "youtube_channel_id": ""}):
            with self.assertRaises(yt.WrongChannel):
                yt.check_login(object())






class BoardTest(unittest.TestCase):
    def test_the_board_lists_the_same_channels_as_the_engine(self):
        board = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        block = board[board.index("const CHANNELS = ["):board.index("];", board.index("const CHANNELS = ["))]
        listed = re.findall(r'id: "([^"]+)", name: "([^"]+)", canMake: (true|false)', block)
        self.assertEqual(listed, [(c["id"], c["name"], str(c["can_make"]).lower()) for c in channel.all_channels()])

    def test_every_workflow_the_board_starts_for_a_channel_accepts_it(self):
        board = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        flows = re.findall(r'"([a-z-]+\.yml)"', re.search(r"const CHANNEL_FLOWS = \[(.*?)\]", board).group(1))
        ids = ", ".join(c["id"] for c in channel.all_channels())
        for name in flows:
            text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
            self.assertIn(f"options: [{ids}]", text, name)
