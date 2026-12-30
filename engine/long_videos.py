"""Your own long videos, and the one that best fits a new Short.

Every Short points viewers to a long video (long videos bring most of the
channel's views): its link goes on the first line of the Short's description
and in the first comment. Only videos from your own uploads list are ever
used, so a Short never links to someone else's channel.

The list is cached in data/long_videos.json for a week, so a normal day costs
no extra YouTube calls. A refresh reads the uploads playlist (1 unit per 50
videos) and the videos' lengths (1 unit per 50 videos).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

LONG_SECONDS = 181          # Shorts can be up to 3 minutes; anything longer is a long video
MAX_AGE = timedelta(days=7)
MAX_SCAN = 1000             # uploads read at most per refresh

STOP = {
    "a", "an", "the", "in", "on", "of", "for", "to", "and", "or", "is", "are", "with", "by", "vs", "kya", "hai",
    "hain", "me", "mein", "ka", "ki", "ke", "se", "ko", "aur", "hindi", "english", "tutorial", "explained",
    "complete", "course", "full", "part", "video", "shorts", "short", "minute", "minutes", "1", "how", "what",
    "why", "when", "use", "using", "learn", "beginners", "beginner", "step", "guide", "questions",
    "question", "answers", "tips", "trick", "tricks", "best", "new", "your", "you", "this", "that", "sab",
    "galat", "bolte", "samjho", "seekho", "ek", "do", "kaise", "kab", "kyun", "ye", "yeh", "wo", "vo",
}

# A long video is "about the same thing" only when it shares one of these with the Short. Any
# other shared word is chance: "database", "connect" or "top" once made an unrelated video
# "the full video". A new topic needs its word here to be linked that way.
TOPIC_WORDS = set("""
upi atm payment payments fraud otp deepfake whatsapp instagram youtube maps netflix swiggy zomato uber ola
internet website dns cables wifi wi-fi 5g phone phones charging gps aadhaar fastag irctc tatkal digilocker
excel resume career careers jobs
llm llms chatgpt claude gemini copilot cursor mcp rag ollama agent agents n8n
docker kubernetes devops git github azure aws caching
linq iqueryable ienumerable groupby async await asynchronous events delegates jwt solid liskov repository
middleware dapper pagination deadlock partition pivot recursion tuples indexes encapsulation abstraction
inheritance versioning aspire
""".split())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _seconds(iso: str) -> int:
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def words(text: str) -> set[str]:
    raw = re.findall(r"[a-z0-9#+.]+", (text or "").lower().replace("c sharp", "c#"))
    out = {w.strip(".") for w in raw}
    if "dotnet" in out:
        out.add(".net")
    return {w for w in out if w and w not in STOP and not w.isdigit() or w in {"c#", ".net"}} - {""}


def fetch(youtube: Any) -> list[dict]:
    """[{id, title, views, published_at, seconds}] for your public videos longer than 3 minutes."""
    return [{k: v[k] for k in ("id", "title", "views", "published_at", "seconds")}
            for v in fetch_all(youtube) if v["seconds"] >= LONG_SECONDS and v["privacy"] == "public"]


def fetch_all(youtube: Any) -> list[dict]:
    """Every upload, Shorts and long, public or not: [{id, title, views, published_at, seconds,
    privacy}], most viewed first. The board's All videos tab lists these."""
    ch = youtube.channels().list(part="contentDetails", mine=True).execute()
    items = ch.get("items") or []
    if not items:
        raise RuntimeError("The YouTube key isn't linked to a channel.")
    uploads = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids: list[str] = []
    token = None
    while len(ids) < MAX_SCAN:
        res = youtube.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50,
                                           pageToken=token).execute()
        ids += [i["contentDetails"]["videoId"] for i in res.get("items", [])]
        token = res.get("nextPageToken")
        if not token:
            break
    out = []
    for i in range(0, len(ids), 50):
        res = youtube.videos().list(part="snippet,contentDetails,statistics,status", id=",".join(ids[i:i + 50])).execute()
        for v in res.get("items", []):
            secs = _seconds((v.get("contentDetails") or {}).get("duration", ""))
            out.append({
                "id": v["id"],
                "title": (v.get("snippet") or {}).get("title", ""),
                "views": int((v.get("statistics") or {}).get("viewCount", 0) or 0),
                "published_at": (v.get("snippet") or {}).get("publishedAt", ""),
                "seconds": secs,
                "privacy": (v.get("status") or {}).get("privacyStatus", ""),
            })
    out.sort(key=lambda v: v["views"], reverse=True)
    return out


def load(cache: Path, youtube: Any = None, *, refresh: bool = False) -> list[dict]:
    """The cached list, refreshed when it is older than a week (needs a YouTube client)."""
    saved: dict = {}
    try:
        saved = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    fresh = False
    try:
        fresh = _now() - datetime.fromisoformat(saved["updated_at"].replace("Z", "+00:00")) < MAX_AGE
    except (KeyError, ValueError, AttributeError):
        pass
    if (refresh or not fresh) and youtube is not None:
        try:
            uploads = fetch_all(youtube)
            videos = [{k: v[k] for k in ("id", "title", "views", "published_at", "seconds")}
                      for v in uploads if v["seconds"] >= LONG_SECONDS and v["privacy"] == "public"]
            cache.parent.mkdir(parents=True, exist_ok=True)
            # "uploads": every video on the channel, for the board's All videos tab (same calls, no extra cost).
            cache.write_text(json.dumps({"updated_at": _now().isoformat(timespec="seconds").replace("+00:00", "Z"),
                                         "videos": videos, "uploads": uploads}, indent=2, ensure_ascii=False) + "\n",
                             encoding="utf-8")
            return videos
        except Exception as exc:  # noqa: BLE001 - an old list is better than none
            print(f"[long videos] refresh skipped: {str(exc)[:120]}")
    return list(saved.get("videos") or [])


def pick(text: str, videos: list[dict], *, fallback_to_top: bool = True) -> tuple[dict | None, str]:
    """(video, why): the long video whose title shares the most topic words with `text`
    (ties go to the one with more views). "related" needs a shared TOPIC_WORDS word; without
    one it is the most viewed video, and callers don't call it the full video."""
    want = words(text)
    best, best_score = None, 0.0
    for v in videos:
        have = words(v.get("title", ""))
        shared = want & have
        if not shared & TOPIC_WORDS:
            continue
        # A rare, specific word (linq, iqueryable) counts more than a broad one (c#, ai).
        score = sum(0.5 if w in {"c#", ".net", "ai", "sql", "api", "code"} else 1.0 for w in shared)
        if score > best_score or (score == best_score and best and v.get("views", 0) > best.get("views", 0)):
            best, best_score = v, score
    if best:
        return best, "related"
    if fallback_to_top and videos:
        return videos[0], "most viewed"
    return None, "none"


def url(video_id: str) -> str:
    return f"https://youtu.be/{video_id}"


def description_with_link(description: str, video: dict, language: str = "hinglish", *, related: bool = True) -> str:
    """Puts the long video's link on the first line of the description (once). related=False:
    it is the most viewed video, not one on this topic, so it isn't called the full video."""
    link = url(video["id"])
    if link in (description or ""):
        return description
    if related:
        lead = "Poori video yahan dekho" if language == "hinglish" else "Watch the full video"
    else:
        lead = "Aur seekhna hai? Yeh dekho" if language == "hinglish" else "Learn more"
    return f"▶ {lead}: {link}\n{video.get('title', '')}\n\n{description or ''}".strip()
