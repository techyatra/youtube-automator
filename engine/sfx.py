"""Sound effects, synthesized here with the standard library, so there is nothing to
license or download. cues() says which sound plays when in a cricket video; the times
follow templates/layouts/cricket.html.
"""

from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path

RATE = 44100


def _noise(seconds: float, low: float, high: float, env, seed: int = 1) -> list[float]:
    """Band-limited noise. low/high are cutoffs in Hz, or functions of 0..1 for a sweep."""
    rng = random.Random(seed)
    n = int(seconds * RATE)
    out, a, b = [], 0.0, 0.0
    for i in range(n):
        u = i / n
        lo = low(u) if callable(low) else low
        hi = high(u) if callable(high) else high
        x = rng.uniform(-1, 1)
        a += (1 - math.exp(-2 * math.pi * hi / RATE)) * (x - a)
        b += (1 - math.exp(-2 * math.pi * lo / RATE)) * (a - b)
        out.append((a - b) * env(u))
    return out


def _tone(seconds: float, freq, env) -> list[float]:
    n = int(seconds * RATE)
    out, phase = [], 0.0
    for i in range(n):
        u = i / n
        phase += 2 * math.pi * (freq(u) if callable(freq) else freq) / RATE
        out.append(math.sin(phase) * env(u))
    return out


def _sum(*tracks: list[float]) -> list[float]:
    out = [0.0] * max(len(t) for t in tracks)
    for t in tracks:
        for i, v in enumerate(t):
            out[i] += v
    return out


def _sounds() -> dict[str, list[float]]:
    hump = lambda u: math.sin(math.pi * u) ** 2
    return {
        "whoosh": _noise(0.45, lambda u: 200 + 1800 * u, lambda u: 900 + 6000 * u, hump),
        "boom": _sum(_tone(0.9, lambda u: 90 - 50 * u, lambda u: math.exp(-u * 5)),
                     _noise(0.9, 40, 400, lambda u: math.exp(-u * 14))),
        "crack": _sum(_noise(0.25, 1200, 9000, lambda u: math.exp(-u * 28), 2),
                      _tone(0.25, 820, lambda u: math.exp(-u * 22)),
                      _tone(0.25, lambda u: 160 - 80 * u, lambda u: math.exp(-u * 9))),
        "crowd": _noise(3.2, 250, 2200, lambda u: min(1.0, u / 0.2) * (1 - u) * (1 + 0.25 * math.sin(37 * u)), 3),
        "pop": _tone(0.14, lambda u: 500 + 700 * u, lambda u: math.exp(-u * 5) * min(1.0, u / 0.03)),
        "rise": _noise(1.1, lambda u: 100 + 900 * u * u, lambda u: 500 + 5000 * u * u, lambda u: u * u * (1 - u ** 8), 4),
    }


def _write(samples: list[float], path: Path) -> Path:
    peak = max(1e-6, max(abs(v) for v in samples))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(v / peak * 0.8 * 32767)) for v in samples))
    return path


def cues(spec: dict) -> list[tuple[str, float, float]]:
    """(sound, start seconds, volume) for a spec that has its _plan."""
    plan = spec["_plan"]
    out = [("boom", 0.0, 0.8), ("rise", 0.15, 0.35), ("crack", 1.3, 0.6)]
    for step, timed in zip(spec.get("steps", []), plan["steps"]):
        start, length = timed["start"], max(0.5, timed["end"] - timed["start"])
        out.append(("whoosh", max(0.0, start - 0.2), 0.5))
        scene = step.get("scene")
        if scene == "question":
            out.append(("pop", start + 0.1, 0.5))
        elif scene == "record":
            out += [("pop", start + f, 0.5) for f in (0.1, 0.35, 0.6)]
            out += [("pop", start + length * 0.3, 0.4), ("pop", start + length * 0.55, 0.4)]
        elif scene == "grounds":
            out += [("pop", start + length * (0.08 + 0.16 * k), 0.5) for k in range(5)]
        elif scene == "series":
            out += [("pop", start + length * f, 0.5) for f in (0.18, 0.42, 0.64, 0.8)]
        elif scene == "verdict":
            out += [("pop", start + length * 0.3, 0.5), ("boom", start + length * 0.58, 0.8), ("pop", start + length * 0.8, 0.5)]
        elif scene == "reaction":
            out += [("rise", start + 0.5, 0.35), ("whoosh", start + 0.5 + length * 0.5, 0.6)]
        elif scene == "launch":
            out += [("pop", start + length * f + 0.6, 0.5) for f in (0.28, 0.5)]
            out += [("crack", start + length * 0.72, 0.8), ("crowd", start + length * 0.72 + 0.8, 0.5)]
        elif scene == "backlift":
            out += [("rise", start + 0.7, 0.3), ("pop", start + length * 0.4, 0.4), ("pop", start + length * 0.66, 0.4)]
        elif scene == "head":
            out += [("pop", start + 0.9, 0.4), ("pop", start + length * 0.55, 0.4)]
        elif scene == "hips":
            out += [("pop", start + length * f, 0.5) for f in (0.4, 0.62, 0.82)]
        elif scene == "impact":
            hit = min(1.5, length * 0.34)
            out += [("crack", start + hit, 1.4), ("boom", start + hit, 0.9), ("crowd", start + hit + 0.15, 0.5)]
        elif scene == "flight":
            out += [("rise", start + 0.1, 0.35), ("crowd", start + length * 0.4, 0.6), ("boom", start + length * 0.45, 0.7)]
        elif scene == "stat":
            out += [("pop", start + length * 0.38, 0.5), ("pop", start + length * 0.68, 0.5), ("boom", start + length * 0.68 + 0.7, 0.6)]
    return out


def clips(spec: dict, work_dir: Path) -> list[dict]:
    """The cues as clips for narration.mix()."""
    work_dir.mkdir(parents=True, exist_ok=True)
    sounds, files = _sounds(), {}
    out = []
    for name, start, volume in cues(spec):
        if name not in files:
            files[name] = _write(sounds[name], work_dir / f"sfx_{name}.wav")
        out.append({"path": files[name], "start": start, "volume": volume})
    return out
