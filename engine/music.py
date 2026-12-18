"""Background music for the silent cheat-sheet formats.

If assets/music/ holds any .mp3/.m4a/.wav files (for example tracks you
download from the YouTube Audio Library, which are free to use on YouTube),
one is picked per video. Otherwise a soft, original pad-and-arpeggio bed is
synthesized here with the standard library only, so there is never a
copyright claim and nothing to pay for.
"""

from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path

MUSIC_DIR = Path(__file__).resolve().parent.parent / "assets" / "music"
RATE = 44100

# I - V - vi - IV in a few keys, as semitone offsets from A4 = 440 Hz.
PROGRESSIONS = [
    [[-9, -5, -2], [-2, 2, 5], [0, 3, 7], [-4, 0, 3]],    # C  G  Am F
    [[-7, -3, 0], [0, 4, 7], [2, 5, 9], [-2, 2, 5]],      # D  A  Bm G
    [[-4, 0, 3], [3, 7, 10], [5, 8, 12], [1, 5, 8]],      # F  C  Dm Bb
]


def _freq(semi: int) -> float:
    return 440.0 * 2 ** (semi / 12)


def synthesize_bed(seconds: float, out_wav: Path, seed: int = 0, bpm: int = 96) -> Path:
    rng = random.Random(seed)
    prog = PROGRESSIONS[seed % len(PROGRESSIONS)]
    beat = 60 / bpm
    bar = beat * 4
    n = int(seconds * RATE)
    out = [0.0] * n
    # Soft pad: three detuned sines per chord, slow attack and release.
    for i in range(n):
        t = i / RATE
        chord = prog[int(t / bar) % len(prog)]
        local = t % bar
        env = min(1.0, local / 0.4) * min(1.0, (bar - local) / 0.3)
        s = 0.0
        for semi in chord:
            f = _freq(semi - 12)
            s += math.sin(2 * math.pi * f * t) + 0.5 * math.sin(2 * math.pi * f * 1.003 * t)
        out[i] = 0.05 * env * s
    # Plucked arpeggio on eighth notes.
    step = beat / 2
    k = 0
    while k * step < seconds:
        start = k * step
        chord = prog[int(start / bar) % len(prog)]
        semi = chord[[0, 1, 2, 1][k % 4]] + (12 if rng.random() < 0.25 else 0)
        f = _freq(semi)
        i0 = int(start * RATE)
        for j in range(int(0.45 * RATE)):
            if i0 + j >= n:
                break
            tt = j / RATE
            out[i0 + j] += 0.11 * math.exp(-tt * 7) * (math.sin(2 * math.pi * f * tt) + 0.3 * math.sin(4 * math.pi * f * tt))
        k += 1
    # Fade in and out.
    fade = int(0.6 * RATE)
    for i in range(min(fade, n)):
        out[i] *= i / fade
        out[n - 1 - i] *= i / fade
    peak = max(1e-6, max(abs(v) for v in out))
    scale = 0.5 / peak
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(v * scale * 32767)) for v in out))
    return out_wav


def pick_music(seconds: float, work_dir: Path, seed: int = 0) -> Path:
    tracks = sorted(
        p for p in MUSIC_DIR.glob("*") if p.suffix.lower() in {".mp3", ".m4a", ".wav", ".ogg"}
    ) if MUSIC_DIR.is_dir() else []
    if tracks:
        return tracks[seed % len(tracks)]
    return synthesize_bed(seconds, work_dir / "music.wav", seed=seed)
