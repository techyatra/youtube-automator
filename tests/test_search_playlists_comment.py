"""Search-based ideas, playlists, the long-video link and the first comment, with no
network and no live channel: every YouTube call goes to a fake client."""

import json
import tempfile
import unittest
from unittest import mock
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from engine import cheatsheet_writer, first_comment, long_videos, playlists, search_topics, trend_ideas


class Call:
    def __init__(self, result, log, name, kw):
        self.result, self.log, self.name, self.kw = result, log, name, kw

    def execute(self):
        self.log.append((self.name, self.kw))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result(self.kw) if callable(self.result) else self.result


class Resource:
    def __init__(self, client, name):
        self.client, self.name = client, name

    def __getattr__(self, method):
        key = f"{self.name}.{method}"
        return lambda **kw: Call(self.client.answers.get(key, {}), self.client.log, key, kw)


class FakeYouTube:
    def __init__(self, answers):
        self.answers, self.log = answers, []

    def __getattr__(self, name):
        return lambda: Resource(self, name)

    def calls(self, key):
        return [kw for k, kw in self.log if k == key]


LONG = [
    {"id": "L1", "title": "LINQ in C# Complete Tutorial in Hindi", "views": 5000, "seconds": 1800},
    {"id": "L2", "title": "Events and Delegates in C# explained", "views": 900, "seconds": 1200},
    {"id": "L3", "title": "SOLID Principles Interview Questions in C#", "views": 3000, "seconds": 1500},
]


class Resp:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


class SearchTopicsTest(unittest.TestCase):
    def test_suggestions_rank_and_dedupe(self):
        answers = {"linq": ["linq", "linq group by", "linq join"], "c#": ["c# linq", "linq group by"]}
        get = lambda url, headers, timeout, params: Resp([params["q"], answers.get(params["q"], [])])  # noqa: E731
        out = search_topics.popular_searches([], seeds={"Programming": ["linq", "c#"]}, get=get, pause=0)
        terms = {o["term"]: o for o in out}
        self.assertNotIn("linq", terms)  # the seed itself is not an idea
        self.assertEqual(terms["linq group by"]["rank"], 2)
        self.assertEqual(len([o for o in out if o["term"] == "linq group by"]), 1)

    def test_own_terms_fall_back_to_the_channel_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "channel.json"
            f.write_text(json.dumps({"search_28": [{"term": "linq", "views": 20}]}))
            terms = search_topics.own_search_terms(analytics=object(), channel_file=f)
        self.assertEqual(terms, [{"term": "linq", "views": 20}])

    def test_search_ideas_skip_covered_topics(self):
        own = [{"term": "linq", "views": 20}, {"term": "events in c#", "views": 9}]
        ideas = search_topics.search_ideas(own, [], covered=["LINQ GroupBy in 60 seconds"])
        self.assertEqual([i["search_term"] for i in ideas], ["events in c#"])
        self.assertEqual(ideas[0]["source"], "your search")


class DoubtfulIdeasTest(unittest.TestCase):
    TODAY = date(2026, 12, 27)

    def test_dotnet_version(self):
        self.assertEqual(trend_ideas.dotnet_version(self.TODAY), 11)
        self.assertEqual(trend_ideas.dotnet_version(date(2026, 6, 1)), 10)

    def test_old_dotnet_is_dropped(self):
        idea = {"title": "Minimal API in .NET 8", "evidence": "Minimal API tutorial"}
        self.assertIn("dated", trend_ideas.doubtful(idea, "minimal api tutorial", self.TODAY))

    def test_name_not_in_signals_is_dropped(self):
        idea = {"title": "Anthropic Rattle language", "evidence": "Anthropic launches Rattle language"}
        self.assertIsNotNone(trend_ideas.doubtful(idea, "claude code tips | mcp server", self.TODAY))

    def test_backed_idea_is_kept(self):
        idea = {"title": "Docker vs VM?", "area": "DevOps and core concepts", "evidence": "docker vs vm | docker"}
        self.assertIsNone(trend_ideas.doubtful(idea, "docker vs vm docker", self.TODAY))

    def test_dotnet_ideas_are_paused(self):
        idea = {"title": "LINQ GroupBy?", "area": "Tech explained", "evidence": "linq group by | linq"}
        self.assertIn("paused", trend_ideas.doubtful(idea, "linq group by linq", self.TODAY))

    def test_evergreen_only_for_concept_areas(self):
        ok = {"title": "How UPI moves money", "area": "Tech explained", "source": "evergreen", "evidence": "evergreen"}
        self.assertIsNone(trend_ideas.doubtful(ok, "", self.TODAY))
        for area in ("LLMs and agents", "Cloud, AWS and Azure", "AI's future and impact"):
            self.assertIsNone(trend_ideas.doubtful({**ok, "area": area}, "", self.TODAY))
        self.assertIsNotNone(trend_ideas.doubtful({**ok, "area": "AI tools and careers"}, "", self.TODAY))
        self.assertIsNotNone(trend_ideas.doubtful({**ok, "area": "Programming"}, "", self.TODAY))

    def test_new_areas_get_their_playlists(self):
        p, new, _ = playlists.choose("AWS vs Azure: which cloud is best for beginners", [])
        self.assertEqual((p, new), (None, "Cloud, AWS and Azure (Shorts)"))
        p, new, _ = playlists.choose("How AI is changing healthcare in India", [])
        self.assertEqual((p, new), (None, "AI's Future and Impact (Shorts)"))
        p, new, _ = playlists.choose("REST API kya hai? Request se response tak", [])
        self.assertEqual((p, new), (None, "Coding Concepts (Shorts)"))
        p, new, _ = playlists.choose("Monolith vs microservices: kab kya chune", [])
        self.assertEqual((p, new), (None, "Workflow and Architecture (Shorts)"))

    def test_missing_own_terms_are_added_only_when_asked(self):
        ideas = [{"title": "Docker vs VM", "search_term": "docker vs vm"}]
        extra = search_topics.search_ideas([{"term": "events in c#", "views": 9}], [], [])
        self.assertEqual(len(trend_ideas.add_missing_search(list(ideas), extra)), 1)
        self.assertEqual(trend_ideas.add_missing_search(list(ideas), extra, most=1)[-1]["search_term"], "events in c#")


class LongVideoTest(unittest.TestCase):
    def test_pick_related(self):
        v, why = long_videos.pick("IEnumerable vs IQueryable? LINQ interview", LONG)
        self.assertEqual((v["id"], why), ("L1", "related"))
        v, _ = long_videos.pick("What are events in C#?", LONG)
        self.assertEqual(v["id"], "L2")

    def test_fallback_to_top(self):
        v, why = long_videos.pick("Docker basics", LONG)
        self.assertEqual((v["id"], why), ("L1", "most viewed"))
        self.assertEqual(long_videos.pick("Docker basics", LONG, fallback_to_top=False)[0], None)

    def test_a_chance_word_is_not_related(self):
        videos = [{"id": "ef", "title": "Entity Framework Core in C# - Database First Approach", "views": 9},
                  {"id": "ssms", "title": "SQL Server Management Studio: Download, Install & Connect", "views": 5}]
        for short in ("How Copilot Works? AI code assistants use a vector database C#",
                      "Claude Code MCP Setup: Connect external tools"):
            self.assertEqual(long_videos.pick(short, videos)[1], "most viewed")

    def test_a_saved_wrong_related_link_is_checked_again(self):
        record = {"video_id": "s", "title": "Claude Code MCP Setup: Connect external tools",
                  "long_video": {"id": "ssms", "why": "related"}}
        videos = [{"id": "ssms", "title": "SQL Server Management Studio: Download, Install & Connect", "views": 5}]
        with mock.patch.object(first_comment, "post", return_value="c1") as post:
            out = first_comment.post_for(record, None, videos)
        self.assertEqual(out["status"], "posted")
        self.assertNotIn("Poori", post.call_args.args[2])

    def test_link_on_first_line_once(self):
        d = long_videos.description_with_link("LINQ samjho\n\n#Shorts", LONG[0])
        self.assertTrue(d.splitlines()[0].endswith("https://youtu.be/L1"))
        self.assertEqual(long_videos.description_with_link(d, LONG[0]), d)

    def test_fetch_keeps_public_long_videos_only(self):
        yt = FakeYouTube({
            "channels.list": {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]},
            "playlistItems.list": {"items": [{"contentDetails": {"videoId": x}} for x in ("a", "b", "c")]},
            "videos.list": {"items": [
                {"id": "a", "snippet": {"title": "Long"}, "contentDetails": {"duration": "PT12M"}, "status": {"privacyStatus": "public"}, "statistics": {"viewCount": "5"}},
                {"id": "b", "snippet": {"title": "Short"}, "contentDetails": {"duration": "PT58S"}, "status": {"privacyStatus": "public"}, "statistics": {}},
                {"id": "c", "snippet": {"title": "Private"}, "contentDetails": {"duration": "PT20M"}, "status": {"privacyStatus": "private"}, "statistics": {}},
            ]},
        })
        self.assertEqual([v["id"] for v in long_videos.fetch(yt)], ["a"])
        # The board's All videos tab gets every upload, Shorts and private ones too.
        every = {v["id"]: v for v in long_videos.fetch_all(yt)}
        self.assertEqual(set(every), {"a", "b", "c"})
        self.assertEqual((every["b"]["seconds"], every["c"]["privacy"]), (58, "private"))
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "long_videos.json"
            self.assertEqual([v["id"] for v in long_videos.load(cache, yt, refresh=True)], ["a"])
            self.assertEqual(len(json.loads(cache.read_text())["uploads"]), 3)


class PlaylistTest(unittest.TestCase):
    EXISTING = [{"id": "P1", "title": "C# LINQ Tutorial in Hindi", "description": ""},
                {"id": "P2", "title": "Docker for beginners", "description": ""}]

    def test_existing_playlist_fits(self):
        p, new, _ = playlists.choose("LINQ GroupBy? Interview mein galat", self.EXISTING)
        self.assertEqual((p["id"], new), ("P1", None))

    def test_new_playlist_only_when_none_fits(self):
        p, new, _ = playlists.choose("What is an MCP server?", self.EXISTING)
        self.assertIsNone(p)
        self.assertEqual(new, "LLMs and AI Agents (Shorts)")

    def test_rule_beats_loose_word_overlap(self):
        # A Docker Short once landed in a ".NET 8" playlist on the word "net".
        have = self.EXISTING + [{"id": "P3", "title": "Level Up Your Coding with .NET 8: Tips", "description": ""},
                                {"id": "P4", "title": "Interview Questions (Shorts)", "description": ""}]
        p, new, _ = playlists.choose("Docker vs Kubernetes for .NET Microservices", have)
        self.assertEqual((p, new), (None, "Workflow and Architecture (Shorts)"))
        p, _, _ = playlists.choose("Docker vs Kubernetes on .NET 8", have)
        self.assertEqual(p["id"], "P2")
        p, new, _ = playlists.choose("Claude Code MCP Setup: Connect external tools interview", have)
        self.assertEqual((p, new), (None, "LLMs and AI Agents (Shorts)"))
        p, new, _ = playlists.choose("How UPI moves money in 2 seconds", have)
        self.assertEqual((p, new), (None, "Tech Explained in Hindi (Shorts)"))

    def test_add_video_creates_and_adds(self):
        yt = FakeYouTube({"playlists.list": {"items": []}, "playlists.insert": {"id": "NEW"},
                          "playlistItems.insert": {"id": "item1"}})
        res = playlists.add_video(yt, "vid1", "SQL JOIN types")
        self.assertEqual((res["playlist"], res["created"]), ("SQL Shorts", True))
        body = yt.calls("playlistItems.insert")[0]["body"]["snippet"]
        self.assertEqual((body["playlistId"], body["resourceId"]["videoId"]), ("NEW", "vid1"))


class FirstCommentTest(unittest.TestCase):
    def rec(self, **kw):
        now = datetime.now(timezone.utc).isoformat()
        return {"video_id": "S1", "title": "IEnumerable vs IQueryable?", "topic": "IEnumerable vs IQueryable",
                "privacy_status": "public", "published_at": now, "first_comment": {"status": "pending"}, **kw}

    def test_due_rules(self):
        self.assertTrue(first_comment.due(self.rec()))
        self.assertFalse(first_comment.due(self.rec(privacy_status="private")))
        self.assertFalse(first_comment.due({k: v for k, v in self.rec().items() if k != "first_comment"}))
        old = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
        self.assertFalse(first_comment.due(self.rec(published_at=old)))

    def test_posts_link_to_own_video_and_question(self):
        yt = FakeYouTube({"commentThreads.insert": {"id": "C1"}})
        fc = first_comment.post_for(self.rec(topic="IEnumerable vs IQueryable LINQ interview"), yt, LONG)
        self.assertEqual((fc["status"], fc["linked"]), ("posted", "L1"))
        text = yt.calls("commentThreads.insert")[0]["body"]["snippet"]["topLevelComment"]["snippet"]["textOriginal"]
        self.assertIn("https://youtu.be/L1", text)
        self.assertIn("?", text.splitlines()[0])  # the question comes first

    def test_never_links_a_video_that_is_not_yours(self):
        yt = FakeYouTube({"commentThreads.insert": {"id": "C1"}})
        fc = first_comment.post_for(self.rec(long_video={"id": "SOMEONE_ELSE", "title": "x"}), yt, LONG)
        self.assertIn(fc["linked"], {v["id"] for v in LONG} | {None})

    def test_missing_permission_is_reported_not_counted(self):
        yt = FakeYouTube({"commentThreads.insert": RuntimeError("Request had insufficient authentication scopes")})
        fc = first_comment.post_for(self.rec(), yt, LONG)
        self.assertEqual(fc["status"], "needs_permission")
        self.assertEqual(fc.get("attempts", 0), 0)


class CommentWordingTest(unittest.TestCase):
    def test_unrelated_video_is_not_called_the_full_video(self):
        yt = FakeYouTube({"commentThreads.insert": {"id": "C1"}})
        rec = {"video_id": "S9", "title": "Ollama Uncensored AI: Run Models Locally in 1 Command", "topic": "Ollama"}
        first_comment.post_for(rec, yt, LONG)
        text = yt.calls("commentThreads.insert")[0]["body"]["snippet"]["topLevelComment"]["snippet"]["textOriginal"]
        self.assertNotIn("Poori detail", text)
        self.assertNotIn("sabse popular", text)  # an unrelated video is never linked
        self.assertNotIn("youtu.be", text)
        self.assertNotIn("Poori", long_videos.description_with_link("d", LONG[0], related=False))

    def test_no_question_has_a_placeholder_left(self):
        for lang, qs in first_comment.QUESTIONS.items():
            for q in qs.values():
                self.assertNotIn("{", q)
                self.assertNotIn(" this kahan", q)


class QuestionTitleTest(unittest.TestCase):
    def test_question_mark_after_search_words(self):
        self.assertEqual(cheatsheet_writer.question_title("IEnumerable vs IQueryable: interview mein galat", "IEnumerable vs IQueryable"),
                         "IEnumerable vs IQueryable? interview mein galat")
        self.assertEqual(cheatsheet_writer.question_title("LINQ GroupBy? samjho"), "LINQ GroupBy? samjho")
        self.assertEqual(cheatsheet_writer.question_title("Docker vs VM - asli fark"), "Docker vs VM? asli fark")


if __name__ == "__main__":
    unittest.main()


class NoAiFallbackTest(unittest.TestCase):
    def test_fallback_drops_paused_and_off_area_terms(self):
        raw = [{"title": "Repository pattern", "search_term": "repository pattern", "source": "your search"},
               {"title": "How claude llm works", "search_term": "how claude llm works", "source": "your search"},
               {"title": "Linq in asp.net c# in hindi", "search_term": "linq in asp.net c#", "source": "youtube search"},
               {"title": "How UPI works", "search_term": "upi", "source": "trending"}]
        self.assertEqual([i["title"] for i in trend_ideas.no_paused(raw)], ["How claude llm works", "How UPI works"])

    def test_fallback_titles_are_clean(self):
        sig = {"youtube": [{"title": "How India&#39;s UPI Works ☕ #upi #shorts", "area": "Tech explained",
                            "views_per_day": 10, "query": "upi", "short": True}]}
        self.assertEqual(trend_ideas.fallback(sig)[0]["title"], "How India's UPI Works ☕")


class VideoQuestionCommentTest(unittest.TestCase):
    def rec(self, **kw):
        return {"video_id": "S2", "title": "How UPI Works in India?", "topic": "how upi works", "subject": "explained",
                "privacy_status": "public", "first_comment": {"status": "pending"}, **kw}

    def text_of(self, yt):
        return yt.calls("commentThreads.insert")[0]["body"]["snippet"]["topLevelComment"]["snippet"]["textOriginal"]

    def test_own_question_then_playlist(self):
        yt = FakeYouTube({"commentThreads.insert": {"id": "C2"}})
        rec = self.rec(comment_question="UPI ya card, aap kya use karte ho?",
                       playlist={"status": "added", "playlist_id": "PLX", "playlist": "Tech Explained in Hindi (Shorts)"})
        fc = first_comment.post_for(rec, yt, LONG)
        lines = self.text_of(yt).splitlines()
        self.assertEqual(lines[0], "UPI ya card, aap kya use karte ho? Comment mein batao 👇")
        self.assertIn("Is topic ki aur videos: Tech Explained in Hindi", lines)
        self.assertIn("https://www.youtube.com/playlist?list=PLX", lines)
        self.assertEqual((fc["playlist_id"], fc["linked"]), ("PLX", None))
        self.assertNotIn("interview", self.text_of(yt).lower())

    def test_area_question_when_none_saved(self):
        self.assertIn("pehle se jaana", first_comment.question(self.rec()))
        self.assertNotIn("interview", first_comment.question({"subject": "zzz"}).lower())

    def test_no_playlist_link_until_added(self):
        yt = FakeYouTube({"commentThreads.insert": {"id": "C3"}})
        first_comment.post_for(self.rec(playlist={"status": "pending"}), yt, LONG)
        self.assertNotIn("playlist?list", self.text_of(yt))
