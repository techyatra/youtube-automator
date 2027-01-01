"""Reach review fixes, batch 2: title rules, made-up links in captions, fact-check notes."""

import sys
import types
import unittest

from engine import titles


class TitleRules(unittest.TestCase):
    def test_emoji_filler_and_typos_go(self):
        self.assertEqual(titles.clean("How UPI Works in India? Simple Explaination"),
                         "How UPI Works in India? Simple Explanation")
        self.assertEqual(titles.clean("Docker vs Kubernetes for .NET Microservices guide 🚀"),
                         "Docker vs Kubernetes for .NET Microservices")
        self.assertEqual(titles.clean("API Versioning in ASP.NET Core 7 - Complete Guide"), "API Versioning in ASP.NET Core 7")
        self.assertEqual(titles.clean("Over and Partition By Clause in SQL Server #sql #ssms"),
                         "Over and Partition By Clause in SQL Server")

    def test_typo_keeps_case(self):
        self.assertEqual(titles.fix_typos("KUBERNATES aur Pyhton")[0], "KUBERNETES aur Python")

    def test_search_words_first_only_when_missing(self):
        self.assertEqual(titles.clean("Phone garam kyun hota hai", search_term="why phone heats up"),
                         "Why phone heats up: Phone garam kyun hota hai")
        kept = "Fast charging ka sach? Battery kharab hoti hai?"
        self.assertEqual(titles.clean(kept, search_term="fast charging"), kept)

    def test_stays_within_limit(self):
        self.assertLessEqual(len(titles.clean("word " * 40)), 100)


class MadeUpLinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.modules.setdefault("requests", types.ModuleType("requests"))
        from engine import social
        cls.social = social

    def test_lines_with_links_go_and_product_names_stay(self):
        text = ("UPI 2 second mein kaise hota hai?\nFree course: https://techyatra.dev/upi\n"
                "ASP.NET and Node.js devs, yeh dekho (details at www.example.com).\nSee lnkd.in/abc for more\n"
                "Watch the 50-second Short:")
        out, gone = self.social.strip_links(text)
        self.assertEqual(out, "UPI 2 second mein kaise hota hai?\nASP.NET and Node.js devs, yeh dekho.\nWatch the 50-second Short:")
        self.assertEqual(len(gone), 3)

    def test_clean_caption_untouched(self):
        text = "No links here. README.md and config.json in ASP.NET Core (v8)."
        self.assertEqual(self.social.strip_links(text), (text, []))


class FactCheckNotes(unittest.TestCase):
    def test_notes_kept_only_when_there_are_some(self):
        from engine import video_queue
        self.assertIsNone(video_queue.check_notes({}))
        self.assertIsNone(video_queue.check_notes({"_safety": {"safe": True, "concerns": []}}))
        got = video_queue.check_notes({"_safety": {"safe": True, "concerns": ["docker push skips the login"]}})
        self.assertEqual(got, {"safe": True, "concerns": ["docker push skips the login"]})


if __name__ == "__main__":
    unittest.main()
