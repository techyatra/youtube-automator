"""Viewer comments that still need your reply, each with a drafted answer for you to check.

Run in the evening sweep. Reads the newest comment threads on the channel (one YouTube
unit per 50), keeps top-level comments from viewers that you haven't answered yet, and
asks Gemini once for a short, friendly Hinglish reply to each. The result goes to
data/comments.json. Nothing is posted: a reply goes out only when you send it yourself
(YouTube Studio, or a later board button you approve).

Why: comments were 6 in 90 days. A reply within a day brings the viewer back and tells
YouTube the video starts conversations.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

MAX_AGE_DAYS = 14   # older unanswered comments are left out
MAX_ITEMS = 20      # at most this many drafts in one run

PROMPT = """You reply to viewer comments on the YouTube channel "{channel}" (simple Hinglish tech
videos: AI tools, tech explained, DevOps). For each comment write one reply in the same
language the viewer used (Hinglish in Roman letters if they wrote Hinglish), 1 or 2 short
sentences, warm and specific to what they said. Answer their question if there is one, in
simple words, and only with facts you are sure of; if unsure, say you'll cover it in a video.
If they suggest a topic, thank them and say you'll add it to the list. No links, no emoji
beyond one at most, no "subscribe" request, never promise a date.

Comments:
{items}

Reply as JSON: {{"replies": [{{"id": "<comment id>", "reply": "..."}}]}}
"""


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))


def fetch_unanswered(youtube: Any, channel_id: str, now: datetime | None = None,
                     pages: int = 2) -> list[dict]:
    """Top-level viewer comments from the last MAX_AGE_DAYS with no reply from the channel."""
    now = now or datetime.now(timezone.utc)
    out: list[dict] = []
    token = None
    for _ in range(pages):
        res = youtube.commentThreads().list(
            part="snippet,replies", allThreadsRelatedToChannelId=channel_id,
            maxResults=50, order="time", textFormat="plainText", pageToken=token,
        ).execute()
        for item in res.get("items", []):
            top = item["snippet"]["topLevelComment"]
            sn = top["snippet"]
            author = (sn.get("authorChannelId") or {}).get("value")
            if author == channel_id:
                continue  # your own comment (the first comment, for one)
            if now - _parse(sn["publishedAt"]) > timedelta(days=MAX_AGE_DAYS):
                return out  # newest first: the rest are older
            replies = (item.get("replies") or {}).get("comments", [])
            if any((r["snippet"].get("authorChannelId") or {}).get("value") == channel_id for r in replies):
                continue  # already answered
            # No viewer names: the repo is public, and the reply doesn't need one.
            out.append({"id": top["id"], "video_id": sn.get("videoId") or item["snippet"].get("videoId"),
                        "text": sn.get("textOriginal") or sn.get("textDisplay", ""),
                        "at": sn["publishedAt"], "likes": sn.get("likeCount", 0)})
        token = res.get("nextPageToken")
        if not token:
            break
    return out


def draft(items: list[dict], titles: dict[str, str], generate_json, channel: str = "Tech Yatra") -> dict[str, str]:
    """{comment id: drafted reply}. One Gemini call for all of them; {} if it fails."""
    if not items:
        return {}
    listed = "\n".join(
        f'- id {c["id"]} on "{titles.get(c["video_id"], "a video")}": {json.dumps(c["text"][:400], ensure_ascii=False)}'
        for c in items)
    try:
        data = generate_json(PROMPT.format(channel=channel, items=listed), required_fields=("replies",))
    except Exception as exc:  # noqa: BLE001 - drafts are optional; the list is still useful
        print(f"[comments] drafts skipped: {exc}")
        return {}
    return {str(r.get("id")): str(r.get("reply", "")).strip()
            for r in data.get("replies", []) if isinstance(r, dict) and r.get("reply")}


def refresh(youtube: Any, channel_id: str, titles: dict[str, str], generate_json, path: Path,
            now: datetime | None = None) -> dict:
    """Writes path (data/comments.json) and returns what it wrote. Drafts already made for a
    comment are kept, so each comment costs one Gemini line once."""
    now = now or datetime.now(timezone.utc)
    old = {}
    if path.exists():
        try:
            old = {c["id"]: c for c in json.loads(path.read_text(encoding="utf-8")).get("items", [])}
        except (ValueError, KeyError):
            old = {}
    items = fetch_unanswered(youtube, channel_id, now)[:MAX_ITEMS]
    need = [c for c in items if not (old.get(c["id"]) or {}).get("draft")]
    drafts = draft(need, titles, generate_json)
    for c in items:
        c["video_title"] = titles.get(c["video_id"], "")
        c["draft"] = drafts.get(c["id"]) or (old.get(c["id"]) or {}).get("draft", "")
    result = {"updated_at": now.isoformat(timespec="seconds").replace("+00:00", "Z"),
              "about": "Viewer comments without your reply yet, newest first, each with a draft. Nothing is posted.",
              "items": items}
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result
