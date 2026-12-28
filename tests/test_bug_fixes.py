"""The fixes from the Dec 27 bug list: weekly report times and missing watch data,
3-tile grids, skipped and repeated notes, and the ElevenLabs credits check."""

import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from engine import cheatsheet_writer, channel_report, elevenlabs_voice, feedback


class ReportTest(unittest.TestCase):
    NOW = datetime(2026, 12, 27, tzinfo=timezone.utc)

    def records(self):
        return [{"video_id": "a", "title": "A", "published_at": "2026-12-20T12:30:00Z"},
                {"video_id": "b", "title": "B", "published_at": "2026-12-21T03:30:00Z"}]

    def test_missing_watch_data_is_not_zero(self):
        data = {"videos": {"a": {"views": 72, "averageViewPercentage": 0, "averageViewDuration": 0},
                           "b": {"views": 10, "averageViewPercentage": 41.2, "averageViewDuration": 20}}}
        rows = {r["video_id"]: r for r in channel_report.build(self.records(), data, now=self.NOW)["videos"]}
        self.assertIsNone(rows["a"]["avg_pct"])
        self.assertEqual(rows["b"]["avg_pct"], 41.2)
        md = channel_report.to_markdown(channel_report.build(self.records(), data, now=self.NOW), None)
        self.assertIn("no data yet", md)
        self.assertNotIn("| 0% |", md)

    def test_ai_gets_ist_times_and_no_single_video_slots(self):
        report = channel_report.build(self.records(), {"videos": {}}, now=self.NOW)
        seen = {}

        def fake(prompt, required_fields):
            seen["prompt"] = prompt
            return {"summary": "s", "changes": ["c"]}

        with mock.patch("engine.gemini_client.generate_json", fake):
            channel_report.suggest(report, "Tech Yatra")
        p = seen["prompt"]
        self.assertIn("IST", p)
        self.assertIn("Do not suggest a publish time", p)
        self.assertNotIn('"hour":', p)  # no bare hour numbers the AI could read as UTC
        self.assertIn('"publish_times_ist": []', p)


class GridTest(unittest.TestCase):
    def test_three_tiles_are_allowed(self):
        tiles = [{"label": x, "caption": "c", "anim": "badge", "params": {"text": x}} for x in ("A", "B", "C")]
        answer = {"title": "Top 3 MCP servers? Yeh dekho", "description": "d", "tags": ["t"], "title_top": "MCP",
                  "tiles": tiles, "hook": "h", "narration": "n"}
        with mock.patch.object(cheatsheet_writer, "_ask", return_value=answer), \
                mock.patch.object(cheatsheet_writer, "GRID_PROMPT", "{min_tiles}"):
            spec = cheatsheet_writer._write_once("grid", {}, None)
        self.assertEqual(len(spec["tiles"]), 3)
        self.assertEqual(cheatsheet_writer.MIN_TILES, 3)


class NotesTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        self.patches = [mock.patch.object(feedback, "PATH", d / "feedback.json"),
                        mock.patch.object(feedback, "SUGGESTIONS", d / "suggestions.json")]
        for p in self.patches:
            p.start()
        notes = [
            "Display the exact DevOps error query as on-screen text in the first two seconds.",
            "Focus on the top 3 MCP servers with a quick code or setup snippet instead of 10 to prevent visual clutter in the grid format.",
            "Start videos with a clear, dynamic visual text hook in the first two seconds to retain viewers.",
            "Focus topics on workplace-ready cloud and AI skills rather than introductory student material.",
            "Place a striking visual or text overlay within the first 3 seconds to grab viewers' attention",
            "Feature at most 3 items with quick code or setup snippets per Short to avoid visual clutter in grid formats.",
            "Title Shorts using high-volume developer search terms rather than niche topics.",
        ]
        (d / "feedback.json").write_text(json.dumps({"notes": [{"text": t, "at": f"2026-12-2{i}"} for i, t in enumerate(notes)]}))
        (d / "suggestions.json").write_text(json.dumps({"items": [{"status": "skipped", "text": notes[3]}]}))

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.dir.cleanup()

    def test_skipped_and_repeated_notes_are_left_out(self):
        used = feedback.recent()
        self.assertFalse(any("workplace" in n for n in used))
        self.assertEqual(sum("seconds" in n for n in used), 1)  # the hook note once
        self.assertEqual(sum("clutter" in n for n in used), 1)
        self.assertIn("Title Shorts using high-volume developer search terms rather than niche topics.", used)
        self.assertTrue(used[0].startswith("Place a striking"))  # the newest wording is kept


class Resp:
    def __init__(self, code, text):
        self.status_code, self.text = code, text

    def json(self):
        return json.loads(self.text)


class CreditsTest(unittest.TestCase):
    def test_refused_balance_is_asked_once_per_run(self):
        calls = []

        class Http:
            def get(self, url, headers, timeout):
                calls.append(url)
                return Resp(401, '{"detail":{"status":"missing_permissions","message":"user_read"}}')

        env = {"ELEVENLABS_API_KEY": "sk_test_once", "ELEVENLABS_VOICE_ID": "v"}
        with mock.patch.dict(os.environ, env), mock.patch.object(elevenlabs_voice, "_REFUSED", {}), \
                mock.patch("engine.usage.voice_error"):
            for _ in range(4):
                s = elevenlabs_voice.Session({"model": "eleven_multilingual_v2"}, http=Http())
                self.assertIsNone(s.credits_left())
                self.assertIsNone(s.credits_left())
        self.assertEqual(len([u for u in calls if u.endswith("/user/subscription")]), 1)


if __name__ == "__main__":
    unittest.main()
