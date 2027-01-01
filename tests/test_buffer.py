"""Posting through Buffer: only this channel's pages, and never the same video twice."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engine import buffer, channel, social

CHANNELS = [
    {"id": "a", "name": "The Tech Yatra", "displayName": None, "service": "linkedin", "isDisconnected": False},
    {"id": "b", "name": "cricket-in-motion", "displayName": "Cricket In Motion", "service": "linkedin", "isDisconnected": False},
    {"id": "c", "name": "thecricketinmotion", "displayName": None, "service": "instagram", "isDisconnected": False},
]


def fake_query(query, variables=None):
    if "account" in query:
        return {"account": {"organizations": [{"id": "org"}]}}
    return {"channels": CHANNELS}


class PagesTest(unittest.TestCase):
    def pages_for(self, channel_id):
        info = channel._find(channel_id)
        with mock.patch.object(channel, "INFO", info), mock.patch.object(buffer, "_query", fake_query):
            return {s: p["id"] for s, p in buffer.pages().items()}

    def test_each_channel_gets_only_its_own_pages(self):
        self.assertEqual(self.pages_for("tech-yatra"), {"linkedin": "a"})
        self.assertEqual(self.pages_for("cricket"), {"linkedin": "b", "instagram": "c"})

    def test_a_channel_without_named_pages_posts_nowhere(self):
        with mock.patch.object(channel, "INFO", {}), mock.patch.object(buffer, "_query", fake_query):
            self.assertEqual(buffer.pages(), {})


class PostTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.video = Path(folder.name) / "final.mp4"
        self.video.write_bytes(b"video")

    def test_instagram_goes_up_as_a_reel(self):
        sent = {}

        def query(q, variables=None):
            sent.update(variables["input"])
            return {"createPost": {"post": {"id": "p1"}}}

        page = {"id": "c", "service": "instagram", "organization_id": "org", "name": "x"}
        with mock.patch.object(buffer, "_query", query), mock.patch.object(buffer, "upload", return_value="asset1"):
            self.assertEqual(buffer.post_video(page=page, video_path=self.video, text="hi"), "p1")
        self.assertEqual(sent["assets"], [{"video": {"id": "asset1"}}])
        self.assertEqual(sent["metadata"]["instagram"]["type"], "reel")
        self.assertEqual(sent["mode"], "shareNow")

    def test_a_refusal_is_raised(self):
        page = {"id": "a", "service": "linkedin", "organization_id": "org"}
        with mock.patch.object(buffer, "_query", return_value={"createPost": {"message": "limit reached"}}), \
                mock.patch.object(buffer, "upload", return_value="asset1"):
            with self.assertRaisesRegex(RuntimeError, "limit reached"):
                buffer.post_video(page=page, video_path=self.video, text="hi")

    def crosspost(self, **patches):
        with mock.patch.dict("os.environ", {"BUFFER_API_KEY": "k"}, clear=True), \
                mock.patch.multiple(buffer, **patches):
            return social.crosspost(
                video_path=self.video, youtube_url="https://youtu.be/x", script={"title": "t"},
                captions={"linkedin": "hello", "instagram": "hi", "facebook": ""},
                enabled={"linkedin": True, "instagram": True, "facebook": False})

    def test_crosspost_uses_buffer_and_adds_the_link_on_linkedin_only(self):
        texts = {}

        def post(*, page, video_path, text):
            texts[page["service"]] = text
            return "id-" + page["service"]

        pages = {s: {"service": s} for s in ("linkedin", "instagram")}
        results = self.crosspost(pages=lambda: pages, post_video=post)
        self.assertEqual(results["linkedin"], {"status": "posted", "id": "id-linkedin"})
        self.assertEqual(results["instagram"]["status"], "posted")
        self.assertEqual(texts, {"linkedin": "hello\nhttps://youtu.be/x", "instagram": "hi"})

    def test_buffer_being_down_is_a_failure_so_it_is_tried_again(self):
        results = self.crosspost(pages=mock.Mock(side_effect=RuntimeError("down")))
        self.assertEqual(results["linkedin"]["status"], "failed")
        self.assertEqual(results["instagram"]["status"], "failed")


if __name__ == "__main__":
    unittest.main()
