"""The first comment under a new video: a link to a related long video of your
own and a short question for viewers. No AI call.

- Posted only once the video is public (YouTube doesn't take comments on
  private or scheduled videos), so it runs right after an upload that goes
  public at once, after Approve, and in the evening sweep for scheduled ones.
- Links only to videos from your own uploads list (engine/long_videos.py).
- Needs the youtube.force-ssl permission. A token minted before this change
  doesn't have it: the record then says "needs_permission" until you run
  scripts/youtube_oauth_setup.py again and update YOUTUBE_REFRESH_TOKEN.
- YouTube's API can't pin a comment. Pin it by hand in YouTube Studio if you want.
"""

from __future__ import annotations

import zlib
from datetime import datetime, timedelta, timezone
from typing import Any

from engine import long_videos

QUESTIONS = {
    "hinglish": [
        "Aapse interview mein yeh question pucha gaya hai kabhi? Comment mein batao 👇",
        "Aap isse kahan use karte ho? Apna example comment mein likho 👇",
        "Is topic par aapka sabse bada doubt kya hai? Neeche likho, agli video usi par 👇",
        "Aapka answer kya hota? Comment mein likho, phir video se match karo 👇",
    ],
    "english": [
        "Have you been asked this in an interview? Tell me in the comments 👇",
        "Where do you use this? Share your example below 👇",
        "What's your biggest doubt on this topic? The next video could answer it 👇",
        "What would your answer be? Comment it, then check it against the video 👇",
    ],
}
RETRY_DAYS = 3


def question(record: dict, language: str = "hinglish") -> str:
    qs = QUESTIONS.get(language, QUESTIONS["hinglish"])
    seed = zlib.crc32(str(record.get("video_id") or record.get("title") or "").encode())
    return qs[seed % len(qs)]


def text(record: dict, video: dict, language: str = "hinglish", *, related: bool = True) -> str:
    """related=False: the video is your most viewed one, not about this topic, so it isn't
    called the full video on it."""
    if related:
        lead = "Poori detail wali video yahan dekho" if language == "hinglish" else "Watch the full video on this"
    else:
        lead = ("Aur seekhna hai? Channel ki sabse popular video yahan dekho" if language == "hinglish"
                else "Want to learn more? Here's the channel's most popular video")
    return f"{lead}: {video.get('title', '')}\n{long_videos.url(video['id'])}\n\n{question(record, language)}"


def post(youtube: Any, video_id: str, body: str) -> str:
    res = youtube.commentThreads().insert(part="snippet", body={
        "snippet": {"videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": body}}},
    }).execute()
    return res.get("id", "")


def due(record: dict, now: datetime | None = None) -> bool:
    """True when this record still needs its first comment and can get it now."""
    fc = record.get("first_comment")
    if not isinstance(fc, dict) or fc.get("status") == "posted" or fc.get("status") == "off":
        return False  # no field: uploaded before this feature, left alone
    if record.get("privacy_status") != "public" or not record.get("video_id") or record.get("rejected"):
        return False
    now = now or datetime.now(timezone.utc)
    try:
        since = datetime.fromisoformat(str(record.get("published_at") or record.get("created_at")).replace("Z", "+00:00"))
    except ValueError:
        since = now
    return now - since <= timedelta(days=RETRY_DAYS) and fc.get("attempts", 0) < 3


def post_for(record: dict, youtube: Any, videos: list[dict], language: str = "hinglish",
             *, fallback_to_top: bool = True) -> dict:
    """Posts the first comment for one record and returns its new first_comment field."""
    fc = dict(record.get("first_comment") or {})
    own = {v["id"]: v for v in videos}
    chosen = record.get("long_video") or {}
    video = own.get(chosen.get("id")) if chosen else None
    about = f"{record.get('title', '')} {record.get('topic', '')}"
    # A saved "related" is checked again: records made before the GENERIC words hold wrong ones.
    related = (chosen or {}).get("why", "related") == "related" \
        and long_videos.pick(about, [video] if video else [], fallback_to_top=False)[0] is not None
    if not video or (chosen.get("why", "related") == "related" and not related):
        # Only ever link a video from your own uploads list.
        video, why = long_videos.pick(about, videos, fallback_to_top=fallback_to_top)
        related = why == "related"
    if not video:
        return {**fc, "status": "skipped", "reason": "no long video of yours to link"}
    body = text(record, video, language, related=related)
    try:
        cid = post(youtube, record["video_id"], body)
    except Exception as exc:  # noqa: BLE001
        msg = str(exc)
        if "insufficient" in msg.lower() or "scope" in msg.lower():
            # Not counted as a try: it works once the new permission is granted.
            return {**fc, "status": "needs_permission",
                    "reason": "the YouTube key lacks the youtube.force-ssl permission"}
        return {**fc, "status": "failed", "reason": msg[:160], "attempts": fc.get("attempts", 0) + 1}
    return {"status": "posted", "id": cid, "linked": video["id"], "linked_title": video.get("title", ""),
            "text": body, "at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")}
