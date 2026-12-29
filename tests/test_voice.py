"""Every Short is 50 to 60 seconds in the owner's voice, or it is not made or posted."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import main
from engine import cheatsheet_writer, narration, video_queue

MINE = {"status": "ok", "provider": "elevenlabs", "seconds": 55.0}


def spec(steps=8, words=17):
    say = " ".join(["shabd"] * words)
    return {"format": "story", "hook": "Ye kaise kaam karta hai", "steps": [{"say": say} for _ in range(steps)]}


def voiced(script, seconds_per_line):
    with tempfile.TemporaryDirectory() as tmp:
        return narration._plan(script, {"name": "x"}, Path(tmp),
                               lambda **kw: {"duration_seconds": seconds_per_line}, strict=True)


class LengthTest(unittest.TestCase):
    def test_every_video_ends_with_the_spoken_call_out(self):
        clips = voiced(spec(), 5.2)["clips"]
        self.assertEqual(len(clips), 10)  # hook, 8 steps, then like / share / subscribe
        self.assertTrue(clips[-1]["path"].name == "cta.mp3")
        self.assertIn("subscribe", narration.spoken_lines(spec())[-1])

    def test_pause_moves_to_keep_the_video_inside_the_limits(self):
        for seconds_per_line in (4.7, 5.2, 5.5):  # 9 lines plus the closing call-out
            with self.subTest(seconds_per_line=seconds_per_line):
                end = voiced(spec(), seconds_per_line)["timing"]["end"]
                self.assertTrue(50 <= end <= 60, end)

    def test_too_short_or_too_long_is_rejected(self):
        for seconds_per_line in (2.5, 8.0):
            with self.subTest(seconds_per_line=seconds_per_line), self.assertRaises(narration.WrongLength):
                voiced(spec(), seconds_per_line)

    def test_script_budget(self):
        self.assertIsNone(cheatsheet_writer.budget_problem(spec()))  # 8 steps, 141 words
        self.assertIn("words", cheatsheet_writer.budget_problem(spec(words=10)))
        self.assertIn("words", cheatsheet_writer.budget_problem(spec(words=23)))
        self.assertIn("steps", cheatsheet_writer.budget_problem(spec(steps=5, words=27)))

    def test_short_draft_gets_a_sentence_added_to_each_line(self):
        def fake(prompt, **kw):
            return {"extra": [{"say": "aur ek chhota sa real example bhi"}] * 8}

        short = spec(words=14)
        with mock.patch("engine.gemini_client.generate_json", fake):
            made = cheatsheet_writer.lengthen(short, {"topic": "t", "lang_name": "hinglish", "voice_rule": ""}, None)
        self.assertIsNone(cheatsheet_writer.budget_problem(made))

    def test_short_script_is_written_again(self):
        def answer(words):
            return {"title": "t", "description": "d", "tags": [], "title_top": "A",
                    "zones": [{"id": "z", "kind": "box"}], "hook": "Ye kaise kaam karta hai",
                    "steps": [{"say": " ".join(["shabd"] * words), "actions": [{"do": "add", "id": f"x{i}", "zone": "z"}]}
                              for i in range(8)]}

        prompts = []

        def fake(prompt, **kw):
            prompts.append(prompt)
            return answer(6 if len(prompts) == 1 else 17)

        with mock.patch("engine.gemini_client.generate_json", fake):
            made = cheatsheet_writer.write_cheatsheet(format="story", topic="t", angle="t",
                                                      niche_config={"audience": "devs"})
        self.assertEqual(cheatsheet_writer.word_count(made), 141)
        self.assertIn("was rejected", prompts[-1])  # prompts[1] asks for longer lines
        with mock.patch("engine.gemini_client.generate_json", lambda *a, **k: answer(6)):
            with self.assertRaises(cheatsheet_writer.BadScript):
                cheatsheet_writer.write_cheatsheet(format="story", topic="t", angle="t",
                                                   niche_config={"audience": "devs"})


class VoiceOnlyTest(unittest.TestCase):
    def test_no_keys_means_no_video(self):
        with mock.patch.dict(os.environ, {"ELEVENLABS_API_KEY": "", "ELEVENLABS_VOICE_ID": ""}):
            with tempfile.TemporaryDirectory() as tmp, self.assertRaises(narration.VoiceUnavailable):
                narration.plan(spec(), narration.clone({}), Path(tmp))

    def test_a_failed_call_never_uses_the_free_voice(self):
        session = mock.Mock()
        session.synth.side_effect = RuntimeError("quota")
        with mock.patch("engine.narration.open_session", return_value=session), \
                mock.patch("engine.voice_generator.generate_scene_audio") as free:
            with tempfile.TemporaryDirectory() as tmp, self.assertRaises(narration.VoiceUnavailable):
                narration.plan(spec(), narration.clone({}), Path(tmp))
        free.assert_not_called()

    def test_voice_turned_off_means_no_video(self):
        with self.assertRaises(narration.VoiceUnavailable):
            narration.clone({"elevenlabs": {"enabled": False}})

    def test_queue_holds_free_voice_and_wrong_length(self):
        self.assertIsNone(video_queue.hold_reason({"voice": MINE}))
        for voice in (None, {"status": "ok", "provider": "edge-tts"}, {"status": "missing"}, {**MINE, "seconds": 24.2},
                      {**MINE, "seconds": 61}):
            with self.subTest(voice=voice):
                self.assertTrue(video_queue.hold_reason({"voice": voice}))

    def test_daily_run_skips_held_videos(self):
        queue = [{"id": "free", "title": "free", "voice": {"status": "ok", "provider": "edge-tts"}},
                 {"id": "short", "title": "short", "voice": {**MINE, "seconds": 22}},
                 {"id": "good", "title": "good", "voice": MINE}]
        with mock.patch("engine.video_queue.items", return_value=queue):
            self.assertEqual(video_queue.next_due()["id"], "good")
        self.assertEqual([m["id"] for _, m in video_queue.posting_plan(queue)], ["good"])

    def test_upload_now_refuses_the_free_voice(self):
        queued = {"id": "free", "title": "t", "voice": {"status": "ok", "provider": "edge-tts"}}
        with mock.patch("engine.video_queue.items", return_value=[queued]), \
                mock.patch("engine.youtube_uploader.upload_video") as upload:
            with self.assertRaises(SystemExit):
                main.cmd_create({"videos": []}, {"niche": "hinglish_dev"}, dry_run=True, manual_topic=None,
                                queue_id="free")
        upload.assert_not_called()

    def test_failure_is_recorded_for_the_board_and_cleared(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "voice_status.json"
            with mock.patch("main.VOICE_STATUS_PATH", path), mock.patch("main.DATA_DIR", Path(tmp)):
                main.set_voice_status(None)
                self.assertFalse(path.exists())
                main.set_voice_status(narration.VoiceUnavailable("low_credits", "used up"), "Make videos")
                self.assertIn("low_credits", path.read_text(encoding="utf-8"))
                main.set_voice_status(None)
                self.assertIn('"ok": true', path.read_text(encoding="utf-8"))

    def test_make_and_remake_queue_nothing_when_the_voice_fails(self):
        settings = {"niche": "hinglish_dev", "language": "hinglish"}
        written = {"title": "t", "tags": [], "description": "d", "steps": [], "language": "hinglish"}
        failed = narration.VoiceUnavailable("low_credits", "used up")
        with tempfile.TemporaryDirectory() as tmp, mock.patch("main.OUTPUT_DIR", Path(tmp)), \
                mock.patch("engine.narration.open_session"), mock.patch("main.recent_looks", return_value=[]), \
                mock.patch("engine.cheatsheet_writer.write_cheatsheet", side_effect=lambda **kw: dict(written)), \
                mock.patch("main.render_cheatsheet", side_effect=failed), mock.patch("main.github_api.has_github", return_value=True), \
                mock.patch("engine.video_queue.taken_dates", return_value=set()), \
                mock.patch("engine.video_queue.add") as add, mock.patch("engine.video_queue.replace_files") as replace:
            with self.assertRaises(narration.VoiceUnavailable):
                main.cmd_make({"videos": []}, settings, topic="t", fmt="versus", subject="devops", count=1,
                              spec_path=None, queue=True)
            queued = {"id": "q", "title": "t", "topic": "t", "format": "versus", "voice": MINE}
            with self.assertRaises(narration.VoiceUnavailable):
                main.run_command({"videos": []}, settings, "/redo", "slower", queued=queued, record=None, issue=1)
        add.assert_not_called()
        replace.assert_not_called()

    def test_a_wrong_length_is_written_once_more(self):
        notes = []

        def draw(made):
            if len(notes) == 1:
                raise narration.WrongLength(44)
            return Path("video.mp4")

        made, video = main.right_length(lambda note: notes.append(note) or {}, draw, check=False)
        self.assertEqual(video, Path("video.mp4"))
        self.assertIn("longer", notes[1])


if __name__ == "__main__":
    unittest.main()
