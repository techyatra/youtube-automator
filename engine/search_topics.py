"""Topic ideas from what people search for. No AI calls.

Two sources:
1. The channel's own YouTube search terms: what viewers typed into YouTube
   before they watched one of your videos (YouTube Analytics,
   insightTrafficSourceDetail with insightTrafficSourceType==YT_SEARCH).
2. The most searched topics in the niche: YouTube's own search suggestions
   (the list that drops down while you type in the YouTube search box) for a
   few seed words such as "c#", "linq" or "ai tools for developers". YouTube
   orders those by how often people search them. Free, no key, no quota.

The Ideas job (engine/trend_ideas.py) passes both lists to its one Gemini
call, and the daily topic picker (engine/topic_generator.py) reads them from
data/ideas.json, so neither adds an AI call.
"""

from __future__ import annotations

import json
import re
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable

import requests

SUGGEST_URL = "https://suggestqueries.google.com/complete/search"
UA = {"User-Agent": "youtube-automator-ideas/1.0"}

# Seed words per area. Each one is typed into YouTube's search box (as an API
# call), and the suggestions that come back are what people search most.
SEEDS: dict[str, list[str]] = {
    "Tech explained": ["how upi works", "how internet works", "how does", "how gps works", "how whatsapp works"],
    "AI tools and careers": ["ai tools for developers", "claude code", "cursor ai", "ai jobs"],
    "AI for everyone": ["chatgpt tricks", "gemini ai", "ai tools for students"],
    "LLMs and agents": ["how llm works", "ai agents", "mcp server"],
    "DevOps and core concepts": ["docker tutorial", "ci cd pipeline", "system design"],
    "Cloud, AWS and Azure": ["aws vs azure", "cloud computing explained", "serverless explained"],
    "AI's future and impact": ["future of ai", "ai impact on jobs", "can ai think"],
    "Coding concepts": ["api explained", "oop concepts", "design patterns", "data structures"],
    "Workflow and architecture": ["system design", "microservices", "software architecture"],
}

AREA_WORDS = {
    "Workflow and architecture": ["system design", "architecture", "microservices", "monolith", "load balancer", "caching",
                                  "message queue", "kafka", "sharding", "api gateway"],
    "AI's future and impact": ["agi", "future of ai", "ai impact", "can ai think", "ai regulation", "replace jobs",
                               "healthcare", "farming", "banking", "education"],
    "Cloud, AWS and Azure": ["azure", "aws", "gcp", "google cloud", "cloud", "serverless", "iaas", "paas", "saas",
                             "data center", "data centre"],
    "AI for everyone": ["excel", "resume", "students", "study", "email", "chatgpt tricks", "gemini tricks"],
    "AI tools and careers": ["cursor", "claude code", "copilot", "career", "jobs", "job", "no code"],
    "LLMs and agents": ["agent", "agents", "mcp", "llm", "rag", "n8n", "automation", "workflow", "plugin", "plugins",
                        "ai", "gpt", "chatgpt", "claude", "gemini", "prompt", "ollama", "model"],
    "Coding concepts": ["api", "rest", "oop", "recursion", "data structures", "algorithm", "algorithms", "big o",
                        "design patterns", "solid", "clean code", "debugging", "async", "compiler", "interpreter"],
    "DevOps and core concepts": ["docker", "kubernetes", "devops", "ci cd", "ci/cd", "github actions", "git", "jenkins",
                                 "dns", "server"],
}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9#+.\s]", " ", (text or "").lower())).strip()


def fits_an_area(term: str) -> bool:
    """True when the term has a word from one of the areas (not just the Tech explained default)."""
    t = f" {_norm(term)} "
    return any(f" {w} " in t for words in AREA_WORDS.values() for w in words)


def area_for(term: str) -> str:
    t = f" {_norm(term)} "
    for area, words in AREA_WORDS.items():
        if any(f" {w} " in t for w in words):
            return area
    return "Tech explained"


# --------------------------------------------------------------------------- source 1

def own_search_terms(analytics: Any = None, *, days: int = 90, limit: int = 25,
                     channel_file: Path | None = None) -> list[dict]:
    """[{term, views}] people typed into YouTube before watching your videos, most views first.

    Falls back to the 28-day list the channel snapshot saved in data/channel.json."""
    try:
        from engine import channel_report

        analytics = analytics or channel_report.analytics_client()
        end = date.today() - timedelta(days=channel_report.LAG_DAYS)
        rows = channel_report._query(
            analytics, startDate=(end - timedelta(days=days - 1)).isoformat(), endDate=end.isoformat(),
            dimensions="insightTrafficSourceDetail", filters="insightTrafficSourceType==YT_SEARCH",
            metrics="views", sort="-views", maxResults=limit,
        )
        terms = [{"term": str(r["insightTrafficSourceDetail"]), "views": int(r.get("views") or 0)} for r in rows]
        if terms:
            return terms
    except Exception as exc:  # noqa: BLE001 - analytics is optional, the snapshot is the backup
        print(f"[search] channel search terms from Analytics skipped: {str(exc)[:120]}")
    if channel_file and channel_file.exists():
        try:
            saved = json.loads(channel_file.read_text(encoding="utf-8")).get("search_28") or []
            return [{"term": str(t["term"]), "views": int(t.get("views") or 0)} for t in saved if t.get("term")]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return []


# --------------------------------------------------------------------------- source 2

def youtube_suggestions(query: str, *, get: Callable[..., Any] = requests.get) -> list[str]:
    """What YouTube's search box suggests for `query`, most searched first."""
    r = get(SUGGEST_URL, headers=UA, timeout=15,
            params={"client": "firefox", "ds": "yt", "hl": "en", "gl": "IN", "q": query})
    r.raise_for_status()
    data = r.json()
    out = data[1] if isinstance(data, list) and len(data) > 1 else []
    return [str(s) for s in out if isinstance(s, str)]


def popular_searches(own_terms: list[dict] | None = None, *, seeds: dict[str, list[str]] | None = None,
                     expand_own: int = 5, get: Callable[..., Any] = requests.get,
                     pause: float = 0.2) -> list[dict]:
    """[{term, seed, area, rank}] from YouTube's suggestions for the seed words and for
    your own top search terms. rank 1 = the first suggestion (searched most)."""
    seeds = seeds or SEEDS
    asks: list[tuple[str, str]] = [(area, s) for area, words in seeds.items() for s in words]
    for t in (own_terms or [])[:expand_own]:
        asks.append((area_for(t["term"]), t["term"]))
    found: dict[str, dict] = {}
    failures = 0
    for area, seed in asks:
        try:
            sugg = youtube_suggestions(seed, get=get)
        except Exception as exc:  # noqa: BLE001
            failures += 1
            print(f"[search] suggestions for {seed!r} skipped: {str(exc)[:100]}")
            if failures >= 3 and not found:
                raise RuntimeError("YouTube search suggestions didn't answer") from exc
            continue
        for rank, s in enumerate(sugg, 1):
            key = _norm(s)
            if not key or key == _norm(seed):
                continue
            if key not in found or rank < found[key]["rank"]:
                found[key] = {"term": s, "seed": seed, "area": area, "rank": rank}
        if pause:
            time.sleep(pause)
    return sorted(found.values(), key=lambda x: (x["rank"], x["term"]))


# --------------------------------------------------------------------------- ideas without AI

def is_covered(term: str, covered: list[str]) -> bool:
    """True when every word of the search term is already in a covered title."""
    words = [w for w in _norm(term).split() if w not in {"in", "the", "a", "of", "for", "and", "hindi"}]
    if not words:
        return True
    for title in covered:
        t = set(_norm(title).split())
        if all(w in t for w in words):
            return True
    return False


def search_ideas(own_terms: list[dict], popular: list[dict], covered: list[str], *, limit: int = 6) -> list[dict]:
    """Ideas straight from the search lists, used when Gemini doesn't answer and to make
    sure your own top search terms always reach the Ideas tab."""
    out: list[dict] = []
    seen: set[str] = set()
    for t in own_terms:
        key = _norm(t["term"])
        if key in seen or is_covered(t["term"], covered):
            continue
        seen.add(key)
        out.append({
            "title": t["term"].strip().capitalize()[:70],
            "area": area_for(t["term"]),
            "why": f"{t['views']} views came from people searching \"{t['term']}\" on YouTube and finding your channel.",
            "best_as": "long",
            "search_term": t["term"],
            "heat": 5 if t["views"] >= 10 else 4,
            "source": "your search",
        })
        if len(out) >= limit // 2 + 1:
            break
    for p in popular:
        if len(out) >= limit:
            break
        key = _norm(p["term"])
        if key in seen or is_covered(p["term"], covered):
            continue
        seen.add(key)
        out.append({
            "title": p["term"].strip().capitalize()[:70],
            "area": p["area"],
            "why": f"YouTube suggests \"{p['term']}\" as search number {p['rank']} when people type \"{p['seed']}\".",
            "best_as": "short",
            "search_term": p["term"],
            "heat": 4 if p["rank"] <= 3 else 3,
            "source": "youtube search",
        })
    return out


def for_prompt(root: Path, limit: int = 15) -> list[str]:
    """Search terms for the daily topic picker, read from data/ideas.json (no API call)."""
    try:
        d = json.loads((root / "data" / "ideas.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    from engine.packaging import is_noise  # other-language and music suggestions

    own = [t for t in (d.get("search_terms") or []) if not is_noise(t.get("term", ""))]
    popular = [p for p in (d.get("popular_searches") or []) if not is_noise(p.get("term", ""))]
    terms = [f"{t['term']} (your channel, {t.get('views', 0)} views)" for t in own[:limit * 2 // 3]]
    terms += [f"{p['term']} (YouTube search)" for p in popular[: limit - len(terms)]]
    if not terms:  # Ideas job hasn't saved the lists yet: use the channel snapshot
        try:
            ch = json.loads((root / "data" / "channel.json").read_text(encoding="utf-8"))
            terms = [f"{t['term']} (your channel, {t.get('views', 0)} views)" for t in (ch.get("search_28") or [])[:limit]]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return terms


HOW_PICKED = [
    "Your channel's search terms: what viewers typed into YouTube before watching your videos (last 90 days).",
    "Most searched in your niche: YouTube's own search suggestions for the topic areas: coding concepts, workflow and architecture, AI, AI's future and impact, cloud and DevOps.",
    "Trending this week: YouTube videos with the most views per day, top Hacker News posts and fast-rising GitHub projects.",
    "One AI call ranks 12 ideas from all of these, skips topics you already made or hid, and drops dated versions and names it can't confirm.",
    "C#/.NET topics are left out, by your choice. Every idea shows its topic area.",
    "The daily video picks its topic from the same areas, in about equal turns.",
]
