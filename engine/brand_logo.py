"""The Tech Yatra logo in the corner of every video.

The logo is laid over the frames in the same ffmpeg run that makes the MP4, so it costs no
extra encode. Shorts get it top left (YouTube's own buttons sit top right and along the
bottom); long videos get it top right, next to the TECH YATRA name.

    inputs, video = brand_logo.ffmpeg_parts(logo_input=2, kind="short")
    cmd = ["ffmpeg", "-y", "-i", frames, "-i", audio, *inputs, *video, "-map", "1:a", ...]

Set "brand_logo": false in config/settings.json to turn it off.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from engine import channel

ROOT = Path(__file__).resolve().parent.parent
LOGO = ROOT / "assets" / "brand" / "logo-watermark.png"

# kind: (size in px, x, y, opacity). x and y are ffmpeg overlay expressions (W = frame width).
PLACES = {
    "short": (104, "28", "28", 0.92),          # 1080x1920
    "long": (84, "W-w-40", "26", 0.95),        # 1920x1080, beside the TECH YATRA name
}


def enabled() -> bool:
    if not LOGO.is_file():
        return False
    settings = channel.CONFIG_DIR / "settings.json"
    if not channel.IS_DEFAULT and not settings.is_file():
        settings = channel.CONFIG_DIR / "settings.example.json"
    try:
        return json.loads(settings.read_text(encoding="utf-8")).get("brand_logo", True) is not False
    except (OSError, ValueError):
        return True


def ffmpeg_parts(*, logo_input: int, kind: str = "short") -> tuple[list[str], list[str]]:
    """(extra input args, video filter + map args). Both empty when the logo is off, so the
    caller then maps the video the usual way. The frames must be input 0."""
    if not enabled():
        return [], []
    size, x, y, opacity = PLACES[kind]
    graph = (f"[{logo_input}:v]scale={size}:{size}:flags=lanczos,format=rgba,"
             f"colorchannelmixer=aa={opacity}[logo];[0:v][logo]overlay={x}:{y}:format=auto[v]")
    return ["-i", str(LOGO)], ["-filter_complex", graph, "-map", "[v]"]


# Queued videos made before the logo existed (PR 67 merged at this time) have no logo in
# their frames. New queue entries record "logo" themselves.
LOGO_SINCE = "2026-12-29T04:16:08Z"


def queued_needs_logo(meta: dict) -> bool:
    """True for a queued video whose frames have no logo yet."""
    if not enabled():
        return False
    if "logo" in meta:
        return not meta["logo"]
    return (meta.get("created_at") or "") < LOGO_SINCE


def stamp(mp4: Path, *, kind: str = "short") -> bool:
    """Lays the logo over a finished MP4 in place (the sound is copied untouched). For queued
    videos made before the logo existed. False, and the file left as it was, if it fails."""
    inputs, video = ffmpeg_parts(logo_input=1, kind=kind)
    if not video:
        return False
    out = mp4.with_name(mp4.stem + "_logo.mp4")
    result = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(mp4), *inputs, *video, "-map", "0:a?",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-c:a", "copy",
         "-movflags", "+faststart", str(out)],
        capture_output=True, text=True)
    if result.returncode != 0 or not out.is_file():
        print(f"[logo] could not add the logo: {result.stderr[-500:]}")
        out.unlink(missing_ok=True)
        return False
    out.replace(mp4)
    return True
