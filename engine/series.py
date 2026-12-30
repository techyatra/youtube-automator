"""A named, numbered Shorts series, run as a half-and-half test (owner's choice, Dec 31 2026).

While the test runs, every other public Short is the next episode: its title ends in
"| <name> #N" and it goes into the series playlist. The rest upload as usual, as the
comparison. It is decided at upload time, so reordering or removing queued videos
never leaves a gap or an episode out of order. A held video gets no number.

settings["series"] = {"name": "...", "start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}
The dates are the day a Short goes public, in IST. After the end date no new episodes
are numbered. data/insights.json compares the two halves under "series_test".
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
TITLE_LIMIT = 100  # YouTube's


def _day(text: str | None) -> date | None:
    try:
        return date.fromisoformat(str(text)[:10]) if text else None
    except ValueError:
        return None


def public_day(record: dict) -> date | None:
    """The IST day the Short goes (or went) public."""
    text = record.get("publish_at") or record.get("published_at") or record.get("created_at")
    try:
        when = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(IST).date()


def _in_test(videos: list[dict], start: date, end: date) -> list[dict]:
    out = []
    for v in videos:
        held = v.get("publish_mode") == "held" and not v.get("approved")
        day = public_day(v)
        if not (v.get("dry_run") or v.get("rejected") or held) and day and start <= day <= end:
            out.append(v)
    return out


def next_episode(settings: dict, videos: list[dict], day: date) -> dict | None:
    """{"name", "episode"} when the Short going public on `day` is the next episode, else None."""
    cfg = settings.get("series") or {}
    name = str(cfg.get("name") or "").strip()
    start, end = _day(cfg.get("start")), _day(cfg.get("end"))
    if not name or not start or not end or not (start <= day <= end):
        return None
    done = _in_test(videos, start, end)
    if done and done[-1].get("series"):
        return None
    last = max((v["series"]["episode"] for v in videos
                if v.get("series") and v["series"].get("name") == name and not v.get("rejected")), default=0)
    return {"name": name, "episode": last + 1}


def title(base: str, episode: dict) -> str:
    """The title with the series tag, shortened at a word if YouTube's limit needs it."""
    tag = f" | {episode['name']} #{episode['episode']}"
    room = TITLE_LIMIT - len(tag)
    if len(base) > room:
        base = base[:room + 1].rsplit(" ", 1)[0][:room]
    return base.rstrip() + tag


def arms(settings: dict, videos: list[dict]) -> dict[str, list[str]]:
    """Video ids uploaded during the test: {"series": [...], "standalone": [...]}."""
    cfg = settings.get("series") or {}
    start, end = _day(cfg.get("start")), _day(cfg.get("end"))
    out: dict[str, list[str]] = {"series": [], "standalone": []}
    if start and end:
        for v in _in_test(videos, start, end):
            if v.get("video_id"):
                out["series" if v.get("series") else "standalone"].append(v["video_id"])
    return out
