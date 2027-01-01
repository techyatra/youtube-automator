"""Title rules for every video, Short or long. No AI calls.

Why (reach review, Jan 2027): titles carried filler ("🚀", "guide") and typos
("Explaination"). Viewers find the channel by searching, so the search words come first,
then the Hinglish hook; emoji and filler add nothing a search can match.

    clean("How UPI Works in India? Simple Explaination 🚀", search_term="how upi works")
    -> "How UPI Works in India? Simple Explanation"
"""

from __future__ import annotations

import re

TITLE_LIMIT = 100  # YouTube's

# Emoji and pictographs (and the joiners and variation marks that glue them together).
_EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF\U0001F1E6-\U0001F1FF"
    "\U0000FE00-\U0000FE0F\U0000200D\U000020E3\U00002190-\U000021FF\U00002300-\U000023FF]+")

# Filler that matches no search: a trailing "guide", "complete guide" and the like, hype words.
_FILLER = [
    re.compile(r"\s*[-:|]?\s*\b(?:the\s+)?(?:complete|ultimate|full|step[- ]by[- ]step|easy|quick)?\s*guide\s*$", re.I),
    re.compile(r"\s*\((?:must watch|hindi|in hindi)\)\s*$", re.I),
    re.compile(r"\b(?:must watch|mind[- ]?blowing)\b[!\s]*", re.I),
    re.compile(r"!{2,}"),
]

# Misspellings seen in AI titles, and common ones in tech words. Fixed keeping the case.
TYPOS = {
    "explaination": "explanation", "explanaton": "explanation",
    "seperate": "separate", "seperately": "separately", "definately": "definitely", "recieve": "receive",
    "occured": "occurred", "begineer": "beginner", "begineers": "beginners", "beginers": "beginners",
    "programing": "programming", "developement": "development", "enviroment": "environment",
    "algorithim": "algorithm", "algorithims": "algorithms", "databse": "database", "datbase": "database",
    "kubernates": "kubernetes", "kubernets": "kubernetes", "kubernetis": "kubernetes",
    "javascipt": "javascript", "pyhton": "python", "phyton": "python", "tutorail": "tutorial",
    "intervew": "interview", "interveiw": "interview", "refrence": "reference", "arguement": "argument",
    "acheive": "achieve", "adress": "address", "comming": "coming", "untill": "until", "succesful": "successful",
    "sucessful": "successful", "managment": "management", "performace": "performance",
    "authetication": "authentication", "authentification": "authentication", "athentication": "authentication",
    "configration": "configuration", "deployement": "deployment", "aplication": "application",
    "applicaton": "application", "artifical": "artificial", "artficial": "artificial", "techonology": "technology",
    "technolgy": "technology", "teh": "the", "wich": "which", "securty": "security", "secuirty": "security",
    "pasword": "password", "paswords": "passwords", "intelligance": "intelligence", "inteligence": "intelligence",
    "containter": "container", "microservies": "microservices", "microserivces": "microservices",
    "asynchronus": "asynchronous", "asyncronous": "asynchronous", "paymnet": "payment", "paymnets": "payments",
    "smartphoen": "smartphone", "networkig": "networking",
}
_WORD = re.compile(r"[A-Za-z]+")


def _keep_case(wrong: str, right: str) -> str:
    if wrong.isupper():
        return right.upper()
    if wrong[:1].isupper():
        return right[:1].upper() + right[1:]
    return right


def fix_typos(text: str) -> tuple[str, list[str]]:
    fixed: list[str] = []

    def repl(m: re.Match) -> str:
        w = m.group(0)
        right = TYPOS.get(w.lower())
        if not right:
            return w
        out = _keep_case(w, right)
        fixed.append(f"{w} -> {out}")
        return out

    return _WORD.sub(repl, text), fixed


def _tidy(t: str) -> str:
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s+([?,.!:])(?=\s|$)", r"\1", t)
    t = re.sub(r"[\s\-:|,]+$", "", t)
    t = re.sub(r"^[\s\-:|,]+", "", t)
    return t


def _cut(t: str, limit: int) -> str:
    if len(t) <= limit:
        return t
    return t[:limit + 1].rsplit(" ", 1)[0][:limit].rstrip(" -:|,")


def search_first(title: str, search_term: str | None, limit: int = TITLE_LIMIT) -> str:
    """Puts the search words at the start when the title leaves them out altogether.
    A title that has them anywhere is left as the writer wrote it."""
    term = _tidy(_EMOJI.sub(" ", search_term or ""))
    if not term or len(term) > 45 or term.lower() in title.lower():
        return title
    words = [w for w in re.findall(r"[a-z0-9.+#]+", term.lower()) if len(w) > 2]
    if words and all(w in title.lower() for w in words):
        return title  # same words, another order: fine for search
    joined = f"{term[:1].upper()}{term[1:]}: {title}"
    return joined if len(joined) <= limit else title


def clean(title: str, *, search_term: str | None = None, limit: int = TITLE_LIMIT) -> str:
    """The title with no emoji or filler, common typos fixed, search words first."""
    t = _EMOJI.sub(" ", title or "")
    t = re.sub(r"(?:(?<=\s)|^)#\w+", " ", t)  # hashtags belong in the description
    for pattern in _FILLER:
        t = pattern.sub(" ", t)
    t, _ = fix_typos(_tidy(t))
    t = search_first(_tidy(t), search_term, limit)
    t = _cut(_tidy(t), limit)
    return t or _cut(_tidy(title or ""), limit)


def changes(before: str, after: str) -> str:
    return "" if before == after else f"{before!r} -> {after!r}"
