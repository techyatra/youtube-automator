"""Trending video ideas across technology for the board's Ideas tab.

Reads what is getting views on YouTube this week (search.list ordered by views,
published in the last 7 days), what developers upvote on Hacker News, which
new GitHub projects are collecting stars, what viewers typed into YouTube to
find this channel and what YouTube suggests people search in the niche
(engine/search_topics.py), then asks Gemini (one call) to turn that into a
ranked list of ideas that fit this channel. Read-only everywhere. Writes
data/ideas.json. Each source is optional: a source that fails is skipped and
named in "sources_missing".
"""

from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from engine import search_topics

AREAS = {
    "AI and LLMs": ["new AI model", "LLM explained", "ChatGPT Claude Gemini"],
    "AI agents and tools": ["AI agents tutorial", "MCP server", "Claude Code Cursor AI coding"],
    "Cloud": ["Azure AWS cloud tutorial", "serverless"],
    "DevOps": ["DevOps Docker Kubernetes", "GitHub Actions CI CD"],
    "Programming": ["C# .NET new features", "system design interview", "python tips"],
}
WEEK = 7
UA = {"User-Agent": "youtube-automator-ideas/1.0"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def youtube_trending(youtube: Any = None, per_query: int = 6) -> list[dict]:
    """Videos from the last 7 days with the most views, for each area's searches."""
    from engine import youtube_uploader as yt

    youtube = youtube or yt.youtube_client()
    after = (_now() - timedelta(days=WEEK)).isoformat(timespec="seconds").replace("+00:00", "Z")
    found: dict[str, dict] = {}
    for area, queries in AREAS.items():
        for q in queries:
            res = youtube.search().list(
                part="snippet", q=q, type="video", order="viewCount", publishedAfter=after,
                relevanceLanguage="en", maxResults=per_query,
            ).execute()
            for it in res.get("items", []):
                vid = (it.get("id") or {}).get("videoId")
                if vid and vid not in found:
                    sn = it.get("snippet", {})
                    found[vid] = {"id": vid, "title": sn.get("title", ""), "channel": sn.get("channelTitle", ""),
                                  "published": sn.get("publishedAt", ""), "area": area, "query": q}
    ids = list(found)
    for i in range(0, len(ids), 50):
        res = youtube.videos().list(part="statistics,contentDetails", id=",".join(ids[i:i + 50])).execute()
        for it in res.get("items", []):
            v = found.get(it["id"])
            if not v:
                continue
            views = int((it.get("statistics") or {}).get("viewCount", 0) or 0)
            dur = (it.get("contentDetails") or {}).get("duration", "")
            v["views"] = views
            v["short"] = _seconds(dur) <= 60
            try:
                age = max(1.0, (_now() - datetime.fromisoformat(v["published"].replace("Z", "+00:00"))).total_seconds() / 86400)
            except ValueError:
                age = WEEK
            v["views_per_day"] = round(views / age)
    out = [v for v in found.values() if "views" in v]
    out.sort(key=lambda v: v["views_per_day"], reverse=True)
    return out


def _seconds(iso: str) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def hacker_news(limit: int = 30) -> list[dict]:
    since = int((_now() - timedelta(days=WEEK)).timestamp())
    r = requests.get("https://hn.algolia.com/api/v1/search", headers=UA, timeout=20, params={
        "tags": "story", "numericFilters": f"created_at_i>{since},points>150", "hitsPerPage": 100})
    r.raise_for_status()
    hits = sorted(r.json().get("hits", []), key=lambda h: h.get("points") or 0, reverse=True)
    return [{"title": h.get("title", ""), "points": h.get("points", 0), "comments": h.get("num_comments", 0)} for h in hits[:limit]]


def github_rising(limit: int = 20) -> list[dict]:
    since = (_now() - timedelta(days=14)).date().isoformat()
    headers = dict(UA, Accept="application/vnd.github+json")
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    r = requests.get("https://api.github.com/search/repositories", headers=headers, timeout=20, params={
        "q": f"created:>{since} stars:>200", "sort": "stars", "order": "desc", "per_page": limit})
    r.raise_for_status()
    return [{"name": it["full_name"], "about": (it.get("description") or "")[:160], "stars": it.get("stargazers_count", 0)}
            for it in r.json().get("items", [])]


PROMPT = """You plan videos for the YouTube channel "Tech Yatra" (Hinglish, for Indian developers
aged 25 to 34, mostly found through YouTube search). It already ranks for C#, .NET, LINQ,
Web API and interview topics, and those bring most of its views. The owner wants ideas
across technology: AI, LLMs, agents, cloud, DevOps and programming, with at least 4 of the
12 on C#, .NET, SQL or interview questions that developers search for every day.
At least 7 of the 12 must work as a 45 to 60 second Short: one clear question or
comparison that a developer can understand in under a minute. Skip rumours, names you
can't confirm from the signals, and news that will be old in a week.

This week's signals:

YouTube videos from the last 7 days with the most views per day (title | channel | views per day | Short?):
{youtube}

Most upvoted on Hacker News this week (title | points):
{hn}

New GitHub projects collecting stars fast (name | about | stars):
{github}

What viewers typed into YouTube before watching THIS channel, last 90 days (search term | views):
{own_search}

Most searched in this niche: YouTube's own search suggestions, best first (search term | typed seed):
{popular}

Topics the channel already covered (do not repeat):
{covered}

Pick 12 video ideas this channel could make now that are most likely to get views.
Mix the areas. At least 4 of the 12 must come from the two search lists (the channel's own
search terms first), keeping the viewer's English search words in "search_term". Prefer
topics that are new this week or that people search for, and that a developer can learn
something concrete from. Today is {today}: the current versions are .NET {dotnet} and C# {csharp}.
Never pitch an older version as new (no "Minimal API in .NET 8"). Never name a product,
language or tool that does not appear in the signals above. For each idea give the evidence from the signals
above in plain words (for example "3 videos on this got over 50K views a day this week").

Respond with ONLY JSON, no markdown:
{{"ideas": [{{
  "title": "video title, under 70 characters",
  "area": "one of: AI and LLMs, AI agents and tools, Cloud, DevOps, Programming",
  "why": "one sentence: why it may get views, with the evidence",
  "best_as": "short or long",
  "search_term": "what a viewer would type into YouTube",
  "source": "your search, youtube search or trending",
  "evidence": "copy the signal line this idea comes from, word for word",
  "heat": 1 to 5
}}]}}
"""


def _covered(root: Path) -> list[str]:
    p = root / "data" / "state.json"
    try:
        state = json.loads(p.read_text())
    except (OSError, ValueError):
        return []
    vids = state.get("videos") if isinstance(state, dict) else None
    items = vids.values() if isinstance(vids, dict) else (vids or [])
    done = [str(v.get("title") or v.get("topic")) for v in items if isinstance(v, dict)][-40:]
    try:  # videos already made and waiting in the queue count as covered too
        from engine import video_queue

        done += [str(q.get("title") or q.get("topic")) for q in video_queue.items()]
    except Exception as exc:  # noqa: BLE001
        print(f"[ideas] could not read the queue: {exc}")
    try:
        done += [str(m.get("title")) for m in json.loads((root / "data" / "ideas.json").read_text()).get("made", [])]
    except (OSError, ValueError, AttributeError):
        pass
    return done


def build(signals: dict, root: Path) -> list[dict]:
    from engine import gemini_client

    yt = "\n".join(f"- {v['title']} | {v['channel']} | {v['views_per_day']} | {'yes' if v.get('short') else 'no'}"
                   for v in signals.get("youtube", [])[:40]) or "(not available)"
    hn = "\n".join(f"- {h['title']} | {h['points']}" for h in signals.get("hn", [])[:25]) or "(not available)"
    gh = "\n".join(f"- {g['name']} | {g['about']} | {g['stars']}" for g in signals.get("github", [])[:15]) or "(not available)"
    covered_list = _covered(root)
    covered = "\n".join(f"- {t}" for t in covered_list) or "(none yet)"
    own = "\n".join(f"- {t['term']} | {t['views']}" for t in signals.get("own_search", [])[:25]) or "(not available)"
    pop = "\n".join(f"- {p['term']} | {p['seed']}" for p in signals.get("popular", [])[:40]) or "(not available)"
    dn = dotnet_version()
    search_extra = search_topics.search_ideas(signals.get("own_search", []), signals.get("popular", []), covered_list)
    try:
        data = gemini_client.generate_json(
            PROMPT.format(youtube=yt, hn=hn, github=gh, covered=covered, own_search=own, popular=pop,
                          today=_now().date().isoformat(), dotnet=dn, csharp=dn + 4),
            required_fields=("ideas",))
        ideas = [i for i in data.get("ideas", []) if isinstance(i, dict) and i.get("title")]
        text = signals_text(signals)
        kept = []
        for i in ideas:
            why_not = doubtful(i, text)
            if why_not:
                print(f"[ideas] dropped {i.get('title')!r}: {why_not}")
            else:
                kept.append(i)
        if kept:
            return add_missing_search(kept, search_extra)[:15]
    except Exception as e:  # noqa: BLE001 - fall back to the raw signals
        print(f"Gemini didn't answer ({e}); using the search lists and top YouTube videos as ideas.")
    return (search_extra + fallback(signals))[:15]


def dotnet_version(today: date | None = None) -> int:
    """The newest .NET release: one every November since .NET 5 in 2020."""
    d = today or _now().date()
    return d.year - 2015 - (0 if d.month >= 11 else 1)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9#+]+", (text or "").lower())


def signals_text(signals: dict) -> str:
    parts = [v.get("title", "") + " " + v.get("query", "") for v in signals.get("youtube", [])]
    parts += [h.get("title", "") for h in signals.get("hn", [])]
    parts += [g.get("name", "") + " " + g.get("about", "") for g in signals.get("github", [])]
    parts += [t.get("term", "") for t in signals.get("own_search", [])]
    parts += [p.get("term", "") + " " + p.get("seed", "") for p in signals.get("popular", [])]
    return " ".join(parts).lower()


def doubtful(idea: dict, text: str, today: date | None = None) -> str | None:
    """Why an AI idea should be dropped: an old .NET or C# version pitched as new, or
    evidence that isn't in the signals (a name the AI may have made up). None = keep."""
    words = f"{idea.get('title', '')} {idea.get('search_term', '')}".lower()
    dn = dotnet_version(today)
    for m in re.finditer(r"\.net\s*(?:core\s*)?(\d+)", words):
        if int(m.group(1)) < dn - 1:
            return f"dated: .NET {m.group(1)} (current is .NET {dn})"
    for m in re.finditer(r"c#\s*(\d+)", words):
        if int(m.group(1)) < dn + 4 - 1:
            return f"dated: C# {m.group(1)} (current is C# {dn + 4})"
    ev = [w for w in _words(idea.get("evidence", "")) if not w.isdigit() and w not in {"yes", "no", "k"}]
    if not ev:
        return "no evidence from the signals"
    have = set(_words(text))
    found = sum(1 for w in ev if w in have)
    if found / len(ev) < 0.7:
        return "its evidence isn't in this week's signals"
    return None


def add_missing_search(ideas: list[dict], search_extra: list[dict], most: int = 3) -> list[dict]:
    """Adds your own top search terms the AI left out, up to `most` of them."""
    have = " | ".join(f"{i.get('title', '')} {i.get('search_term', '')}".lower() for i in ideas)
    added = 0
    for s in search_extra:
        if s.get("source") != "your search" or added >= most:
            continue
        if search_topics._norm(s["search_term"]) in search_topics._norm(have):
            continue
        ideas.append(s)
        added += 1
    return ideas


def fallback(signals: dict) -> list[dict]:
    out = []
    for v in signals.get("youtube", [])[:12]:
        out.append({"title": v["title"][:70], "area": v["area"], "best_as": "short" if v.get("short") else "long",
                    "why": f"A video on this got about {v['views_per_day']:,} views a day this week.",
                    "search_term": v["query"], "heat": 3, "source": "trending"})
    return out


def fetch_and_build(root: Path, youtube: Any = None) -> dict:
    signals: dict[str, list] = {}
    missing: list[str] = []
    for name, fn in (("youtube", lambda: youtube_trending(youtube)), ("hn", hacker_news), ("github", github_rising),
                     ("own_search", lambda: search_topics.own_search_terms(channel_file=root / "data" / "channel.json"))):
        try:
            signals[name] = fn()
        except Exception as e:  # noqa: BLE001
            print(f"{name} skipped: {e}")
            missing.append(name)
            signals[name] = []
    try:
        signals["popular"] = search_topics.popular_searches(signals["own_search"])
    except Exception as e:  # noqa: BLE001
        print(f"popular searches skipped: {e}")
        missing.append("popular")
        signals["popular"] = []
    ideas = build(signals, root)
    for n, i in enumerate(ideas, 1):
        i["id"] = f"{_now():%Y%m%d}-{n:02d}"
        i["best_as"] = "long" if str(i.get("best_as", "")).lower().startswith("long") else "short"
        src = str(i.get("source", "")).lower()
        i["source"] = "your search" if "your" in src else "youtube search" if "search" in src else "trending"
        i.pop("evidence", None)
        try:
            i["heat"] = max(1, min(5, int(i.get("heat", 3))))
        except (TypeError, ValueError):
            i["heat"] = 3
    made = []
    try:  # ideas the owner already made a video from (the board records them)
        made = json.loads((root / "data" / "ideas.json").read_text()).get("made", [])[-50:]
    except (OSError, ValueError):
        pass
    return {
        "updated_at": _now().isoformat(timespec="seconds").replace("+00:00", "Z"),
        "ideas": ideas,
        "made": made,
        "top_youtube": [{k: v[k] for k in ("title", "channel", "views_per_day", "area", "id")} for v in signals["youtube"][:10]],
        "sources_missing": missing,
        "search_terms": signals["own_search"][:15],
        "popular_searches": [{k: p[k] for k in ("term", "seed", "area", "rank")} for p in signals["popular"][:20]],
        "how_picked": search_topics.HOW_PICKED,
    }


def to_markdown(d: dict) -> str:
    lines = [f"## Video ideas ({d['updated_at'][:10]})", ""]
    for i in d["ideas"]:
        lines.append(f"- **{i['title']}** ({i.get('area')}, best as {i['best_as']}, heat {i['heat']}/5): {i.get('why', '')}")
    if d.get("sources_missing"):
        lines += ["", f"Skipped sources: {', '.join(d['sources_missing'])}"]
    return "\n".join(lines)
