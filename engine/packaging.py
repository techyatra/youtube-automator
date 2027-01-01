"""Search-led hashtags and tags for a Short. No AI calls.

Why: every Short used to get the same generic hashtags (#Shorts #TechYatra #coding
#hindi plus a few subject words) and tags the AI guessed. Viewers find this channel
by searching for the thing itself ("upi payment", "wifi slow"), so the hashtags name
the video's own topic and the tags include the channel's real search terms that match it.

apply(spec, ...) changes spec["description"] and spec["tags"] in place.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

MAX_HASHTAGS = 5
MAX_TAGS = 15
MAX_TAG_CHARS = 450  # YouTube allows 500 characters of tags in all

# Words in a topic -> the hashtag people actually use for it. Checked in order; the
# first three that match become the video's topic hashtags.
TOPIC_HASHTAGS: list[tuple[str, str]] = [
    # Everyday tech (the channel's main areas)
    (r"\bupi\b", "#UPI"),
    (r"\bupi\b|\bpayments?\b|\bfastag\b|\bqr\b|\batm\b|\b(credit|debit) cards?\b", "#DigitalPayments"),
    (r"\bwhatsapp\b", "#WhatsApp"),
    (r"\bwi-?fi\b|\brouters?\b", "#WiFi"),
    (r"\b5g\b", "#5G"),
    (r"\binternet\b|\bwebsites?\b|\b(undersea|submarine) cables?\b|\bdns\b", "#Internet"),
    (r"\bfast[- ]charging\b|\bchargers?\b|\bcharging\b", "#Charging"),
    (r"\bbattery\b", "#Battery"),
    (r"\b(smart)?phones?\b|\bmobile\b|\bandroid\b|\biphone\b", "#Smartphone"),
    (r"\bgps\b|\bgoogle maps\b", "#GPS"),
    (r"\bscams?\b|\bfraud\b|\bphishing\b|\botp\b|\bdeepfakes?\b|\bhack|\bpasswords?\b|\bonline safety\b|\bcyber",
     "#OnlineSafety"),
    (r"\baadhaar\b|\birctc\b|\bdigilocker\b|\btatkal\b", "#DigitalIndia"),
    (r"\bgemini\b", "#Gemini"),
    (r"\bai tools?\b", "#AITools"),
    (r"\bcareers?\b|\bjobs\b|\btech job\b|\bresumes?\b|\bfreshers?\b", "#TechCareers"),
    # DevOps and core concepts
    (r"\bweb ?api\b|\brest api\b", "#webapi"),
    (r"\bsql\b", "#sql"),
    (r"\bsolid principles?\b", "#solidprinciples"),
    (r"\bdesign pattern|\brepository pattern\b|\bunit of work\b", "#designpatterns"),
    (r"\boop\b|\binheritance\b|\bpolymorphism\b|\bencapsulation\b", "#oops"),
    (r"\basync\b|\bawait\b|\bmultithread", "#asyncawait"),
    (r"\bjwt\b", "#jwt"),
    (r"\bangular\b", "#angular"),
    (r"\btypescript\b", "#typescript"),
    (r"\bjavascript\b|\bjs\b", "#javascript"),
    (r"\bgit\b(?! ?hub actions)", "#git"),
    (r"\bgithub actions\b|\bci ?/? ?cd\b", "#githubactions"),
    (r"\bdocker\b", "#docker"),
    (r"\bkubernetes\b|\bk8s\b", "#kubernetes"),
    (r"\bazure\b", "#azure"),
    (r"\baws\b", "#aws"),
    (r"\bmcp\b", "#mcp"),
    (r"\bsemantic kernel\b", "#semantickernel"),
    (r"\bcopilot\b", "#githubcopilot"),
    (r"\bclaude\b", "#claude"),
    (r"\bchatgpt\b|\bgpt\b", "#chatgpt"),
    (r"\bllm|\blarge language model", "#llm"),
    (r"\brag\b", "#rag"),
    (r"\bai\b|\bagent", "#ai"),
    (r"\bdata structure|\bhashset\b|\blinked list\b|\bbinary (tree|search)\b", "#datastructures"),
    (r"\bbig[- ]?o\b|\balgorithm", "#algorithms"),
]
INTERVIEW = (r"\binterview\b|\?\s*$", "#interviewquestions")
BRAND = "#TechYatra"
# Terms from the channel's C# days: only for a video that is itself about them.
OLD_DEV_TERM = r"c#|\.net\b|\bdotnet\b|\bcsharp\b|\blinq\b"

# Search suggestions that are noise for this channel (other languages, music).
NOISE_WORDS = ("tamil", "telugu", "kannada", "malayalam", "bangla", "bengali", "marathi",
               "urdu", "gujarati", "tanpura", "song", "lyrics")
STOP_WORDS = {"in", "the", "a", "an", "of", "for", "and", "to", "vs", "what", "is", "how",
              "with", "on", "hindi", "tutorial", "questions", "question", "interview", "c",
              # too general to say two topics are the same
              "c#", ".net", "net", "asp.net", "dotnet", "csharp", "core", "web", "api", "programming",
              "principles", "pattern", "basics", "beginners", "explained"}


def is_noise(term: str) -> bool:
    t = (term or "").lower()
    return any(re.search(rf"\b{w}\b", t) for w in NOISE_WORDS)


def topic_hashtags(text: str, *, limit: int = 3) -> list[str]:
    t = f" {(text or '').lower()} "
    out: list[str] = []
    for pattern, tag in TOPIC_HASHTAGS:
        if tag not in out and re.search(pattern, t):
            out.append(tag)
        if len(out) >= limit:
            break
    return out


def pick_hashtags(text: str, *, interview: bool = False, subject_tags: list[str] | None = None,
                  brand: str = BRAND, search_term: str | None = None) -> list[str]:
    """Up to 5: the topic's own hashtags first (2-3), #interviewquestions when it is one,
    then #Shorts and the channel tag. Generic words like #coding and #hindi are left out."""
    tags = topic_hashtags(search_term or "", limit=3)  # the search words first
    tags += [t for t in topic_hashtags(text, limit=3) if t not in tags]
    tags = tags[:3]
    if interview and INTERVIEW[1] not in tags:
        tags = tags[:2] + [INTERVIEW[1]]
    for t in subject_tags or []:  # fall back to the subject's words when the topic gave few
        if len(tags) >= 2:
            break
        if t.lower() not in {x.lower() for x in tags} and t.lower() not in ("#coding", "#hindi", "#programming"):
            tags.append(t)
    tags.append("#Shorts")
    if brand:
        tags.append(brand)
    seen: set[str] = set()
    out = []
    for t in tags:
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out[:MAX_HASHTAGS]


def set_hashtags(description: str, hashtags: list[str]) -> str:
    """Removes the hashtags the AI wrote and ends the description with ours, on one line."""
    kept = []
    for ln in (description or "").rstrip().splitlines():
        cleaned = re.sub(r"(?:(?<=\s)|^)#\w+", "", ln)
        cleaned = re.sub(r"[ \t]{2,}", " ", re.sub(r"\s+([.,!?])", r"\1", cleaned)).rstrip()
        if ln.strip() and not cleaned.strip():
            continue  # the line held hashtags only
        kept.append(cleaned)
    while kept and not kept[-1].strip():
        kept.pop()
    return "\n".join(kept).rstrip() + "\n\n" + " ".join(hashtags)


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9#.+]+", (text or "").lower()) if w not in STOP_WORDS and len(w) > 1}


def matching_search_terms(text: str, own_terms: list[dict], *, limit: int = 5) -> list[str]:
    """The channel's real search terms that share a topic word with this video."""
    words = _words(text)
    dev = re.search(OLD_DEV_TERM, (text or "").lower())
    out = []
    for t in own_terms:
        term = str(t.get("term") or "").strip()
        if not term or is_noise(term) or (not dev and re.search(OLD_DEV_TERM, term.lower())):
            continue
        if _words(term) & words:
            out.append(term)
        if len(out) >= limit:
            break
    return out


def merge_tags(ai_tags: list[str], extra: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    total = 0
    for t in [*extra, *(ai_tags or [])]:
        t = re.sub(r"[<>]", "", str(t)).strip().lstrip("#").strip()
        key = t.lower()
        if not t or key in seen:
            continue
        if total + len(t) + 1 > MAX_TAG_CHARS or len(out) >= MAX_TAGS:
            break
        seen.add(key)
        out.append(t)
        total += len(t) + 1
    return out


def own_search_terms(root: Path) -> list[dict]:
    for name, key in (("ideas.json", "search_terms"), ("channel.json", "search_28")):
        try:
            d = json.loads((root / "data" / name).read_text(encoding="utf-8"))
            terms = d.get(key) or []
            if terms:
                return terms
        except (OSError, ValueError, AttributeError):
            continue
    return []


def apply(spec: dict[str, Any], *, search_term: str | None, topic: str = "", root: Path | None = None,
          subject_tags: list[str] | None = None, language: str = "hinglish", brand: str = BRAND) -> dict[str, Any]:
    """Title rules (engine/titles.py), topic hashtags in the description and real search terms in the tags."""
    from engine import titles

    spec["title"] = titles.clean(spec.get("title", ""), search_term=search_term)
    text = " ".join([spec.get("title", ""), topic or "", search_term or ""])
    interview = "interview" in text.lower()  # not every question title: most are everyday questions
    spec["description"] = set_hashtags(spec.get("description", ""), pick_hashtags(
        text, interview=interview, subject_tags=subject_tags, brand=brand, search_term=search_term))
    extra: list[str] = []
    phrase = (search_term or "").strip()
    if phrase:
        extra.append(phrase)
        if language == "hinglish" and "hindi" not in phrase.lower():
            extra.append(f"{phrase} in hindi")
        if interview and "interview" not in phrase.lower():
            extra.append(f"{phrase} interview question")
    if root is not None:
        extra += matching_search_terms(text, own_search_terms(root))
    spec["tags"] = merge_tags(spec.get("tags") or [], extra)
    return spec
