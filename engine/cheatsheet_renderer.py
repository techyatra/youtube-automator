"""Renders a cheat-sheet spec (grid or spotlight) to an MP4 with music, and a
voice-over when the spec has spoken lines (see engine/narration.py).

Same "edit as code" idea as scene_renderer: templates/cheatsheet.html draws
the frame for any time t, Playwright screenshots each frame, ffmpeg joins
them and lays the music under it.
"""

from __future__ import annotations

import functools
import math
import os
import subprocess
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from engine import looks, music, narration, timing

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
TEMPLATE_PATH = TEMPLATES_DIR / "cheatsheet.html"
STORY_TEMPLATE = "story.html"
END_CARD_SECONDS = 2.6  # without a voice-over, the end card takes the last 2.6 s of a grid or spotlight
EXPLAIN_TEMPLATE = "explain.html"  # story steps drawn as a code editor, a versus split, a flowchart or a terminal


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # keep the render log readable
        pass


def _serve_templates() -> ThreadingHTTPServer:
    """The 3D story template loads three.js as an ES module, which Chromium
    refuses over file://, so it is served from a local throwaway server."""
    handler = functools.partial(_Quiet, directory=str(TEMPLATES_DIR))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def probe_seconds(media: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(media)],
                         capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def spec_duration(spec: dict) -> float:
    if spec.get("_timing", {}).get("end"):
        return float(spec["_timing"]["end"])
    if spec.get("format") == "story":
        # Must match planTimes() in templates/story.html.
        hook = 2.4 if spec.get("hook") else 0.4
        steps = len(spec.get("steps", [])) * float(spec.get("seconds_per_step", 4))
        return hook + steps + (2.6 if spec.get("outro") else 1.0)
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
    report: dict | None = None,
) -> Path:
    """voice: {"name": edge-tts voice, "rate": "+5%"} to narrate the spec's
    spoken lines, or None for music only."""
    from playwright.sync_api import sync_playwright

    caller_spec = spec
    spec = dict(spec)
    spec.pop("_timing", None)
    spec["look"] = looks.resolve(spec)
    voice_plan = None
    lines = narration.has_lines(spec)
    if voice and lines:
        voice_plan = narration.plan(spec, voice, work_dir)
        if voice_plan:
            spec["_timing"] = voice_plan["timing"]
            # Which voice it really got (the clone, or the free voice as fallback), for the voice check.
            caller_spec["voice_used"] = voice_plan.get("voice_used")
    if voice and not lines:
        print("[voice] the script has no spoken lines, so this video has music only")
    if report is not None:
        # What happened to the voice, for engine/voice_check.py.
        report.update(wanted=bool(voice), lines=lines,
                      clips=len(voice_plan["clips"]) if voice_plan else 0,
                      error=narration.LAST_ERROR if voice and lines and not voice_plan else None)

    seconds = spec_duration(spec)
    layout = spec.get("layout") or ""
    own_page = f"layouts/{layout}.html" if layout and (TEMPLATES_DIR / "layouts" / f"{layout}.html").is_file() else None
    if own_page:
        spec["_plan"] = timing.plan(spec)
        seconds = spec["_plan"]["end"]
    # The 3D layouts save their frames as high-quality JPEG: encoding a PNG took three times
    # longer than drawing the frame, and x264 can't tell the difference.
    three_d = bool(own_page) and "scene3d.js" in (TEMPLATES_DIR / own_page).read_text(encoding="utf-8")
    ext, shot = ("jpg", {"type": "jpeg", "quality": 95}) if three_d else ("png", {})
    frames_dir = work_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    launch: dict[str, Any] = {}
    if os.environ.get("PLAYWRIGHT_CHROMIUM_PATH"):
        launch["executable_path"] = os.environ["PLAYWRIGHT_CHROMIUM_PATH"]

    story = spec.get("format") == "story"
    if not story and spec.get("outro"):
        # The end card ("Subscribe to ...") shows from the closing line to the end.
        start = (spec.get("_timing") or {}).get("outro_start")
        spec["_outro_start"] = float(start) if start is not None else max(0.0, seconds - END_CARD_SECONDS)
    server = None
    if story:
        # WebGL in headless Chromium without a GPU: the SwiftShader software renderer.
        launch["args"] = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
        server = _serve_templates()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(**launch)
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        if story:
            page_name = own_page or (EXPLAIN_TEMPLATE if spec.get("layout") in ("editor", "versus", "flowchart", "terminal") else STORY_TEMPLATE)
            page.goto(f"http://127.0.0.1:{server.server_address[1]}/{page_name}")
            page.wait_for_function("window.__ready === true || window.__failed", timeout=30000)
        else:
            page.goto(TEMPLATE_PATH.as_uri())
        page.wait_for_function("window.setSpec !== undefined")
        page.evaluate("document.fonts.ready")
        page.evaluate("setSpec", spec)
        if errors:
            raise RuntimeError(f"template error: {errors[0]}")
        for i in range(math.ceil(seconds * fps)):
            page.evaluate(f"renderFrame({i / fps})")
            page.screenshot(path=str(frames_dir / f"frame_{i:05d}.{ext}"), **shot)
        if poster_png:
            # A calm, fully drawn moment for the thumbnail.
            page.evaluate(f"renderFrame({round(seconds * 0.62, 2) if story else 1.4})")
            poster_png.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(poster_png))
        browser.close()
    if server:
        server.shutdown()
    if errors:
        raise RuntimeError(f"template error: {errors[0]}")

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
            "-framerate", str(fps), "-i", str(frames_dir / f"frame_%05d.{ext}"),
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
