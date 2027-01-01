"""The upload queue: videos made ahead of time, waiting for the daily run.

Each queued video lives in a draft GitHub release (private to the repository's
owners even in a public repository) holding video.mp4, poster.png and
spec.json. The release text shows the title and posting date, and carries the
queue details as JSON in a hidden comment. Each queued video also gets an issue
labelled `short-queue`, where the owner can comment /date, /remove, /redo or
/feedback.

The daily run takes, in order:
  1. the earliest video whose date is today or already past (India time),
  2. otherwise the oldest video with no date,
and leaves videos with a future date alone. Only the daily run uploads, so
there is never more than one upload a day.

A video is held (hold_reason) when it is not in the owner's ElevenLabs voice,
when no voice was heard in it, or when it is not 50 to 60 seconds long: the daily
run skips it until it is remade with /redo. Upload now still refuses a video that
is not in the owner's voice; one that is only the wrong length can be picked.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from engine import brand_logo, channel, github_api, voice_check
from engine.narration import MAX_SECONDS, MIN_SECONDS

TAG_PREFIX = "queue-"
QUEUE_LABEL = "short-queue"
IST = timezone(timedelta(hours=5, minutes=30))
_META_RE = re.compile(r"<!-- conceptreel-queue\s*(\{.*?\})\s*-->", re.S)


def today_ist() -> date:
    return datetime.now(IST).date()


def parse_date(text: str | None) -> date | None:
    """Accepts YYYY-MM-DD, DD-MM-YYYY, DD/MM/YYYY, 'today' and 'tomorrow'.
    Returns None for empty, 'none' or 'any' (no fixed date)."""
    value = (text or "").strip().lower()
    if value in ("", "none", "any", "next", "-"):
        return None
    if value == "today":
        return today_ist()
    if value == "tomorrow":
        return today_ist() + timedelta(days=1)
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Could not read the date {text!r}. Use YYYY-MM-DD, for example 2026-12-25.")


def voice_problem(meta: dict) -> str | None:
    """Why this video may not be posted because of its voice, or None."""
    voice = meta.get("voice") or {}
    if voice.get("status") == "missing":
        return f"no voice, {voice.get('reason') or 'no speech found'}"
    if voice.get("status") != "ok" or voice.get("provider") != "elevenlabs":
        return "not in your voice"
    return None


def hold_reason(meta: dict) -> str | None:
    """Why the daily run must skip this video, or None."""
    problem = voice_problem(meta)
    if problem:
        return problem
    seconds = (meta.get("voice") or {}).get("seconds")
    if seconds and not MIN_SECONDS - 0.1 <= float(seconds) <= MAX_SECONDS + 0.1:
        return f"{float(seconds):.0f} s long, not {MIN_SECONDS:.0f} to {MAX_SECONDS:.0f} s"
    return meta.get("hold")


def _what_to_do(reason: str, redo: str) -> str:
    """Remaking a duplicate spends credits on a topic already queued, so don't suggest it."""
    if reason.startswith("same topic"):
        return "Comment `/remove` to drop it, or press Upload now on the board if you want it anyway."
    return redo


def _body(meta: dict) -> str:
    when = meta.get("date") or "the next free day"
    lines = [
        f"**{meta.get('title', '')}**",
        "",
        f"- Posts on: **{when}** (the daily run uploads one video a day)",
        f"- Topic: {meta.get('topic', '')}",
        f"- Style: {meta.get('format', '')}, language: {meta.get('language', 'english')}",
        f"- {voice_check.label(meta.get('voice'))}",
    ]
    if hold_reason(meta):
        lines.append(f"- **Held, won't post:** {hold_reason(meta)}. {_what_to_do(hold_reason(meta), 'Remake it with /redo.')}")
    if meta.get("issue"):
        lines.append(f"- To change the date, remake or remove it, comment on issue #{meta['issue']}")
    if meta.get("redo_note"):
        lines.append(f"- Remade with: {meta['redo_note']}")
    lines += ["", "Download `video.mp4` below to watch it.", "", "<!-- conceptreel-queue", json.dumps(meta, ensure_ascii=False), "-->"]
    return "\n".join(lines)


def _meta(release: dict) -> dict | None:
    # GitHub lists a draft whose tag doesn't exist yet as "untagged-...", so a
    # queued video is any draft release carrying the conceptreel-queue block.
    if not release.get("draft"):
        return None
    m = _META_RE.search(release.get("body") or "")
    if not m:
        return None
    try:
        meta = json.loads(m.group(1))
    except json.JSONDecodeError:
        return None
    meta["release_id"] = release["id"]
    meta["release_url"] = release.get("html_url")
    meta["_assets"] = {a["name"]: a for a in release.get("assets", [])}
    meta["_release"] = release
    return meta


def items() -> list[dict]:
    """Every queued video, in the order the daily run would take them."""
    # Videos queued before channels existed carry no tag: they are the default channel's.
    found = [m for m in (_meta(r) for r in github_api.list_releases())
             if m and (m.get("channel") or channel.DEFAULT) == channel.ID]
    return sorted(found, key=_order_key)


def _order_key(m: dict):
    d = m.get("date")
    first = 0 if m.get("priority") else 1
    return (0, d, first, m.get("created_at", "")) if d else (1, "", first, m.get("created_at", ""))


def next_due(today: date | None = None, min_age_hours: float = 0) -> dict | None:
    """The next video due today or earlier that has waited at least min_age_hours,
    so the owner always had time to watch it on the board before it goes up."""
    today = today or today_ist()
    now = datetime.now(timezone.utc)
    for m in items():
        if hold_reason(m):
            print(f"[queue] {m.get('title')!r} is held: {hold_reason(m)}")
            continue
        if m.get("date") and date.fromisoformat(m["date"]) > today:
            continue
        made = m.get("updated_at") or m.get("created_at")
        if min_age_hours and made and not m.get("priority"):
            try:
                age = (now - datetime.fromisoformat(made.replace("Z", "+00:00"))).total_seconds() / 3600
            except ValueError:
                age = min_age_hours
            if age < min_age_hours:
                print(f"[queue] {m.get('title')!r} has only been on the board {age:.1f} h; waiting for {min_age_hours:g} h.")
                continue
        return m
    return None


def taken_dates() -> set[str]:
    return {m["date"] for m in items() if m.get("date")}


def assign_dates(first: date | None, count: int, taken: set[str]) -> list[str | None]:
    """Consecutive free days from `first`, skipping days that already have a video."""
    if not first:
        return [None] * count
    out, day = [], first
    while len(out) < count:
        if day.isoformat() not in taken:
            out.append(day.isoformat())
            taken.add(day.isoformat())
        day += timedelta(days=1)
    return out


def _topic_words(text: str) -> set[str]:
    skip = {"how", "what", "is", "the", "a", "an", "in", "to", "of", "kya", "hai", "kaise", "explained", "works"}
    return set(re.findall(r"[a-z0-9#+]+", str(text or "").lower())) - skip


def same_topic(topic: str, queued: list[dict]) -> str | None:
    """The title of a queued video on the same topic, or None."""
    mine = _topic_words(topic)
    for m in queued:
        theirs = _topic_words(m.get("topic"))
        if mine and theirs and len(mine & theirs) / len(mine | theirs) >= 0.7:
            return str(m.get("title") or m.get("topic"))
    return None


def add(video_dir: Path, *, spec: dict, topic: str, subject: str | None, post_date: str | None,
        made_at: str, voice: dict | None = None, hold: str | None = None) -> dict:
    """Stores a finished video (video.mp4, poster.png, spec.json in video_dir) in the queue."""
    meta = {
        "id": uuid.uuid4().hex[:8],
        "channel": channel.ID,
        "title": spec.get("title") or f"{spec.get('title_top', '')} {spec.get('title_bottom', '')}".strip(),
        "topic": topic,
        "subject": subject or spec.get("subject"),
        "format": spec.get("layout") or spec.get("format"),  # editor/versus/flowchart/terminal are stored as story + layout
        "language": spec.get("language", "english"),
        "date": post_date,
        "created_at": made_at,
        "look": (spec.get("look") or {}).get("name"),
        "redo_count": 0,
        "voice": voice_meta(voice),
        "logo": brand_logo.enabled(),  # whether the logo is in the frames (engine/brand_logo.py)
    }
    if not hold:
        try:
            twin = same_topic(topic, items())
        except Exception as exc:  # noqa: BLE001 - a failed look must not lose the video
            print(f"[queue] could not look for the same topic: {exc}")
            twin = None
        if twin:
            hold = f"same topic as the queued video {twin!r}"
            print(f"[queue] held: {hold}")
    if hold:
        meta["hold"] = hold
    notes = check_notes(spec)
    if notes:
        meta["check"] = notes  # the board warns before this video goes public
    release = github_api.create_draft_release(tag=TAG_PREFIX + meta["id"], name=f"[Queued] {meta['title']}", body=_body(meta))
    for name in ("video.mp4", "poster.png", "spec.json"):
        if (video_dir / name).is_file():
            github_api.upload_release_asset(release, video_dir / name)
    github_api.ensure_label(QUEUE_LABEL, "0e8a16", "A video waiting in the upload queue")
    labels = [QUEUE_LABEL]
    if not channel.IS_DEFAULT:  # the comment workflow reads the channel from this label
        label = f"channel-{channel.ID}"
        github_api.ensure_label(label, "15803d", f"Video for {channel.INFO['name']}")
        labels.append(label)
    meta["issue"] = github_api.create_issue(title=f"[Queued] {meta['title']}", body=issue_body(meta, release), labels=labels)
    github_api.update_release(release["id"], body=_body(meta))
    meta["release_id"] = release["id"]
    meta["release_url"] = release.get("html_url")
    return meta


def check_notes(spec: dict) -> dict | None:
    """What the script check still noted on a video it passed (spec["_safety"]), kept with the
    queued video so the board can show a warning before it goes public. None if nothing."""
    verdict = spec.get("_safety") or {}
    concerns = [str(c).strip() for c in verdict.get("concerns") or [] if str(c).strip()]
    return {"safe": bool(verdict.get("safe", True)), "concerns": concerns[:6]} if concerns else None


def voice_meta(info: dict | None) -> dict | None:
    """The part of a voice check kept with a queued video (the board's Voice label reads it)."""
    if not info:
        return None
    keep = ("status", "name", "provider", "fallback", "speech_seconds", "seconds", "reason", "checked_at")
    return {k: info[k] for k in keep if info.get(k) is not None}


def set_voice(meta: dict, info: dict | None) -> None:
    """Records a voice check on a queued video and holds it, or lets it go, to match."""
    meta["voice"] = voice_meta(info)
    if info and info.get("status") == "missing":
        meta["hold"] = f"no voice, {info.get('reason') or 'no speech found'}"
    else:
        meta.pop("hold", None)


def save(meta: dict) -> None:
    """Writes changed queue details (date, redo note) back to the release and its issue."""
    clean = {k: v for k, v in meta.items() if not k.startswith("_") and k not in ("release_id", "release_url")}
    github_api.update_release(meta["release_id"], name=f"[Queued] {clean['title']}", body=_body(clean))
    if meta.get("issue"):
        github_api.update_issue(meta["issue"], title=f"[Queued] {clean['title']}", body=issue_body(clean, meta.get("_release")))


def replace_files(meta: dict, video_dir: Path) -> None:
    meta["logo"] = brand_logo.enabled()  # remade now, so with today's logo setting; saved by the caller
    release = meta.get("_release") or {"id": meta["release_id"], "assets": list(meta.get("_assets", {}).values())}
    if "upload_url" not in release:
        release = next(r for r in github_api.list_releases() if r["id"] == meta["release_id"])
    for name in ("video.mp4", "poster.png", "spec.json"):
        if (video_dir / name).is_file():
            github_api.upload_release_asset(release, video_dir / name)


def download(meta: dict, dest_dir: Path) -> dict[str, Path]:
    out = {}
    for name, asset in meta.get("_assets", {}).items():
        out[name] = github_api.download_release_asset(asset, dest_dir / name)
    return out


def download_video(meta: dict, dest_dir: Path) -> Path | None:
    asset = meta.get("_assets", {}).get("video.mp4")
    return github_api.download_release_asset(asset, dest_dir / "video.mp4") if asset else None


def remove(meta: dict) -> None:
    github_api.delete_release(meta["release_id"])


def find_by_issue(issue: int) -> dict | None:
    return next((m for m in items() if m.get("issue") == issue), None)


def issue_body(meta: dict, release: dict | None) -> str:
    when = meta.get("date") or "the next free day"
    url = (release or {}).get("html_url") or meta.get("release_url")
    lines = [
        f"**{meta.get('title', '')}** is waiting in the upload queue.",
        "",
        f"- Posts on: **{when}**",
        f"- Topic: {meta.get('topic', '')}",
        f"- Style: {meta.get('format', '')}, {meta.get('language', 'english')}",
        f"- {voice_check.label(meta.get('voice'))}",
    ]
    if hold_reason(meta):
        lines.append(f"- **Held, won't post:** {hold_reason(meta)}. {_what_to_do(hold_reason(meta), 'Comment `/redo` to make it again.')}")
    if url:
        lines.append(f"- Watch: download `video.mp4` from the [draft release]({url}) (only you can see it)")
    if meta.get("redo_note"):
        lines.append(f"- Remade with: {meta['redo_note']}")
    lines += [
        "",
        "Comment one of these:",
        "- `/date 2026-12-25` to post it on that day (`/date today`, or `/date none` for the next free day)",
        "- `/redo slower, bigger code` to make it again with your notes",
        "- `/feedback what you liked or didn't` to shape every video after this one",
        "- `/remove` to take it out of the queue",
        "",
        f"<sub>queue id {meta.get('id')}</sub>",
    ]
    return "\n".join(lines)


def posting_plan(queue: list[dict], first_day: date | None = None) -> list[tuple[str, dict]]:
    """Plays the daily run forward, one video a day, and returns (day, video) in posting order."""
    now = datetime.now(IST)
    day = first_day or (now.date() if now.hour < 6 else now.date() + timedelta(days=1))
    rest, out = [m for m in queue if not hold_reason(m)], []
    for _ in range(800):
        if not rest:
            break
        dated = sorted((m for m in rest if m.get("date") and date.fromisoformat(m["date"]) <= day), key=_order_key)
        pick = dated[0] if dated else next(iter(sorted((m for m in rest if not m.get("date")), key=_order_key)), None)
        if pick:
            out.append((day.isoformat(), pick))
            rest.remove(pick)
        day += timedelta(days=1)
    return out


def summary(queue: list[dict]) -> str:
    if not queue:
        return "The upload queue is empty."
    rows = ["| # | Posts on (once the daily upload is on) | Title | Issue |", "|---|---|---|---|"]
    for i, (day, m) in enumerate(posting_plan(queue), 1):
        kind = "set date" if m.get("date") else "next free day"
        rows.append(f"| {i} | {day} ({kind}) | {m.get('title', '')} | #{m.get('issue', '')} |")
    for m in queue:
        if hold_reason(m):
            rows.append(f"| - | held: {hold_reason(m)} | {m.get('title', '')} | #{m.get('issue', '')} |")
    return "\n".join(rows)
