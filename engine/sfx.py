"""Sound effects for the Shorts: a soft key click for every letter of a step's headline as
it types out, soft keyboard typing when the thing being talked about appears, a hit and a riser around the hook, and a chime with the
subscribe banner. (The owner didn't like the whoosh on step changes or the pop, so the
cut is silent and reveals type instead.)

Every sound is synthesized here with the standard library (like engine/music.py),
so there is no licence to check and nothing to download. The times come from the
same plan the pictures use (engine/timing.py), so sound and picture stay together.

A spec can turn them off with "sound_effects": false.
"""

from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path

RATE = 44100

# How loud each sound sits in the mix (the voice is mixed at 1.6).
GAIN = {"whoosh": 0.5, "pop": 0.35, "typing": 0.32, "riser": 0.4, "hit": 0.45, "chime": 0.28, "typewriter": 0.32}
WHOOSH_LEAD = 0.12  # the whoosh starts a touch early, so its peak lands on the cut
POP_GAP = 0.9       # no two typing bursts closer than this
RISER_SECONDS = 0.7


def _write(path: Path, samples: list[float]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    peak = max(1e-9, max(abs(s) for s in samples))
    scale = 0.89 / peak if peak > 0.89 else 1.0
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s * scale)) * 32767)) for s in samples))
    return path


def whoosh(seconds: float = 0.42, seed: int = 1) -> list[float]:
    """Noise through a filter that opens and closes: air rushing past."""
    rng = random.Random(seed)
    n = int(seconds * RATE)
    out, y = [], 0.0
    for i in range(n):
        u = i / n
        a = 0.015 + 0.33 * math.sin(math.pi * u) ** 2  # filter opens in the middle
        y += a * (rng.uniform(-1, 1) - y)
        out.append(y * math.sin(math.pi * u) ** 1.5 * 1.6)
    return out


def pop(seconds: float = 0.09) -> list[float]:
    """A short bubble: a sine that drops in pitch and dies away."""
    n = int(seconds * RATE)
    out, phase = [], 0.0
    for i in range(n):
        u = i / n
        f = 350 + 650 * math.exp(-u * 6)
        phase += 2 * math.pi * f / RATE
        out.append(math.sin(phase) * math.exp(-u * 5) * min(1.0, i / 40))
    return out


def riser(seconds: float = RISER_SECONDS, seed: int = 2) -> list[float]:
    """Noise and a rising tone that build up to the cut after the hook."""
    rng = random.Random(seed)
    n = int(seconds * RATE)
    out, y, phase = [], 0.0, 0.0
    for i in range(n):
        u = i / n
        y += (0.01 + 0.4 * u) * (rng.uniform(-1, 1) - y)
        phase += 2 * math.pi * (300 + 700 * u * u) / RATE
        out.append((0.8 * y + 0.35 * math.sin(phase)) * u ** 2)
    return out


def hit(seconds: float = 0.6, seed: int = 3) -> list[float]:
    """A soft low thump under the first frame."""
    rng = random.Random(seed)
    n = int(seconds * RATE)
    out, phase = [], 0.0
    for i in range(n):
        u = i / n
        phase += 2 * math.pi * (45 + 30 * math.exp(-u * 8)) / RATE
        body = math.sin(phase) * math.exp(-u * 4.5)
        click = rng.uniform(-1, 1) * math.exp(-i / (0.012 * RATE)) * 0.5
        out.append((body + click) * min(1.0, i / 30))
    return out


def chime(seconds: float = 0.8) -> list[float]:
    """Two bright notes together, for the subscribe banner."""
    n = int(seconds * RATE)
    return [(math.sin(2 * math.pi * 1046.5 * i / RATE) + 0.6 * math.sin(2 * math.pi * 1568.0 * i / RATE))
            * math.exp(-i / n * 4.5) * min(1.0, i / 60) for i in range(n)]


def typing(seconds: float = 0.5, seed: int = 4) -> list[float]:
    """Soft keyboard typing: a few quiet key clicks, unevenly spaced like real typing."""
    rng = random.Random(seed)
    n = int(seconds * RATE)
    out = [0.0] * n
    t = 0.01
    while t < seconds - 0.03:
        start, amp = int(t * RATE), rng.uniform(0.55, 1.0)
        prev = 0.0
        for k in range(int(0.012 * RATE)):  # a 12 ms click: bright noise plus a tiny low knock
            if start + k >= n:
                break
            x = rng.uniform(-1, 1)
            hi = x - prev  # crude high-pass, so it sounds like plastic keys, not hiss
            prev = x
            knock = math.sin(2 * math.pi * 180 * k / RATE)
            out[start + k] += amp * (0.7 * hi + 0.3 * knock) * math.exp(-k / (0.0025 * RATE))
        t += rng.uniform(0.055, 0.095)
    return out


def key_click(seed: int) -> list[float]:
    """One soft key press, 10 ms: muffled noise and a small low knock, no pop."""
    rng = random.Random(seed)
    out, prev, lp = [], 0.0, 0.0
    amp = rng.uniform(0.6, 1.0)
    knock_f = rng.uniform(150, 210)
    for k in range(int(0.010 * RATE)):
        x = rng.uniform(-1, 1)
        hi = x - prev
        prev = x
        lp += 0.35 * (hi - lp)  # take the hiss off the top, so it stays soft
        knock = math.sin(2 * math.pi * knock_f * k / RATE)
        out.append(2.2 * amp * (0.6 * lp + 0.4 * knock) * math.exp(-k / (0.0022 * RATE)))
    return out


# The typewriter headline (templates/shared/fx.js): keep these in step with TYPE_* there.
TYPE_DELAY, TYPE_CPS, TYPE_MAX = 0.08, 20.0, 1.5


def type_times(text: str, start: float) -> list[float]:
    """When each letter of a step's headline appears (spaces get no click)."""
    n = len(text)
    if not n:
        return []
    rate = max(TYPE_CPS, n / TYPE_MAX)
    # fx.js shows letter k (0-based) once floor((t - start - delay) * rate) + 1 > k.
    return [start + TYPE_DELAY + k / rate for k, ch in enumerate(text) if not ch.isspace()]


def typewriter_track(times: list[float], seconds: float) -> list[float]:
    """The whole video's key clicks on one track, so the mix gets one clip, not hundreds."""
    out = [0.0] * int(seconds * RATE + RATE * 0.05)
    for i, at in enumerate(times):
        start = int(at * RATE)
        for k, v in enumerate(key_click(seed=100 + i)):
            if 0 <= start + k < len(out):
                out[start + k] += v
    return out


def typewriter_times(spec: dict, plan: dict | None) -> list[float]:
    """Every key click of the typed headlines in one video, or none when it is turned off."""
    if spec.get("typewriter") is False or not plan or not plan.get("steps"):
        return []
    times: list[float] = []
    for st, p in zip(spec.get("steps") or [], plan["steps"]):
        if p.get("start") is not None:
            times += type_times(str(st.get("caption") or ""), float(p["start"]))
    return times


SOUNDS = {"whoosh": whoosh, "pop": pop, "typing": typing, "riser": riser, "hit": hit, "chime": chime}


def events(spec: dict, plan: dict | None, seconds: float) -> list[tuple[str, float]]:
    """(sound, start time) pairs for one video, in time order."""
    out: list[tuple[str, float]] = []
    hook = bool(spec.get("hook"))
    if plan and plan.get("steps"):
        hook_end = float(plan.get("hook_end") or 0)
        if hook:
            out.append(("hit", 0.0))
            out.append(("riser", max(0.3, hook_end - RISER_SECONDS)))
        last_pop = -9.0
        # While a headline types out it already clicks, so no typing burst on top of it.
        busy = []
        if spec.get("typewriter") is not False:
            for st, p in zip(spec.get("steps") or [], plan["steps"]):
                tt = type_times(str(st.get("caption") or ""), float(p.get("start") or 0))
                if tt:
                    busy.append((tt[0] - 0.2, tt[-1] + 0.3))
        for s in plan["steps"]:
            # The step change itself is silent: the owner didn't like the whoosh there.
            for at in [s.get("cue"), *(s.get("cues") or [])]:
                if at is None:
                    continue
                at = float(at)
                if any(a <= at <= b for a, b in busy):
                    continue
                if at - last_pop >= POP_GAP:
                    out.append(("typing", at))
                    last_pop = at
        if spec.get("outro") != "":
            out.append(("chime", max(hook_end, float(plan.get("outro_start") or seconds) - 1.0)))
    else:
        # Grid and spotlight sheets have no steps: a hit to open, a chime with the banner.
        out.append(("hit", 0.0))
        if spec.get("_outro_start") is not None:
            out.append(("chime", float(spec["_outro_start"])))
    return sorted(((n, round(t, 3)) for n, t in out if t < seconds - 0.2), key=lambda e: e[1])


def build(spec: dict, plan: dict | None, seconds: float, work_dir: Path) -> list[dict]:
    """The sound clips to mix in: [{"path", "start", "gain"}]. Empty when turned off."""
    if spec.get("sound_effects") is False:
        return []
    made: dict[str, Path] = {}
    clips = []
    for name, at in events(spec, plan, seconds):
        if name not in made:
            made[name] = _write(work_dir / "sfx" / f"{name}.wav", SOUNDS[name]())
        clips.append({"path": made[name], "start": at, "gain": GAIN[name]})
    keys = [t for t in typewriter_times(spec, plan) if t < seconds - 0.2]
    if keys:
        path = _write(work_dir / "sfx" / "typewriter.wav", typewriter_track(keys, seconds))
        clips.append({"path": path, "start": 0.0, "gain": GAIN["typewriter"]})
    return clips
