"""ConceptReel: Tech Yatra's visual tech-concept Shorts pipeline.

    python main.py make                # just make a video (no upload, no posting)
    python main.py make --subject devops --format grid --topic "Docker commands" --count 2
    python main.py make --spec scripts/my_sheet.json   # render your own spec, no Gemini needed
    python main.py create              # make today's Short and upload it (default command)
    python main.py create --dry-run    # everything except YouTube and social posting
    python main.py create --topic "..." --subject ai --format spotlight
    python main.py sweep               # refresh stats, cross-post Shorts that went public
    python main.py approve --issue 12  # publish a held Short now and cross-post it
    python main.py reject --issue 12   # keep a Short private and cancel its scheduled publish
    python main.py make --length long --queue --first-date 2026-12-25   # make ahead into the upload queue
    python main.py queue               # list the upload queue
    python main.py comment --issue 12  # act on a /feedback, /redo, /date or /remove comment (COMMENT_BODY)

create: topic (steered by past views) -> Hinglish script -> the owner's voice clone ->
safety + accuracy check (and fix) of the script -> render -> thumbnail -> upload -> review issue.

Every video is 50 to 60 seconds and spoken by the ElevenLabs clone. When that
can't be done, nothing is made or queued and data/voice_status.json says why.

publish_mode in config/settings.json decides what happens after upload:
  window  (default) upload private with publishAt = now + review_window_hours.
          YouTube publishes it by itself; comment /reject on the issue to stop it.
  review  upload private and wait for /approve on the issue.
  auto    publish immediately and cross-post right away.
A failed safety check always keeps the video private and waits for /approve.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# --channel must be read before the engine modules load, since they fix their data paths then.
for _i, _arg in enumerate(sys.argv):
    if __name__ == "__main__" and (_arg == "--channel" or _arg.startswith("--channel=")):
        _value = _arg.partition("=")[2] or (sys.argv[_i + 1] if _i + 1 < len(sys.argv) else "")
        del sys.argv[_i:_i + (1 if "=" in _arg else 2)]
        os.environ["CHANNEL"] = _value
        break

sys.path.insert(0, str(Path(__file__).resolve().parent))

from engine import channel as active_channel
from engine import buffer, cheatsheet_writer, content_safety_check, feedback, github_api, looks, script_writer, social  # noqa: E402
from engine import channel_insights, channel_report, channel_snapshot, video_queue, video_review  # noqa: E402
from engine.cheatsheet_renderer import probe_seconds, render_cheatsheet  # noqa: E402
from engine import narration, thumbnail_generator, topic_generator, voice_check, voice_generator  # noqa: E402
from engine import youtube_uploader as yt  # noqa: E402
from engine import brand_logo, comment_replies, first_comment, gemini_client, hook_test, long_videos, playlists, search_topics, series  # noqa: E402
from engine.scene_renderer import render_video  # noqa: E402

ROOT = Path(__file__).resolve().parent
CONFIG_DIR = active_channel.CONFIG_DIR
DATA_DIR = active_channel.DATA_DIR
OUTPUT_DIR = ROOT / "output"
STATE_PATH = DATA_DIR / "state.json"
LONG_VIDEOS_PATH = DATA_DIR / "long_videos.json"  # your long videos, for the link in each Short
VOICE_STATUS_PATH = DATA_DIR / "voice_status.json"  # why the last video could not be made (the board shows it)
# The failures that mean "no video", as opposed to a bug.


class ScriptFlagged(cheatsheet_writer.BadScript):
    """The safety and accuracy check still flagged the script after it was rewritten once."""
    reason = "check"


NO_VIDEO = (narration.VoiceUnavailable, narration.WrongLength, cheatsheet_writer.BadScript)

REVIEW_LABEL = "short-review"
ATTENTION_LABEL = "needs-attention"


# --------------------------------------------------------------------------- helpers

def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def load_settings() -> dict:
    path = CONFIG_DIR / "settings.json"
    if not path.is_file():
        path = CONFIG_DIR / "settings.example.json"
    from engine import suggestions

    settings = suggestions.merge_settings(json.loads(path.read_text(encoding="utf-8")))
    github_api.ISSUES_ON = bool(settings.get("github_issues", False))
    return settings


def load_state() -> dict:
    if STATE_PATH.is_file():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"videos": []}


def save_state(state: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def set_voice_status(problem: Exception | None, what: str = "") -> None:
    """Records why no video could be made, or clears it once one is made again."""
    if problem is None:
        if not VOICE_STATUS_PATH.is_file() or json.loads(VOICE_STATUS_PATH.read_text(encoding="utf-8")).get("ok"):
            return
        status = {"ok": True, "at": iso(now_utc())}
    else:
        reason = getattr(problem, "reason", "length" if isinstance(problem, narration.WrongLength) else "script")
        status = {"ok": False, "at": iso(now_utc()), "what": what, "reason": reason, "message": str(problem)[:300]}
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    VOICE_STATUS_PATH.write_text(json.dumps(status, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def find_by_issue(state: dict, issue: int) -> dict:
    for record in state["videos"]:
        if record.get("issue") == issue:
            return record
    raise SystemExit(f"No video in data/state.json is linked to issue #{issue}")


def performance(state: dict, lookback: int) -> dict[str, list[dict]]:
    """Top and bottom Shorts by views, only counting ones public for 48h+."""
    cutoff = now_utc() - timedelta(hours=48)
    scored = [
        v for v in state["videos"][-lookback:]
        if v.get("stats") and v.get("published_at") and parse_iso(v["published_at"]) < cutoff
    ]
    if len(scored) < 2:
        return {}
    keys = ("title", "topic", "pool", "format")
    flat = [{**{k: v.get(k) for k in keys}, **v["stats"]} for v in scored]
    flat.sort(key=lambda v: v.get("views", 0), reverse=True)
    n = max(1, min(3, len(flat) // 2))
    return {"top": flat[:n], "bottom": flat[-n:]}


def owner_notes(settings: dict) -> list[str]:
    """The owner's newest /feedback notes, which every new video follows."""
    return feedback.recent(int(settings.get("feedback_notes_used", 15)))


def gh(fn, *args, **kwargs):
    """Runs a GitHub helper when available; failures never stop the pipeline."""
    if not github_api.has_github():
        return None
    try:
        return fn(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001
        print(f"[github] {fn.__name__} failed: {exc}")
        return None


def choose_format(state: dict, settings: dict, forced: str | None) -> str:
    if forced:
        return forced
    weights = {k: float(v) for k, v in settings.get("formats", {"explainer": 1}).items() if float(v) > 0}
    if not weights:
        return "explainer"
    last = [v.get("format", "explainer") for v in state["videos"][-2:]]
    if len(last) == 2 and last[0] == last[1] and len(weights) > 1:
        weights.pop(last[0], None)  # never the same format three days running
    names = list(weights)
    return random.choices(names, weights=[weights[n] for n in names])[0]


def choose_subject(state: dict, settings: dict, niche: dict, forced: str | None) -> str | None:
    """Rotates the subjects (topic areas) by weight. The main subject (highest weight, today
    "explained") may run twice in a row; the others never do."""
    names = topic_generator.subject_names(niche)
    if forced:
        if names and forced not in names:
            raise SystemExit(f"Unknown subject {forced!r}. Known: {', '.join(names)}")
        return forced
    if not names:
        return None
    cfg = settings.get("subjects") or {}
    weights = {n: float(cfg.get(n, 1)) for n in names if float(cfg.get(n, 1)) > 0}
    if not weights:
        return None
    last = state["videos"][-1].get("subject") if state["videos"] else None
    before = state["videos"][-2].get("subject") if len(state["videos"]) > 1 else None
    main_subject = max(weights, key=weights.get)
    if last in weights and len(weights) > 1 and (last != main_subject or before == last):
        weights.pop(last)
    pick = list(weights)
    return random.choices(pick, weights=[weights[n] for n in pick])[0]


def subject_settings(settings: dict, niche: dict, subject: str | None) -> dict:
    """settings with "formats" narrowed to the formats that suit the subject (niches.json
    subjects.<name>.formats), so a "Tech explained" Short never lands in a code editor."""
    allowed = ((niche.get("subjects") or {}).get(subject or "") or {}).get("formats")
    if not allowed:
        return settings
    fmts = {k: v for k, v in (settings.get("formats") or {}).items() if k in allowed and float(v) > 0}
    return {**settings, "formats": fmts or {allowed[0]: 1}}


def topic_search_terms(niche: dict, subject: str | None) -> list[str]:
    """The channel's own search terms (C#/.NET) steer only subjects that ask for them."""
    if ((niche.get("subjects") or {}).get(subject or "") or {}).get("formats"):
        return []
    return search_topics.for_prompt(active_channel.ROOT)


def review_issue_body(record: dict, script: dict, captions: dict, settings: dict) -> str:
    vid = record.get("video_id")
    lines = [f"**{script['title']}**", ""]
    if vid:
        lines += [f"- Watch (private until published): {yt.video_url(vid)}", f"- YouTube Studio: {yt.studio_url(vid)}"]
    if record.get("artifact"):
        lines.append(f"- The MP4 is also in the run's artifacts as `{record['artifact']}`")
    lines.append("")
    safety = record["safety"]
    if not safety.get("safe"):
        lines += [
            "### Held: the automatic check flagged this video",
            *[f"- {c}" for c in safety.get("concerns", [])],
            f"_{safety.get('reasoning', '')}_",
            "",
            "It stays **private** until you comment `/approve`.",
        ]
    elif record["publish_mode"] == "window":
        local = parse_iso(record["publish_at"]).astimezone(timezone(timedelta(hours=5, minutes=30)))
        lines += [
            f"Goes **public automatically at {local:%d %b %I:%M %p} IST**.",
            "Comment `/reject` to stop it, or `/approve` to publish it now.",
        ]
    elif record["publish_mode"] == "review":
        lines += ["Waiting for you: comment `/approve` to publish, or `/reject` to keep it private."]
    lines += ["", "### Automatic check", f"safe = {safety.get('safe')}: {safety.get('reasoning', '')}"]
    lines += ["", f"### {'Script' if record.get('format', 'explainer') == 'explainer' else 'On screen'} ({record.get('format', 'explainer')})"]
    for i, scene in enumerate(script["scenes"], 1):
        lines.append(f"{i}. **[{scene['type']}]** {scene['narration']}")
    lines += ["", "### Cross-post captions (posted when the Short goes public)"]
    names = {"linkedin": "LinkedIn", "instagram": "Instagram", "facebook": "Facebook"}
    for platform, name in names.items():
        enabled = settings.get("crosspost", {}).get(platform, True)
        lines += [f"**{name}**{'' if enabled else ' (turned off)'}", "```", captions.get(platform, ""), "```"]
    lines += ["", f"<sub>run {record['run_id']} · topic pool: {record.get('pool')}</sub>"]
    return "\n".join(lines)


def link_long_video(script: dict, topic: dict, settings: dict, *, dry_run: bool) -> dict | None:
    """Puts a related long video of yours on the first line of the description.
    Returns that video, or None. YouTube Studio's "Related video" has no API: set it by hand."""
    if not settings.get("link_long_video", True):
        return None
    try:
        client = yt.youtube_client() if yt.has_credentials() and not dry_run else None
        videos = long_videos.load(LONG_VIDEOS_PATH, client)
        text = f"{script['title']} {topic.get('topic', '')} {topic.get('search_term', '')} {' '.join(script.get('tags', []))}"
        video, why = long_videos.pick(text, videos)
    except Exception as exc:  # noqa: BLE001 - a missing link never stops an upload
        print(f"[link] long video skipped: {str(exc)[:120]}")
        return None
    if not video:
        print("[link] no long video of yours to link yet")
        return None
    script["description"] = long_videos.description_with_link(script["description"], video, settings.get("language", "hinglish"),
                                                              related=why == "related")
    video = {**video, "why": why}
    print(f"[link] Long video ({why}): {video['title']} {long_videos.url(video['id'])}. "
          "Set it as the Related video in YouTube Studio by hand (no API for that).")
    return video


def after_upload(record: dict, settings: dict) -> None:
    """Playlist and first comment for one record, each at most once. Safe to call often."""
    if record.get("dry_run") or not record.get("video_id") or not yt.has_credentials():
        return
    pl = record.get("playlist")
    safe = (record.get("safety") or {}).get("safe") or record.get("approved")
    if isinstance(pl, dict) and pl.get("status") not in ("added",) and pl.get("attempts", 0) < 3 \
            and safe and not record.get("rejected"):
        try:
            text = f"{record.get('title', '')} {record.get('topic', '')} {pl.get('text', '')}"
            add = playlists.add_video
            if record.get("series"):  # an episode goes to the series' own playlist
                add, text = playlists.add_named, record["series"]["name"]
            record["playlist"] = add(yt.youtube_client(), record["video_id"], text, settings.get("playlists"))
            print(f"[playlist] {record['title']!r} -> {record['playlist']['playlist']!r}"
                  f"{' (new playlist)' if record['playlist']['created'] else ''}: {record['playlist']['why']}")
        except Exception as exc:  # noqa: BLE001
            record["playlist"] = {**pl, "status": "failed", "reason": str(exc)[:160], "attempts": pl.get("attempts", 0) + 1}
            print(f"[playlist] not added: {str(exc)[:160]}")
    if first_comment.due(record, now_utc()):
        try:
            client = yt.youtube_client()
            videos = long_videos.load(LONG_VIDEOS_PATH, client)
            record["first_comment"] = first_comment.post_for(
                record, client, videos, settings.get("language", "hinglish"),
                fallback_to_top=(settings.get("first_comment") or {}).get("fallback_to_top", True))
        except Exception as exc:  # noqa: BLE001
            fc = record["first_comment"]
            record["first_comment"] = {**fc, "status": "failed", "reason": str(exc)[:160], "attempts": fc.get("attempts", 0) + 1}
        fc = record["first_comment"]
        print(f"[comment] {fc['status']}: {fc.get('linked_title') or fc.get('reason', '')}")


def crosspost_record(record: dict, settings: dict, *, video_path: Path | None) -> dict:
    """Cross-posts a public video once, saving per-platform results on the record."""
    previous = record.get("crosspost") or {}
    if not video_path and record.get("artifact"):
        video_path = gh(
            github_api.download_artifact_file,
            artifact_name=record["artifact"],
            file_name="final.mp4",
            dest_dir=OUTPUT_DIR / record["run_id"],
        )
    enabled = dict(settings.get("crosspost", {}))
    for platform, result in previous.items():
        if result.get("status") == "posted":
            enabled[platform] = False  # never post the same Short twice
    results = social.crosspost(
        video_path=video_path,
        youtube_url=yt.video_url(record["video_id"]),
        script={"title": record["title"], "scenes": [], "description": ""},
        captions=record.get("captions", {}),
        enabled=enabled,
    )
    for platform, result in previous.items():
        if result.get("status") == "posted":
            results[platform] = result
    record["crosspost"] = results
    record["crossposted_at"] = iso(now_utc())
    record["crosspost_attempts"] = record.get("crosspost_attempts", 0) + 1
    summary = "\n".join(
        f"- {p}: {r['status']} ({r.get('id') or r.get('reason') or r.get('error') or ''})"
        for p, r in results.items()
    )
    print("[crosspost]\n" + summary)
    if record.get("issue"):
        gh(github_api.comment, record["issue"], f"Live: {yt.video_url(record['video_id'])}\n\nCross-posting:\n{summary}")
        if not any(r["status"] == "failed" for r in results.values()):
            gh(github_api.close_issue, record["issue"])
    return results


# --------------------------------------------------------------------------- commands

def publish_time(now: datetime, settings: dict, n_videos: int) -> datetime:
    """When the next Short goes public.

    With `publish_hours_ist` set (for example [18, 20, 22]) the Shorts take
    turns at those times so the weekly report can compare them; each still
    stays private for at least `review_window_hours`. With it empty, the Short
    goes public exactly `review_window_hours` after upload.
    """
    window = timedelta(hours=float(settings.get("review_window_hours", 12)))
    hours = [int(h) for h in settings.get("publish_hours_ist") or []]
    if not hours:
        return now + window
    ist = timezone(timedelta(hours=5, minutes=30))
    hour = hours[n_videos % len(hours)]
    target = now.astimezone(ist).replace(hour=hour, minute=0, second=0, microsecond=0)
    while target < now + window:
        target += timedelta(days=1)
    return target.astimezone(timezone.utc)


def cmd_report(state: dict, settings: dict, *, sample: bool = False) -> str:
    """Weekly channel report: posts it as an issue and saves it under data/reports."""
    channel = settings.get("channel_name") or active_channel.INFO["name"]
    if sample:
        records, data = channel_report.sample_data()
    else:
        if not yt.has_credentials():
            print("[report] YouTube secrets not set; skipping")
            return ""
        records = state["videos"]
        ids = [v["video_id"] for v in records if v.get("video_id") and not v.get("dry_run")]
        try:
            data = channel_report.fetch(ids)
        except channel_report.MissingPermission as exc:
            if "turned off" in str(exc):
                print(f"[report] {exc}")
                raise SystemExit(1)
            text = (
                "The weekly report needs YouTube's read-only analytics permission, which the current "
                "YouTube key doesn't have. Run `python scripts/youtube_oauth_setup.py` again (it now asks "
                "for it), enable **YouTube Analytics API** in the same Google Cloud project, and update "
                "the `YOUTUBE_REFRESH_TOKEN` secret."
            )
            gh(github_api.ensure_label, "weekly-report", "0e8a16", "Weekly channel report")
            gh(github_api.create_issue, title="Weekly channel report: permission needed", body=text, labels=["weekly-report"])
            print(text)
            return text
    report = channel_report.build(records, data)
    advice = channel_report.suggest(report, channel) if os.environ.get("GEMINI_API_KEY") else None
    body = channel_report.to_markdown(report, advice)
    if sample:
        body = "> Sample numbers, made up for testing. Nothing here is from your channel.\n\n" + body
    out = DATA_DIR / "reports" / f"{report['end']}{'-sample' if sample else ''}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body + "\n", encoding="utf-8")
    latest = {
        "start": report["start"], "end": report["end"], "file": out.name,
        "summary": (advice or {}).get("summary"), "changes": (advice or {}).get("changes") or [],
        "traffic": report["traffic"], "best_hour": report["best_hour"], "issue": None,
    }
    if not sample:
        gh(github_api.ensure_label, "weekly-report", "0e8a16", "Weekly channel report")
        number = gh(
            github_api.create_issue,
            title=f"Weekly channel report: {report['start']} to {report['end']}",
            body=body, labels=["weekly-report"],
        )
        print(f"[report] posted as issue #{number}" if number else "[report] GitHub not available; saved only")
        latest["issue"] = number
        if latest["changes"]:
            from engine import suggestions

            try:
                added = suggestions.add(latest["changes"], source=f"Weekly report {report['start']} to {report['end']}",
                                        settings=settings, link=f"#{number}" if number else None)
                print(f"[report] {len(added)} suggestions waiting for your approval on the board")
            except Exception as exc:  # noqa: BLE001
                print(f"[report] suggestions skipped: {exc}")
        (DATA_DIR / "reports" / "latest.json").write_text(json.dumps(latest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(body)
    return body


def cmd_insights() -> None:
    """Saves data/insights.json, the deeper analysis behind the growth plan."""
    if not yt.has_credentials():
        print("[insights] YouTube secrets not set; skipping")
        return
    data = channel_insights.fetch(series_arms=series.arms(load_settings(), load_state()["videos"]))
    channel_snapshot.write(DATA_DIR / "insights.json", data)
    print(channel_insights.to_markdown(data))


def latest_report() -> dict:
    """data/reports/latest.json, rebuilt from the newest saved report when it's missing."""
    import re

    path = DATA_DIR / "reports" / "latest.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    files = sorted(f for f in (DATA_DIR / "reports").glob("*.md") if not f.stem.endswith("-sample"))
    if not files:
        raise SystemExit("No weekly report saved yet.")
    text = files[-1].read_text(encoding="utf-8")
    week = re.search(r"Week (\d{4}-\d{2}-\d{2}) to (\d{4}-\d{2}-\d{2})", text)
    tips = text.split("**Try next week:**", 1)[1].split("###", 1)[0] if "**Try next week:**" in text else ""
    changes = [re.sub(r"^\d+\.\s*", "", ln).strip() for ln in tips.splitlines() if re.match(r"^\d+\.", ln.strip())]
    paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    latest = {
        "start": week.group(1) if week else files[-1].stem, "end": week.group(2) if week else files[-1].stem,
        "file": files[-1].name, "summary": paras[1] if len(paras) > 1 and not paras[1].startswith("**") else None,
        "changes": changes, "traffic": None, "best_hour": None, "issue": None,
    }
    path.write_text(json.dumps(latest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return latest


def layout_suggestion(topic: str) -> dict:
    """The layout that explains this kind of topic best, with a one-line reason (config/layout_rules.json).

    The board reads the same file to suggest a design on each idea and on Make videos."""
    import re

    data = json.loads((ROOT / "config" / "layout_rules.json").read_text(encoding="utf-8"))
    low = topic.lower()
    for rule in data["rules"]:
        if re.search(rule["match"], low) and not (rule.get("unless") and re.search(rule["unless"], low)):
            return {"layout": rule["layout"], "why": rule["why"]}
    return dict(data["fallback"])


def format_for_topic(topic: str) -> str:
    """The video style that explains this kind of topic best."""
    return layout_suggestion(topic)["layout"]


def recent_looks(state: dict) -> list[str]:
    """Looks of the newest uploaded and queued videos, so a new video never repeats them."""
    queued: list[dict] = []
    if github_api.has_github():
        try:
            queued = video_queue.items()
        except Exception as exc:  # noqa: BLE001
            print(f"[look] couldn't read the queue: {exc}")
    return looks.recent_looks(state, queued)


def cmd_ideas() -> None:
    """Trending video ideas for the board's Ideas tab (data/ideas.json)."""
    from engine import trend_ideas

    data = trend_ideas.fetch_and_build(active_channel.ROOT)
    out = DATA_DIR / "ideas.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(trend_ideas.to_markdown(data))


def cmd_channel() -> None:
    """Saves data/channel.json (channel numbers and recent uploads) for the board."""
    if buffer.configured():  # a check that posts nothing: which pages would this channel post to?
        try:
            found = buffer.pages()
            print("[buffer] pages for this channel: " + (", ".join(f"{s} ({p['name']})" for s, p in found.items()) or "none"))
        except Exception as exc:  # noqa: BLE001 - never stops the numbers
            print(f"[buffer] {str(exc)[:200]}")
    if not yt.has_credentials():
        print("[channel] YouTube secrets not set; skipping")
        return
    data = channel_snapshot.fetch()
    channel_snapshot.write(DATA_DIR / "channel.json", data)
    c = data["channel"]
    print(f"[channel] {c['title']}: {c['subscribers']} subscribers, {c['views']} views, {len(data['recent'])} recent uploads")
    ex = data.get("subscribers_exact") or {}
    print(f"[channel] exact subscribers: {ex.get('count')} (Analytics all-time net {ex.get('analytics_net')}, public {ex.get('public_rounded')})")
    if data.get("analytics_note"):
        print(f"[channel] {data['analytics_note']}")


def cmd_sweep(state: dict, settings: dict) -> None:
    """Refreshes view counts and cross-posts any Short that has gone public."""
    if not yt.has_credentials():
        print("[sweep] YouTube secrets not set; skipping")
        return
    ids = [v["video_id"] for v in state["videos"] if v.get("video_id") and not v.get("rejected")]
    lookback = int(settings.get("analytics_lookback_videos", 30))
    details = yt.fetch_video_details(ids[-lookback:])
    for record in state["videos"]:
        info = details.get(record.get("video_id") or "")
        if not info:
            continue
        record["privacy_status"] = info["privacy"]
        record["stats"] = {k: info[k] for k in ("views", "likes", "comments")}
        record["stats_at"] = iso(now_utc())
        if info["privacy"] == "public":
            record.setdefault("published_at", record.get("publish_at") or iso(now_utc()))
            failed = any(r.get("status") == "failed" for r in (record.get("crosspost") or {}).values())
            if not record.get("crossposted_at") or (failed and record.get("crosspost_attempts", 0) < 3):
                crosspost_record(record, settings, video_path=None)
        after_upload(record, settings)
    save_state(state)
    try:
        cmd_channel()
    except Exception as exc:  # noqa: BLE001
        print(f"[sweep] channel snapshot skipped: {exc}")
    try:
        review_videos(state, settings, details)
    except Exception as exc:  # noqa: BLE001
        print(f"[sweep] video reviews skipped: {exc}")
    try:
        refresh_comments(state)
    except Exception as exc:  # noqa: BLE001
        print(f"[sweep] comment list skipped: {exc}")


def refresh_comments(state: dict) -> None:
    """data/comments.json: viewer comments you haven't answered, each with a drafted reply."""
    channel = json.loads((DATA_DIR / "channel.json").read_text(encoding="utf-8")).get("channel") or {}
    if not channel.get("id"):
        print("[comments] no channel id yet; skipped")
        return
    titles = {v["id"]: v.get("title", "") for v in (channel_recent() or [])}
    if LONG_VIDEOS_PATH.exists():
        titles.update({v["id"]: v.get("title", "") for v in json.loads(LONG_VIDEOS_PATH.read_text(encoding="utf-8")).get("videos", [])})
    titles.update({r["video_id"]: r.get("title", "") for r in state["videos"] if r.get("video_id")})
    out = comment_replies.refresh(yt.youtube_client(), channel["id"], titles, gemini_client.generate_json,
                                  DATA_DIR / "comments.json")
    print(f"[comments] {len(out['items'])} without your reply")


def channel_recent() -> list[dict]:
    try:
        return json.loads((DATA_DIR / "channel.json").read_text(encoding="utf-8")).get("recent") or []
    except (OSError, ValueError):
        return []


def review_videos(state: dict, settings: dict, details: dict) -> None:
    """Checks each public Short a day and three days after it went public."""
    now = now_utc()
    channel_path = DATA_DIR / "channel.json"
    channel = json.loads(channel_path.read_text(encoding="utf-8")) if channel_path.exists() else None
    analytics = None
    name = settings.get("channel_name") or active_channel.INFO["name"]
    for record in state["videos"]:
        for stage in video_review.due(record, now):
            if stage == "day1":
                numbers = video_review.day1(record, state["videos"], details.get(record["video_id"]) or record.get("stats") or {})
            else:
                analytics = analytics or channel_report.analytics_client()
                try:
                    numbers = video_review.day3(record, state["videos"], analytics, channel)
                except channel_report.MissingPermission as exc:
                    print(f"[review] day-3 check needs YouTube Analytics: {exc}")
                    continue
            words = video_review.explain(record, stage, numbers, name)  # falls back to a plain line without Gemini
            record.setdefault("review", {})[stage] = {"at": iso(now), **numbers, **words}
            print(f"[review] {record.get('title')}: {stage} {numbers.get('verdict')}")
            if record.get("issue"):
                gh(github_api.comment, record["issue"], video_review.to_comment(stage, numbers, words))
            if words.get("try_next"):
                from engine import suggestions

                try:
                    suggestions.add([words["try_next"]], source=f"After \"{record.get('title')}\" ({stage})",
                                    settings=settings, link=f"#{record['issue']}" if record.get("issue") else None)
                except Exception as exc:  # noqa: BLE001
                    print(f"[review] suggestion skipped: {exc}")
            save_state(state)


def cmd_create(
    state: dict,
    settings: dict,
    *,
    dry_run: bool,
    manual_topic: str | None,
    forced_format: str | None = None,
    forced_subject: str | None = None,
    queue_id: str | None = None,
    go_public_at: str | None = None,
) -> dict:
    """queue_id: upload this queued video now (the owner picked it on the board, so it skips the wait).
    go_public_at: when it goes public, as YYYY-MM-DDTHH:MM in IST; a time already past means right away."""
    niche = topic_generator.load_niche_config(settings["niche"], CONFIG_DIR / "niches.json")
    channel = settings.get("channel_name") or active_channel.INFO["name"]
    mode = settings.get("publish_mode", "window")
    if not dry_run:
        cmd_sweep(state, settings)

    queued = None
    if queue_id:
        queued = next((m for m in video_queue.items() if m.get("id") == queue_id), None)
        if not queued:
            raise SystemExit(f"No queued video has the id {queue_id!r}.")
        if not queued.get("voice"):
            check_queued_voice(queued, OUTPUT_DIR / "voice-check" / queued["id"])
        if video_queue.voice_problem(queued):
            raise SystemExit(f"[voice] Not uploading {queue_id}: {video_queue.voice_problem(queued)}. "
                             "Remake it first. Nothing was posted.")
        if video_queue.hold_reason(queued):
            print(f"[queue] {queue_id} is held ({video_queue.hold_reason(queued)}), uploading anyway because you picked it.")
    elif not (manual_topic or forced_format or forced_subject) and github_api.has_github():
        try:
            for m in video_queue.items():  # made before the voice check: listen to them now
                if not m.get("voice"):
                    check_queued_voice(m, OUTPUT_DIR / "voice-check" / m["id"])
            queued = video_queue.next_due(min_age_hours=float(settings.get("min_preview_hours", 12)))
        except Exception as exc:  # noqa: BLE001
            print(f"[queue] could not read the upload queue: {exc}")
    if queued is None and not dry_run and settings.get("upload_only_from_queue", True) and github_api.has_github():
        # Nothing has waited long enough on the board, so nothing goes up today. Make the next
        # video now and queue it for tomorrow, so the owner can watch it first.
        if settings.get("make_when_queue_empty", True) is False and not (manual_topic or forced_format or forced_subject):
            print("[queue] Nothing ready in the queue and make_when_queue_empty is false: no upload today.")
            return {"run_id": None, "skipped": "queue empty"}
        tomorrow = (video_queue.today_ist() + timedelta(days=1)).isoformat()
        print(f"[queue] Nothing ready to upload today. Making one video for the queue, to post from {tomorrow}.")
        cmd_make(state, settings, topic=manual_topic, fmt=forced_format, subject=forced_subject, count=1,
                 spec_path=None, queue=True, first_date=tomorrow)
        return {"run_id": None, "skipped": "queued for review"}
    if queued is None and not (manual_topic or forced_format or forced_subject) \
            and settings.get("make_when_queue_empty", True) is False:
        print("[queue] Nothing due in the queue and make_when_queue_empty is false: no upload today.")
        return {"run_id": None, "skipped": "queue empty"}

    recent = [v["topic"] for v in state["videos"][-20:]]
    notes = owner_notes(settings)
    if queued:
        fmt, subject = queued.get("format") or "story", queued.get("subject")
        topic = {"topic": queued.get("topic", queued["title"]), "angle": "", "pool": "queue", "subject": subject}
        print(f"[queue] Using queued video {queued['id']} ({queued.get('date') or 'no date'}): {queued['title']}")
    elif manual_topic:
        subject = choose_subject(state, settings, niche, forced_subject)
        fmt = choose_format(state, subject_settings(settings, niche, subject), forced_format)
        topic = {"topic": manual_topic, "angle": manual_topic, "pool": "manual", "subject": subject}
    else:
        subject = choose_subject(state, settings, niche, forced_subject)
        fmt = choose_format(state, subject_settings(settings, niche, subject), forced_format)
        topic = topic_generator.pick_topic(
            niche_config=niche,
            format=fmt,
            subject=subject,
            recent_topics=recent,
            performance=performance(state, int(settings.get("analytics_lookback_videos", 30))),
            channel_name=channel,
            owner_notes=notes,
            search_terms=topic_search_terms(niche, subject),
            interview_question=bool(settings.get("shorts_as_interview_questions", True)),
        )
    print(f"[1/8] Format: {fmt}. Subject: {subject}. Topic: {topic['topic']} ({topic['pool']})")

    run_id = now_utc().strftime("%Y%m%d_%H%M%S")
    work_dir = OUTPUT_DIR / run_id
    work_dir.mkdir(parents=True, exist_ok=True)
    thumbnail = None

    if queued:
        files = video_queue.download(queued, work_dir / "queued")
        spec = json.loads(files["spec.json"].read_text(encoding="utf-8"))
        script = {
            "title": spec["title"],
            "description": spec["description"],
            "tags": spec["tags"],
            "scenes": cheatsheet_writer.as_scenes(spec),
        }
        (work_dir / "script.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
        final_mp4 = work_dir / "final.mp4"
        final_mp4.write_bytes(files["video.mp4"].read_bytes())
        thumbnail = work_dir / "thumbnails" / "poster.png"
        thumbnail.parent.mkdir(parents=True, exist_ok=True)
        if "poster.png" in files:
            thumbnail.write_bytes(files["poster.png"].read_bytes())
        else:
            thumbnail = None
        print(f"[2-5/8] Took the finished video from the queue: {final_mp4}")
        if brand_logo.queued_needs_logo(queued):
            # Made before the logo existed, so its frames have none yet.
            print("[logo] added the logo to this older queued video" if brand_logo.stamp(final_mp4)
                  else "[logo] this older queued video goes up without the logo")
    elif fmt in cheatsheet_writer.FORMATS:
        cs_voice = cheatsheet_voice(settings)
        narration.open_session(cs_voice)  # no keys: stop before asking for a script
        look = looks.pick(subject, recent_looks(state))
        print(f"[look] {look['name']}")
        thumbnail = work_dir / "thumbnails" / "poster.png"
        report: dict = {}

        def write(note: str | None) -> dict:
            made = cheatsheet_writer.write_cheatsheet(
                format=fmt, topic=topic["topic"], angle=topic["angle"], niche_config=niche, subject=subject,
                channel_name=channel, language=settings.get("language", "english"),
                owner_notes=notes, redo_note=note, search_term=topic.get("search_term"),
            )
            made["look"] = look
            made["opening"] = hook_test.opening(settings, len(state["videos"]))
            return made

        def draw(made: dict) -> Path:
            print(f"[2/8] Script: {len(made.get('tiles') or made.get('steps') or made.get('rows'))} items, title={made['title']!r}")
            print("[3/8] Voice: your ElevenLabs clone")
            return render_cheatsheet(
                spec=made, work_dir=work_dir / "render", out_mp4=work_dir / "final.mp4",
                fps=settings.get("fps", 30), seed=len(state["videos"]), poster_png=thumbnail,
                voice=cs_voice, report=report,
            )

        spec, final_mp4 = right_length(write, draw)
        script = {
            "title": spec["title"],
            "description": spec["description"],
            "tags": spec["tags"],
            "scenes": cheatsheet_writer.as_scenes(spec),
        }
        (work_dir / "script.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[4/8] Rendered: {final_mp4}")
        heard = voice_gate(spec, work_dir / "script.json", final_mp4, cs_voice, report)
        finished_check(heard, final_mp4)
        set_voice_status(None)
        print(f"[5/8] Thumbnail: {thumbnail}")
    else:
        script = script_writer.write_script(
            topic=topic["topic"],
            angle=topic["angle"],
            niche_config=niche,
            target_seconds=settings.get("video_length_seconds_target", 55),
            channel_name=channel,
        )
        print(f"[2/8] Script: {len(script['scenes'])} scenes, title={script['title']!r}")
        (work_dir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
        voice_used = narration.scene_audio(
            scenes=script["scenes"], voice=narration.clone(settings), work_dir=work_dir / "audio"
        )
        print(f"[3/8] Voice: {voice_used}")
        final_mp4 = render_video(
            scenes=script["scenes"],
            work_dir=work_dir / "render",
            out_mp4=work_dir / "final.mp4",
            fps=settings.get("fps", 30),
            resolution=(settings["resolution"]["width"], settings["resolution"]["height"]),
            brand=channel,
        )
        print(f"[4/8] Rendered: {final_mp4}")
        finished_check({"ok": True}, final_mp4)
        set_voice_status(None)
        thumbs = thumbnail_generator.generate_thumbnails(
            variant_texts=[script["title"]], out_dir=work_dir / "thumbnails", badge=channel
        )
        thumbnail = thumbs[0] if thumbs else None
        print(f"[5/8] Thumbnail: {thumbnail}")

    saved = (spec.get("_upload") or {}) if queued else {}
    if not queued and fmt in cheatsheet_writer.FORMATS and spec.get("_safety"):
        saved = {**saved, "safety": spec["_safety"]}  # checked on the script, before the render
    try:
        if saved.get("safety"):
            safety = saved["safety"]
            print("[6/8] Using the safety check made on the script, before the render")
        else:
            safety = content_safety_check.check_script_safety(
                title=script["title"], description=script["description"], scenes=script["scenes"]
            )
    except Exception as exc:  # noqa: BLE001 - AI busy, out of quota or key refused
        if queued and queue_id:
            # The owner watched this finished video and pressed Upload now on the board,
            # so their press is the review. Don't fail the upload because the AI is busy.
            safety = {"safe": True, "concerns": [], "reasoning": f"AI check unavailable ({str(exc)[:80]}); approved by the owner's Upload now."}
        else:
            # Unattended runs stay private when the check can't run.
            safety = {"safe": False, "concerns": ["The AI safety check could not run, so the video stays private."],
                      "reasoning": str(exc)[:160]}
    print(f"[6/8] Check: safe={safety['safe']} concerns={safety['concerns']}")
    try:
        captions = saved.get("captions") or social.write_captions(script=script, channel_name=channel)
    except Exception as exc:  # noqa: BLE001 - cross-post captions are optional
        print(f"[6/8] Cross-post captions skipped: {str(exc)[:120]}")
        captions = {}

    long_video = link_long_video(script, topic, settings, dry_run=dry_run)

    yt_cfg = settings.get("youtube", {})
    publish_at = None
    privacy = "private"
    if safety["safe"] and mode == "auto":
        privacy = "public"
    elif safety["safe"] and mode == "window":
        publish_at = iso(publish_time(now_utc(), settings, len(state["videos"])))
    if safety["safe"] and go_public_at:
        ist = timezone(timedelta(hours=5, minutes=30))
        when = datetime.fromisoformat(go_public_at).replace(tzinfo=ist).astimezone(timezone.utc)
        if when <= now_utc() + timedelta(minutes=2):
            privacy, publish_at = "public", None
        else:
            privacy, publish_at = "private", iso(when)
        print(f"[6/8] Go-public time chosen on the board: {go_public_at} IST")
    from engine import titles  # imported here to keep this change apart from the imports above

    cleaned = titles.clean(script["title"], search_term=topic.get("search_term"))
    if cleaned != script["title"]:
        print(f"[6/8] Title rules: {titles.changes(script['title'], cleaned)}")
        script["title"] = cleaned
    episode = None
    if safety["safe"]:
        episode = series.next_episode(settings, state["videos"],
                                      series.public_day({"publish_at": publish_at, "created_at": iso(now_utc())}))
    if episode:
        script["title"] = series.title(script["title"], episode)
        print(f"[6/8] Series: episode {episode['episode']} of {episode['name']!r}")
        if not dry_run:
            print(f"[6/8] Opening line {series.opening_text(episode)!r}: "
                  + ("added" if series.stamp_opening(final_mp4, episode) else "skipped"))
    video_id = yt.upload_video(
        video_path=final_mp4,
        thumbnail_path=thumbnail,
        title=script["title"],
        description=script["description"],
        tags=script["tags"],
        category_id=yt_cfg.get("category_id", "28"),
        privacy_status=privacy,
        publish_at=publish_at,
        default_language=yt_cfg.get("default_language") or ("hi" if settings.get("language") == "hinglish" else "en"),
        contains_synthetic_media=yt_cfg.get("contains_synthetic_media"),
        dry_run=dry_run,
    )
    print(f"[7/8] Upload: id={video_id} privacy={privacy} publish_at={publish_at} dry_run={dry_run}")

    record = {
        "run_id": run_id,
        "topic": topic["topic"],
        "pool": topic.get("pool"),
        "subject": subject,
        "format": fmt,
        "look": ((spec if fmt in cheatsheet_writer.FORMATS or queued else {}) or {}).get("look", {}).get("name"),
        "opening": ((spec if fmt in cheatsheet_writer.FORMATS or queued else {}) or {}).get("opening"),
        # The script's A-or-B outro: said at the end and asked again in the first comment.
        "comment_question": ((spec if fmt in cheatsheet_writer.FORMATS or queued else {}) or {}).get("outro"),
        "title": script["title"],
        "video_id": video_id,
        "publish_mode": mode if safety["safe"] else "held",
        "privacy_status": privacy,
        "publish_at": publish_at,
        "safety": safety,
        "captions": captions,
        "artifact": os.environ.get("SHORT_ARTIFACT_NAME"),
        "queue_id": queued["id"] if queued else None,
        "dry_run": dry_run,
        "created_at": iso(now_utc()),
        "long_video": {"id": long_video["id"], "title": long_video.get("title", ""),
                       "why": long_video.get("why", "related")} if long_video else None,
    }
    if episode:
        record["series"] = episode
    # Pending until done; records from before these features have no field and are left alone.
    if (settings.get("playlists") or {}).get("enabled", True):
        record["playlist"] = {"status": "pending", "text": " ".join([topic.get("pool") or "", *script.get("tags", [])])[:300]}
    if (settings.get("first_comment") or {}).get("enabled", True):
        record["first_comment"] = {"status": "pending"}
    if privacy == "public":
        record["published_at"] = record["created_at"]

    if not dry_run:
        state["videos"].append(record)
        save_state(state)
        after_upload(record, settings)
        if privacy == "public":
            crosspost_record(record, settings, video_path=final_mp4)
        else:
            gh(github_api.ensure_label, REVIEW_LABEL, "fbca04", "A Short waiting to go public")
            labels = [REVIEW_LABEL]
            if not safety["safe"]:
                gh(github_api.ensure_label, ATTENTION_LABEL, "d93f0b", "The automatic check held this Short")
                labels.append(ATTENTION_LABEL)
            prefix = "Held" if not safety["safe"] else ("Scheduled" if publish_at else "Review")
            record["issue"] = gh(
                github_api.create_issue,
                title=f"[{prefix}] {script['title']}",
                body=review_issue_body(record, script, captions, settings),
                labels=labels,
            )
        save_state(state)
        if queued:
            # The video is on YouTube now, so it leaves the queue.
            gh(video_queue.remove, queued)
            if queued.get("issue"):
                where = f"See #{record['issue']}." if record.get("issue") else f"{yt.video_url(video_id)}"
                gh(github_api.comment, queued["issue"], f"Uploaded to YouTube today. {where}")
                gh(github_api.close_issue, queued["issue"])
    print(f"[8/8] Done. issue={record.get('issue')}")
    return record


def cmd_approve(state: dict, settings: dict, issue: int | None, record: dict | None = None) -> None:
    record = record or find_by_issue(state, issue)
    if record.get("crossposted_at") and record.get("privacy_status") == "public":
        gh(github_api.comment, issue, "This Short is already public and cross-posted.")
        return
    yt.set_privacy(record["video_id"], "public")
    record.update(privacy_status="public", published_at=iso(now_utc()), approved=True, rejected=False)
    save_state(state)
    crosspost_record(record, settings, video_path=None)
    after_upload(record, settings)
    save_state(state)


def cmd_reject(state: dict, settings: dict, issue: int | None, record: dict | None = None) -> None:
    record = record or find_by_issue(state, issue)
    was_public = record.get("privacy_status") == "public"
    yt.set_privacy(record["video_id"], "private")
    note = (
        "It was already public, so it is private again now. Posts already made on other sites stay up."
        if was_public
        else "It stays private and will not be published."
    )
    record.update(privacy_status="private", publish_at=None, rejected=True)
    save_state(state)
    gh(github_api.comment, issue, note)
    gh(github_api.close_issue, issue, "not_planned")


def _slug(text: str) -> str:
    out = "".join(c.lower() if c.isalnum() else "-" for c in text)
    return "-".join(filter(None, out.split("-")))[:40] or "video"


def cheatsheet_voice(settings: dict, enabled: bool = True) -> dict | None:
    """The owner's voice clone, or None for a music-only test render (never queued or posted)."""
    return narration.clone(settings) if enabled else None


def right_length(write, draw, attempts: int = 2, check: bool = True) -> tuple[dict, Path]:
    """write(note) -> spec, draw(spec) -> video. Each script is checked for safety and accuracy
    (and fixed) before any voice or frame is made. A script that would not make a 50 to 60 second
    video is written once more (draw stops before any frame is drawn)."""
    note = None
    for attempt in range(1, attempts + 1):
        spec = write(note)
        if check:
            spec = checked_script(spec, write, note)
        try:
            return spec, draw(spec)
        except narration.WrongLength as exc:
            if attempt == attempts:
                raise
            change = "longer: use more words, near 148" if exc.seconds < narration.MIN_SECONDS else "shorter: use fewer words, near 132"
            note = f"The last script made a {exc.seconds:.0f} second video. Make the spoken lines {change}."
            print(f"[length] {exc}; writing the script again")
    raise AssertionError("unreachable")


SCRIPT_FIXES = 1  # rewrites of a flagged script before the make stops


def checked_script(spec: dict, write, note: str | None) -> dict:
    """The safety and accuracy check, run on the script before the voice and the render, so a
    mistake is fixed while it costs only a rewrite. A flagged script is written again with the
    concerns as the note and checked again. The verdict is saved in spec["_safety"], so the
    upload doesn't ask again. When the check can't run (AI busy), it is left for the upload."""
    for fix in range(SCRIPT_FIXES + 1):
        try:
            verdict = content_safety_check.check_script_safety(
                title=spec.get("title", ""), description=spec.get("description", ""),
                scenes=cheatsheet_writer.as_scenes(spec))
        except Exception as exc:  # noqa: BLE001 - AI busy, out of quota or key refused
            print(f"[check] script check left for upload: {str(exc)[:100]}")
            spec.pop("_safety", None)
            return spec
        verdict = {**verdict, "checked_at": iso(now_utc()), "fixes": fix}
        spec["_safety"] = verdict
        if verdict.get("safe"):
            print(f"[check] script passed{' after ' + str(fix) + ' fix' if fix else ''}")
            return spec
        concerns = [str(c) for c in verdict.get("concerns") or []] or [str(verdict.get("reasoning", ""))]
        if fix == SCRIPT_FIXES:
            raise ScriptFlagged("the safety check still flagged the script after a rewrite: " + " ".join(concerns)[:240])
        print(f"[check] script flagged, writing it again: {concerns}")
        fix_note = ("The safety and accuracy check flagged the last script. Fix exactly these and keep "
                    "the rest: " + " ".join(f"({i}) {c}" for i, c in enumerate(concerns, 1)))
        spec = write(f"{note}\n- {fix_note}" if note else fix_note)
    raise AssertionError("unreachable")


def finished_check(heard: dict, video: Path) -> None:
    """The last gate on a finished video: your voice is in it and it is 50 to 60 seconds long."""
    if not heard.get("ok"):
        raise narration.VoiceUnavailable("missing", f"your voice can't be heard in the video: {heard.get('reason')}")
    seconds = probe_seconds(video)
    if not narration.MIN_SECONDS - 0.1 <= seconds <= narration.MAX_SECONDS + 0.1:
        raise narration.WrongLength(seconds)


def cmd_make(
    state: dict,
    settings: dict,
    *,
    topic: str | None,
    fmt: str | None,
    subject: str | None,
    count: int,
    spec_path: str | None,
    language: str | None = None,
    voice_on: bool = True,
    queue: bool = False,
    first_date: str | None = None,
    look: str | None = None,
) -> list[Path]:
    """Makes videos only: no upload, no posting, no change to data/state.json.
    Output goes to output/made/<time>_<title>/ (video.mp4, poster.png, spec.json)."""
    niche = topic_generator.load_niche_config(settings["niche"], CONFIG_DIR / "niches.json")
    channel = settings.get("channel_name") or active_channel.INFO["name"]
    language = cheatsheet_writer.normalize_language(language or settings.get("language"))
    made: list[Path] = []
    recent = [v["topic"] for v in state["videos"][-20:]]
    look_recent = recent_looks(state)
    fake_state = {"videos": list(state["videos"])}
    notes = owner_notes(settings)
    cs_voice = cheatsheet_voice(settings, voice_on)
    if queue and not cs_voice:
        raise SystemExit("A queued video needs your voice: drop --no-voice or --queue.")
    if cs_voice:
        narration.open_session(cs_voice)  # no keys: stop before asking for a script
    if queue and not github_api.has_github():
        print("[make] The upload queue lives on GitHub; run this from the Make videos workflow to queue videos.")
        queue = False
    dates: list[str | None] = [None] * max(1, count)
    if queue:
        dates = video_queue.assign_dates(video_queue.parse_date(first_date), max(1, count), video_queue.taken_dates())
    for i in range(max(1, count)):
        if spec_path:
            given = json.loads(Path(spec_path).read_text(encoding="utf-8"))
            given.setdefault("brand", channel)
            given.setdefault("format", "story" if given.get("steps") else "spotlight" if given.get("rows") else "grid")
            if given["format"] == "grid":
                given.setdefault("seconds", 12)
            elif given["format"] == "story":
                given.setdefault("seconds_per_step", 4)
            else:
                given.setdefault("seconds_per_row", 3)
            this_subject = given.get("subject")
        else:
            this_subject = choose_subject(fake_state, settings, niche, subject)
            narrowed = subject_settings(settings, niche, this_subject)
            this_fmt = fmt or (format_for_topic(topic) if topic else None) or choose_format(fake_state, {**narrowed, "formats": {
                k: v for k, v in narrowed.get("formats", {}).items() if k in cheatsheet_writer.FORMATS} or {"story": 1}}, None)
            if topic:
                t = {"topic": topic, "angle": topic}
            else:
                t = topic_generator.pick_topic(
                    niche_config=niche, format=this_fmt, subject=this_subject, recent_topics=recent,
                    channel_name=channel, owner_notes=notes, search_terms=topic_search_terms(niche, this_subject),
                    interview_question=bool(settings.get("shorts_as_interview_questions", True)),
                )
            print(f"[make {i + 1}/{count}] {this_fmt} / {this_subject}: {t['topic']}")
        # chosen on the board's Designs gallery, else picked for the subject
        this_look = looks.by_name(look) if look else (spec_path and given.get("look")) or looks.pick(
            this_subject, look_recent, seed=len(state["videos"]) + i)

        def write(note: str | None) -> dict:
            if spec_path:
                return {**given, "look": this_look}
            made_spec = cheatsheet_writer.write_cheatsheet(
                format=this_fmt, topic=t["topic"], angle=t["angle"], niche_config=niche,
                subject=this_subject, channel_name=channel, language=language,
                owner_notes=notes, redo_note=note, search_term=t.get("search_term"),
            )
            made_spec.update(topic=t["topic"], look=this_look,
                             opening=hook_test.opening(settings, len(state["videos"]) + i))
            return made_spec

        report: dict = {}
        out: dict = {}

        def draw(spec: dict) -> Path:
            title = spec.get("title") or f"{spec.get('title_top', '')} {spec.get('title_bottom', '')}"
            out_dir = OUTPUT_DIR / "made" / f"{now_utc().strftime('%Y%m%d_%H%M%S')}_{i + 1}_{_slug(title)}"
            out_dir.mkdir(parents=True, exist_ok=True)
            out.update(dir=out_dir, title=title)
            print(f"[look] {spec['look']['name']}")
            (out_dir / "spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
            return render_cheatsheet(
                spec=spec, work_dir=out_dir / "render", out_mp4=out_dir / "video.mp4",
                fps=settings.get("fps", 30), seed=len(state["videos"]) + i,
                poster_png=out_dir / "poster.png", voice=cs_voice, report=report,
            )

        spec, video = right_length(write, draw, attempts=1 if spec_path else 2, check=not spec_path)
        out_dir, title = out["dir"], out["title"]
        if not spec_path:
            recent.append(t["topic"])
            fake_state["videos"].append({"topic": t["topic"], "format": this_fmt, "subject": this_subject})
        look_recent.append(spec["look"]["name"])
        heard = voice_gate(spec, out_dir / "spec.json", video, cs_voice, report)
        if cs_voice:
            finished_check(heard, video)
            set_voice_status(None)
        if spec.get("description"):
            (out_dir / "youtube.txt").write_text(
                f"{spec.get('title', '')}\n\n{spec['description']}\n\nTags: {', '.join(spec.get('tags', []))}\n",
                encoding="utf-8",
            )
        print(f"[make] {video}")
        made.append(video)
        if queue:
            spec = precheck(spec, out_dir, settings.get("channel_name") or active_channel.INFO["name"])
            item = video_queue.add(
                out_dir, spec=spec, topic=spec.get("topic") or title, subject=spec.get("subject"),
                post_date=dates[i], made_at=iso(now_utc()), voice=heard,
            )
            print(f"[queue] Added {item['id']} for {item['date'] or 'the next free day'}")
        if spec_path:
            break
    return made


def cmd_queue() -> None:
    queue = video_queue.items()
    for m in queue:
        if not m.get("voice"):
            try:
                check_queued_voice(m, OUTPUT_DIR / "voice-check" / m["id"])
            except Exception as exc:  # noqa: BLE001
                print(f"[queue] could not check the voice of {m.get('id')}: {str(exc)[:120]}")
    text = video_queue.summary(queue)
    print(text)
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write("## Upload queue\n\n" + text + "\n")


def precheck(spec: dict, out_dir: Path, channel: str) -> dict:
    """Runs the safety check and writes the cross-post captions while a video is made, and saves
    both into its spec.json, so Upload now later needs no AI. Never fails the make: anything that
    can't run now is simply left for the upload to try."""
    script = {"title": spec.get("title", ""), "description": spec.get("description", ""),
              "tags": spec.get("tags", []), "scenes": cheatsheet_writer.as_scenes(spec)}
    done: dict = {"checked_at": iso(now_utc())}
    if spec.get("_safety"):
        done["safety"] = spec.pop("_safety")  # checked on the script, before the render
    else:
        try:
            done["safety"] = content_safety_check.check_script_safety(
                title=script["title"], description=script["description"], scenes=script["scenes"])
        except Exception as exc:  # noqa: BLE001
            print(f"[precheck] safety check left for upload: {str(exc)[:100]}")
    try:
        done["captions"] = social.write_captions(script=script, channel_name=channel)
    except Exception as exc:  # noqa: BLE001
        print(f"[precheck] captions left for upload: {str(exc)[:100]}")
    spec["_upload"] = done
    (out_dir / "spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[precheck] saved: {', '.join(k for k in ('safety', 'captions') if k in done) or 'nothing'}")
    return spec


def voice_gate(spec: dict, spec_file: Path, video: Path, voice: dict | None, report: dict) -> dict:
    """Listens to a finished video for its voice-over and saves the result in its spec
    (spec["_voice"]). Returns voice_check.check()'s answer; "ok" is False when the video
    was meant to have a voice and none is heard."""
    if voice:
        voice = {"name": "your voice clone", "provider": "elevenlabs"}
    heard = voice_check.check(video, voice=voice, report=report)
    spec["_voice"] = video_queue.voice_meta(heard)
    spec_file.write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[voice] {voice_check.label(heard)}"
          + (f", {heard['speech_seconds']} s of speech in {heard['seconds']} s" if "speech_seconds" in heard else ""))
    return heard


def check_queued_voice(m: dict, work_dir: Path) -> dict:
    """Listens to a queued video made before the voice check existed and saves the result on it."""
    video = video_queue.download_video(m, work_dir)
    if not video:
        return {"status": "missing", "ok": False, "reason": "the queued video file is missing"}
    # Its spec says which voice it was made with; without that it counts as the free voice.
    used: dict = {}
    spec_asset = m.get("_assets", {}).get("spec.json")
    if spec_asset:
        spec_file = github_api.download_release_asset(spec_asset, work_dir / "spec.json")
        used = json.loads(spec_file.read_text(encoding="utf-8")).get("voice_used") or {}
    if used.get("engine") == "elevenlabs":
        voice = {"name": "your voice clone", "provider": "elevenlabs"}
    else:
        voice = {**narration.voice_for(m.get("language") or "english"), "provider": "edge-tts"}
    heard = voice_check.check(video, voice=voice)
    video_queue.set_voice(m, heard)
    video_queue.save(m)
    print(f"[queue] {m.get('id')}: {voice_check.label(heard)}")
    return heard


def remake(settings: dict, *, topic: str, fmt: str, subject: str | None,
           language: str | None, note: str, out_dir: Path, seed: int, old_look: str | None = None,
           look_recent: list[str] | None = None) -> dict:
    """Makes a video again from the same topic, following the owner's note."""
    niche = topic_generator.load_niche_config(settings["niche"], CONFIG_DIR / "niches.json")
    cs_voice = cheatsheet_voice(settings)
    narration.open_session(cs_voice)  # no keys: stop before asking for a script
    look = looks.pick(subject, look_recent, avoid=old_look, seed=seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict = {}

    def write(length_note: str | None) -> dict:
        made = cheatsheet_writer.write_cheatsheet(
            format=fmt if fmt in cheatsheet_writer.FORMATS else "story", topic=topic, angle=topic,
            niche_config=niche, subject=subject, channel_name=settings.get("channel_name") or active_channel.INFO["name"],
            language=language or settings.get("language"), owner_notes=owner_notes(settings),
            redo_note=f"{note}\n- {length_note}" if length_note else note,
        )
        made.update(topic=topic, look=look, opening=hook_test.opening(settings, seed))
        return made

    def draw(made: dict) -> Path:
        (out_dir / "spec.json").write_text(json.dumps(made, indent=2, ensure_ascii=False), encoding="utf-8")
        return render_cheatsheet(
            spec=made, work_dir=out_dir / "render", out_mp4=out_dir / "video.mp4", fps=settings.get("fps", 30),
            seed=seed, poster_png=out_dir / "poster.png", voice=cs_voice, report=report,
        )

    spec, video = right_length(write, draw)
    finished_check(voice_gate(spec, out_dir / "spec.json", video, cs_voice, report), video)
    set_voice_status(None)
    return precheck(spec, out_dir, settings.get("channel_name") or active_channel.INFO["name"])


def cmd_comment(state: dict, settings: dict, issue: int, body: str) -> str:
    """Acts on an owner's comment on a video issue. Returns the command it ran."""
    parts = (body or "").strip().split(None, 1)
    word = parts[0].lower() if parts else ""
    rest = parts[1].strip() if len(parts) > 1 else ""
    queued = video_queue.find_by_issue(issue) if word in ("/date", "/remove", "/redo", "/feedback") else None
    record = next((v for v in state["videos"] if v.get("issue") == issue), None)
    return run_command(state, settings, word, rest, queued=queued, record=record, issue=issue)


def cmd_board(state: dict, settings: dict, command: str, target: str, note: str,
              layout: str = "", language: str = "") -> str:
    """A command from the board's buttons. target is a queue id or a YouTube video id."""
    word = "/" + command.strip().lstrip("/").lower()
    queued = next((m for m in video_queue.items() if m.get("id") == target), None)
    record = next((v for v in state["videos"] if target and target in (v.get("video_id"), v.get("run_id"))), None)
    if not (queued or record):
        raise SystemExit(f"No queued or uploaded video has the id {target!r}.")
    return run_command(state, settings, word, (note or "").strip(), queued=queued, record=record,
                       issue=(queued or record).get("issue"), layout=layout, language=language)


def run_command(state: dict, settings: dict, word: str, rest: str, *, queued: dict | None,
                record: dict | None, issue: int | None, layout: str = "", language: str = "") -> str:
    """layout and language: the choices in the board's Remake dialog; empty keeps the usual ones."""
    if word == "/approve":
        cmd_approve(state, settings, issue, record)
    elif word == "/reject":
        cmd_reject(state, settings, issue, record)
    elif word == "/feedback":
        if not rest:
            github_api.comment(issue, "Add your note after `/feedback`, for example `/feedback more real-world examples`.")
            return word
        title = (queued or record or {}).get("title")
        feedback.add(rest, issue=issue, title=title)
        github_api.comment(issue, "Saved. Every video made from now on will follow this note. "
                                  "To remake this video with it, comment `/redo` and the change you want.")
    elif word == "/date":
        if not queued:
            github_api.comment(issue, "Only a video waiting in the queue can get a new date.")
            return word
        try:
            new = video_queue.parse_date(rest)
        except ValueError as exc:
            github_api.comment(issue, str(exc))
            return word
        if new and new < video_queue.today_ist():
            github_api.comment(issue, "That date has passed. Pick today or a later day.")
            return word
        queued["date"] = new.isoformat() if new else None
        video_queue.save(queued)
        others = [m for m in video_queue.items() if m.get("date") == queued["date"] and m["id"] != queued["id"]]
        clash = f" Another queued video ({others[0].get('title')}) also has that date; they'll go on consecutive days." if queued["date"] and others else ""
        github_api.comment(issue, f"This video will now post on {queued['date'] or 'the next free day'}.{clash}")
    elif word == "/priority":
        if not queued:
            github_api.comment(issue, "Only a video waiting in the queue can be moved up.")
            return word
        queued.update(priority=True, date=video_queue.today_ist().isoformat())
        video_queue.save(queued)
        held = video_queue.hold_reason(queued)
        github_api.comment(issue, f"Moved to the front, but it is held ({held}) so it won't post. Remake it with `/redo`."
                           if held else "Moved to the front. It skips the wait and goes up at the next daily run.")
    elif word == "/remove":
        if not queued:
            github_api.comment(issue, "This video isn't in the queue any more.")
            return word
        video_queue.remove(queued)
        github_api.comment(issue, "Removed from the queue. It won't be uploaded.")
        github_api.close_issue(issue, "not_planned")
    elif word == "/redo":
        note = rest or "Make it clearer and more visual."
        out_dir = OUTPUT_DIR / "redo" / now_utc().strftime("%Y%m%d_%H%M%S")
        if queued:
            # "new style" (typed as /redo new style) remakes an older queued video in
            # Hinglish with the layout its topic gets today, instead of its original language and format.
            fresh = note.lower().startswith("new style")
            q_topic = queued.get("topic") or queued["title"]
            q_fmt = layout or (format_for_topic(q_topic) if fresh else (queued.get("format") or "story"))
            q_lang = language or ("hinglish" if fresh else queued.get("language"))
            spec = remake(settings, topic=q_topic, fmt=q_fmt,
                          subject=queued.get("subject"), language=q_lang,
                          note=note, out_dir=out_dir, seed=queued.get("redo_count", 0) + 7,
                          old_look=queued.get("look"), look_recent=recent_looks(state))
            video_queue.replace_files(queued, out_dir)
            queued.update(title=spec["title"], redo_note=note, redo_count=queued.get("redo_count", 0) + 1,
                          format=spec.get("layout") or spec.get("format"), language=spec.get("language", q_lang),
                          look=spec["look"]["name"],
                          updated_at=iso(now_utc()))
            video_queue.set_voice(queued, spec.get("_voice"))
            video_queue.save(queued)
            github_api.comment(issue, f"Remade with your note: {note}\n\nThe new video replaced the old one in the "
                                      f"[draft release]({queued.get('release_url')}). Its date stays "
                                      f"{queued.get('date') or 'the next free day'}.")
        elif record:
            if record.get("redone_as"):
                # A second press (or a press before the board refreshed) would make a duplicate.
                msg = (f"This upload was already remade (queue id {record['redone_as']}). Remake that one "
                       f"from the Queue if it needs more changes.")
                print(f"[redo] {msg}")
                if issue:
                    github_api.comment(issue, msg)
                return word
            if record.get("privacy_status") == "public":
                github_api.comment(issue, "This video is already public, so I won't replace it. Your note is saved as feedback instead.")
                feedback.add(note, issue=issue, title=record.get("title"))
                return word
            spec = remake(settings, topic=record["topic"], fmt=layout or record.get("format") or "story",
                          subject=record.get("subject"), language=language or settings.get("language"), note=note,
                          out_dir=out_dir, seed=len(state["videos"]) + 7,
                          old_look=record.get("look"), look_recent=recent_looks(state))
            item = video_queue.add(out_dir, spec=spec, topic=record["topic"], subject=record.get("subject"),
                                   post_date=video_queue.today_ist().isoformat(), made_at=iso(now_utc()),
                                   voice=spec.get("_voice"))
            item["redo_note"] = note
            video_queue.save(item)
            if record.get("video_id"):
                yt.set_privacy(record["video_id"], "private")
            record.update(privacy_status="private", publish_at=None, rejected=True, redone_as=item["id"])
            save_state(state)
            github_api.comment(issue, f"Remade with your note: {note}\n\nThis upload stays private. The new version is "
                                      f"first in the queue and goes up once you've had time to watch it.")
            github_api.close_issue(issue, "not_planned")
        else:
            github_api.comment(issue, "I couldn't find this video in the queue or in the uploads.")
    else:
        print(f"[comment] Not a command: {word!r}")
    return word


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command")
    create = sub.add_parser("create")
    create.add_argument("--dry-run", action="store_true")
    create.add_argument("--topic", default=None)
    create.add_argument("--format", choices=[*cheatsheet_writer.FORMATS, "explainer"], default=None)
    create.add_argument("--subject", default=None, help="programming, ai, devops or cloud (default: rotate)")
    create.add_argument("--language", choices=["english", "hinglish"], default=None)
    create.add_argument("--queue-id", default=None, help="upload this queued video now")
    create.add_argument("--go-public-at", default=None, help="YYYY-MM-DDTHH:MM in IST")
    make = sub.add_parser("make", help="make videos only: no upload, no posting")
    make.add_argument("--topic", default=None)
    make.add_argument("--format", choices=list(cheatsheet_writer.FORMATS), default=None)
    make.add_argument("--subject", default=None, help="programming, ai, devops or cloud (default: rotate)")
    make.add_argument("--count", type=int, default=1)
    make.add_argument("--spec", default=None, help="render this JSON spec as is (no Gemini needed)")
    make.add_argument("--language", choices=["english", "hinglish"], default=None,
                      help="on-screen text and voice-over (default: settings, else english)")
    make.add_argument("--no-voice", action="store_true", help="music-only test render, never queued")
    make.add_argument("--queue", action="store_true", help="add the videos to the upload queue (GitHub only)")
    make.add_argument("--first-date", default=None, help="queue from this day (YYYY-MM-DD), one video a day")
    make.add_argument("--look", type=looks.canonical, choices=sorted(looks.LOOKS), default=None, help="colour look for every video (default: picked per video)")
    sub.add_parser("sweep")
    rep = sub.add_parser("report", help="weekly channel report from YouTube Analytics")
    rep.add_argument("--sample", action="store_true", help="made-up numbers, no keys needed, nothing posted")
    sub.add_parser("channel", help="save channel numbers and recent uploads for the board")
    sub.add_parser("insights", help="save the deeper channel analysis (data/insights.json)")
    sub.add_parser("ideas", help="save trending video ideas for the board (data/ideas.json)")
    board = sub.add_parser("board", help="run a command from the board's buttons")
    board.add_argument("--cmd", required=True, choices=["approve", "reject", "feedback", "redo", "date", "remove", "priority"])
    board.add_argument("--target", required=True, help="queue id or YouTube video id")
    board.add_argument("--note", default="")
    board.add_argument("--layout", default="", help="remake with this layout")
    board.add_argument("--language", default="", choices=["", "english", "hinglish"], help="remake in this language")
    sub.add_parser("suggest-latest", help="turn the latest weekly report's advice into suggestions on the board")
    sub.add_parser("queue", help="list the upload queue")
    com = sub.add_parser("comment", help="act on an issue comment; the text comes from COMMENT_BODY")
    com.add_argument("--issue", type=int, required=True)
    for name in ("approve", "reject"):
        p = sub.add_parser(name)
        p.add_argument("--issue", type=int, required=True)
    # Backwards compatible: `python main.py --dry-run` still means create.
    parser.add_argument("--dry-run", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--topic", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args()

    try:
        run(args)
    except NO_VIDEO as exc:
        command = args.command or "create"
        set_voice_status(exc, {"create": "today's video", "make": "Make videos", "board": "a remake", "comment": "a remake"}.get(command, command))
        issue = getattr(args, "issue", None)
        if issue:
            gh(github_api.comment, issue, f"No video was made, and the queue is unchanged: {exc}")
        raise SystemExit(f"[no video] {exc}. Nothing was queued or posted.")


def run(args: argparse.Namespace) -> None:
    settings = load_settings()
    if getattr(args, "language", None) and args.command == "create":
        settings["language"] = args.language
    state = load_state()
    command = args.command or "create"
    writes = command in ("create", "make", "ideas", "report") or (command == "board" and args.cmd == "redo")
    if writes and not active_channel.INFO.get("can_make"):
        raise SystemExit(f"Videos cannot be made for {active_channel.INFO['name']} yet: its video engine is not built.")
    # A channel without its own writer only draws scripts saved in channels/<id>/scripts: the
    # general writer would invent cricket numbers and draw them on a programming layout.
    if writes and active_channel.INFO.get("ready_scripts_only"):
        invents = any(getattr(args, a, None) for a in ("topic", "format", "subject"))
        if not (command == "make" and args.spec) and not (command == "create" and not invents):
            raise SystemExit(f"{active_channel.INFO['name']} makes videos from ready scripts only: "
                             "pick one in channels/cricket/scripts (main.py make --spec FILE).")
    if command == "create":
        record = cmd_create(
            state, settings, dry_run=args.dry_run, manual_topic=args.topic,
            forced_format=getattr(args, "format", None), forced_subject=getattr(args, "subject", None),
            queue_id=getattr(args, "queue_id", None), go_public_at=getattr(args, "go_public_at", None),
        )
        print(json.dumps({k: v for k, v in record.items() if k != "captions"}, indent=2, ensure_ascii=False))
    elif command == "make":
        cmd_make(
            state, settings, topic=args.topic, fmt=args.format, subject=args.subject,
            count=min(max(args.count, 1), 10), spec_path=args.spec,
            language=args.language, voice_on=not args.no_voice,
            queue=args.queue, first_date=args.first_date, look=args.look,
        )
    elif command == "sweep":
        cmd_sweep(state, settings)
    elif command == "report":
        cmd_report(state, settings, sample=args.sample)
    elif command == "channel":
        cmd_channel()
    elif command == "insights":
        cmd_insights()
    elif command == "ideas":
        cmd_ideas()
    elif command == "board":
        cmd_board(state, settings, args.cmd, args.target, args.note, args.layout, args.language)
    elif command == "suggest-latest":
        from engine import suggestions

        latest = latest_report()
        added = suggestions.add(latest.get("changes") or [], source=f"Weekly report {latest['start']} to {latest['end']}",
                                settings=load_settings(), link=f"#{latest['issue']}" if latest.get("issue") else None)
        for a in added:
            print(f"- [{a['kind']}] {a['title']}")
    elif command == "queue":
        cmd_queue()
    elif command == "comment":
        cmd_comment(state, settings, args.issue, os.environ.get("COMMENT_BODY", ""))
    elif command == "approve":
        cmd_approve(state, settings, args.issue)
    elif command == "reject":
        cmd_reject(state, settings, args.issue)


if __name__ == "__main__":
    main()
