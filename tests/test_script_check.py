"""The safety and accuracy check runs on the script, before the voice and the render."""

import unittest
from pathlib import Path
from unittest import mock

import main

SAFE = {"safe": True, "concerns": [], "reasoning": "fine"}
BAD = {"safe": False, "concerns": ["vector search is not an exact match"], "reasoning": "wrong"}


def spec(n):
    return {"title": f"t{n}", "description": "d", "tags": [], "format": "story", "steps": []}


class ScriptCheckTest(unittest.TestCase):
    def run_check(self, verdicts, draw=lambda s: Path("video.mp4")):
        notes, drawn = [], []

        def write(note):
            notes.append(note)
            return spec(len(notes))

        def draw_and_log(s):
            drawn.append(s)
            return draw(s)

        with mock.patch.object(main.cheatsheet_writer, "as_scenes", return_value=[]), \
                mock.patch.object(main.content_safety_check, "check_script_safety", side_effect=verdicts) as chk:
            result = main.right_length(write, draw_and_log)
        return result, notes, drawn, chk

    def test_a_safe_script_is_checked_once_and_saved(self):
        (made, _), notes, drawn, chk = self.run_check([SAFE])
        self.assertEqual(chk.call_count, 1)
        self.assertEqual(notes, [None])
        self.assertTrue(made["_safety"]["safe"])

    def test_a_flagged_script_is_fixed_before_the_render(self):
        (made, _), notes, drawn, chk = self.run_check([BAD, SAFE])
        self.assertEqual(len(notes), 2)
        self.assertIn("vector search is not an exact match", notes[1])
        self.assertEqual(len(drawn), 1)  # only the fixed script is voiced and rendered
        self.assertEqual(drawn[0]["title"], "t2")
        self.assertEqual(made["_safety"]["fixes"], 1)

    def test_still_flagged_after_a_fix_stops_before_any_voice(self):
        with self.assertRaises(main.ScriptFlagged):
            self.run_check([BAD, BAD], draw=lambda s: self.fail("rendered a flagged script"))

    def test_a_check_that_cannot_run_is_left_for_the_upload(self):
        (made, _), notes, drawn, chk = self.run_check([RuntimeError("quota")])
        self.assertNotIn("_safety", made)
        self.assertEqual(len(drawn), 1)

    def test_the_fix_note_keeps_the_length_note(self):
        notes = []

        def write(note):
            notes.append(note)
            return spec(len(notes))

        main.checked_script  # noqa: B018
        with mock.patch.object(main.cheatsheet_writer, "as_scenes", return_value=[]), \
                mock.patch.object(main.content_safety_check, "check_script_safety", side_effect=[BAD, SAFE]):
            main.checked_script(spec(0), write, "make it longer")
        self.assertIn("make it longer", notes[0])
        self.assertIn("flagged", notes[0])

    def test_precheck_reuses_the_script_check(self):
        s = {**spec(1), "_safety": SAFE}
        with mock.patch.object(main.cheatsheet_writer, "as_scenes", return_value=[]), \
                mock.patch.object(main.content_safety_check, "check_script_safety") as chk, \
                mock.patch.object(main.social, "write_captions", return_value={}), \
                mock.patch.object(Path, "write_text"):
            out = main.precheck(s, Path("/tmp"), "Tech Yatra")
        chk.assert_not_called()
        self.assertEqual(out["_upload"]["safety"], SAFE)
        self.assertNotIn("_safety", out)


class OneRemakeTest(unittest.TestCase):
    def test_a_second_remake_of_a_held_upload_makes_no_duplicate(self):
        record = {"video_id": "abc", "topic": "RAG", "redone_as": "ae139302", "privacy_status": "private"}
        with mock.patch.object(main, "remake") as remake:
            main.run_command({"videos": [record]}, {}, "/redo", "fix it", queued=None, record=record, issue=None)
        remake.assert_not_called()


if __name__ == "__main__":
    unittest.main()
