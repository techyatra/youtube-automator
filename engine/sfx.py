"""Sound effects for long videos, made in code (no downloads, no licence question)."""

from __future__ import annotations

import math
import random
import wave
from array import array
from pathlib import Path

RATE = 44100


def _tone(seconds: float, fn) -> list[float]:
    return [fn(i / RATE, i / (seconds * RATE)) for i in range(int(seconds * RATE))]


def _whoosh() -> list[float]:
    rng, low = random.Random(3), 0.0
    out = []
    for i in range(int(0.7 * RATE)):
        p = i / (0.7 * RATE)
        cut = 0.02 + 0.35 * math.sin(math.pi * p) ** 2  # the filter opens and closes
        low += cut * (rng.uniform(-1, 1) - low)
        out.append(low * math.sin(math.pi * p) ** 2 * 0.9)
    return out


def _boom() -> list[float]:
    rng = random.Random(5)
    return _tone(0.7, lambda t, p: (math.sin(2 * math.pi * (95 - 55 * p) * t) + rng.uniform(-.25, .25) * max(0, 1 - p * 8))
                 * math.exp(-5 * p) * 0.9)


def _pop() -> list[float]:
    return _tone(0.14, lambda t, p: math.sin(2 * math.pi * (380 + 620 * p) * t) * (1 - p) ** 2 * 0.45)


def _click() -> list[float]:
    rng = random.Random(11)
    return _tone(0.022, lambda t, p: rng.uniform(-1, 1) * (1 - p) ** 4 * 0.22)


def _ding() -> list[float]:
    return _tone(0.9, lambda t, p: sum(math.sin(2 * math.pi * f * t) for f in (1046.5, 1568.0, 2093.0))
                 * math.exp(-5 * p) * 0.13)


SOUNDS = {"whoosh": _whoosh, "boom": _boom, "pop": _pop, "click": _click, "ding": _ding}


def track(events: list[tuple[float, str]], seconds: float, out_wav: Path, level: float = 0.55) -> Path:
    """One mono track with every (time, sound) event on it."""
    cache = {name: make() for name, make in SOUNDS.items()}
    mix = [0.0] * int(seconds * RATE)
    for at, name in events:
        start = max(0, int(at * RATE))
        for i, v in enumerate(cache[name][: len(mix) - start]):
            mix[start + i] += v
    data = array("h", (int(max(-1.0, min(1.0, v * level)) * 32767) for v in mix))
    with wave.open(str(out_wav), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(data.tobytes())
    return out_wav
