"""Channel snapshot for the board: data/channel.json.

Read-only. Collects the channel's public numbers (name, picture,
subscribers, total views, video count), its 12 newest uploads with views,
likes and comments, and, when the analytics permission is there, the last
28 days (views, watch hours, subscribers gained) plus each recent upload's
average % watched. The board's Channel tab reads the file through the
GitHub API, so it needs no YouTube key of its own.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

RECENT = 12


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _thumb(snippet: dict) -> str | None:
    thumbs = snippet.get("thumbnails") or {}
    for size in ("medium", "high", "default"):
        if thumbs.get(size, {}).get("url"):
            return thumbs[size]["url"]
    return None


def fetch(youtube: Any = None, analytics: Any = None) -> dict:
    from engine import channel_report
    from engine import youtube_uploader as yt

    youtube = youtube or yt.youtube_client()
    ch = youtube.channels().list(part="snippet,statistics,contentDetails", mine=True).execute()
    items = ch.get("items") or []
    if not items:
        raise RuntimeError("The YouTube key isn't linked to a channel.")
    c = items[0]
    sn, st = c.get("snippet", {}), c.get("statistics", {})
    uploads = (c.get("contentDetails", {}).get("relatedPlaylists") or {}).get("uploads")
    out: dict[str, Any] = {
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "channel": {
            "id": c.get("id"),
            "title": sn.get("title"),
            "handle": sn.get("customUrl"),
            "thumbnail": _thumb(sn),
            "subscribers": None if st.get("hiddenSubscriberCount") else _int(st.get("subscriberCount")),
            "views": _int(st.get("viewCount")),
            "videos": _int(st.get("videoCount")),
        },
        "recent": [],
        "last_28_days": None,
        "analytics_note": None,
    }

    ids: list[str] = []
    if uploads:
        pl = youtube.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=RECENT).execute()
        ids = [i["contentDetails"]["videoId"] for i in pl.get("items", [])]
    if ids:
        vids = youtube.videos().list(part="snippet,statistics,contentDetails,status", id=",".join(ids)).execute()
        by_id = {v["id"]: v for v in vids.get("items", [])}
        for vid in ids:
            v = by_id.get(vid)
            if not v:
                continue
            s, stats = v.get("snippet", {}), v.get("statistics", {})
            out["recent"].append({
                "id": vid,
                "title": s.get("title"),
                "published_at": s.get("publishedAt"),
                "thumbnail": _thumb(s),
                "privacy": (v.get("status") or {}).get("privacyStatus"),
                "duration": (v.get("contentDetails") or {}).get("duration"),
                "views": _int(stats.get("viewCount")) or 0,
                "likes": _int(stats.get("likeCount")) or 0,
                "comments": _int(stats.get("commentCount")) or 0,
                "avg_pct": None,
            })

    try:
        analytics = analytics or channel_report.analytics_client()
        end = date.today() - timedelta(days=channel_report.LAG_DAYS)
        start = end - timedelta(days=27)
        rows = channel_report._query(
            analytics, startDate=start.isoformat(), endDate=end.isoformat(),
            metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost",
        )
        if rows:
            r = rows[0]
            out["last_28_days"] = {
                "start": start.isoformat(), "end": end.isoformat(),
                "views": _int(r.get("views")) or 0,
                "watch_hours": round(float(r.get("estimatedMinutesWatched") or 0) / 60, 1),
                "subscribers": (_int(r.get("subscribersGained")) or 0) - (_int(r.get("subscribersLost")) or 0),
            }
        if ids:
            per = channel_report._query(
                analytics, startDate="2020-01-01", endDate=end.isoformat(),
                metrics="averageViewPercentage", dimensions="video",
                filters="video==" + ",".join(ids), maxResults=50, sort="-averageViewPercentage",
            )
            pct = {row["video"]: round(float(row["averageViewPercentage"]), 1) for row in per}
            for v in out["recent"]:
                v["avg_pct"] = pct.get(v["id"])
    except channel_report.MissingPermission:
        out["analytics_note"] = "YouTube Analytics isn't available to this key, so watch time and % watched are missing."
    except Exception as exc:  # noqa: BLE001
        out["analytics_note"] = f"YouTube Analytics didn't answer: {str(exc)[:160]}"
    return out


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
