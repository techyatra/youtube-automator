"""What the board's "AI status" tab reads: counts only, never a key or a raw error."""

import json
import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from engine import elevenlabs_voice, gemini_client, usage


class UsageTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.patches = [mock.patch.object(usage, "USAGE_DIR", Path(self.dir.name)),
                        mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "1", "ELEVENLABS_API_KEY": "sk_secret"})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.dir.cleanup()

    def text(self):
        return next(Path(self.dir.name).glob("*.json")).read_text(encoding="utf-8")

    def saved(self):
        return json.loads(self.text())

    def test_tokens_add_up_and_last_error_survives_a_success(self):
        gemini_client._record("m", False, error="busy")
        gemini_client._record("m", True, tokens=(10, 5, 15))
        gemini_client._record("m", True, tokens=(1, 2, 3))
        m = self.saved()["models"]["m"]
        self.assertEqual((m["prompt_tokens"], m["output_tokens"], m["tokens"]), (11, 7, 18))
        self.assertEqual(m["last_error"]["error"], "busy")
        self.assertTrue(m["last"]["ok"])

    def test_only_a_daily_quota_is_taken_as_the_daily_limit(self):
        day = "quotaId': 'GenerateRequestsPerDayPerProjectPerModel-FreeTier', 'quotaValue': '20'"
        minute = "quotaId': 'GenerateRequestsPerMinutePerProjectPerModel-FreeTier', 'quotaValue': '5'"
        self.assertEqual(gemini_client._quota_value(Exception(day)), 20)
        self.assertIsNone(gemini_client._quota_value(Exception(minute)))

    def test_groq_headers(self):
        res = types.SimpleNamespace(headers={"x-ratelimit-limit-requests": "100",
                                             "x-ratelimit-remaining-requests": "97",
                                             "x-ratelimit-reset-requests": "14m24s"})
        self.assertEqual(gemini_client._groq_rate(res), {"limit": 100, "remaining": 97, "reset": "14m24s"})
        self.assertIsNone(gemini_client._groq_rate(None))

    def test_voice_balance_follows_what_is_used(self):
        answer = types.SimpleNamespace(status_code=200, text="{}", json=lambda: {
            "character_count": 100, "character_limit": 1000, "next_character_count_reset_unix": 5})
        http = types.SimpleNamespace(get=lambda *a, **k: answer)
        self.assertEqual(elevenlabs_voice.refresh_balance(http), "ElevenLabs: balance saved")
        usage.voice_call(40)
        usage.voice_video()
        v = self.saved()["elevenlabs"]
        self.assertEqual((v["balance"]["used"], v["characters"], v["videos"]), (140, 40, 1))
        self.assertNotIn("sk_secret", self.text())

    def test_missing_permission_is_a_short_reason(self):
        answer = types.SimpleNamespace(status_code=401, text="missing the permission user_read")
        http = types.SimpleNamespace(get=lambda *a, **k: answer)
        elevenlabs_voice.refresh_balance(http)
        self.assertEqual(self.saved()["elevenlabs"]["last_error"]["error"], "no_permission")

    def test_youtube_costs(self):
        for method in ("youtube.videos.insert", "youtube.search.list", "youtube.videos.list",
                       "youtube.thumbnails.set"):
            usage.youtube_call(method)
        y = self.saved()["youtube"]
        self.assertEqual((y["uploads"], y["searches"], y["units"]), (1, 1, 51))

    def test_youtube_requests_are_counted_once_each(self):
        try:
            from googleapiclient.http import HttpRequest
        except ImportError:
            self.skipTest("google-api-python-client is not installed")
        from engine import youtube_uploader

        cls = youtube_uploader._counting_request()
        request = cls(None, None, "u", methodId="youtube.videos.insert")
        with mock.patch.object(HttpRequest, "next_chunk", return_value=(None, None)):
            request.next_chunk()
            request.next_chunk()
        self.assertEqual(self.saved()["youtube"]["uploads"], 1)


if __name__ == "__main__":
    unittest.main()
