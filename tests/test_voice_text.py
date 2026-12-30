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
        self.assertEqual(spoken_text("MCP server aur LLM"), "M C P server aur L L M")
        self.assertEqual(spoken_text("EF Core aur VS Code"), "E F कोर aur V S Code")

    def test_words_heard_wrong_in_the_review(self):
        self.assertEqual(spoken_text("ye null deta hai"), "ye नल deta hai")

    def test_joined_code_names_are_split(self):
        self.assertEqual(spoken_text("FirstOrDefault aur OrderService"), "First Or Default aur Order Service")

    def test_names_said_as_words_and_fixed_spellings_stay(self):
        self.assertEqual(spoken_text("SOLID, RAG, JSON, LINQ, ASP.NET, C#"),
                         "solid, rag, jason, link, A S P dot net, C sharp")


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


class RealLongVideoLinesTest(unittest.TestCase):
    """Lines from the long videos made on 30 December: all correct Hindi, so the voice must read them as written."""

    LINES = [
        "Ye waiting mein poora time waste hota hai junior developer ka.",
        "Async def keyword batata hai ki yeh function ruk sakta hai execution ke beech mein.",
        "Hum apni voice use karte hain taaki long term me brand consistency bani rahe.",
        "Network call par retry policy honi chahiye warna poora upload fail ho jayega beech me.",
        "Automation se bina browser khole, video seedhe live ho jata hai YouTube par.",
        "Fiber optics glass ke andar light ke pulses use karta hai bina kisi rukawat ke.",
        "Ek ke done par baaki sabhi tasks wait karte rehte hain, koi fayda nahi milta.",
        "अगली video: Building MCP Servers in C# .NET। Subscribe कर लो, ताकि miss ना हो।",
    ]

    def test_correct_lines_are_left_alone(self):
        for line in self.LINES:
            with self.subTest(line=line):
                self.assertEqual(voice_text.tidy_line(line), line)

    def test_cut_lines_are_still_finished(self):
        self.assertEqual(voice_text.tidy_line("Wo kuch bhi productive nahi kar raha."), "Wo kuch bhi productive nahi kar raha.")
        self.assertEqual(voice_text.tidy_line("Iska future represent karta."), "Iska future represent karta hai.")
