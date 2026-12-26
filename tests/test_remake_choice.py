"""The board's Remake dialog passes its layout and language through to the remake."""

from __future__ import annotations

import unittest
from unittest import mock

import main


class RemakeChoiceTest(unittest.TestCase):
    def remake_with(self, **choice):
        queued = {"id": "a1", "title": "T", "topic": "git rebase", "format": "story", "language": "english"}
        spec = {"title": "T", "layout": "quiz", "look": {"name": "dark"}, "language": "hinglish"}
        with mock.patch.object(main, "remake", return_value=spec) as made, \
                mock.patch.object(main.video_queue, "replace_files"), mock.patch.object(main.video_queue, "save"), \
                mock.patch.object(main.video_queue, "set_voice"), mock.patch.object(main.github_api, "comment"), \
                mock.patch.object(main, "recent_looks", return_value=[]):
            main.run_command({"videos": []}, {}, "/redo", "slower", queued=queued, record=None, issue=None, **choice)
        return made.call_args.kwargs

    def test_the_chosen_layout_and_language_are_used(self):
        kwargs = self.remake_with(layout="quiz", language="hinglish")
        self.assertEqual((kwargs["fmt"], kwargs["language"]), ("quiz", "hinglish"))

    def test_without_a_choice_the_video_keeps_its_own(self):
        kwargs = self.remake_with()
        self.assertEqual((kwargs["fmt"], kwargs["language"]), ("story", "english"))


if __name__ == "__main__":
    unittest.main()
