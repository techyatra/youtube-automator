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


def rounding_step(public: int | None) -> int:
    """How much YouTube's public count is rounded down by.

    Since 2019 the Data API shows only the first 3 digits of any count of 1,000
    or more (3,828 comes back as 3,820, 12,345 as 12,300).
    """
    if public is None or public < 1000:
        return 1
    return 10 ** (len(str(public)) - 3)


def exact_subscribers(public: int | None, lifetime_net: int | None) -> int | None:
    """The exact count, from Analytics' all-time gained minus lost, when it fits.

    The true count lies between the public (rounded down) number and the next
    step. Analytics' all-time net is used only when it falls inside that range;
    otherwise (Analytics behind, or old spam removals that it never counted as
    lost) None is returned and the board shows the rounded number as it is.
    """
    if public is None or lifetime_net is None:
        return None
    step = rounding_step(public)
    if step == 1:
        return public
    return lifetime_net if public <= lifetime_net < public + step else None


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
        "subscribers_exact": None,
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
        e = end.isoformat()

        def q(**kw: Any) -> list[dict]:
            return channel_report._query(analytics, endDate=e, **kw)

        periods = {}
        for days in (7, 28, 90):
            start = (end - timedelta(days=days - 1)).isoformat()
            rows = q(startDate=start, metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost,"
                     "averageViewDuration,averageViewPercentage,likes,shares,comments")
            r = rows[0] if rows else {}
            periods[str(days)] = {
                "start": start, "end": e,
                "views": _int(r.get("views")) or 0,
                "watch_hours": round(float(r.get("estimatedMinutesWatched") or 0) / 60, 1),
                "subs_gained": _int(r.get("subscribersGained")) or 0,
                "subs_lost": _int(r.get("subscribersLost")) or 0,
                "avg_view_seconds": _int(r.get("averageViewDuration")) or 0,
                "avg_pct": round(float(r.get("averageViewPercentage") or 0), 1),
                "likes": _int(r.get("likes")) or 0, "shares": _int(r.get("shares")) or 0, "comments": _int(r.get("comments")) or 0,
            }
        out["periods"] = periods
        # All-time gained minus lost, up to today (Analytics fills the last 2 to 3 days late).
        born = (sn.get("publishedAt") or "2005-04-23")[:10]
        try:
            life = channel_report._query(analytics, startDate=born, endDate=date.today().isoformat(),
                                         metrics="subscribersGained,subscribersLost")
        except Exception as exc:  # noqa: BLE001
            out.setdefault("analytics_parts_missing", []).append(str(exc)[:120])
            life = []
        lr = life[0] if life else {}
        net = (_int(lr.get("subscribersGained")) or 0) - (_int(lr.get("subscribersLost")) or 0) if life else None
        public = out["channel"]["subscribers"]
        out["subscribers_exact"] = {
            "count": exact_subscribers(public, net),
            "analytics_net": net,
            "public_rounded": public,
            "step": rounding_step(public),
        }
        p28 = periods["28"]
        out["last_28_days"] = {"start": p28["start"], "end": e, "views": p28["views"], "watch_hours": p28["watch_hours"],
                               "subscribers": p28["subs_gained"] - p28["subs_lost"]}
        s28 = (end - timedelta(days=27)).isoformat()
        s90 = (end - timedelta(days=89)).isoformat()

        def soft(fn):
            try:
                return fn()
            except Exception as exc:  # noqa: BLE001
                out.setdefault("analytics_parts_missing", []).append(str(exc)[:120])
                return []

        names = {"shorts": "Shorts", "videoOnDemand": "Long videos", "liveStream": "Live", "story": "Stories"}
        out["by_type_28"] = [
            {"type": names.get(r["creatorContentType"], r["creatorContentType"]), "views": _int(r.get("views")) or 0,
             "subs": _int(r.get("subscribersGained")) or 0, "avg_pct": round(float(r.get("averageViewPercentage") or 0), 1)}
            for r in soft(lambda: q(startDate=s28, dimensions="creatorContentType",
                                    metrics="views,subscribersGained,averageViewPercentage"))
            if r.get("creatorContentType") in names
        ]
        traffic = soft(lambda: q(startDate=s28, dimensions="insightTrafficSourceType", metrics="views", sort="-views"))
        total = sum(_int(t.get("views")) or 0 for t in traffic) or 1
        out["traffic_28"] = [
            {"source": channel_report.TRAFFIC_NAMES.get(t["insightTrafficSourceType"], t["insightTrafficSourceType"].replace("_", " ").title()),
             "share": round((_int(t.get("views")) or 0) / total * 100)}
            for t in traffic[:6]
        ]
        out["search_28"] = [
            {"term": t["insightTrafficSourceDetail"], "views": _int(t.get("views")) or 0}
            for t in soft(lambda: q(startDate=s28, dimensions="insightTrafficSourceDetail",
                                    filters="insightTrafficSourceType==YT_SEARCH", metrics="views", sort="-views", maxResults=10))
        ]
        out["countries_28"] = [
            {"country": c["country"], "views": _int(c.get("views")) or 0}
            for c in soft(lambda: q(startDate=s28, dimensions="country", metrics="views", sort="-views", maxResults=5))
        ]
        out["audience_90"] = sorted(
            [{"group": f'{a["ageGroup"].replace("age", "")} {a["gender"].lower()}', "share": round(float(a["viewerPercentage"]), 1)}
             for a in soft(lambda: q(startDate=s90, dimensions="ageGroup,gender", metrics="viewerPercentage"))],
            key=lambda x: x["share"], reverse=True,
        )[:6]
        out["subs_daily_90"] = [
            {"day": r["day"], "net": (_int(r.get("subscribersGained")) or 0) - (_int(r.get("subscribersLost")) or 0), "views": _int(r.get("views")) or 0}
            for r in soft(lambda: q(startDate=s90, dimensions="day", metrics="views,subscribersGained,subscribersLost", sort="day"))
        ]
        if ids:
            per = soft(lambda: q(startDate="2020-01-01", metrics="averageViewPercentage", dimensions="video",
                                 filters="video==" + ",".join(ids), maxResults=50, sort="-averageViewPercentage"))
            pct = {row["video"]: round(float(row["averageViewPercentage"]), 1) for row in per}
            for v in out["recent"]:
                v["avg_pct"] = pct.get(v["id"])
    except channel_report.MissingPermission as exc:
        out["analytics_note"] = f"YouTube Analytics isn't available to this key: {exc}"[:200]
    except Exception as exc:  # noqa: BLE001
        out["analytics_note"] = f"YouTube Analytics didn't answer: {str(exc)[:160]}"
    return out


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
