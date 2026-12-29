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
from pathlib import Path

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
    settings = ROOT / "config" / "settings.json"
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
