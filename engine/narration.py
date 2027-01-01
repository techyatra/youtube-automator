"""Voice-over: the owner's ElevenLabs voice clone, and only that voice.

The spec can carry spoken lines:
  hook   - first line, said in the first ~2 seconds
  rows[].say (spotlight) - said while that row is lit
  steps[].say (story)    - said while that step plays
  narration (grid)       - one short paragraph over the grid
  cta    - the closing call-out, said under the end banner: the script's A-or-B
           "outro" question (also shown on the banner and asked in the first
           comment) plus a short comment and subscribe ask (cta_lines). If that
           makes the Short longer than MAX_SECONDS, a shorter ask is tried, then
           the old fixed line (CTA_LINES).

plan() turns those into audio clips and a timeline. The timeline goes into
spec["_timing"]; the template uses it to light each row exactly while its
line is spoken, and the renderer uses its "end" as the video length.

clone() is the voice every real video is made with. If it can't voice the whole
video (no keys, too few credits, a failed call) plan() raises VoiceUnavailable
and no video is made. A clone video must be MIN_SECONDS to MAX_SECONDS long:
the pauses between lines stretch or shrink a little to get there, and past that
plan() raises WrongLength. Plain edge-tts voice dicts are still accepted for the
free test renders (scripts/smoke_test.py), never for a video that is posted.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from engine import channel, usage, voice_generator

# Free Microsoft Edge voices. Override in settings.json -> "cheatsheet_voice".
DEFAULT_VOICES = {
    "english": {"name": "en-IN-PrabhatNeural", "rate": "+15%"},
    "hinglish": {"name": "hi-IN-MadhurNeural", "rate": "+22%"},
}

MIN_SECONDS = 50.0  # every Short is this long...
MAX_SECONDS = 60.0  # ...to this long
GAP = 0.3           # silence after each spoken line
GAP_MIN, GAP_MAX = 0.15, 0.4  # how far the pause may move to land inside the length
ROW_MIN = 2.2       # a row stays lit at least this long
LEAD_IN = 0.25      # before the hook starts
# The closing call-out every video ends with, in the owner's voice.
# Hinglish is said from Devanagari (the voice reads it naturally), as the scripts' voice lines are.
CTA_LINES = {
    "hinglish": "वीडियो अच्छी लगी? तो like, share और टैक यात्रा को subscribe करो!",  # Latin "Tech" was heard as "tag", टेक as "take"
    "english": "Liked this video? Like, share and subscribe to Tech Yatra!",
}


# Said right after the video's own question. Longest first; the next is tried when a Short runs long.
ASKS = {
    "hinglish": ["कमेंट में बताओ, और टैक यात्रा को subscribe करो!", "कमेंट में बताओ!"],
    "english": ["Tell me in the comments, and subscribe to Tech Yatra!", "Tell me in the comments!"],
}
SUBSCRIBE = {"hinglish": "और टैक यात्रा को subscribe करो!", "english": "And subscribe to Tech Yatra!"}


def cta_lines(spec: dict) -> list[str]:
    """Closing lines to try, best first: question + comment and subscribe ask, question +
    comment ask, then the old fixed like/share/subscribe line."""
    lang = str(spec.get("language") or "hinglish").lower()
    own = channel.INFO.get("cta_lines")  # channels/index.json; the default channel has none
    lines = own or CTA_LINES
    fixed = spec.get("cta_voice") or lines.get(lang, lines["hinglish"])
    q = " ".join(str((spec.get("outro_voice") if lang == "hinglish" else None) or spec.get("outro") or "").split())
    if not q or spec.get("cta_voice"):
        return [fixed]
    if not q.endswith(("?", "।", "!", ".")):
        q += "?"
    asks = ASKS.get(lang, ASKS["hinglish"])
    if "comment" in q.lower() or "कमेंट" in q:  # the question already asks for a comment
        asks = [SUBSCRIBE.get(lang, SUBSCRIBE["hinglish"]), ""]
    if own:  # ASKS and SUBSCRIBE name Tech Yatra, so another channel only asks for a comment
        asks = [""] if "comment" in q.lower() or "कमेंट" in q else [ASKS.get(lang, ASKS["hinglish"])[-1]]
    return [f"{q} {ask}".strip() for ask in asks] + [fixed]


def cta_line(spec: dict) -> str:
    return cta_lines(spec)[0]


def timing_note(closing: str) -> str:
    return f"the closing line ({len(closing.split())} words)"
TAIL = 0.8          # after the last word

# Why the last plan() returned None, so the voice check can say what went wrong.
LAST_ERROR: str | None = None


def voice_for(language: str, settings: dict | None = None) -> dict:
    custom = ((settings or {}).get("cheatsheet_voice") or {}).get(language)
    return custom or DEFAULT_VOICES.get(language, DEFAULT_VOICES["english"])


class VoiceUnavailable(RuntimeError):
    """The clone can't voice this video. `reason` is a short code for the board."""

    def __init__(self, reason: str, detail: str):
        super().__init__(detail)
        self.reason = reason


class WrongLength(RuntimeError):
    """The voiced video would not be MIN_SECONDS to MAX_SECONDS long."""

    def __init__(self, seconds: float):
        super().__init__(f"the video would be {seconds:.0f} s long, not {MIN_SECONDS:.0f} to {MAX_SECONDS:.0f} s")
        self.seconds = seconds


def clone(settings: dict | None = None) -> dict:
    """The owner's voice clone. There is no other voice to fall back to."""
    cfg = (settings or {}).get("elevenlabs") or {}
    if cfg.get("enabled", True) is False:
        raise VoiceUnavailable("disabled", 'your voice is turned off in settings ("elevenlabs": {"enabled": false})')
    return {"engine": "elevenlabs", "name": "elevenlabs-clone", "settings": cfg}


def open_session(voice: dict):
    """One ElevenLabs session, or VoiceUnavailable saying why not."""
    from engine import elevenlabs_voice as el

    try:
        return el.Session(voice.get("settings"))
    except el.Unavailable as exc:
        raise VoiceUnavailable(exc.reason, str(exc)) from exc


def free_used(voice: dict) -> dict:
    return {"engine": "edge-tts", "name": voice.get("name")}


def spoken_lines(spec: dict) -> list[str]:
    lines = [spec.get("hook_voice") or spec.get("hook"), spec.get("narration_voice") or spec.get("narration")]
    lines += [r.get("voice") or r.get("say") for r in spec.get("rows", []) + spec.get("steps", [])]
    lines = [x for x in lines if x]
    return lines + [cta_line(spec)] if lines else lines


def has_lines(spec: dict) -> bool:
    if spec.get("hook") or spec.get("narration"):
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


def _per_shown_word(shown: str, voiced: str, starts: list, texts: list, say_as: dict | None) -> tuple[list, list]:
    """One start time for each word on screen. The voice reads terms spelled out
    ("API" is three words), so matching by position alone drifts."""
    from engine.elevenlabs_voice import spoken_text

    source, screen = voiced.split(), shown.split()
    counts = [max(1, len(spoken_text(w, say_as).split())) for w in source]
    if not screen or sum(counts) != len(starts):
        return starts, texts
    first = [sum(counts[:i]) for i in range(len(source))]
    index = [first[min(len(source) - 1, j * len(source) // len(screen))] for j in range(len(screen))]
    return [starts[i] for i in index], [texts[i] for i in index]


def plan(spec: dict, voice: dict, work_dir: Path, synth=None) -> dict[str, Any] | None:
    """Synthesizes every spoken line and returns
    {"clips": [{"path", "start"}], "timing": {...}, "voice_used": {...}}.

    For the clone, raises VoiceUnavailable or WrongLength. A free test voice
    returns None when the voice service fails."""
    if voice.get("engine") == "elevenlabs" and synth is None:
        cfg = voice.get("settings") or {}
        session = open_session(voice)
        from engine import elevenlabs_voice as el

        try:
            session.ensure_credits(sum(len(el.spoken_text(x, cfg.get("say_as"))) for x in spoken_lines(spec)))
            result = _plan(spec, voice, work_dir, session.synth, strict=True)
        except WrongLength:
            raise
        except Exception as exc:  # noqa: BLE001 - keys, credits, network
            raise VoiceUnavailable(getattr(exc, "reason", "error"), str(exc) or exc.__class__.__name__) from exc
        usage.voice_video()
        result["voice_used"] = {"engine": "elevenlabs", "name": "your voice clone", "model": session.model_id,
                                "characters": session.characters_used}
        print(f"[voice] ElevenLabs clone ({session.model_id}), {session.characters_used} characters, "
              f"{result['timing']['end']:.1f} s")
        return result
    result = _plan(spec, voice, work_dir, synth)
    if result:
        result["voice_used"] = free_used(voice)
    return result


def _timeline(spec: dict, lines: dict, gap: float) -> tuple[dict, list[dict]]:
    """Places the voiced lines one after another with `gap` seconds between them."""
    clips: list[dict[str, Any]] = []
    t = LEAD_IN
    hook_end = t
    if "hook" in lines:
        path, d = lines["hook"]
        clips.append({"path": path, "start": t})
        t += d + gap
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
            if i in lines:
                path, d, words, texts = lines[i]
                clips.append({"path": path, "start": t})
                said.append({"words": words, "texts": texts, "end": round(d, 2)})
                t += max(least, d + gap)
            else:
                said.append(None)
                t += max(least, per)
        timing[key] = starts
        timing[key + "_said"] = said
        timing[key + "_end"] = round(t, 3)
    else:
        if "narration" in lines:
            path, d = lines["narration"]
            clips.append({"path": path, "start": t})
            t += d + gap
        # Give the grid's animations time to be seen even with a short script.
        t = max(t, float(spec.get("seconds", 12)))

    timing["outro_start"] = round(t, 3)
    if "cta" in lines:
        path, d = lines["cta"]
        clips.append({"path": path, "start": t})
        t += d
    timing["end"] = round(t + TAIL, 3)
    return timing, clips


def _fit_length(spec: dict, lines: dict) -> tuple[dict, list[dict]]:
    """A timeline MIN_SECONDS to MAX_SECONDS long, by moving the pause between lines."""
    timing, clips = _timeline(spec, lines, GAP)
    gap = GAP
    # A half second inside each limit, so rounding to frames can't step outside it.
    low, high = MIN_SECONDS + 0.5, MAX_SECONDS - 0.5
    for _ in range(12):
        end = timing["end"]
        if low <= end <= high:
            break
        want = low if end < low else high
        step = (want - end) / max(1, len(clips))
        new = min(GAP_MAX, max(GAP_MIN, gap + step + (0.005 if step > 0 else -0.005)))
        if new == gap:
            break
        gap = new
        timing, clips = _timeline(spec, lines, gap)
    if not MIN_SECONDS <= timing["end"] <= MAX_SECONDS:
        raise WrongLength(timing["end"])
    return timing, clips


def _plan(spec: dict, voice: dict, work_dir: Path, synth=None, strict: bool = False) -> dict[str, Any] | None:
    """strict: the real clone video, so errors are raised and the length is enforced."""
    global LAST_ERROR
    LAST_ERROR = None
    synth = synth or voice_generator.generate_scene_audio
    audio = work_dir / "voice"
    audio.mkdir(parents=True, exist_ok=True)
    lines: dict[Any, tuple] = {}
    try:
        if spec.get("hook"):
            d = _say(spec.get("hook_voice") or spec["hook"], voice, audio / "hook.mp3", synth)
            lines["hook"] = (audio / "hook.mp3", d)
        if spec.get("format") in ("spotlight", "story"):
            key = "steps" if spec["format"] == "story" else "rows"
            for i, row in enumerate(spec.get(key, [])):
                if row.get("say"):
                    out = audio / f"{key}_{i:02d}.mp3"
                    words: list = []
                    texts: list = []
                    d = _say(row.get("voice") or row["say"], voice, out, synth, words, texts)
                    words, texts = _per_shown_word(row["say"], row.get("voice") or row["say"], words, texts,
                                                   (voice.get("settings") or {}).get("say_as"))
                    lines[i] = (out, d, words, texts)
        elif spec.get("narration"):
            d = _say(spec.get("narration_voice") or spec["narration"], voice, audio / "narration.mp3", synth)
            lines["narration"] = (audio / "narration.mp3", d)
        if lines:
            closings = cta_lines(spec)
            for n, closing in enumerate(closings):
                out = audio / f"cta{'' if n == 0 else n}.mp3"
                d = _say(closing, voice, out, synth)
                lines["cta"] = (out, d)
                if not strict:
                    timing, clips = _timeline(spec, lines, GAP)
                    break
                try:
                    timing, clips = _fit_length(spec, lines)
                    break
                except WrongLength:
                    if n == len(closings) - 1:
                        raise
                    print(f"[voice] {timing_note(closing)} made the Short too long; trying a shorter closing line")
            spec["_cta_said"] = closing
        else:
            timing, clips = _fit_length(spec, lines) if strict else _timeline(spec, lines, GAP)
    except Exception as exc:  # network, voice name, empty audio...
        if strict:
            raise
        print(f"[voice] skipped, rendering with music only: {exc}")
        LAST_ERROR = str(exc) or exc.__class__.__name__
        return None
    return {"clips": clips, "timing": timing}


def scene_audio(*, scenes: list[dict], voice: dict, work_dir: Path) -> dict:
    """Explainer format: voices every scene with the clone, returns voice_used."""
    session = open_session(voice)
    from engine import elevenlabs_voice as el

    cfg = voice.get("settings") or {}
    try:
        session.ensure_credits(sum(len(el.spoken_text(s["narration"], cfg.get("say_as"))) for s in scenes))
        for i, scene in enumerate(scenes):
            out = work_dir / f"scene_{i:02d}.mp3"
            info = session.speak(scene["narration"], out)
            scene.update(audio_path=str(out), duration_seconds=info["duration_seconds"], words=info["words"])
    except Exception as exc:  # noqa: BLE001
        raise VoiceUnavailable(getattr(exc, "reason", "error"), str(exc) or exc.__class__.__name__) from exc
    usage.voice_video()
    return {"engine": "elevenlabs", "name": "your voice clone", "model": session.model_id,
            "characters": session.characters_used}


LOUDNESS = -14.0     # LUFS, what YouTube plays everything at
PEAK_LIMIT = 0.7     # about -3 dBFS: AAC adds up to 2 dB on sharp clicks (ffmpeg 8), and peaks must stay under -1 dBTP
MUSIC_UNDER_VOICE = 0.30  # the music's level; it dips further while the voice speaks
# The voice pushes the music down while it speaks, and lets it back up in the pauses.
DUCK = "sidechaincompress=threshold=0.025:ratio=8:attack=20:release=450"


def mix(*, clips: list[dict], music: Path | None, seconds: float, out_audio: Path,
        sfx: list[dict] | None = None) -> Path:
    """Lays the voice clips at their start times over music that dips under the voice,
    adds the sound effects (engine/sfx.py), and evens the loudness out to YouTube's level."""
    sfx = list(sfx or [])
    cmd = ["ffmpeg", "-y"]
    for c in clips:
        cmd += ["-i", str(c["path"])]
    for c in sfx:
        cmd += ["-i", str(c["path"])]
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(music)]
    parts, labels, fx = [], [], []
    for i, c in enumerate(clips):
        ms = int(round(c["start"] * 1000))
        parts.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms},volume=1.6[v{i}]")
        labels.append(f"[v{i}]")
    for j, c in enumerate(sfx):
        k, ms = len(clips) + j, int(round(c["start"] * 1000))
        parts.append(f"[{k}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms},volume={c.get('gain', 0.5)}[x{j}]")
        fx.append(f"[x{j}]")
    final = []
    if labels:
        parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0[voice]")
    if music:
        m = len(clips) + len(sfx)
        fade = max(0.0, seconds - 0.8)
        parts.append(
            f"[{m}:a]aresample=44100,aformat=channel_layouts=stereo,atrim=0:{seconds:.2f},"
            f"afade=t=in:d=0.4,afade=t=out:st={fade:.2f}:d=0.8,volume={MUSIC_UNDER_VOICE if labels else 0.9}[bg0]"
        )
        if labels:
            parts.append("[voice]asplit=2[voice][sc]")
            parts.append(f"[bg0][sc]{DUCK}[bg]")
        else:
            parts.append("[bg0]anull[bg]")
        final.append("[bg]")
    if labels:
        final.insert(0, "[voice]")
    if fx:
        parts.append(f"{''.join(fx)}amix=inputs={len(fx)}:normalize=0[fx]")
        final.append("[fx]")
    if not final:
        raise ValueError("nothing to mix")
    mixed = f"{''.join(final)}amix=inputs={len(final)}:normalize=0:duration=longest" if len(final) > 1 else f"{final[0]}anull"
    parts.append(f"{mixed},apad,atrim=0:{seconds:.2f},loudnorm=I={LOUDNESS}:TP=-1.5:LRA=11,aresample=44100,"
                 f"alimiter=limit={PEAK_LIMIT}:level=false:attack=2:release=60[out]")
    cmd += ["-filter_complex", ";".join(parts), "-map", "[out]", "-t", f"{seconds:.2f}",
            "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", str(out_audio)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg audio mix failed:\n{result.stderr[-2000:]}")
    return out_audio
