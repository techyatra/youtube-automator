"""Adds each new video to the playlist that fits its topic.

1. Reads your playlists (1 unit per 50).
2. Picks the existing playlist whose title shares the most topic words with
   the video (title, topic and tags). Rule words (below) count too, so a
   LINQ Short finds "C# LINQ Tutorial in Hindi".
3. Only when none fits, it creates one, named by the first rule that matches
   the video (50 units), and adds the video to it (50 units).

Uses the "youtube" permission the uploader already has; no new scope.
Private and scheduled videos can be added: they show in the playlist once public.
"""

from __future__ import annotations

from typing import Any

from engine.long_videos import words

# First match wins when a new playlist has to be made. Override in settings.json
# under "playlists": {"rules": [...]}.
DEFAULT_RULES: list[dict] = [
    # The topic areas (Dec 29 2026; cloud and AI future added Jan 1 2027), first match wins.
    {"name": "Tech Explained in Hindi (Shorts)", "keywords": [
        "upi", "atm", "card", "fraud", "payment", "payments", "whatsapp", "instagram", "maps", "youtube", "swiggy",
        "zomato", "uber", "ola", "netflix", "internet", "website", "cables", "5g", "wifi", "wi-fi", "phone", "phones",
        "charging", "gps", "aadhaar", "fastag", "irctc", "tatkal", "digilocker", "otp", "deepfake", "deepfakes"]},
    {"name": "Workflow and Architecture (Shorts)", "keywords": ["architecture", "microservices", "monolith", "design",
                                                              "caching", "cache", "queue", "queues", "kafka", "sharding",
                                                              "balancer", "gateway", "scale", "scaling"]},
    {"name": "AI's Future and Impact (Shorts)", "keywords": ["agi", "future", "impact", "healthcare", "farming",
                                                           "agriculture", "banking", "education", "law", "regulation",
                                                           "replace", "energy"]},
    {"name": "Cloud, AWS and Azure (Shorts)", "keywords": ["azure", "aws", "gcp", "cloud", "serverless", "iaas", "paas",
                                                         "saas", "autoscaling", "cdn", "datacenter", "datacentre"]},
    {"name": "AI for Everyone (Shorts)", "keywords": ["excel", "resume", "students", "study", "email", "office", "notes"]},
    {"name": "AI Tools and Tech Careers (Shorts)", "keywords": ["cursor", "copilot", "career", "careers", "jobs", "job",
                                                                "no-code", "nocode"]},
    {"name": "LLMs and AI Agents (Shorts)", "keywords": ["ai", "llm", "llms", "claude", "chatgpt", "gemini", "mcp", "ollama",
                                                         "agent", "agents", "rag", "prompt", "workflow", "workflows",
                                                         "plugin", "plugins", "skills", "n8n"]},
    {"name": "Coding Concepts (Shorts)", "keywords": ["api", "apis", "rest", "json", "async", "await", "oop", "recursion",
                                                    "algorithm", "algorithms", "solid", "patterns", "debugging",
                                                    "compiler", "interpreter", "heap", "stack", "coding"]},
    {"name": "DevOps and Core Concepts (Shorts)", "keywords": ["docker", "kubernetes", "devops", "git", "github", "actions",
                                                               "ci", "cd", "pipeline", "dns",
                                                               "server", "servers", "cache", "caching", "database"]},
    # Older areas, kept so older Shorts still find their playlists.
    {"name": "LINQ in C# (Shorts)", "keywords": ["linq", "groupby", "iqueryable", "ienumerable"]},
    {"name": "C# and .NET Shorts", "keywords": ["c#", ".net", "dotnet", "asp.net", "blazor", "solid", "jwt"]},
    {"name": "SQL Shorts", "keywords": ["sql", "join", "joins"]},
]
FALLBACK = "Tech Yatra Shorts"


def list_playlists(youtube: Any) -> list[dict]:
    out, token = [], None
    while True:
        res = youtube.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=token).execute()
        for p in res.get("items", []):
            sn = p.get("snippet") or {}
            out.append({"id": p["id"], "title": sn.get("title", ""), "description": sn.get("description", "")})
        token = res.get("nextPageToken")
        if not token:
            return out


def rule_for(video_words: set[str], rules: list[dict]) -> dict | None:
    for r in rules:
        if video_words & {k.lower() for k in r.get("keywords", [])}:
            return r
    return None


def choose(video_text: str, playlists: list[dict], rules: list[dict] | None = None,
           *, short: bool = True) -> tuple[dict | None, str | None, str]:
    """(existing playlist or None, name to create or None, why)."""
    rules = rules if rules is not None else DEFAULT_RULES
    vw = words(video_text)
    rule = rule_for(vw, rules)
    # A matching rule decides: its own playlist, or a new one with its name. Word overlap with
    # other playlists put a Docker Short in ".NET 8 tips" (the word "net") before.
    if rule:
        for p in playlists:
            if p["title"].strip().lower() == rule["name"].lower():
                return p, None, f"same name as the {rule['name']!r} rule"
        hits = {k.lower() for k in rule["keywords"]} & vw  # the rule's words this video has
        best, best_n = None, 0
        for p in playlists:
            n = len(hits & words(p["title"]))
            if n > best_n:
                best, best_n = p, n
        if best:
            return best, None, f"shares the {rule['name']!r} rule's words {sorted(hits & words(best['title']))}"
        return None, rule["name"], f"no playlist fits; the {rule['name']!r} rule matches"
    keys = vw
    best, best_score = None, 0.0
    for p in playlists:
        pw = words(p["title"])
        shared = {w for w in keys & pw if len(w) > 3}
        if not shared:
            continue
        score = sum(0.5 if w in {"c#", ".net", "ai"} else 1.0 for w in shared)
        if short and "shorts" in p["title"].lower():
            score += 0.25
        if score > best_score:
            best, best_score = p, score
    if best and best_score >= 2:
        return best, None, f"shares the words {sorted(w for w in keys & words(best['title']) if len(w) > 3)}"
    return None, FALLBACK, "no playlist or rule fits"


def create(youtube: Any, name: str, privacy: str = "public") -> dict:
    res = youtube.playlists().insert(part="snippet,status", body={
        "snippet": {"title": name[:150], "description": f"{name} by Tech Yatra."},
        "status": {"privacyStatus": privacy},
    }).execute()
    return {"id": res["id"], "title": name, "description": ""}


def add(youtube: Any, playlist_id: str, video_id: str) -> str:
    res = youtube.playlistItems().insert(part="snippet", body={
        "snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}},
    }).execute()
    return res.get("id", "")


def add_named(youtube: Any, video_id: str, name: str, cfg: dict | None = None) -> dict:
    """Adds the video to the playlist with exactly this title, creating it the first time."""
    found = next((p for p in list_playlists(youtube) if p["title"].strip().lower() == name.lower()), None)
    playlist = found or create(youtube, name, (cfg or {}).get("privacy_for_new", "public"))
    item = add(youtube, playlist["id"], video_id)
    return {"status": "added", "playlist_id": playlist["id"], "playlist": playlist["title"],
            "created": found is None, "why": "series episode", "item_id": item}


def add_video(youtube: Any, video_id: str, video_text: str, cfg: dict | None = None) -> dict:
    """Adds the video to the best playlist, creating one only when none fits.
    Returns what happened, for the upload record."""
    cfg = cfg or {}
    rules = cfg.get("rules") or DEFAULT_RULES
    found = list_playlists(youtube)
    existing, new_name, why = choose(video_text, found, rules)
    created = False
    if existing is None:
        existing = create(youtube, new_name or FALLBACK, cfg.get("privacy_for_new", "public"))
        created = True
    item = add(youtube, existing["id"], video_id)
    return {"status": "added", "playlist_id": existing["id"], "playlist": existing["title"],
            "created": created, "why": why, "item_id": item}
