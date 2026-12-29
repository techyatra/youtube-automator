"""The voice reads each sentence once, finished, with tech names said right (Dec 29 review)."""

import unittest

from engine import cheatsheet_writer, layouts, voice_text
from engine.elevenlabs_voice import spoken_text


class DoubledSentenceTest(unittest.TestCase):
    def test_exact_repeat_is_read_once(self):
        line = ("Copilot contextual relevance se code predict karta hai. "
                "Copilot contextual relevance se code predict karta hai.")
        self.assertEqual(voice_text.dedupe(line), "Copilot contextual relevance se code predict karta hai.")

    def test_near_copy_keeps_the_devanagari_one(self):
        line = "Copilot contextual relevance से code predict karta है। Copilot contextual relevance से code predict करता है।"
        self.assertEqual(voice_text.dedupe(line), "Copilot contextual relevance से code predict करता है।")

    def test_roman_half_after_devanagari_half_is_dropped(self):
        line = ("मिडलवेयर टोकन सिग्नेचर वेरीफाई करके यूजर आइडेंटिटी कन्फर्म करता। यह प्रोसेस हर कॉल पर चलती। "
                "Middleware token signature verify karke user identity confirm karta. Yeh process har call par chalti.")
        self.assertNotIn("Middleware", voice_text.dedupe(line))
        self.assertEqual(len(voice_text.sentences(voice_text.dedupe(line))), 2)

    def test_two_different_sentences_stay(self):
        line = "अब SqlRepo class interface को implement करेगा। Database detail अब separate हो गई है।"
        self.assertEqual(voice_text.dedupe(line), line)


class CutSentenceTest(unittest.TestCase):
    def test_bare_verb_gets_its_helper(self):
        self.assertEqual(voice_text.finish("Connection string hamesha Key Vault se fetch hoti."),
                         "Connection string hamesha Key Vault se fetch hoti hai.")
        self.assertEqual(voice_text.finish("फिर यह डेटा डेटाबेस चेकिंग के लिए जाता।"), "फिर यह डेटा डेटाबेस चेकिंग के लिए जाता है।")

    def test_dangling_last_word_is_dropped(self):
        self.assertEqual(voice_text.finish("Isse aapka code clean aur maintainable banta hai har."),
                         "Isse aapka code clean aur maintainable banta hai.")

    def test_finished_sentences_and_questions_are_untouched(self):
        for s in ("Copilot code predict karta hai.", "Kya agent professional hoga?", "Interface pass karo."):
            self.assertEqual(voice_text.finish(s), s)


class TermsTest(unittest.TestCase):
    def test_unknown_short_names_are_spelled(self):
        self.assertEqual(spoken_text("MCP server aur LLMs"), "M C P server aur L L M s")
        self.assertEqual(spoken_text("EF Core aur VS Code"), "E F कोर aur V S Code")

    def test_words_heard_wrong_in_the_review(self):
        self.assertEqual(spoken_text("ye null deta hai"), "ye नल deta hai")

    def test_joined_code_names_are_split(self):
        self.assertEqual(spoken_text("FirstOrDefault aur OrderService"), "First Or Default aur Order Service")

    def test_names_said_as_words_and_fixed_spellings_stay(self):
        self.assertEqual(spoken_text("SOLID, RAG, JSON, LINQ, ASP.NET, C#, GitHub"),
                         "solid, rag, jason, link, A S P dot net, C sharp, GitHub")


class EnglishInDevanagariTest(unittest.TestCase):
    def test_mostly_english_line_is_read_from_the_roman_copy(self):
        spec = {"steps": [{"say": "Copilot agent request bhejta hai aur MCP instructions parse karta hai.",
                           "voice": "को-पायलट एजेंट रिक्वेस्ट भेजता है और एम सी पी इंस्ट्रक्शन्स पार्स करता है।"},
                          {"say": "Developers sochte hain AI exact text match karta hai.",
                           "voice": "Developers सोचते हैं A I exact text match करता है।"}]}
        voice_text.tidy_spec(spec)
        self.assertEqual(spec["steps"][0]["voice"], "")  # Roman copy is read
        self.assertIn("सोचते", spec["steps"][1]["voice"])  # mixed line stays as written


class WriterTest(unittest.TestCase):
    def test_lengthen_skips_a_sentence_sent_back_and_a_roman_one_for_a_devanagari_line(self):
        say = " ".join(["shabd"] * 14) + "."
        spec = {"format": "story", "hook": "Ye kaise kaam karta hai",
                "steps": [{"say": say, "voice": "शब्द " * 14} for _ in range(8)]}
        from unittest import mock

        with mock.patch("engine.gemini_client.generate_json",
                        lambda prompt, **kw: {"extra": [{"say": say}] * 8}):
            made = cheatsheet_writer.lengthen(spec, {"topic": "t", "lang_name": "hinglish", "voice_rule": ""}, None)
        self.assertTrue(all(s["say"] == say for s in made["steps"]))
        with mock.patch("engine.gemini_client.generate_json",
                        lambda prompt, **kw: {"extra": [{"say": "aur ek naya example bhi hai yahan"}] * 8}):
            made = cheatsheet_writer.lengthen(spec, {"topic": "t", "lang_name": "hinglish", "voice_rule": ""}, None)
        self.assertTrue(all("naya" not in s["voice"] for s in made["steps"]))


class LabelTest(unittest.TestCase):
    def test_labels_never_show_half_a_word(self):
        self.assertEqual(layouts._text("Azure Functions", 13), "Functions")
        self.assertEqual(layouts._text("Authentication", 13), "Authenticati…")
        self.assertEqual(layouts._text("App Service", 13), "App Service")


if __name__ == "__main__":
    unittest.main()
