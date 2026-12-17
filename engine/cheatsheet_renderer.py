"""Renders a cheat-sheet spec (grid or spotlight) to an MP4 with music.

Same "edit as code" idea as scene_renderer: templates/cheatsheet.html draws
the frame for any time t, Playwright screenshots each frame, ffmpeg joins
them and lays the music under it.
"""

from __future__ import annotations

import math
import os
import subprocess
from pathlib import Path
from typing import Any

from engine import music

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "templates" / "cheatsheet.html"


def spec_duration(spec: dict) -> float:
    if spec.get("format") == "spotlight":
        return len(spec.get("rows", [])) * float(spec.get("seconds_per_row", 3)) + 1.0
    return float(spec.get("seconds", 12))


def render_cheatsheet(
    *,
    spec: dict[str, Any],
    work_dir: Path,
    out_mp4: Path,
    fps: int = 30,
    seed: int = 0,
    poster_png: Path | None = None,
) -> Path:
    from playwright.sync_api import sync_playwright

    seconds = spec_duration(spec)
    frames_dir = work_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    launch: dict[str, Any] = {}
    if os.environ.get("PLAYWRIGHT_CHROMIUM_PATH"):
        launch["executable_path"] = os.environ["PLAYWRIGHT_CHROMIUM_PATH"]

    with sync_playwright() as pw:
        browser = pw.chromium.launch(**launch)
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        page.goto(TEMPLATE_PATH.as_uri())
        page.wait_for_function("window.setSpec !== undefined")
        page.evaluate("document.fonts.ready")
        page.evaluate("setSpec", spec)
        for i in range(math.ceil(seconds * fps)):
            page.evaluate(f"renderFrame({i / fps})")
            page.screenshot(path=str(frames_dir / f"frame_{i:05d}.png"))
        if poster_png:
            # A calm, fully drawn moment for the thumbnail.
            page.evaluate("renderFrame(1.4)")
            poster_png.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(poster_png))
        browser.close()

    track = music.pick_music(seconds, work_dir, seed=seed)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            "ffmpeg", "-y",
            "-framerate", str(fps), "-i", str(frames_dir / "frame_%05d.png"),
            "-stream_loop", "-1", "-i", str(track),
            "-t", f"{seconds:.2f}",
            "-af", f"afade=t=in:d=0.4,afade=t=out:st={max(0.0, seconds - 0.8):.2f}:d=0.8,volume=0.9",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
            "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
            "-shortest", str(out_mp4),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\n{result.stderr[-2000:]}")
    return out_mp4
