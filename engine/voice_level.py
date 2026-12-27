"""Makes every spoken line of the clone sound alike: the same loudness, and no
silence of its own before or after it, so the pauses between lines are even.

Each line is a separate ElevenLabs call, and they come back at different levels."""

from __future__ import annotations

import math
import subprocess
from array import array
from pathlib import Path

RATE = 44100
TARGET_DB = -15.5  # average level of the spoken parts of every line
FLOOR_DB = -40.0   # quieter than this is silence
LEAD, TAIL = 0.04, 0.12  # silence kept around the words
# Evens out loud and soft words inside one line.
COMPRESS = "acompressor=threshold=0.1:ratio=3:attack=8:release=200"


def _samples(path: Path) -> array:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(RATE),
                          "-af", COMPRESS, "-f", "s16le", "-"], capture_output=True).stdout
    return array("h", raw[: len(raw) // 2 * 2])


def measure(samples: array) -> tuple[float, float, float] | None:
    """(start, end, gain in dB) of the speech, or None if nothing is heard."""
    step = RATE // 50
    powers = [sum(v * v for v in samples[i:i + step]) / step / 32768 ** 2
              for i in range(0, len(samples) - step + 1, step)]
    floor = 10 ** (FLOOR_DB / 10)
    heard = [i for i, p in enumerate(powers) if p > floor]
    if not heard:
        return None
    # Quiet breaths and word gaps don't count towards how loud the line is.
    voiced = [p for p in powers if p > floor * 10]
    voiced = voiced or [powers[i] for i in heard]
    gain = TARGET_DB - 10 * math.log10(sum(voiced) / len(voiced))
    start = max(0.0, heard[0] * step / RATE - LEAD)
    end = (heard[-1] + 1) * step / RATE + TAIL
    return start, end, max(-12.0, min(12.0, gain))


def even(path: Path) -> float:
    """Rewrites one line in place. Returns the seconds cut from its start."""
    found = measure(_samples(path))
    if not found:
        return 0.0
    start, end, gain = found
    out = path.with_name(path.stem + "_even.mp3")
    result = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(path), "-af",
         f"{COMPRESS},atrim={start:.3f}:{end:.3f},asetpts=PTS-STARTPTS,volume={gain:.2f}dB,"
         "alimiter=limit=0.6:level=disabled", "-c:a", "libmp3lame", "-b:a", "192k", str(out)],
        capture_output=True,
    )
    if result.returncode != 0:
        return 0.0
    out.replace(path)
    return start
