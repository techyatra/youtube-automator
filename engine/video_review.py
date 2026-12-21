"""Automatic check of each uploaded Short, a day and three days after it
goes public: how its reach compares with earlier Shorts and why.

- Day 1 (24 h after going public): views, likes and comments from the
  YouTube Data API, which is close to real time, compared with the median
  day-1 views of the earlier Shorts.
- Day 3 (72 h): YouTube Analytics, which runs about 2-3 days behind:
  average % watched, average seconds watched, subscribers gained, shares and
  where the views came from (Shorts feed, search, ...), compared with the
  channel's Shorts over the last 28 days.

Gemini writes two or three plain sentences on why the reach was higher or
lower and one thing to try next; without Gemini a rule-based line is used.
The result is saved on the video's record in data/state.json (the board's
Uploaded tab shows it) and posted on the video's GitHub issue. Read-only on
YouTube.
"""

from __future__ import annotations

import json
import statistics
from datetime import datetime, timedelta, timezone
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))
STAGES = (("day1", timedelta(hours=24)), ("day3", timedelta(hours=72)))


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def due(record: dict, now: datetime) -> list[str]:
    if not record.get("video_id") or record.get("rejected") or record.get("dry_run"):
        return []
    if record.get("privacy_status") != "public" or not record.get("published_at"):
        return []
    done = record.get("review") or {}
    went_public = _parse(record["published_at"])
    return [name for name, after in STAGES if name not in done and now - went_public >= after]


def _verdict(value: float, baseline: float | None) -> str:
    if not baseline:
        return "first"
    ratio = value / baseline
    return "higher" if ratio >= 1.3 else "lower" if ratio <= 0.7 else "usual"


def day1(record: dict, records: list[dict], stats: dict) -> dict:
    earlier = [r["review"]["day1"]["views"] for r in records
               if r is not record and (r.get("review") or {}).get("day1")]
    base = statistics.median(earlier) if earlier else None
    views = int(stats.get("views") or 0)
    return {"views": views, "likes": int(stats.get("likes") or 0), "comments": int(stats.get("comments") or 0),
            "baseline_views": base, "verdict": _verdict(views, base)}


def day3(record: dict, records: list[dict], analytics: Any, channel: dict | None) -> dict:
    from engine import channel_report as cr

    vid = record["video_id"]
    end = (datetime.now(IST).date()).isoformat()
    start = _parse(record["published_at"]).astimezone(IST).date().isoformat()
    rows = cr._query(analytics, startDate=start, endDate=end, dimensions="video", filters=f"video=={vid}",
                     metrics="views,averageViewPercentage,averageViewDuration,subscribersGained,likes,shares")
    r = rows[0] if rows else {}
    traffic = cr._query(analytics, startDate=start, endDate=end, dimensions="insightTrafficSourceType",
                        filters=f"video=={vid}", metrics="views", sort="-views")
    total = sum(int(t.get("views") or 0) for t in traffic) or 1
    shorts_pct = next((t["avg_pct"] for t in (channel or {}).get("by_type_28", []) if t["type"] == "Shorts"), None)
    earlier = [x["review"]["day3"]["views"] for x in records
               if x is not record and (x.get("review") or {}).get("day3")]
    base = statistics.median(earlier) if earlier else None
    views = int(r.get("views") or 0)
    return {
        "views": views, "avg_pct": round(float(r.get("averageViewPercentage") or 0), 1),
        "avg_seconds": int(r.get("averageViewDuration") or 0), "subs": int(r.get("subscribersGained") or 0),
        "likes": int(r.get("likes") or 0), "shares": int(r.get("shares") or 0),
        "sources": [{"source": cr.TRAFFIC_NAMES.get(t["insightTrafficSourceType"], t["insightTrafficSourceType"]),
                     "share": round(int(t.get("views") or 0) / total * 100)} for t in traffic[:4]],
        "baseline_views": base, "channel_shorts_avg_pct": shorts_pct, "verdict": _verdict(views, base),
        "note": "YouTube Analytics runs 2-3 days behind, so these may still grow." ,
    }


PROMPT = """You review one YouTube Short for the channel "{channel}" (programming, AI,
DevOps and cloud for working developers in India). Numbers as JSON:

{numbers}

"baseline_views" is the median for this channel's earlier Shorts at the same
age; "verdict" says whether this one is higher, lower, usual, or the first.
"avg_pct" is the average percent of the Short people watched;
"channel_shorts_avg_pct" is the channel's Shorts average.

Return JSON {{"why": "...", "try_next": "..."}}:
- why: 2 or 3 plain sentences on why the reach was higher or lower, tied to
  the numbers (topic, title, the first seconds, length, % watched, where the
  views came from, publish time). Say plainly when the numbers are too few to tell.
- try_next: one specific thing to change in the next Short. Do not invent numbers.
"""


def explain(record: dict, stage: str, numbers: dict, channel_name: str) -> dict:
    from engine import gemini_client

    went = _parse(record["published_at"]).astimezone(IST)
    info = {"title": record.get("title"), "topic": record.get("topic"), "format": record.get("format"),
            "length": record.get("length"), "went_public_ist": went.strftime("%a %d %b, %I:%M %p"), "stage": stage, **numbers}
    try:
        out = gemini_client.generate_json(PROMPT.format(channel=channel_name, numbers=json.dumps(info, ensure_ascii=False)),
                                          required_fields=("why", "try_next"))
        return {"why": str(out["why"]), "try_next": str(out["try_next"])}
    except Exception as exc:  # noqa: BLE001
        print(f"[review] Gemini skipped: {exc}")
        v = numbers.get("verdict")
        why = {"first": "This is the first Short checked, so there is nothing to compare with yet.",
               "higher": "It reached more people than the usual Short at this age.",
               "lower": "It reached fewer people than the usual Short at this age.",
               "usual": "Its reach is about the same as the usual Short at this age."}.get(v, "")
        return {"why": why, "try_next": ""}


def to_comment(stage: str, n: dict, words: dict) -> str:
    title = {"day1": "One day in", "day3": "Three days in"}[stage]
    vs = f" (earlier Shorts: {n['baseline_views']:.0f})" if n.get("baseline_views") else ""
    lines = [f"**{title}:** {n['views']} views{vs}, {n.get('likes', 0)} likes."]
    if stage == "day3":
        lines.append(f"Watched {n['avg_pct']}% on average ({n['avg_seconds']} s)"
                     + (f", channel Shorts average {n['channel_shorts_avg_pct']}%" if n.get("channel_shorts_avg_pct") else "")
                     + f"; {n['subs']} new subscribers, {n['shares']} shares.")
        if n.get("sources"):
            lines.append("Views came from: " + ", ".join(f"{s['source']} {s['share']}%" for s in n["sources"]) + ".")
    if words.get("why"):
        lines += ["", words["why"]]
    if words.get("try_next"):
        lines += ["", f"**Try next:** {words['try_next']}"]
    return "\n".join(lines)
