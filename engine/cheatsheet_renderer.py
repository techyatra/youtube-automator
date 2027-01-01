"""Renders a cheat-sheet spec (grid or spotlight) to an MP4 with music, and a
voice-over when the spec has spoken lines (see engine/narration.py).

Same "edit as code" idea as scene_renderer: templates/cheatsheet.html draws
the frame for any time t, Playwright screenshots each frame, ffmpeg joins
them and lays the music under it.
"""

from __future__ import annotations

import functools
import math
import multiprocessing
import os
import subprocess
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from engine import brand_logo, cricket_sfx, looks, music, narration, sfx, timing

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
TEMPLATE_PATH = TEMPLATES_DIR / "cheatsheet.html"
STORY_TEMPLATE = "story.html"
BANNER_SECONDS = 2.0  # the subscribe banner takes the last 2 s of a grid or spotlight
EXPLAIN_TEMPLATE = "explain.html"  # story steps drawn as a code editor, a versus split, a flowchart or a terminal
# Frames are drawn by this many browsers at once, each taking its own stretch of the video.
# renderFrame(t) depends only on t, so the stretches join up exactly. A GitHub runner has
# 4 cores; RENDER_WORKERS overrides it (1 = the old one-browser loop).
MAX_WORKERS = 4
MIN_FRAMES_PER_WORKER = 90  # a short clip isn't worth starting extra browsers for
# Every frame is saved as high-quality JPEG: encoding a 1080x1920 PNG took longer than
# drawing the frame, and x264 (crf 20) can't tell the difference. The poster stays PNG.
FRAME_EXT, FRAME_SHOT = "jpg", {"type": "jpeg", "quality": 95}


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
        return hook + steps + 1.0
    if spec.get("format") == "spotlight":
        return len(spec.get("rows", [])) * float(spec.get("seconds_per_row", 3)) + 1.0
    return float(spec.get("seconds", 12))


def render_workers(frames: int) -> int:
    env = os.environ.get("RENDER_WORKERS", "").strip()
    if env.isdigit() and int(env) > 0:
        wanted = int(env)
    else:
        wanted = min(MAX_WORKERS, os.cpu_count() or 1)
    return max(1, min(wanted, frames // MIN_FRAMES_PER_WORKER or 1))


def split_frames(frames: int, workers: int) -> list[range]:
    """Contiguous stretches of frame numbers, one per browser, together covering 0..frames-1."""
    workers = max(1, min(workers, frames or 1))
    size, extra = divmod(frames, workers)
    out, start = [], 0
    for w in range(workers):
        end = start + size + (1 if w < extra else 0)
        out.append(range(start, end))
        start = end
    return out


def _capture(job: dict[str, Any]) -> list[str]:
    """Opens one browser and saves the frames in job["frames"]. Runs in its own process, so
    several of these draw at once. Returns the page errors it saw."""
    from playwright.sync_api import sync_playwright

    errors: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**job["launch"])
        page = browser.new_page(viewport=job.get("viewport") or {"width": 1080, "height": 1920})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(job["url"])
        if job["story"]:
            page.wait_for_function("window.__ready === true || window.__failed", timeout=30000)
        page.wait_for_function("window.setSpec !== undefined")
        page.evaluate("document.fonts.ready")
        page.evaluate("setSpec", job["spec"])
        if errors:
            browser.close()
            return errors
        frames_dir, fps = Path(job["frames_dir"]), job["fps"]
        for i in job["frames"]:
            page.evaluate(f"renderFrame({i / fps})")
            page.screenshot(path=str(frames_dir / f"frame_{i:05d}.{FRAME_EXT}"), **FRAME_SHOT)
        if job.get("poster_png"):
            page.evaluate(f"renderFrame({job['poster_t']})")
            # A list's thumbnail: the list behind the question stays readable, not washed out.
            page.evaluate("const v = document.getElementById('veil'); if (v) v.style.opacity = Math.min(+v.style.opacity, 0.5)")
            Path(job["poster_png"]).parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(job["poster_png"]))
        browser.close()
    return errors


def capture_frames(jobs: list[dict[str, Any]]) -> list[str]:
    if len(jobs) == 1:
        return _capture(jobs[0])
    # "spawn": each worker starts clean, with no copy of this process's threads (the template server).
    with ProcessPoolExecutor(max_workers=len(jobs), mp_context=multiprocessing.get_context("spawn")) as pool:
        results = list(pool.map(_capture, jobs))
    return [e for errs in results for e in errs]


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
    elif layout:  # explain.html: when each step's second sentence starts
        spec["_plan"] = timing.plan(spec)
    frames_dir = work_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    launch: dict[str, Any] = {}
    if os.environ.get("PLAYWRIGHT_CHROMIUM_PATH"):
        launch["executable_path"] = os.environ["PLAYWRIGHT_CHROMIUM_PATH"]

    story = spec.get("format") == "story"
    if not story and spec.get("outro"):
        # The subscribe banner covers the heading for the last moments.
        spec["_outro_start"] = max(0.0, seconds - BANNER_SECONDS)
    server = None
    if story:
        # WebGL in headless Chromium without a GPU: the SwiftShader software renderer.
        launch["args"] = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
        server = _serve_templates()
        page_name = own_page or (EXPLAIN_TEMPLATE if spec.get("layout") in ("editor", "versus", "flowchart", "terminal") else STORY_TEMPLATE)
        url = f"http://127.0.0.1:{server.server_address[1]}/{page_name}"
    else:
        url = TEMPLATE_PATH.as_uri()

    total = math.ceil(seconds * fps)
    parts = split_frames(total, render_workers(total))
    jobs = [{"url": url, "story": story, "launch": launch, "spec": spec, "fps": fps,
             "frames_dir": str(frames_dir), "frames": part} for part in parts]
    if poster_png:
        jobs[0]["poster_png"] = str(poster_png)
        # The thumbnail is the opening: the hook over the finished picture, without
        # the half sentence a mid-video frame would carry.
        jobs[0]["poster_t"] = 1.0 if spec.get("hook") or not story else round(seconds * 0.62, 2)
    started = time.monotonic()
    try:
        errors = capture_frames(jobs)
    finally:
        if server:
            server.shutdown()
    if errors:
        raise RuntimeError(f"template error: {errors[0]}")
    took = time.monotonic() - started
    print(f"[render] {total} frames in {took:.0f} s with {len(jobs)} browser(s), {took / max(total, 1):.2f} s a frame")

    track = music.pick_music(seconds, work_dir, seed=seed)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    plan = spec.get("_plan") or (timing.plan(spec) if spec.get("steps") else None)
    # Cricket videos have their own sound cues, timed to their scenes.
    if str(spec.get("layout", "")).startswith("cricket"):
        effects = cricket_sfx.clips(spec, work_dir / "sfx")
    else:
        effects = sfx.build(spec, plan, seconds, work_dir)
    if voice_plan or effects:
        audio = narration.mix(clips=voice_plan["clips"] if voice_plan else [], music=track, seconds=seconds,
                              out_audio=work_dir / "mix.m4a", sfx=effects)
        audio_in = ["-i", str(audio)]
        audio_filter: list[str] = []
        audio_codec = ["-c:a", "copy"]  # already AAC: encoding it again pushes the peaks up
    else:
        audio_in = ["-stream_loop", "-1", "-i", str(track)]
        audio_filter = ["-af", f"afade=t=in:d=0.4,afade=t=out:st={max(0.0, seconds - 0.8):.2f}:d=0.8,volume=0.9"]
        audio_codec = ["-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2"]
    logo_in, logo_video = brand_logo.ffmpeg_parts(logo_input=2, kind="short")
    result = subprocess.run(
        [
            "ffmpeg", "-y",
            "-framerate", str(fps), "-i", str(frames_dir / f"frame_%05d.{FRAME_EXT}"),
            *audio_in,
            *logo_in,
            *logo_video, *(["-map", "1:a"] if logo_video else []),
            "-t", f"{seconds:.2f}",
            *audio_filter,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
            *audio_codec,
            "-shortest", str(out_mp4),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\n{result.stderr[-2000:]}")
    return out_mp4
