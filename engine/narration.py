"""Voice-over for the cheat-sheet formats (free, via edge-tts).

The spec can carry spoken lines:
  hook   - first line, said in the first ~2 seconds
  rows[].say (spotlight) - said while that row is lit
  steps[].say (story)    - said while that step plays
  narration (grid)       - one short paragraph over the grid
  outro  - closing follow line

plan() turns those into audio clips and a timeline. The timeline goes into
spec["_timing"]; the template uses it to light each row exactly while its
line is spoken, and the renderer uses its "end" as the video length.
If the voice service can't be reached, plan() returns None and the video is
rendered with music only, as before.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from engine import voice_generator

# Free Microsoft Edge voices. Override in settings.json -> "cheatsheet_voice".
DEFAULT_VOICES = {
    "english": {"name": "en-IN-PrabhatNeural", "rate": "+15%"},
    "hinglish": {"name": "hi-IN-MadhurNeural", "rate": "+22%"},
}

GAP = 0.18          # silence after each spoken line
ROW_MIN = 2.2       # a row stays lit at least this long
LEAD_IN = 0.25      # before the hook starts
TAIL = 0.8          # after the last word

# Why the last plan() returned None, so the voice check can say what went wrong.
LAST_ERROR: str | None = None


def voice_for(language: str, settings: dict | None = None) -> dict:
    custom = ((settings or {}).get("cheatsheet_voice") or {}).get(language)
    return custom or DEFAULT_VOICES.get(language, DEFAULT_VOICES["english"])


def has_lines(spec: dict) -> bool:
    if spec.get("hook") or spec.get("outro") or spec.get("narration"):
        return True
    return any(r.get("say") for r in spec.get("rows", []) + spec.get("steps", []))


def _say(text: str, voice: dict, out: Path, synth, words: list | None = None) -> float:
    info = synth(text=text, voice=voice["name"], out_mp3=out, rate=voice.get("rate", "+0%"))
    if words is not None:
        # When each spoken word starts, so captions can follow the real voice.
        words[:] = [round(float(w["start"]), 2) for w in info.get("words") or []]
    return float(info["duration_seconds"])


def plan(spec: dict, voice: dict, work_dir: Path, synth=None) -> dict[str, Any] | None:
    """Synthesizes every spoken line and returns
    {"clips": [{"path", "start"}], "timing": {...}} or None on failure."""
    global LAST_ERROR
    LAST_ERROR = None
    synth = synth or voice_generator.generate_scene_audio
    audio = work_dir / "voice"
    audio.mkdir(parents=True, exist_ok=True)
    clips: list[dict[str, Any]] = []
    t = LEAD_IN
    try:
        hook_end = t
        if spec.get("hook"):
            d = _say(spec.get("hook_voice") or spec["hook"], voice, audio / "hook.mp3", synth)
            clips.append({"path": audio / "hook.mp3", "start": t})
            t += d + GAP
            hook_end = t

        timing: dict[str, Any] = {"hook_end": round(hook_end, 3)}
        if spec.get("format") in ("spotlight", "story"):
            story = spec["format"] == "story"
            key = "steps" if story else "rows"
            per = float(spec.get("seconds_per_step" if story else "seconds_per_row", 4 if story else 3))
            starts, said = [], []
            for i, row in enumerate(spec.get(key, [])):
                starts.append(round(t, 3))
                # A story step needs time for its actions to play out.
                least = max(2.4, 1.0 + 0.2 * len(row.get("actions", []))) if story else ROW_MIN
                if row.get("say"):
                    out = audio / f"{key}_{i:02d}.mp3"
                    words: list = []
                    d = _say(row.get("voice") or row["say"], voice, out, synth, words)
                    clips.append({"path": out, "start": t})
                    said.append({"words": words, "end": round(d, 2)})
                    t += max(least, d + GAP)
                else:
                    said.append(None)
                    t += max(least, per)
            timing[key] = starts
            timing[key + "_said"] = said
            timing[key + "_end"] = round(t, 3)
        else:
            if spec.get("narration"):
                d = _say(spec.get("narration_voice") or spec["narration"], voice, audio / "narration.mp3", synth)
                clips.append({"path": audio / "narration.mp3", "start": t})
                t += d + GAP
            # Give the grid's animations time to be seen even with a short script.
            t = max(t, float(spec.get("seconds", 12)) - (2.5 if spec.get("outro") else 0))

        timing["outro_start"] = round(t, 3)
        if spec.get("outro"):
            d = _say(spec.get("outro_voice") or spec["outro"], voice, audio / "outro.mp3", synth)
            clips.append({"path": audio / "outro.mp3", "start": t})
            t += d
        timing["end"] = round(t + TAIL, 3)
    except Exception as exc:  # network, voice name, empty audio...
        print(f"[voice] skipped, rendering with music only: {exc}")
        LAST_ERROR = str(exc) or exc.__class__.__name__
        return None
    return {"clips": clips, "timing": timing}


def mix(*, clips: list[dict], music: Path | None, seconds: float, out_audio: Path) -> Path:
    """Lays the voice clips at their start times over quieter music."""
    cmd = ["ffmpeg", "-y"]
    for c in clips:
        cmd += ["-i", str(c["path"])]
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(music)]
    parts, labels = [], []
    for i, c in enumerate(clips):
        ms = int(round(c["start"] * 1000))
        parts.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms},volume=1.6[v{i}]")
        labels.append(f"[v{i}]")
    if labels:
        parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0[voice]")
    if music:
        m = len(clips)
        fade = max(0.0, seconds - 0.8)
        parts.append(
            f"[{m}:a]aresample=44100,aformat=channel_layouts=stereo,atrim=0:{seconds:.2f},"
            f"afade=t=in:d=0.4,afade=t=out:st={fade:.2f}:d=0.8,volume={0.18 if labels else 0.9}[bg]"
        )
        parts.append("[voice][bg]amix=inputs=2:normalize=0:duration=longest[out]" if labels else "[bg]anull[out]")
    else:
        parts.append("[voice]anull[out]")
    cmd += ["-filter_complex", ";".join(parts), "-map", "[out]", "-t", f"{seconds:.2f}",
            "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", str(out_audio)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg audio mix failed:\n{result.stderr[-2000:]}")
    return out_audio
