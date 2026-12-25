"""Checks that a finished video really has a voice-over before it can be posted.

The music bed is made of soft tones that all sit below about 3.6 kHz
(engine/music.py), while speech always carries hiss and "s" sounds above
4.5 kHz. So the audio above 4.5 kHz is close to silent in a music-only video
(about -80 dB) and clearly there when someone speaks (about -35 dB). The check
counts the seconds that rise above SPEECH_DB in that band.

If real music tracks are ever added to assets/music, the band check can be
fooled by cymbals, so check() also trusts the renderer's own report: no voice
clips, a voice error or a script with no spoken lines always fails.
"""

from __future__ import annotations

import math
import subprocess
from array import array
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HIGH_HZ = 4500        # speech hiss lives above this; the music bed doesn't
SPEECH_DB = -55       # louder than this in the high band counts as speech
MIN_SPEECH_S = 3.0    # at least this much speech in any video
MIN_SHARE = 0.15      # and at least this share of the video's length

FRAME_S = 0.1         # loudness is measured in 100 ms slices
RATE = 16000


def _duration(media: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(media)],
        capture_output=True, text=True,
    )
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def has_audio(media: Path) -> bool:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(media)],
        capture_output=True, text=True,
    )
    return bool(out.stdout.strip())


def speech_seconds(media: Path) -> tuple[float, float]:
    """Returns (seconds that sound like speech, length of the media)."""
    seconds = _duration(media)
    if not has_audio(media):
        return 0.0, seconds
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(media), "-vn", "-ac", "1", "-ar", str(RATE),
         "-af", f"highpass=f={HIGH_HZ},highpass=f={HIGH_HZ}", "-f", "s16le", "-"],
        capture_output=True,
    ).stdout
    samples = array("h", raw[: len(raw) // 2 * 2])
    step = int(RATE * FRAME_S)
    floor = 32768 * 10 ** (SPEECH_DB / 20)
    loud = 0
    for i in range(0, len(samples) - step + 1, step):
        chunk = samples[i:i + step]
        if math.sqrt(sum(x * x for x in chunk) / step) > floor:
            loud += 1
    return loud * FRAME_S, seconds


def check(video: Path, *, voice: dict | None, report: dict | None = None) -> dict[str, Any]:
    """voice: the voice the video was meant to have ({"name", "provider"}), or None when it was
    made without a voice on purpose. report: what the renderer saw (see render_cheatsheet).

    Returns {"status": "ok" | "missing" | "off", "ok": bool, "name", "provider",
    "speech_seconds", "seconds", "reason", "checked_at"}. "ok" is False only for "missing"."""
    report = report or {}
    info: dict[str, Any] = {
        "name": (voice or {}).get("name"),
        "provider": (voice or {}).get("provider", "edge-tts") if voice else None,
        "fallback": (voice or {}).get("fallback"),
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if not voice:
        info.update(status="off", ok=True, reason="made without a voice on purpose")
        return info
    speech, seconds = speech_seconds(video)
    info.update(speech_seconds=round(speech, 1), seconds=round(seconds, 1))
    reason = None
    if report.get("error"):
        reason = f"the voice service failed: {str(report['error'])[:120]}"
    elif report.get("lines") is False:
        reason = "the script had no spoken lines"
    elif report and not report.get("clips"):
        reason = "no voice clips were made"
    elif speech < max(MIN_SPEECH_S, MIN_SHARE * seconds):
        reason = f"only {speech:.1f} s of speech heard in {seconds:.0f} s of video"
    info.update(status="missing" if reason else "ok", ok=not reason, reason=reason)
    return info


def label(info: dict | None) -> str:
    """A short line for the board, issues and logs."""
    if not info:
        return "Voice: not checked yet"
    if info.get("status") == "off":
        return "Voice: off"
    if info.get("status") == "missing":
        return f"Voice: missing ({info.get('reason') or 'no speech found'})"
    who = info.get("name") or "voice"
    via = info.get("provider")
    why = FALLBACK_WHY.get(info.get("fallback"), info.get("fallback"))
    return f"Voice: {who}" + (f" ({via})" if via else "") + (f", free voice because {why}" if why else "")


# Why the ElevenLabs clone wasn't used (engine/elevenlabs_voice.py Unavailable.reason).
FALLBACK_WHY = {"missing_keys": "the ElevenLabs secrets are not set", "bad_key": "ElevenLabs refused the key",
                "low_credits": "ElevenLabs credits ran out", "error": "the ElevenLabs call failed"}


if __name__ == "__main__":
    import json
    import sys

    for path in sys.argv[1:]:
        print(path, json.dumps(check(Path(path), voice={"name": "?"})))
