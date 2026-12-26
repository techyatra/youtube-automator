"""Voice-over for the cheat-sheet formats: the owner's ElevenLabs clone, else free edge-tts.

The spec can carry spoken lines:
  hook   - first line, said in the first ~2 seconds
  rows[].say (spotlight) - said while that row is lit
  steps[].say (story)    - said while that step plays
  narration (grid)       - one short paragraph over the grid
  outro  - closing subscribe line

plan() turns those into audio clips and a timeline. The timeline goes into
spec["_timing"]; the template uses it to light each row exactly while its
line is spoken, and the renderer uses its "end" as the video length.
If the voice service can't be reached, plan() returns None and the video is
rendered with music only, as before.

with_clone() wraps a free voice so plan() first tries the ElevenLabs clone
(engine/elevenlabs_voice.py). If the clone can't voice the whole video (no keys,
too few credits, a failed call), the video is voiced with the free voice instead.
plan() reports which voice it used in "voice_used"; it goes on the board.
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


def with_clone(free_voice: dict, settings: dict | None = None) -> dict:
    """The clone voice, with `free_voice` as the fallback, unless turned off in settings."""
    cfg = (settings or {}).get("elevenlabs") or {}
    if cfg.get("enabled", True) is False:
        return free_voice
    return {"engine": "elevenlabs", "name": "elevenlabs-clone", "settings": cfg, "fallback": free_voice}


def free_used(voice: dict, reason: str | None = None) -> dict:
    used = {"engine": "edge-tts", "name": voice.get("name")}
    if reason:
        used["reason"] = reason
    return used


def spoken_lines(spec: dict) -> list[str]:
    lines = [spec.get("hook_voice") or spec.get("hook"), spec.get("narration_voice") or spec.get("narration"),
             spec.get("outro_voice") or spec.get("outro")]
    lines += [r.get("voice") or r.get("say") for r in spec.get("rows", []) + spec.get("steps", [])]
    return [x for x in lines if x]


def has_lines(spec: dict) -> bool:
    if spec.get("hook") or spec.get("outro") or spec.get("narration"):
        return True
    return any(r.get("say") for r in spec.get("rows", []) + spec.get("steps", []))


def _say(text: str, voice: dict, out: Path, synth, words: list | None = None,
         texts: list | None = None) -> float:
    info = synth(text=text, voice=voice["name"], out_mp3=out, rate=voice.get("rate", "+0%"))
    if words is not None:
        # When each spoken word starts, so captions can follow the real voice.
        words[:] = [round(float(w["start"]), 2) for w in info.get("words") or []]
    if texts is not None:
        texts[:] = [str(w.get("text", "")) for w in info.get("words") or []]
    return float(info["duration_seconds"])


def plan(spec: dict, voice: dict, work_dir: Path, synth=None) -> dict[str, Any] | None:
    """Synthesizes every spoken line and returns
    {"clips": [{"path", "start"}], "timing": {...}, "voice_used": {...}} or None on failure."""
    if voice.get("engine") == "elevenlabs" and synth is None:
        from engine import elevenlabs_voice as el

        try:
            session = el.Session(voice.get("settings"))
            cfg = voice.get("settings") or {}
            session.ensure_credits(sum(len(el.spoken_text(x, cfg.get("say_as"))) for x in spoken_lines(spec)))
            result = _plan(spec, voice, work_dir, session.synth, strict=True)
            result["voice_used"] = {"engine": "elevenlabs", "name": "your voice clone", "model": session.model_id,
                                    "characters": session.characters_used}
            print(f"[voice] ElevenLabs clone ({session.model_id}), {session.characters_used} characters")
            return result
        except Exception as exc:  # noqa: BLE001 - keys, credits, network: use the free voice
            reason = getattr(exc, "reason", "error")
            print(f"[voice] ElevenLabs clone not used ({exc}); using the free voice")
        free = voice.get("fallback") or DEFAULT_VOICES["hinglish"]
        result = _plan(spec, free, work_dir)
        if result:
            result["voice_used"] = free_used(free, reason)
        return result
    result = _plan(spec, voice, work_dir, synth)
    if result:
        result["voice_used"] = free_used(voice)
    return result


def _plan(spec: dict, voice: dict, work_dir: Path, synth=None, strict: bool = False) -> dict[str, Any] | None:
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
                least = max(least, float(row.get("hold") or 0))  # e.g. the quiz countdown
                if row.get("say"):
                    out = audio / f"{key}_{i:02d}.mp3"
                    words: list = []
                    texts: list = []
                    d = _say(row.get("voice") or row["say"], voice, out, synth, words, texts)
                    clips.append({"path": out, "start": t})
                    said.append({"words": words, "texts": texts, "end": round(d, 2)})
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
        if strict:
            raise
        print(f"[voice] skipped, rendering with music only: {exc}")
        LAST_ERROR = str(exc) or exc.__class__.__name__
        return None
    return {"clips": clips, "timing": timing}


def scene_audio(*, scenes: list[dict], voice: dict, work_dir: Path) -> dict:
    """Explainer format: voices every scene (clone first, free voice if it can't), returns voice_used."""
    if voice.get("engine") == "elevenlabs":
        from engine import elevenlabs_voice as el

        try:
            session = el.Session(voice.get("settings"))
            session.ensure_credits(sum(len(el.spoken_text(s["narration"])) for s in scenes))
            for i, scene in enumerate(scenes):
                out = work_dir / f"scene_{i:02d}.mp3"
                info = session.speak(scene["narration"], out)
                scene.update(audio_path=str(out), duration_seconds=info["duration_seconds"], words=info["words"])
            return {"engine": "elevenlabs", "name": "your voice clone", "model": session.model_id,
                    "characters": session.characters_used}
        except Exception as exc:  # noqa: BLE001
            print(f"[voice] ElevenLabs clone not used ({exc}); using the free voice")
            reason = getattr(exc, "reason", "error")
        free = voice.get("fallback") or {"name": "hi-IN-MadhurNeural"}
    else:
        free, reason = voice, None
    voice_generator.generate_all_scene_audio(scenes=scenes, voice=free["name"], rate=free.get("rate", "+0%"),
                                             work_dir=work_dir)
    return free_used(free, reason)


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
