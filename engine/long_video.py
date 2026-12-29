"""Renders a long 16:9 video from a script of scenes (templates/long.html).

A script is {"title", "scenes": [{"type", "heading", "chapter"?, "beats": [...]}]}.
A beat is one spoken line ("say") and what the picture shows while it is said; a beat
without "say" is held for "hold" seconds. A scene with "chapter" starts a new chapter.

Writes video.mp4, captions.srt, chapters.txt and poster.png into out_dir. Nothing is
uploaded or queued.
"""

from __future__ import annotations

import copy
import json
import math
import os
import subprocess
import time
from pathlib import Path
from typing import Any

from engine import cheatsheet_renderer as frames_engine
from engine import brand_logo, long_sfx, music, narration, voice_generator

TEMPLATE = frames_engine.TEMPLATES_DIR / "long.html"
THUMBNAIL = TEMPLATE.with_name("long_thumb.html")
SIZE = {"width": 1920, "height": 1080}
LEAD_IN = 0.3
GAP = 0.35          # silence after each spoken line
TAIL = 1.5
CUE_CHARS = 80      # longest caption
TYPE_SPEED = 38     # characters a second typed in the terminal


def _shown_words(shown: str, words: list[dict]) -> list[dict]:
    """The words as written in the script, each with the time the voice says it. The voice may
    split "C#" or "Task.Delay" into pieces, so the written words are spread over its timings."""
    screen = shown.split()
    if not words:
        return []
    return [{"text": word, "start": round(words[j * len(words) // len(screen)]["start"], 2)}
            for j, word in enumerate(screen)]


def with_intro(script: dict) -> dict:
    """A short logo screen in front. The first chapter still starts at 0:00, as YouTube needs."""
    if not script.get("intro") or script["scenes"][0]["type"] == "intro":
        return script
    out = copy.deepcopy(script)
    first = out["scenes"][0]
    intro = {"type": "intro", "beats": [{"hold": 1.4}]}
    if first.get("chapter"):
        intro["chapter"] = first.pop("chapter")
    out["scenes"].insert(0, intro)
    return out


def build_timeline(script: dict, spoken: dict[tuple[int, int], dict]) -> dict:
    """A copy of the script with "start" and "length" on every scene and beat, the list of
    chapters and the total "seconds". spoken[(scene, beat)] is that line's audio info."""
    out = copy.deepcopy(script)
    t = LEAD_IN
    chapters: list[dict[str, Any]] = []
    for i, scene in enumerate(out["scenes"]):
        scene["start"] = round(t, 3) if i else 0.0
        if scene.get("chapter"):
            chapters.append({"title": scene["chapter"], "start": scene["start"]})
        for j, beat in enumerate(scene["beats"]):
            beat["start"] = round(t, 3)
            said = spoken.get((i, j))
            length = max(float(beat.get("hold") or 0), said["duration_seconds"] + GAP if said else 0.0,
                         typing_seconds(beat) + 0.6 if beat.get("run") else 0.0)
            beat["words_said"] = _shown_words(beat["say"], said["words"]) if said else []
            beat["length"] = round(length, 3)
            if beat.get("stamp"):
                # A stamp is a second change of picture, so it lands near the middle of the line.
                beat["stamp"].setdefault("at", round(max(0.25, length * 0.4), 2))
            t += length
    out["seconds"] = round(t + TAIL, 3)
    chapters = merge_short(chapters, out["seconds"])
    for c, after in zip(chapters, chapters[1:] + [{"start": out["seconds"]}]):
        c["end"] = after["start"]
    out["chapters"] = chapters
    return out


def sound_events(timeline: dict) -> list[tuple[float, str]]:
    """When each effect plays. Follows the same timing as templates/long.html."""
    events: list[tuple[float, str]] = []
    for i, scene in enumerate(timeline["scenes"]):
        if i:
            events.append((scene["start"] - 0.35, "whoosh"))
        for beat in scene["beats"]:
            start = beat["start"]
            step = max(float(beat.get("step", 0.45)), beat["length"] * 0.38)
            for n in range(len(beat.get("words") or [])):
                events.append((start + n * step + 0.1, "boom"))
            if beat.get("point"):
                events.append((start + beat["length"] * 0.45, "pop"))
            if scene["type"] == "intro":
                events.append((start + 0.1, "boom"))
            elif scene["type"] == "checklist":
                events.append((start + 0.1, "pop"))
            elif scene["type"] == "end":
                events.append((start + beat["length"] * 0.45, "click"))
                events.append((start + beat["length"] * 0.45 + 0.1, "ding"))
            elif scene["type"] == "browser" and beat is scene["beats"][0]:
                events += [(start + 0.2 + c * 0.09, "click") for c in range(int(len(scene["url"]) / 22 / 0.09))]
                events.append((start + 0.7 + len(scene["url"]) / 22, "ding"))
            if beat.get("stamp"):
                events.append((start + float(beat["stamp"].get("at", 0.25)) + 0.15, "pop"))
            events += [(start + 0.1, "pop")] * bool(beat.get("show") or beat.get("card") or scene["type"] == "recap")
            if scene["type"] == "code" and beat is scene["beats"][0]:
                events += [(start + 0.1 + c * 0.11, "click") for c in range(int(min(beat["length"], len(scene["lines"]) / 7) / 0.11))]
            if beat.get("result") or beat.get("status") == "Running" or beat.get("show_output"):
                events.append((start + 0.2, "ding"))
            at = start + 0.15
            for run in beat.get("run") or []:
                if scene["type"] != "term":
                    break
                typing = len(run["cmd"]) / TYPE_SPEED
                events += [(at + c * 0.075, "click") for c in range(int(typing / 0.075))]
                at += typing + 0.4 + len(run.get("out") or []) * 0.3
    return events


def typing_seconds(beat: dict) -> float:
    return sum(len(r["cmd"]) / TYPE_SPEED + 0.4 + len(r.get("out") or []) * 0.3 for r in beat.get("run") or []
               if isinstance(r, dict))


def merge_short(chapters: list[dict], seconds: float) -> list[dict]:
    """YouTube ignores all chapters if one is under 10 seconds, so a short one joins its neighbour."""
    kept = list(chapters)
    i = 0
    while i < len(kept) and len(kept) > 3:
        end = kept[i + 1]["start"] if i + 1 < len(kept) else seconds
        if end - kept[i]["start"] < 10:
            if i:
                del kept[i]
                i -= 1
            else:
                del kept[1]
        else:
            i += 1
    return kept


def chapter_lines(chapters: list[dict]) -> str:
    """The list YouTube turns into chapters: it must start at 0:00, have three or more, each 10 s or longer."""
    if len(chapters) < 3 or chapters[0]["start"] != 0 or any(c["end"] - c["start"] < 10 for c in chapters):
        raise ValueError("YouTube needs 3 or more chapters from 0:00, each at least 10 seconds long: "
                         + ", ".join(f"{c['title']} {c['end'] - c['start']:.1f} s" for c in chapters))
    return "".join(f"{int(c['start']) // 60:02d}:{int(c['start']) % 60:02d} {c['title']}\n" for c in chapters)


def _stamp(seconds: float) -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def captions(timeline: dict, spoken: dict[tuple[int, int], dict]) -> str:
    """An .srt file from the voice's own word timings, to upload beside the video."""
    cues: list[tuple[float, float, str]] = []
    for (i, j), said in sorted(spoken.items()):
        start = timeline["scenes"][i]["beats"][j]["start"]
        words: list[dict] = []
        for word in said["words"]:
            text = " ".join(w["text"] for w in words + [word])
            if words and len(text) > CUE_CHARS:
                cues.append((start + words[0]["start"], start + words[-1]["end"], " ".join(w["text"] for w in words)))
                words = []
            words.append(word)
        if words:
            cues.append((start + words[0]["start"], start + words[-1]["end"], " ".join(w["text"] for w in words)))
    return "".join(f"{n}\n{_stamp(a)} --> {_stamp(b)}\n{text}\n\n" for n, (a, b, text) in enumerate(cues, 1))


def _free_speech(text: str, voice: dict, mp3: Path) -> dict:
    """The free voice service sometimes drops the same request again and again on GitHub's
    machines, so each new try waits longer and asks at a slightly different speed."""
    from engine.elevenlabs_voice import spoken_text

    text = spoken_text(text)  # the same spellings the cloned voice gets
    speed = int(voice.get("rate", "+0%").rstrip("%"))
    waits = (3, 10, 25, 45, 60)
    for attempt in range(len(waits) + 1):
        try:
            return voice_generator.generate_scene_audio(
                text=text, voice=voice["name"], out_mp3=mp3, rate=f"{speed - attempt:+d}%")
        except Exception as exc:  # noqa: BLE001 - any failure here is worth one more try
            if attempt == len(waits):
                print(f"[voice] could not speak this line: {text!r}")
                raise
            print(f"[voice] dropped ({type(exc).__name__}); trying again in {waits[attempt]}s")
            time.sleep(waits[attempt])


def thumbnail(script: dict, out: Path) -> Path:
    """1280x720: the big words, and the wrong-against-right code from the video when it has one."""
    from playwright.sync_api import sync_playwright

    compare = next((s for s in script["scenes"] if s["type"] == "compare"), None)
    code = next((s for s in script["scenes"] if s["type"] == "code"), None)
    cards = [{"lines": compare[k]["lines"][:5], "tone": k} for k in ("left", "right")] if compare else \
        [{"lines": code["lines"][:8], "tone": "right"}] if code else []
    launch: dict[str, Any] = {}
    if os.environ.get("PLAYWRIGHT_CHROMIUM_PATH"):
        launch["executable_path"] = os.environ["PLAYWRIGHT_CHROMIUM_PATH"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**launch)
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.goto(THUMBNAIL.as_uri())
        page.wait_for_function("window.draw !== undefined")
        page.evaluate("draw", {"text": script["thumbnail_text"], "cards": cards, "theme": script.get("theme")})
        page.screenshot(path=str(out))
        browser.close()
    return out


def render(script: dict, *, voice: dict, out_dir: Path, assets: Path, fps: int = 30) -> Path:
    """voice: a free voice {"name", "rate"} or narration.clone(settings)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    script = with_intro(script)
    from engine import voice_text

    for scene in script["scenes"]:  # each sentence once, none cut short (Dec 29 review)
        for b in scene["beats"]:
            if b.get("say"):
                b["say"] = voice_text.tidy_line(str(b["say"]))
    session = narration.open_session(voice) if voice.get("engine") == "elevenlabs" else None
    lines = [(i, j, b) for i, s in enumerate(script["scenes"]) for j, b in enumerate(s["beats"]) if b.get("say")]
    if session:
        from engine import elevenlabs_voice as el

        session.ensure_credits(sum(len(el.spoken_text(b["say"])) for _, _, b in lines))
    spoken: dict[tuple[int, int], dict] = {}
    clips: list[Path] = []
    for i, j, beat in lines:
        mp3 = out_dir / "voice" / f"{i:02d}_{j:02d}.mp3"
        mp3.parent.mkdir(exist_ok=True)
        if session:
            spoken[i, j] = session.speak(beat["say"], mp3)
        else:
            spoken[i, j] = _free_speech(beat["say"], voice, mp3)

    timeline = build_timeline(script, spoken)
    timeline["type_speed"] = TYPE_SPEED
    for scene in timeline["scenes"]:
        for key in ("image", "phone"):
            if scene.get(key):
                scene[key] = (assets / scene[key]).resolve().as_uri()
    chapters = chapter_lines(timeline["chapters"])
    (out_dir / "chapters.txt").write_text(chapters, encoding="utf-8")
    (out_dir / "captions.srt").write_text(captions(timeline, spoken), encoding="utf-8")
    seconds = timeline["seconds"]

    frames_dir = out_dir / "frames"
    frames_dir.mkdir(exist_ok=True)
    launch: dict[str, Any] = {}
    if os.environ.get("PLAYWRIGHT_CHROMIUM_PATH"):
        launch["executable_path"] = os.environ["PLAYWRIGHT_CHROMIUM_PATH"]
    total = math.ceil(seconds * fps)
    jobs = [{"url": TEMPLATE.as_uri(), "story": False, "launch": launch, "spec": timeline, "fps": fps,
             "viewport": SIZE, "frames_dir": str(frames_dir), "frames": part}
            for part in frames_engine.split_frames(total, frames_engine.render_workers(total))]
    jobs[0].update(poster_png=str(out_dir / "poster.png"), poster_t=float(script.get("poster_at", 2.0)))
    started = time.monotonic()
    errors = frames_engine.capture_frames(jobs)
    if errors:
        raise RuntimeError(f"template error: {errors[0]}")
    took = time.monotonic() - started
    print(f"[render] {total} frames in {took:.0f} s with {len(jobs)} browser(s), {took / total:.2f} s a frame")

    effects = long_sfx.track(sound_events(timeline), seconds, out_dir / "sfx.wav")
    audio = narration.mix(
        sfx=[{"path": effects, "start": 0.0, "gain": 1.0}],
        clips=[{"path": out_dir / "voice" / f"{i:02d}_{j:02d}.mp3", "start": timeline["scenes"][i]["beats"][j]["start"]}
               for i, j in sorted(spoken)],
        music=music.pick_music(seconds, out_dir, seed=1), seconds=seconds, out_audio=out_dir / "mix.m4a")
    video = out_dir / "video.mp4"
    logo_in, logo_video = brand_logo.ffmpeg_parts(logo_input=2, kind="long")
    result = subprocess.run(
        ["ffmpeg", "-y", "-framerate", str(fps), "-i", str(frames_dir / f"frame_%05d.{frames_engine.FRAME_EXT}"),
         "-i", str(audio), *logo_in, *logo_video, *(["-map", "1:a"] if logo_video else []), "-t", f"{seconds:.2f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22",
         "-af", "alimiter=limit=0.9:level=false", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(video)],
        capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed:\n{result.stderr[-2000:]}")
    (out_dir / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=1), encoding="utf-8")
    return video
