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
    {"name": "LINQ in C# (Shorts)", "keywords": ["linq", "groupby", "iqueryable", "ienumerable"]},
    {"name": "Interview Questions (Shorts)", "keywords": ["interview"]},
    {"name": "C# and .NET Shorts", "keywords": ["c#", ".net", "dotnet", "asp.net", "ef", "entity", "blazor",
                                                "async", "await", "delegate", "events", "solid", "jwt", "api"]},
    {"name": "SQL Shorts", "keywords": ["sql", "join", "joins", "database", "index", "query"]},
    {"name": "AI Tools for Developers (Shorts)", "keywords": ["ai", "llm", "claude", "chatgpt", "gemini", "copilot",
                                                              "cursor", "mcp", "ollama", "agent", "agents", "rag", "prompt"]},
    {"name": "DevOps and Cloud (Shorts)", "keywords": ["docker", "kubernetes", "devops", "git", "github", "actions",
                                                       "azure", "aws", "cloud", "ci", "cd", "pipeline"]},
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
    keys = vw | ({k.lower() for k in rule["keywords"]} & vw if rule else set())
    best, best_score = None, 0.0
    for p in playlists:
        pw = words(p["title"])
        if rule and p["title"].strip().lower() == rule["name"].lower():
            return p, None, f"same name as the {rule['name']!r} rule"
        shared = keys & pw
        if not shared:
            continue
        score = sum(0.5 if w in {"c#", ".net", "ai"} else 1.0 for w in shared)
        if short and "shorts" in p["title"].lower():
            score += 0.25
        if score > best_score:
            best, best_score = p, score
    if best:
        return best, None, f"shares the words {sorted(keys & words(best['title']))}"
    if rule:
        return None, rule["name"], f"no playlist fits; the {rule['name']!r} rule matches"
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
