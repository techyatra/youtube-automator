"""Weekly channel report from the YouTube Analytics API (read-only).

What it answers each week, for the Shorts this pipeline uploaded:
- How each Short did: views, average % watched, watch time, likes, shares,
  subscribers gained. "% watched" is the clearest sign of whether people
  stayed or swiped away.
- The channel as a whole: this week against last week.
- Who watches: age and gender split, top countries.
- How people found the Shorts: traffic sources (Shorts feed, search, ...).
- Which publish time works: median views at 48h+ per publish hour (IST),
  once each hour has at least two Shorts.
- Two or three concrete changes to try next week, written by Gemini from
  the numbers above (skipped if Gemini is unavailable).

Needs the extra read-only permission
`https://www.googleapis.com/auth/yt-analytics.readonly` on the refresh token
and the "YouTube Analytics API" enabled in the Google Cloud project. If the
permission is missing the report says so instead of failing.

YouTube Analytics data runs about 2-3 days behind, so the report covers the
seven days ending three days ago.
"""

from __future__ import annotations

import statistics
from datetime import date, datetime, timedelta, timezone
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))
LAG_DAYS = 3

VIDEO_METRICS = (
    "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,"
    "likes,comments,shares,subscribersGained"
)
CHANNEL_METRICS = "views,estimatedMinutesWatched,subscribersGained,subscribersLost"

TRAFFIC_NAMES = {
    "SHORTS": "Shorts feed",
    "YT_SEARCH": "YouTube search",
    "SUBSCRIBER": "Subscriptions",
    "BROWSE": "Home and browse",
    "RELATED_VIDEO": "Suggested videos",
    "EXT_URL": "Outside YouTube",
    "YT_CHANNEL": "Your channel page",
    "NOTIFICATION": "Notifications",
    "PLAYLIST": "Playlists",
    "HASHTAGS": "Hashtag pages",
    "NO_LINK_OTHER": "Direct or unknown",
    "YT_OTHER_PAGE": "Other YouTube pages",
}


class MissingPermission(RuntimeError):
    """The refresh token was minted without the analytics read permission."""


# --------------------------------------------------------------------- fetch
def analytics_client() -> Any:
    from googleapiclient.discovery import build

    from engine.youtube_uploader import credentials_from_env

    return build("youtubeAnalytics", "v2", credentials=credentials_from_env(), cache_discovery=False)


def _rows(resp: dict) -> list[dict]:
    names = [h["name"] for h in resp.get("columnHeaders", [])]
    return [dict(zip(names, row)) for row in resp.get("rows", []) or []]


def _query(client: Any, **kw: Any) -> list[dict]:
    from googleapiclient.errors import HttpError

    try:
        return _rows(client.reports().query(ids="channel==MINE", **kw).execute())
    except HttpError as exc:
        status = getattr(exc.resp, "status", None)
        text = str(exc)
        if status == 403 and "accessNotConfigured" in text:
            raise MissingPermission(
                "YouTube Analytics API is turned off in the Google Cloud project. "
                "Enable it under APIs & Services > Library, wait a few minutes and run again."
            ) from exc
        if status in (401, 403) and ("scope" in text.lower() or "insufficient" in text.lower() or "forbidden" in text.lower()):
            raise MissingPermission(text) from exc
        raise


def fetch(video_ids: list[str], *, today: date | None = None, client: Any = None) -> dict:
    """Pulls every number the report needs. Raises MissingPermission."""
    today = today or datetime.now(IST).date()
    end = today - timedelta(days=LAG_DAYS)
    start = end - timedelta(days=6)
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=6)
    month_start = end - timedelta(days=27)
    client = client or analytics_client()
    d = lambda x: x.isoformat()  # noqa: E731

    data: dict[str, Any] = {"start": d(start), "end": d(end)}
    data["week"] = (_query(client, startDate=d(start), endDate=d(end), metrics=CHANNEL_METRICS) or [{}])[0]
    data["prev_week"] = (_query(client, startDate=d(prev_start), endDate=d(prev_end), metrics=CHANNEL_METRICS) or [{}])[0]

    per_video: dict[str, dict] = {}
    for i in range(0, len(video_ids), 200):
        chunk = video_ids[i:i + 200]
        for row in _query(
            client, startDate="2020-01-01", endDate=d(end), metrics=VIDEO_METRICS,
            dimensions="video", filters="video==" + ",".join(chunk), maxResults=200, sort="-views",
        ):
            per_video[row.pop("video")] = row
    data["videos"] = per_video

    data["traffic"] = _query(
        client, startDate=d(month_start), endDate=d(end), metrics="views",
        dimensions="insightTrafficSourceType", sort="-views",
    )
    data["countries"] = _query(
        client, startDate=d(month_start), endDate=d(end), metrics="views",
        dimensions="country", sort="-views", maxResults=5,
    )
    data["audience"] = _query(
        client, startDate=d(month_start), endDate=d(end), metrics="viewerPercentage",
        dimensions="ageGroup,gender",
    )
    return data


# ------------------------------------------------------------------- analyse
def _ist_hour(iso_text: str) -> int:
    return datetime.fromisoformat(iso_text.replace("Z", "+00:00")).astimezone(IST).hour


def publish_time_table(records: list[dict], analytics_videos: dict, now: datetime) -> list[dict]:
    """Median views per IST publish hour, for Shorts public for 48h or more."""
    by_hour: dict[int, list[int]] = {}
    for r in records:
        when = r.get("published_at")
        vid = r.get("video_id")
        if not when or not vid or r.get("rejected"):
            continue
        if datetime.fromisoformat(when.replace("Z", "+00:00")) > now - timedelta(hours=48):
            continue
        views = int((analytics_videos.get(vid) or {}).get("views") or (r.get("stats") or {}).get("views") or 0)
        by_hour.setdefault(_ist_hour(when), []).append(views)
    return [
        {"hour": h, "shorts": len(v), "median_views": int(statistics.median(v))}
        for h, v in sorted(by_hour.items())
    ]


MIN_PER_SLOT = 2  # Shorts needed at one publish time before it counts


def best_hour(table: list[dict]) -> dict | None:
    ready = [row for row in table if row["shorts"] >= MIN_PER_SLOT]
    if len(ready) < 2:
        return None
    return max(ready, key=lambda row: row["median_views"])


def _pct(a: float, b: float) -> str:
    if not b:
        return "new" if a else "no change"
    change = (a - b) / b * 100
    return f"{change:+.0f}%"


def _hour_label(h: int) -> str:
    suffix = "AM" if h < 12 else "PM"
    return f"{(h % 12) or 12}:00 {suffix}"


def build(records: list[dict], data: dict, *, now: datetime | None = None) -> dict:
    """Turns raw numbers into the report's rows. Pure: no network."""
    now = now or datetime.now(timezone.utc)
    vids = data.get("videos", {})
    rows = []
    for r in records:
        vid = r.get("video_id")
        if not vid or r.get("rejected") or r.get("dry_run"):
            continue
        a = vids.get(vid) or {}
        # YouTube leaves a Short out (or at 0) until it has watch data: that is "no data", not 0%.
        pct = float(a.get("averageViewPercentage") or 0)
        has_watch = bool(a) and (pct > 0 or int(a.get("averageViewDuration") or 0) > 0)
        rows.append({
            "title": r.get("title") or r.get("topic") or vid,
            "video_id": vid,
            "format": r.get("format"),
            "subject": r.get("subject"),
            "published_at": r.get("published_at"),
            "views": int(a.get("views") or (r.get("stats") or {}).get("views") or 0),
            "avg_pct": round(pct, 1) if has_watch else None,
            "avg_sec": int(a.get("averageViewDuration") or 0),
            "likes": int(a.get("likes") or (r.get("stats") or {}).get("likes") or 0),
            "shares": int(a.get("shares") or 0),
            "subs": int(a.get("subscribersGained") or 0),
        })
    rows.sort(key=lambda x: x["views"], reverse=True)
    week, prev = data.get("week") or {}, data.get("prev_week") or {}
    total_traffic = sum(int(t.get("views") or 0) for t in data.get("traffic", [])) or 1
    table = publish_time_table(records, vids, now)
    return {
        "start": data.get("start"),
        "end": data.get("end"),
        "week": {
            "views": int(week.get("views") or 0),
            "minutes": int(week.get("estimatedMinutesWatched") or 0),
            "subs_net": int(week.get("subscribersGained") or 0) - int(week.get("subscribersLost") or 0),
        },
        "prev_week": {
            "views": int(prev.get("views") or 0),
            "minutes": int(prev.get("estimatedMinutesWatched") or 0),
            "subs_net": int(prev.get("subscribersGained") or 0) - int(prev.get("subscribersLost") or 0),
        },
        "videos": rows,
        "traffic": [
            {"source": TRAFFIC_NAMES.get(t["insightTrafficSourceType"], t["insightTrafficSourceType"].title()),
             "share": round(int(t.get("views") or 0) / total_traffic * 100)}
            for t in data.get("traffic", [])[:5]
        ],
        "countries": [{"country": c["country"], "views": int(c.get("views") or 0)} for c in data.get("countries", [])],
        "audience": sorted(
            [{"group": f'{a["ageGroup"].replace("age", "")} {a["gender"].lower()}', "share": round(float(a["viewerPercentage"]), 1)}
             for a in data.get("audience", [])],
            key=lambda x: x["share"], reverse=True,
        )[:5],
        "publish_times": table,
        "best_hour": best_hour(table),
    }


# ------------------------------------------------------------------- suggest
SUGGEST_PROMPT = """You are the growth adviser for "{channel}", a YouTube Shorts channel
that teaches programming, AI, DevOps and cloud to students and junior developers.
Below are last week's numbers as JSON. "avg_pct" is the average percent of each
Short that people watched; under 60 means many swiped away early. avg_pct null
means YouTube has no watch data for that Short yet: never call it 0% or a drop.
All times are India time (IST), written like "6:00 PM IST". Never write UTC.
{times_rule}

{numbers}

Return JSON {{"summary": "...", "changes": ["...", "...", "..."]}}:
- summary: 2 plain sentences on how the week went, naming the best Short.
- changes: 2 or 3 specific things to try next week, each one sentence, each
  tied to a number above (topic picks, the first 2 seconds, length, publish
  time, format). No generic advice. Do not invent numbers.
"""


def suggest(report: dict, channel: str) -> dict | None:
    import json

    from engine import gemini_client

    slim = {k: report[k] for k in ("week", "prev_week", "traffic", "countries", "audience")}
    slim["videos"] = report["videos"][:10]
    # Only times with 2 or more Shorts can be compared; one video per slot is luck, not a pattern.
    ready = [r for r in report["publish_times"] if r["shorts"] >= MIN_PER_SLOT]
    slim["publish_times_ist"] = [{"goes_public": f"{_hour_label(r['hour'])} IST", "shorts": r["shorts"],
                                  "median_views": r["median_views"]} for r in ready]
    times_rule = (
        "Publish times: only suggest a change if \"publish_times_ist\" has 2 or more rows; it lists only\n"
        "times with at least 2 Shorts each.\n"
        if report.get("best_hour") else
        "Publish times: there isn't enough data to compare times yet. Do not suggest a publish time.\n"
    )
    try:
        out = gemini_client.generate_json(
            SUGGEST_PROMPT.format(channel=channel, numbers=json.dumps(slim, ensure_ascii=False), times_rule=times_rule),
            required_fields=("summary", "changes"),
        )
        return {"summary": str(out["summary"]), "changes": [str(c) for c in out["changes"]][:3]}
    except Exception as exc:  # noqa: BLE001
        print(f"[report] Gemini suggestions skipped: {exc}")
        return None


# ---------------------------------------------------------------- markdown
def to_markdown(report: dict, advice: dict | None) -> str:
    w, p = report["week"], report["prev_week"]
    out = [
        f"**Week {report['start']} to {report['end']}** (YouTube's numbers run about {LAG_DAYS} days behind)",
        "",
    ]
    if advice:
        out += [advice["summary"], "", "**Try next week:**"] + [f"{i}. {c}" for i, c in enumerate(advice["changes"], 1)] + [""]
    out += [
        "### Channel",
        "| | This week | Last week | Change |",
        "|---|---:|---:|---:|",
        f"| Views | {w['views']:,} | {p['views']:,} | {_pct(w['views'], p['views'])} |",
        f"| Minutes watched | {w['minutes']:,} | {p['minutes']:,} | {_pct(w['minutes'], p['minutes'])} |",
        f"| Subscribers (net) | {w['subs_net']:+} | {p['subs_net']:+} | |",
        "",
        "### Each Short (all time)",
    ]
    if report["videos"]:
        out += ["| Short | Views | Watched | Likes | Shares | Subs |", "|---|---:|---:|---:|---:|---:|"]
        for v in report["videos"][:15]:
            pct = f"{v['avg_pct']:.0f}%" if v["avg_pct"] is not None else "no data yet"
            title = v["title"].replace("|", "/")[:60]
            out.append(
                f"| [{title}](https://youtube.com/shorts/{v['video_id']}) | {v['views']:,} | {pct} | {v['likes']} | {v['shares']} | {v['subs']} |"
            )
        out.append("")
        out.append("*Watched* is the average share of the Short people saw. Under 60% means many swiped away early.")
    else:
        out.append("No uploaded Shorts yet.")
    out += ["", "### Publish time (IST)"]
    if report["publish_times"]:
        out += ["| Goes public | Shorts | Median views |", "|---|---:|---:|"]
        out += [f"| {_hour_label(r['hour'])} | {r['shorts']} | {r['median_views']:,} |" for r in report["publish_times"]]
        best = report["best_hour"]
        out.append("")
        out.append(
            f"Best so far: **{_hour_label(best['hour'])}**." if best
            else "Not enough Shorts yet to compare times (needs 2 or more at each time)."
        )
    else:
        out.append("No Short has been public for 48 hours yet.")
    if report["traffic"]:
        out += ["", "### How people found you (last 28 days)"]
        out += [f"- {t['source']}: {t['share']}%" for t in report["traffic"]]
    if report["audience"]:
        out += ["", "### Who watches (last 28 days)"]
        out += [f"- {a['group']}: {a['share']}%" for a in report["audience"]]
    if report["countries"]:
        out += ["", "Top countries: " + ", ".join(f"{c['country']} ({c['views']:,})" for c in report["countries"])]
    return "\n".join(out)


# ------------------------------------------------------------------ sample
def sample_data() -> tuple[list[dict], dict]:
    """Made-up numbers for testing the report without YouTube keys."""
    now = datetime.now(timezone.utc)
    recs, vids = [], {}
    topics = [
        ("Stack vs heap in C#", "story", 18, 1840, 71.2), ("Docker in 60 seconds", "grid", 20, 960, 48.5),
        ("How RAG works", "spotlight", 22, 2310, 77.9), ("Git rebase vs merge", "story", 18, 1210, 63.0),
        ("Kubernetes pods", "grid", 20, 700, 41.3), ("async and await in C#", "story", 22, 1990, 74.4),
    ]
    for i, (t, f, h, views, pct) in enumerate(topics):
        day = (now - timedelta(days=9 - i)).astimezone(IST).replace(hour=h, minute=0, second=0, microsecond=0)
        vid = f"SAMPLE{i:05d}"
        recs.append({"title": t, "topic": t, "format": f, "video_id": vid,
                     "published_at": day.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")})
        vids[vid] = {"views": views, "averageViewPercentage": pct, "averageViewDuration": int(pct * 0.45),
                     "likes": views // 25, "shares": views // 120, "subscribersGained": views // 150}
    data = {
        "start": (now.date() - timedelta(days=9)).isoformat(), "end": (now.date() - timedelta(days=3)).isoformat(),
        "week": {"views": 8410, "estimatedMinutesWatched": 2950, "subscribersGained": 61, "subscribersLost": 4},
        "prev_week": {"views": 5120, "estimatedMinutesWatched": 1720, "subscribersGained": 30, "subscribersLost": 3},
        "videos": vids,
        "traffic": [{"insightTrafficSourceType": "SHORTS", "views": 7300}, {"insightTrafficSourceType": "YT_SEARCH", "views": 640},
                    {"insightTrafficSourceType": "SUBSCRIBER", "views": 310}, {"insightTrafficSourceType": "EXT_URL", "views": 160}],
        "countries": [{"country": "IN", "views": 7100}, {"country": "US", "views": 420}, {"country": "PK", "views": 260}],
        "audience": [{"ageGroup": "age18-24", "gender": "MALE", "viewerPercentage": 52.1},
                     {"ageGroup": "age25-34", "gender": "MALE", "viewerPercentage": 24.4},
                     {"ageGroup": "age18-24", "gender": "FEMALE", "viewerPercentage": 11.8},
                     {"ageGroup": "age25-34", "gender": "FEMALE", "viewerPercentage": 6.2}],
    }
    return recs, data
