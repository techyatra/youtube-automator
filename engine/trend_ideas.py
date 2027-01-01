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

import html
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from engine import search_topics

# The channel's topic areas (Dec 29 2026: broad tech, no longer C#/.NET). Each area's
# searches find what is getting views this week. The names show on the board's Ideas cards.
AREAS = {
    "Tech explained": ["how upi works", "how internet works explained", "how it works technology explained hindi"],
    "AI tools and careers": ["claude code cursor", "ai tools for developers", "ai jobs future"],
    "AI for everyone": ["chatgpt tips and tricks", "gemini ai tricks", "ai tools for students"],
    "LLMs and agents": ["ai agents explained", "mcp server", "how llm works"],
    "DevOps and core concepts": ["devops explained", "ci cd pipeline explained", "system design basics"],
    "Cloud, AWS and Azure": ["aws vs azure", "cloud computing explained", "serverless explained"],
    "AI's future and impact": ["future of ai", "ai impact on jobs", "agi explained"],
    "Coding concepts": ["coding concepts explained", "api explained", "design patterns explained"],
    "Workflow and architecture": ["system design explained", "microservices vs monolith", "how whatsapp works system design"],
}
# Areas whose ideas may be evergreen concepts with no trending signal behind them.
EVERGREEN_AREAS = {"Tech explained", "LLMs and agents", "Cloud, AWS and Azure", "AI's future and impact",
                   "Coding concepts", "Workflow and architecture", "DevOps and core concepts", "AI for everyone"}
AREA_NAMES = list(AREAS)
# C#/.NET and other single-language topics are paused (owner's choice, 29 Dec 2026).
PAUSED = re.compile(r"(^|\W)(c#|\.net|dotnet|asp\.net|linq|entity framework|ef core|blazor)(\W|$)")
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


PROMPT = """You plan videos for the YouTube channel "Tech Yatra" (Hinglish, for Indian viewers aged 18 to 34:
students, young working people and developers, watching on phones). The owner has moved the
channel away from C# and .NET. Coding concepts in general are welcome, explained without tying
them to one language. The owner wants these six groups, two ideas each:
- Coding concepts: how code really runs, APIs, async and threads, OOP, recursion, data
  structures and Big-O, design patterns, SOLID, clean code, testing, debugging, Git.
- Workflow and architecture: how big apps are built, system design, monolith vs microservices,
  how a request travels, caching, queues and events, databases at scale, real app architectures
  (WhatsApp, Netflix, UPI, Swiggy), how an order, payment or login flows through a system.
- AI: how LLMs, agents, MCP, skills and plugins work, and AI tools for people in tech. Use the
  area "LLMs and agents" for how AI works and "AI tools and careers" for tools and careers.
- AI's future and impact: what AI can and can't do and why, where AI is going (AGI), and how
  it changes healthcare, farming, banking, education, law and jobs, and why.
- Cloud, AWS and Azure: what the cloud is, IaaS/PaaS/SaaS, AWS vs Azure vs Google Cloud,
  serverless, how apps survive huge traffic, cloud bills, GPUs and data centres for AI.
- DevOps and core concepts: CI/CD, Docker, Kubernetes, servers, DNS, monitoring.

Concept bank the owner wants covered (use these, and find more like them; every idea should
explain why, not only what):
- Coding: compiler vs interpreter, stack vs heap, what happens on an API call, REST vs GraphQL,
  async vs threads, OOP in plain words, recursion, Big-O, design patterns, SOLID, clean code,
  unit tests, debugging habits, Git branches and pull requests.
- Architecture: a request's journey (DNS, load balancer, server, database), monolith vs
  microservices, caching, message queues, SQL vs NoSQL, replicas and sharding, API gateways and
  rate limits, system design of WhatsApp, Netflix, UPI and Swiggy.
- How AI works: what an LLM is, tokens and context window, why AI hallucinates, training vs
  inference, embeddings and vector databases, RAG, prompting vs fine-tuning, open vs closed
  models, small vs big and reasoning models, what benchmarks mean.
- Agents: what an AI agent is, MCP in simple words, MCP server vs an API, skills vs plugins vs
  tools, function calling, agent workflows, prompt injection.
- AI tools: ChatGPT vs Claude vs Gemini, Cursor vs Claude Code vs Copilot, free AI on your own
  laptop, free vs paid AI plans.
- Cloud: renting someone else's computer, IaaS/PaaS/SaaS, AWS vs Azure vs Google Cloud,
  serverless, a cricket final's traffic, why cloud bills surprise people, why AI needs data centres.
- AI's limits and future: can AI think, why it fails at counting letters and maths, why it
  can't know today's news, spotting deepfakes, AI myths, AGI, AI in each sector, which jobs
  change first, AI's energy and water use, rules for AI.

Give 12 ideas: exactly 2 "Coding concepts", 2 "Workflow and architecture", 2 AI ("LLMs and
agents" or "AI tools and careers"), 2 "AI's future and impact", 2 "Cloud, AWS and Azure" and
2 "DevOps and core concepts". No idea about C#, .NET, LINQ or ASP.NET, and no topic that only
makes sense in one language (Java syntax, Python decorators). At least 8 of the 12 must work as a
45 to 60 second Short: one clear question a beginner understands in under a minute. Skip rumours,
names you can't confirm, and news that will be old in a week. Any idea except AI tools and
careers may be an evergreen concept (what MCP is, how caching works) with no signal behind it:
then set "source" to "evergreen" and "evidence" to "evergreen". Prefer a topic with a signal
when one fits.

This week's signals:

YouTube videos from the last 7 days with the most views per day (title | channel | views per day | Short?):
{youtube}

Most upvoted on Hacker News this week (title | points):
{hn}

New GitHub projects collecting stars fast (name | about | stars):
{github}

What viewers typed into YouTube before watching THIS channel, last 90 days (search term | views;
mostly C#/.NET, so use only the ones outside programming languages):
{own_search}

Most searched in these areas: YouTube's own search suggestions, best first (search term | typed seed):
{popular}

Topics the channel already covered (do not repeat):
{covered}

Today is {today}. Never name a product or tool that appears neither in the signals above nor in
the concept bank.
For each idea give the evidence from the signals in plain words (for example "3 videos on
this got over 50K views a day this week"), or say it is an evergreen question people ask.

Respond with ONLY JSON, no markdown:
{{"ideas": [{{
  "title": "video title, under 70 characters: the search words first, then a short Hinglish hook; no emoji, no filler like guide",
  "area": "one of: Coding concepts, Workflow and architecture, LLMs and agents, AI tools and careers, AI's future and impact, Cloud, AWS and Azure, DevOps and core concepts",
  "why": "one sentence: why it may get views, with the evidence",
  "best_as": "short or long",
  "search_term": "what a viewer would type into YouTube",
  "source": "your search, youtube search, trending or evergreen",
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
    # The channel's own search terms are mostly C#/.NET, which is paused: keep the rest.
    signals = {**signals, "own_search": [t for t in signals.get("own_search", []) if not PAUSED.search(f" {t.get('term', '')} ".lower())]}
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
            from engine import titles

            for i in kept:  # title rules: no emoji or filler, typos fixed (reach review, Jan 2027)
                i["title"] = titles.clean(str(i["title"]), search_term=i.get("search_term"))
            return add_missing_search(kept, search_extra)[:15]
    except Exception as e:  # noqa: BLE001 - fall back to the raw signals
        print(f"Gemini didn't answer ({e}); using the search lists and top YouTube videos as ideas.")
    return no_paused(search_extra + fallback(signals))[:15]


def no_paused(ideas: list[dict]) -> list[dict]:
    """The raw-list ideas used when the AI doesn't answer, without C#/.NET topics and without
    your old search terms that fit none of the channel's areas (repository pattern and such)."""
    out = []
    for i in ideas:
        words = f" {i.get('title', '')} {i.get('search_term', '')} ".lower()
        if PAUSED.search(words):
            continue
        if i.get("source") == "your search" and not search_topics.fits_an_area(i.get("search_term", "")):
            continue
        out.append(i)
    return out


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
    if str(idea.get("area", "")) not in AREA_NAMES:
        return f"area {idea.get('area')!r} isn't one of the channel's areas"
    if PAUSED.search(f" {words} "):
        return "C#/.NET topics are paused (owner's choice, 29 Dec 2026)"
    if str(idea.get("source", "")).lower() == "evergreen":
        return None if idea.get("area") in EVERGREEN_AREAS else f"{idea.get('area')} ideas need a signal, not evergreen"
    ev = [w for w in _words(idea.get("evidence", "")) if not w.isdigit() and w not in {"yes", "no", "k"}]
    if not ev:
        return "no evidence from the signals"
    have = set(_words(text))
    found = sum(1 for w in ev if w in have)
    if found / len(ev) < 0.7:
        return "its evidence isn't in this week's signals"
    return None


def add_missing_search(ideas: list[dict], search_extra: list[dict], most: int = 0) -> list[dict]:
    """Adds your own top search terms the AI left out, up to `most` of them. Off (0) since the
    channel moved away from C#/.NET, which is what those terms are about."""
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
        title = re.sub(r"\s+", " ", re.sub(r"#\S+", "", html.unescape(v["title"]))).strip()
        out.append({"title": title[:70], "area": v["area"], "best_as": "short" if v.get("short") else "long",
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
        own = [t for t in signals["own_search"] if not PAUSED.search(f" {t.get('term', '')} ".lower())]
        signals["popular"] = search_topics.popular_searches(own)
    except Exception as e:  # noqa: BLE001
        print(f"popular searches skipped: {e}")
        missing.append("popular")
        signals["popular"] = []
    ideas = build(signals, root)
    for n, i in enumerate(ideas, 1):
        i["id"] = f"{_now():%Y%m%d}-{n:02d}"
        i["best_as"] = "long" if str(i.get("best_as", "")).lower().startswith("long") else "short"
        src = str(i.get("source", "")).lower()
        i["source"] = ("your search" if "your" in src else "youtube search" if "search" in src
                       else "evergreen" if "evergreen" in src else "trending")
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
