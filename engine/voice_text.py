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


def _same(a: str, b: str) -> bool:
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
        twin = next((i for i, k in enumerate(kept) if _same(k, p)), None)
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
_CAPS = re.compile(r"([A-Z]{2,5})(s?)")
_JOINED = re.compile(r"[A-Za-z]*[a-z][A-Z][A-Za-z0-9]*")  # IEnumerable, FirstOrDefault, SqlRepo


def _term(word: str) -> str:
    if word in AS_WORD:
        return AS_WORD[word]
    m = _CAPS.fullmatch(word)
    if m:  # MCP -> "M C P", LLMs -> "L L M s"
        return " ".join(m.group(1)) + (" s" if m.group(2) else "")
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
