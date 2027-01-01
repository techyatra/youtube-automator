import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from engine import comment_replies, narration


class EndQuestionTest(unittest.TestCase):
    def test_closing_line_asks_the_video_question(self):
        spec = {"language": "hinglish", "outro": "UPI ya card?", "outro_voice": "UPI या card, आप क्या use करते हो"}
        lines = narration.cta_lines(spec)
        self.assertTrue(lines[0].startswith("UPI या card, आप क्या use करते हो? कमेंट में बताओ"))
        self.assertIn("subscribe", lines[0])
        self.assertEqual(lines[-1], narration.CTA_LINES["hinglish"])  # old line is the last fallback
        self.assertLess(len(lines[1]), len(lines[0]))

    def test_no_outro_keeps_the_old_line(self):
        self.assertEqual(narration.cta_lines({"language": "english"}), [narration.CTA_LINES["english"]])

    def test_a_long_closing_falls_back_to_a_shorter_one(self):
        spec = {"language": "english", "hook": "h", "outro": "Card or UPI?",
                "format": "story", "steps": [{"say": "s"}]}
        lengths = {}

        def synth(text, voice, out_mp3, rate):
            Path(out_mp3).write_bytes(b"x")
            if text == "h":
                d = 20.0
            elif text == "s":
                d = 34.0
            else:
                d = 0.4 * len(text.split())  # the long ask pushes past 60 s
            lengths[text] = d
            return {"duration_seconds": d, "words": []}

        with tempfile.TemporaryDirectory() as tmp:
            res = narration._plan(spec, {"name": "x"}, Path(tmp), synth, strict=True)
        self.assertLessEqual(res["timing"]["end"], narration.MAX_SECONDS)
        self.assertEqual(spec["_cta_said"], narration.cta_lines(spec)[1])  # the shorter ask fitted
        self.assertEqual(len(lengths), 4)  # hook, step, the long closing, then the short one


class FakeComments:
    def __init__(self, items):
        self.items = items

    def commentThreads(self):
        return self

    def list(self, **kw):
        self.kw = kw
        return self

    def execute(self):
        return {"items": self.items}


def thread(cid, text, author, when, replies=()):
    return {"snippet": {"videoId": "V1", "topLevelComment": {"id": cid, "snippet": {
        "videoId": "V1", "textOriginal": text, "authorDisplayName": "Someone",
        "authorChannelId": {"value": author}, "publishedAt": when, "likeCount": 0}}},
        "replies": {"comments": [{"snippet": {"authorChannelId": {"value": a}}} for a in replies]}}


class CommentRepliesTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 1, 1, tzinfo=timezone.utc)
        iso = lambda d: (self.now - timedelta(days=d)).isoformat().replace("+00:00", "Z")  # noqa: E731
        self.yt = FakeComments([
            thread("c1", "Docker pe long video banao", "viewer1", iso(1)),
            thread("c2", "My own first comment", "ME", iso(1)),
            thread("c3", "Thanks!", "viewer2", iso(2), replies=["ME"]),
            thread("c4", "old one", "viewer3", iso(30)),
        ])

    def test_keeps_only_unanswered_recent_viewer_comments(self):
        out = comment_replies.fetch_unanswered(self.yt, "ME", self.now)
        self.assertEqual([c["id"] for c in out], ["c1"])
        self.assertNotIn("author", out[0])  # no viewer names in the public repo

    def test_refresh_writes_drafts_once(self):
        calls = []

        def gen(prompt, required_fields):
            calls.append(prompt)
            return {"replies": [{"id": "c1", "reply": "Zaroor, list mein add kar diya!"}]}

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "comments.json"
            out = comment_replies.refresh(self.yt, "ME", {"V1": "Docker basics"}, gen, path, self.now)
            self.assertEqual(out["items"][0]["draft"], "Zaroor, list mein add kar diya!")
            self.assertEqual(json.loads(path.read_text())["items"][0]["video_title"], "Docker basics")
            comment_replies.refresh(self.yt, "ME", {"V1": "Docker basics"}, gen, path, self.now)
        self.assertEqual(len(calls), 1)  # the saved draft is reused, no second AI call

    def test_failed_ai_still_lists_comments(self):
        def gen(prompt, required_fields):
            raise RuntimeError("busy")

        with tempfile.TemporaryDirectory() as tmp:
            out = comment_replies.refresh(self.yt, "ME", {}, gen, Path(tmp) / "c.json", self.now)
        self.assertEqual((len(out["items"]), out["items"][0]["draft"]), (1, ""))


if __name__ == "__main__":
    unittest.main()
