"""Cleans the lines the voice clone reads, so every word comes out right.

Found by transcribing ten queued Shorts (Dec 29, 2026) and comparing with their scripts:

1. Doubled sentences. The "make it longer" step (cheatsheet_writer.lengthen) sometimes
   gets the same sentence back and appends it, and a voice line can hold a sentence
   twice, once in Roman letters and once in Devanagari. The clone then says it twice,
   and the second copy is read in the other accent. dedupe() keeps one copy.
2. Terms the clone guesses at: short capital-letter names it doesn't know (MCP, LLM,
   EF, VS) and joined-up code names (FirstOrDefault, IEnumerable, SqlRepo). terms()
   spells the first letter by letter and splits the second into words.

Tech terms that people say as a word (SOLID, RAG, JSON, LINQ ...) are kept as words.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

# Said as a word, not letter by letter (from how Indian developers say them).
AS_WORD = {
    "SOLID": "solid", "RAG": "rag", "JEPA": "jepa", "JSON": "jason", "REST": "rest",
    "CRUD": "crud", "YAML": "yaml", "OAuth": "O auth", "NASA": "nasa", "SaaS": "saas",
    "DOM": "dom", "GUID": "goo id", "ASCII": "aski", "WASM": "wasm", "LINQ": "link",
    "NuGet": "new get", "GitHub": "GitHub", "DevOps": "DevOps", "PostgreSQL": "postgres Q L",
    "MySQL": "my S Q L", "NoSQL": "no S Q L", "MongoDb": "Mongo D B", "MongoDB": "Mongo D B",
    "JavaScript": "JavaScript", "TypeScript": "TypeScript", "OpenAI": "Open A I",
    "ChatGPT": "Chat G P T", "YouTube": "YouTube", "iPhone": "iPhone", "macOS": "mac O S",
    "kubectl": "kube control", "Kubernetes": "Kubernetes", "Gemma": "Gemma",
}

_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_LATIN = re.compile(r"[A-Za-z]")
_SENTENCE = re.compile(r"(?<=[.?!\u0964])\s+")


def _script_share(text: str) -> float:
    """Share of letters that are Devanagari (0 = all Roman, 1 = all Devanagari)."""
    dev, lat = len(_DEVANAGARI.findall(text)), len(_LATIN.findall(text))
    return dev / (dev + lat) if dev + lat else 0.0


def _norm(sentence: str) -> str:
    s = unicodedata.normalize("NFC", sentence).lower()
    return re.sub(r"[\W_]+", "", s)  # "A I" == "AI", punctuation ignored


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.split(text or "") if s.strip()]


def same_sentence(a: str, b: str) -> bool:
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return False
    return na == nb or SequenceMatcher(None, na, nb).ratio() >= 0.8


def dedupe(text: str) -> str:
    """Drops a sentence that repeats one already in the line. Of two near-copies the one
    with more Devanagari stays (the clone reads Hindi best from Devanagari). A line that
    is a block of Roman sentences followed by the same number in Devanagari (or the other
    way round) is the same text twice: the Devanagari half stays."""
    parts = sentences(text)
    if len(parts) < 2:
        return (text or "").strip()
    kept: list[str] = []
    for p in parts:
        twin = next((i for i, k in enumerate(kept) if same_sentence(k, p)), None)
        if twin is None:
            kept.append(p)
        elif _script_share(p) > _script_share(kept[twin]):
            kept[twin] = p
    n = len(kept)
    if n >= 2 and n % 2 == 0:
        a, b = kept[: n // 2], kept[n // 2:]
        sa, sb = [_script_share(x) for x in a], [_script_share(x) for x in b]
        if max(sa) < 0.3 <= min(sb):
            kept = b
        elif max(sb) < 0.3 <= min(sa):
            kept = a
    return " ".join(kept)


# ------------------------------------------------------------------ terms

_TOKEN = re.compile(r"(?<![\w.#])[A-Za-z][A-Za-z0-9]*(?![\w#]|\.[A-Za-z])")
_CAPS = re.compile(r"([A-Z]{2,5})")  # plurals such as IDs and URLs stay whole, as the voice says them
_JOINED = re.compile(r"[A-Za-z]*[a-z][A-Z][A-Za-z0-9]*")  # IEnumerable, FirstOrDefault, SqlRepo


def _term(word: str) -> str:
    if word in AS_WORD:
        return AS_WORD[word]
    m = _CAPS.fullmatch(word)
    if m:  # MCP -> "M C P"
        return " ".join(m.group(1))
    if _JOINED.fullmatch(word):  # "FirstOrDefault" -> "First Or Default", "IEnumerable" -> "I Enumerable"
        return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", word)
    return word


def terms(text: str) -> str:
    """Spells unknown capital-letter names and splits joined-up code names into words.
    Run after the fixed spellings (elevenlabs_voice.SAY_AS), which handle ASP.NET, C# and the like."""
    return _TOKEN.sub(lambda m: _term(m.group(0)), text)


def clean(text: str) -> str:
    """Everything the voice needs before the clone reads a line."""
    return terms(dedupe(text))


# ------------------------------------------------------------------ cut-off endings

# A Hindi sentence that stops on a bare participle ("... code ko tod deta.") or a
# postposition ("... banta hai har.") was cut to hit a word count. These endings are
# finished the way a speaker would say them.
_PARTICIPLE = {  # ending word -> helper verb to add
    **{w: "hai" for w in "deta karta banata banta hota jata leta sakta lagta milta chalta rakhta badhta padta "
                         "deti karti banati banti hoti jati leti sakti lagti milti chalti rakhti badhti padti "
                         "raha rahi".split()},
    **{w: "hain" for w in "dete karte banate bante hote jate lete sakte lagte milte chalte rakhte padte paate rahe".split()},
    **{w: "है" for w in "देता करता बनाता बनता होता जाता लेता सकता लगता मिलता चलता रखता बढ़ता पड़ता "
                         "देती करती बनाती बनती होती जाती लेती सकती लगती मिलती चलती रखती पड़ती रहा रही".split()},
    **{w: "हैं" for w in "देते करते बनाते बनते होते जाते लेते सकते लगते मिलते चलते रखते पड़ते पाते रहे".split()},
}
_DANGLING = set("har ke ki ka ko se mein me par aur ya हर के की का को से में पर और या".split())
_END = re.compile(r"^(.*?)([.?!\u0964]*)$", re.S)


def finish(sentence: str) -> str:
    """Finishes a sentence that was cut short: "tod deta." -> "tod deta hai."."""
    m = _END.match(sentence.strip())
    body, stop = m.group(1).rstrip(), m.group(2) or ""
    words = body.split()
    if len(words) < 3 or stop == "?":
        return sentence.strip()
    while len(words) > 3 and words[-1].lower() in _DANGLING:
        words.pop()
    last = words[-1].lower()
    if last in _PARTICIPLE:
        words.append(_PARTICIPLE[last])
    return " ".join(words) + (stop or ".")


def tidy_line(text: str) -> str:
    """One spoken line: no doubled sentences, no sentence cut short."""
    return " ".join(finish(s) for s in sentences(dedupe(text)))


SPOKEN_KEYS = ("hook", "hook_voice", "narration", "narration_voice")


def tidy_spec(spec: dict) -> dict:
    """Tidies every spoken line of a script, both the shown copy (say) and the voice copy."""
    for key in SPOKEN_KEYS:
        if spec.get(key):
            spec[key] = tidy_line(str(spec[key]))
    pairs = [(spec, "hook", "hook_voice"), (spec, "narration", "narration_voice")]
    for item in [*(spec.get("steps") or []), *(spec.get("rows") or [])]:
        for key in ("say", "voice"):
            if item.get(key):
                item[key] = tidy_line(str(item[key]))
        pairs.append((item, "say", "voice"))
    for obj, shown, voiced in pairs:
        if english_in_devanagari(str(obj.get(shown) or ""), str(obj.get(voiced) or "")):
            obj[voiced] = ""  # the clone reads the Roman copy (shown on screen) instead
    return spec


# ------------------------------------------------------------------ English written in Devanagari

# Common Hindi words in Roman letters; any other word in a Roman line is taken as English.
_HINDI = set("""hai hain tha thi the ka ki ke ko se mein me main par pe aur ya yeh ye yah woh wo vo karta karti karte
karo karein karke kar ho hota hoti hote hoga hogi jata jati jate jaata jaati jayega toh to bhi hi ek do kya kaise
kyun kyon kyunki nahi nahin na abhi ab phir agar jab tab jo sab bahut liye lie sath saath wala wali wale raha rahi
rahe deta deti dete diya leta leti lete lekar banata banati banate banta banti bante hamesha pehle baad aap aapka
aapki aapke tum tumhara tumhari tumhare hum humara iska iski iske uska uski uske isse usse yahan yaha wahan jaise
waise sakta sakti sakte chahiye zaroori zaruri tarah matlab samjho samajh samjhte dekho dekhte naya nayi naye bada
badi chhota sahi galat turant doston dost bina beech andar bahar upar niche kuch koi kitna jyada zyada kam aise
waisa yahi wahi apna apni apne milta milti milte mil jaye kaam baat kehte bolte bolo pata aata aati aate lagta
lagti lagte jaldi seedha""".split())


def _english_share(roman: str) -> float:
    words = re.findall(r"[A-Za-z][A-Za-z0-9']*", roman)
    return sum(w.lower() not in _HINDI for w in words) / len(words) if words else 0.0


def english_in_devanagari(say: str, voice: str) -> bool:
    """True when the voice copy spells a mostly-English line in Devanagari ("कॉन्टेक्स्ट फेच"),
    which the clone reads with Hindi sounds ("phej" for fetch). The Roman copy reads better."""
    if not say or not voice or _script_share(say) > 0.1:
        return False
    return _script_share(voice) > 0.95 and _english_share(say) >= 0.5
