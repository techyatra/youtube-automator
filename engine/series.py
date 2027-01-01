"""A named, numbered Shorts series, run as a half-and-half test (owner's choice, Dec 31 2026).

While the test runs, every other public Short is the next episode: its title ends in
"| <name> Part N", it opens with the same line on screen ("<name> · Part N", first 3.5 s,
beside the logo) and it goes into the series playlist (one playlist for the whole series). The rest upload as usual, as the
comparison. It is decided at upload time, so reordering or removing queued videos
never leaves a gap or an episode out of order. A held video gets no number.

settings["series"] = {"name": "...", "start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}
The dates are the day a Short goes public, in IST. After the end date no new episodes
are numbered. data/insights.json compares the two halves under "series_test".
"""

from __future__ import annotations

import os
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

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
    tag = f" | {episode['name']} Part {episode['episode']}"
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


# The opening line: the same words on every episode, laid over the first seconds beside the
# logo (top left, where no layout draws). It is added at upload, when the episode number is
# known, so it costs no voice credits and never leaves a gap when the queue is reordered.
OPENING_SECONDS = 3.5
PILL_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;background:transparent}
#w{display:inline-block;padding:24px}
#p{display:inline-flex;align-items:center;gap:14px;padding:14px 30px 14px 24px;border-radius:999px;
background:#1769d2;color:#fff;font:800 40px "Noto Sans","Inter","Segoe UI",Arial,sans-serif;letter-spacing:.5px;
box-shadow:0 8px 22px rgba(10,20,50,.28);white-space:nowrap}
#p b{font-weight:800;color:#ffd23f}
#d{width:12px;height:12px;border-radius:50%;background:#f28c28}
</style></head><body><div id="w"><div id="p"></div></div><script>
window.setPill=(name,part)=>{const e=document.getElementById("p");
e.innerHTML="";e.append(document.createTextNode(name));const d=document.createElement("span");d.id="d";e.append(d);
const b=document.createElement("b");b.textContent="Part "+part;e.append(b);};
</script></body></html>"""


def opening_text(episode: dict) -> str:
    return f"{episode['name']} · Part {episode['episode']}"


def pill_png(episode: dict, out: Path) -> Path:
    """The opening line as a transparent PNG, drawn by the same Chromium as the videos."""
    from playwright.sync_api import sync_playwright

    launch: dict = {}
    if os.environ.get("PLAYWRIGHT_CHROMIUM_PATH"):
        launch["executable_path"] = os.environ["PLAYWRIGHT_CHROMIUM_PATH"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**launch)
        page = browser.new_page(viewport={"width": 1000, "height": 200})
        page.set_content(PILL_HTML)
        page.evaluate("([n, p]) => setPill(n, p)", [episode["name"], episode["episode"]])
        page.locator("#w").screenshot(path=str(out), omit_background=True)  # room for the soft shadow
        browser.close()
    return out


def stamp_opening(mp4: Path, episode: dict, *, x: int = 126, y: int = 20) -> bool:
    """Lays the opening line over the first OPENING_SECONDS of a finished 1080x1920 Short, in
    place; the sound is copied untouched. False, and the file left as it was, if it fails."""
    pill = mp4.with_name("series_pill.png")
    out = mp4.with_name(mp4.stem + "_series.mp4")
    try:
        pill_png(episode, pill)
        fade = f"fade=t=out:st={OPENING_SECONDS - 0.4}:d=0.4:alpha=1"
        graph = (f"[1:v]format=rgba,{fade}[p];"
                 f"[0:v][p]overlay={x}:{y}:enable='lt(t,{OPENING_SECONDS})':format=auto[v]")
        result = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(mp4), "-loop", "1", "-t", str(OPENING_SECONDS), "-i", str(pill),
             "-filter_complex", graph, "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-crf", "18", "-c:a", "copy", "-movflags", "+faststart", str(out)],
            capture_output=True, text=True)
        if result.returncode != 0 or not out.is_file():
            print(f"[series] could not add the opening line: {result.stderr[-400:]}")
            return False
        out.replace(mp4)
        return True
    except Exception as exc:  # noqa: BLE001 - the episode still uploads, just without the line
        print(f"[series] could not add the opening line: {exc}")
        return False
    finally:
        out.unlink(missing_ok=True)
        pill.unlink(missing_ok=True)
