"""The first comment under a new video: the video's own A-or-B question for viewers,
a link to the playlist it was added to, and a related long video of yours when one
fits. No AI call.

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

from datetime import datetime, timedelta, timezone
from typing import Any

from engine import long_videos

# Used only when a record has no question of its own ("comment_question", the script's
# A-or-B outro, saved since Jan 2027). One pair per area, about the viewer, never an interview.
QUESTIONS = {
    "hinglish": {
        "explained": "Aapne yeh pehle se jaana tha ya aaj pata chala? Comment mein batao 👇",
        "ai_tools": "Aap yeh tool use karte ho ya abhi tak nahi? Comment mein batao 👇",
        "ai_everyday": "Aap AI roz use karte ho ya kabhi kabhi? Comment mein batao 👇",
        "ai": "Aap yeh khud try karoge ya pehle aur samajhna hai? Comment mein batao 👇",
        "devops": "Aapki team mein yeh use hota hai ya nahi? Comment mein batao 👇",
        "": "Yeh aapke kaam ka tha ya nahi? Comment mein batao 👇",
    },
    "english": {
        "explained": "Did you know this already, or is it new to you? Tell me in the comments 👇",
        "ai_tools": "Do you use this tool yet, or not? Tell me in the comments 👇",
        "ai_everyday": "Do you use AI daily or only sometimes? Tell me in the comments 👇",
        "ai": "Will you try this yourself, or want more first? Tell me in the comments 👇",
        "devops": "Does your team use this or not? Tell me in the comments 👇",
        "": "Was this useful to you or not? Tell me in the comments 👇",
    },
}
ASK = {"hinglish": "Comment mein batao 👇", "english": "Tell me in the comments 👇"}
RETRY_DAYS = 3


def question(record: dict, language: str = "hinglish") -> str:
    """The video's own question (the A-or-B outro the narrator also says), else one for its area."""
    lang = language if language in QUESTIONS else "hinglish"
    own = " ".join(str(record.get("comment_question") or "").split())
    if own:
        return own if "👇" in own or "comment" in own.lower() else f"{own} {ASK[lang]}"
    qs = QUESTIONS[lang]
    return qs.get(str(record.get("subject") or ""), qs[""])


def playlist_url(playlist_id: str) -> str:
    return f"https://www.youtube.com/playlist?list={playlist_id}"


def text(record: dict, video: dict | None, language: str = "hinglish") -> str:
    """The question first (it is what gets comments), then the matching playlist, then a
    long video only when it is about this topic. Never the channel's most popular video:
    a 2023 JWT tutorial under an AI Short read as off-topic."""
    hin = language != "english"
    lines = [question(record, language)]
    pl = record.get("playlist") or {}
    if pl.get("status") == "added" and pl.get("playlist_id"):
        lead = "Is topic ki aur videos" if hin else "More on this topic"
        lines += ["", f"{lead}: {pl.get('playlist', '').replace(' (Shorts)', '')}", playlist_url(pl["playlist_id"])]
    if video:
        lead = "Poori detail wali video" if hin else "The full video on this"
        lines += ["", f"{lead}: {video.get('title', '')}", long_videos.url(video["id"])]
    return "\n".join(lines)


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
             *, fallback_to_top: bool = False) -> dict:
    """Posts the first comment for one record and returns its new first_comment field.
    fallback_to_top is kept for old callers and ignored: an unrelated video is never linked."""
    fc = dict(record.get("first_comment") or {})
    own = {v["id"]: v for v in videos}
    chosen = record.get("long_video") or {}
    about = f"{record.get('title', '')} {record.get('topic', '')}"
    video = own.get(chosen.get("id")) if chosen.get("why", "related") == "related" else None
    # A saved "related" is checked again: records made before the GENERIC words hold wrong ones.
    if video and long_videos.pick(about, [video], fallback_to_top=False)[0] is None:
        video = None
    if not video:
        # Only ever link a video from your own uploads list, and only a related one.
        video, _why = long_videos.pick(about, videos, fallback_to_top=False)
    body = text(record, video, language)
    try:
        cid = post(youtube, record["video_id"], body)
    except Exception as exc:  # noqa: BLE001
        msg = str(exc)
        if "insufficient" in msg.lower() or "scope" in msg.lower():
            # Not counted as a try: it works once the new permission is granted.
            return {**fc, "status": "needs_permission",
                    "reason": "the YouTube key lacks the youtube.force-ssl permission"}
        return {**fc, "status": "failed", "reason": msg[:160], "attempts": fc.get("attempts", 0) + 1}
    pl = record.get("playlist") or {}
    return {"status": "posted", "id": cid, "linked": video["id"] if video else None,
            "linked_title": video.get("title", "") if video else "",
            "playlist_id": pl.get("playlist_id") if pl.get("status") == "added" else None,
            "text": body, "at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")}
