"""Deeper channel analysis for growth planning: data/insights.json.

Read-only. Pulls from the YouTube Analytics and Data APIs:
- subscribers and views by month for the last 12 months, and by day for 90
- Shorts vs long videos vs live (views, watch time, subscribers, % watched)
- the videos that brought the most subscribers and views (last 365 days)
- traffic sources and the YouTube search terms people used (last 90 days)
- how many Shorts and long videos were published each month
Each part is optional: one that YouTube refuses is noted and skipped.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any


def _iso_secs(d: str | None) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def by_month(day_rows: list[dict]) -> list[dict]:
    """Adds daily rows up into one row per month ("YYYY-MM"), oldest first."""
    months: dict[str, dict] = {}
    for r in day_rows:
        key = str(r.get("day", ""))[:7]
        if len(key) != 7:
            continue
        m = months.setdefault(key, {"month": key, "views": 0, "estimatedMinutesWatched": 0,
                                    "subscribersGained": 0, "subscribersLost": 0})
        for f in ("views", "estimatedMinutesWatched", "subscribersGained", "subscribersLost"):
            m[f] += int(r.get(f) or 0)
    return [months[k] for k in sorted(months)]


def fetch(youtube: Any = None, analytics: Any = None, today: date | None = None,
          series_arms: dict[str, list[str]] | None = None) -> dict:
    from engine import channel_report as cr
    from engine import youtube_uploader as yt

    youtube = youtube or yt.youtube_client()
    analytics = analytics or cr.analytics_client()
    today = today or date.today()
    end = today - timedelta(days=cr.LAG_DAYS)
    d90 = (end - timedelta(days=89)).isoformat()
    d365 = (end - timedelta(days=364)).isoformat()
    e = end.isoformat()
    out: dict[str, Any] = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "end": e, "notes": []}

    def q(name: str, **kw: Any) -> list[dict]:
        try:
            return cr._query(analytics, endDate=kw.pop("endDate", e), **kw)
        except Exception as exc:  # noqa: BLE001
            out["notes"].append(f"{name}: {str(exc)[:200]}")
            return []

    # Monthly totals are added up from daily rows: YouTube refuses the "month" dimension
    # for this channel with a 400, while daily reports with the same metrics work.
    month_end = end.replace(day=1) - timedelta(days=1)
    month_start = (month_end.replace(day=1) - timedelta(days=330)).replace(day=1)
    out["by_month"] = by_month(q("by_month", startDate=month_start.isoformat(), endDate=month_end.isoformat(),
                                 metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost",
                                 dimensions="day", sort="day"))
    out["by_day_90"] = q("by_day_90", startDate=d90, metrics="views,subscribersGained,subscribersLost", dimensions="day", sort="day")
    out["by_type_90"] = q("by_type_90", startDate=d90, dimensions="creatorContentType",
                          metrics="views,estimatedMinutesWatched,subscribersGained,averageViewPercentage,averageViewDuration")
    out["by_type_365"] = q("by_type_365", startDate=d365, dimensions="creatorContentType",
                           metrics="views,estimatedMinutesWatched,subscribersGained,averageViewPercentage,averageViewDuration")
    top_subs = q("top_subs", startDate=d365, dimensions="video", sort="-subscribersGained", maxResults=25,
                 metrics="views,subscribersGained,averageViewPercentage,averageViewDuration,likes,shares")
    top_views = q("top_views", startDate=d365, dimensions="video", sort="-views", maxResults=25,
                  metrics="views,subscribersGained,averageViewPercentage,averageViewDuration,likes,shares")
    out["traffic_90"] = q("traffic_90", startDate=d90, dimensions="insightTrafficSourceType", metrics="views,estimatedMinutesWatched", sort="-views")
    out["search_terms_90"] = q("search_terms_90", startDate=d90, dimensions="insightTrafficSourceDetail",
                               filters="insightTrafficSourceType==YT_SEARCH", metrics="views", sort="-views", maxResults=25)
    out["countries_90"] = q("countries_90", startDate=d90, dimensions="country", metrics="views,subscribersGained", sort="-views", maxResults=8)
    out["age_gender_90"] = q("age_gender_90", startDate=d90, dimensions="ageGroup,gender", metrics="viewerPercentage")

    # The named-series test (engine/series.py): each half's totals since its Shorts went up.
    test: dict[str, dict] = {}
    for arm, ids_ in (series_arms or {}).items():
        if not ids_:
            continue
        rows = q(f"series_test {arm}", startDate=d365, filters="video==" + ",".join(ids_[:200]),
                 metrics="views,subscribersGained,subscribersLost,averageViewPercentage")
        if rows:
            r = rows[0]
            per_1000 = round(1000 * (r.get("subscribersGained") or 0) / r["views"], 2) if r.get("views") else None
            test[arm] = {"videos": len(ids_), **r, "subscribers_per_1000_views": per_1000}
    if test:
        out["series_test"] = test

    # Titles and lengths for the top videos, and the upload history.
    ch = youtube.channels().list(part="contentDetails,statistics", mine=True).execute()["items"][0]
    out["channel_stats"] = ch.get("statistics", {})
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while True:
        pl = youtube.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50, pageToken=token).execute()
        ids += [i["contentDetails"]["videoId"] for i in pl.get("items", [])]
        token = pl.get("nextPageToken")
        if not token or len(ids) >= 500:
            break
    info: dict[str, dict] = {}
    for i in range(0, len(ids), 50):
        vs = youtube.videos().list(part="snippet,contentDetails,statistics,status", id=",".join(ids[i:i + 50])).execute()
        for v in vs.get("items", []):
            secs = _iso_secs(v["contentDetails"].get("duration"))
            info[v["id"]] = {
                "title": v["snippet"]["title"], "published": v["snippet"]["publishedAt"][:10],
                "seconds": secs, "privacy": v["status"].get("privacyStatus"),
                "views": int(v["statistics"].get("viewCount", 0)),
                "lang": v["snippet"].get("defaultAudioLanguage") or v["snippet"].get("defaultLanguage"),
            }
    per_month: dict[str, dict[str, int]] = {}
    for v in info.values():
        if v["privacy"] != "public":
            continue
        m = v["published"][:7]
        kind = "short" if v["seconds"] and v["seconds"] <= 180 else "long"
        per_month.setdefault(m, {"short": 0, "long": 0})[kind] += 1
    out["uploads_per_month"] = dict(sorted(per_month.items()))
    out["public_videos"] = sum(1 for v in info.values() if v["privacy"] == "public")

    def named(rows: list[dict]) -> list[dict]:
        res = []
        for r in rows:
            v = info.get(r.get("video"), {})
            res.append({**r, "title": v.get("title"), "published": v.get("published"), "seconds": v.get("seconds")})
        return res

    out["top_by_subscribers_365"] = named(top_subs)
    out["top_by_views_365"] = named(top_views)
    recent = sorted((v | {"id": k} for k, v in info.items() if v["privacy"] == "public"), key=lambda x: x["published"], reverse=True)[:20]
    out["latest_20"] = recent
    return out


def to_markdown(d: dict) -> str:
    lines = [f"## Channel insights (data to {d['end']})", ""]
    lines.append("### By month")
    lines.append("| Month | Views | Watch hours | Subs + | Subs - |")
    lines.append("|---|---:|---:|---:|---:|")
    for r in d.get("by_month", []):
        lines.append(f"| {r['month']} | {r['views']} | {round(r['estimatedMinutesWatched'] / 60)} | {r['subscribersGained']} | {r['subscribersLost']} |")
    lines += ["", "### Shorts vs long (90 days, then 365)"]
    for key in ("by_type_90", "by_type_365"):
        for r in d.get(key, []):
            lines.append(f"- {key}: {r}")
    if d.get("series_test"):
        lines += ["", "### Series test"] + [f"- {arm}: {r}" for arm, r in d["series_test"].items()]
    lines += ["", "### Uploads per month (public)"] + [f"- {m}: {c}" for m, c in d.get("uploads_per_month", {}).items()]
    lines += ["", "### Top videos by subscribers (365 days)"]
    for r in d.get("top_by_subscribers_365", [])[:15]:
        lines.append(f"- {r.get('subscribersGained')} subs, {r.get('views')} views, {round(r.get('averageViewPercentage') or 0)}% watched, {r.get('seconds')}s, {r.get('published')}: {r.get('title')}")
    lines += ["", "### Top videos by views (365 days)"]
    for r in d.get("top_by_views_365", [])[:15]:
        lines.append(f"- {r.get('views')} views, {r.get('subscribersGained')} subs, {round(r.get('averageViewPercentage') or 0)}% watched, {r.get('seconds')}s, {r.get('published')}: {r.get('title')}")
    lines += ["", "### Traffic (90 days)"] + [f"- {r}" for r in d.get("traffic_90", [])]
    lines += ["", "### Search terms (90 days)"] + [f"- {r}" for r in d.get("search_terms_90", [])]
    lines += ["", "### Countries (90 days)"] + [f"- {r}" for r in d.get("countries_90", [])]
    lines += ["", "### Age and gender (90 days)"] + [f"- {r}" for r in d.get("age_gender_90", [])]
    lines += ["", "### Latest 20 public uploads"] + [f"- {v['published']} {v['seconds']}s {v['views']} views: {v['title']}" for v in d.get("latest_20", [])]
    if d.get("notes"):
        lines += ["", "### Notes"] + [f"- {n}" for n in d["notes"]]
    return "\n".join(lines)
