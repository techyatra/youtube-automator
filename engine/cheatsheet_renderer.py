"""Renders a cheat-sheet spec (grid or spotlight) to an MP4 with music, and a
voice-over when the spec has spoken lines (see engine/narration.py).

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

from engine import music, narration

TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "templates" / "cheatsheet.html"


def spec_duration(spec: dict) -> float:
    if spec.get("_timing", {}).get("end"):
        return float(spec["_timing"]["end"])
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
    voice: dict | None = None,
) -> Path:
    """voice: {"name": edge-tts voice, "rate": "+5%"} to narrate the spec's
    spoken lines, or None for music only."""
    from playwright.sync_api import sync_playwright

    spec = dict(spec)
    spec.pop("_timing", None)
    voice_plan = None
    if voice and narration.has_lines(spec):
        voice_plan = narration.plan(spec, voice, work_dir)
        if voice_plan:
            spec["_timing"] = voice_plan["timing"]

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
    if voice_plan:
        audio = narration.mix(clips=voice_plan["clips"], music=track, seconds=seconds,
                              out_audio=work_dir / "mix.m4a")
        audio_in = ["-i", str(audio)]
        audio_filter: list[str] = []
    else:
        audio_in = ["-stream_loop", "-1", "-i", str(track)]
        audio_filter = ["-af", f"afade=t=in:d=0.4,afade=t=out:st={max(0.0, seconds - 0.8):.2f}:d=0.8,volume=0.9"]
    result = subprocess.run(
        [
            "ffmpeg", "-y",
            "-framerate", str(fps), "-i", str(frames_dir / "frame_%05d.png"),
            *audio_in,
            "-t", f"{seconds:.2f}",
            *audio_filter,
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
