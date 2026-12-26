"""One timing helper for every layout: when each step starts and ends, and when
the thing it talks about should appear.

A step may name a `cue`: a word from its spoken line. Its reveal then happens
when the narrator reaches that word, using the voice's word timings.
"""

from __future__ import annotations

import re
from typing import Any

HOOK_SECONDS = 2.4
OUTRO_SECONDS = 1.0  # a short hold on the finished picture, under the subscribe banner
CUE_LEAD = 0.1  # start the reveal a touch early, so it has landed as the word is heard


def _norm(word: str) -> str:
    return re.sub(r"[^\w]", "", str(word)).lower()


def cue_offset(step: dict, said: dict | None, length: float) -> float:
    """Seconds into the step at which the cue word is spoken (0 without a cue)."""
    cue = (str(step.get("cue") or "").split() or [""])[0]
    cue = _norm(cue)
    if not cue:
        return 0.0
    line = [_norm(w) for w in str(step.get("say") or "").split()]
    starts = list((said or {}).get("words") or [])
    spoken = [_norm(w) for w in (said or {}).get("texts") or []]
    where = next((i for i, w in enumerate(line) if w == cue), None)
    if where is None:
        where = next((i for i, w in enumerate(line) if cue in w), None)
    if starts:
        # The voice may read a Devanagari copy of the line: tech words stay in English
        # letters and match exactly, anything else goes by its place in the sentence.
        hits = [i for i, w in enumerate(spoken[: len(starts)]) if w == cue]
        if hits:
            guess = (where / max(1, len(line))) * len(starts) if where is not None else 0
            return float(starts[min(hits, key=lambda i: abs(i - guess))])
        if where is None:
            return 0.0
        return float(starts[min(len(starts) - 1, round(where / max(1, len(line)) * len(starts)))])
    if where is None:
        return 0.0
    return where / max(1, len(line)) * length * 0.9


def second_sentence(step: dict, said: dict | None, length: float) -> float | None:
    """Seconds into the step at which its second sentence starts, or None if it has one."""
    line = str(step.get("say") or "").split()
    cut = next((i + 1 for i, w in enumerate(line[:-1]) if w.endswith((".", "?", "!", "।"))), None)
    if cut is None:
        return None
    starts = list((said or {}).get("words") or [])
    if starts:
        return float(starts[min(len(starts) - 1, round(cut / len(line) * len(starts)))])
    return cut / len(line) * length * 0.95


def plan(spec: dict) -> dict[str, Any]:
    """{"hook_end", "outro_start", "end", "steps": [{"start", "end", "cue", "mid"}]} in seconds.
    Uses the narration's timing (spec["_timing"]) when there is one."""
    steps = spec.get("steps") or []
    tm = spec.get("_timing") or {}
    per = float(spec.get("seconds_per_step") or 4)
    hook_end = float(tm.get("hook_end", HOOK_SECONDS if spec.get("hook") else 0.4))
    starts = list(tm.get("steps") or [])
    # Without a voice every step gets the same time, unless it asks to be held longer.
    lengths = [max(per, float(s.get("hold") or 0)) for s in steps]
    if len(starts) != len(steps):
        starts = [hook_end + sum(lengths[:i]) for i in range(len(steps))]
    outro_start = float(tm.get("outro_start", hook_end + sum(lengths)))
    end = float(tm.get("end", outro_start + OUTRO_SECONDS))
    said = tm.get("steps_said") or []
    out = []
    for i, step in enumerate(steps):
        start = float(starts[i])
        stop = float(starts[i + 1]) if i + 1 < len(steps) else outro_start
        heard = said[i] if i < len(said) else None
        spoken_for = float((heard or {}).get("end") or (stop - start))

        def at(word: dict) -> float:
            cue = start + max(0.0, cue_offset(word, heard, spoken_for) - CUE_LEAD)
            return round(min(cue, max(start, stop - 0.6)), 3)

        entry = {"start": round(start, 3), "end": round(stop, 3), "cue": at(step)}
        second = second_sentence(step, heard, spoken_for)
        if second is not None:  # the screen moves again when the second sentence starts
            entry["mid"] = round(min(start + max(0.0, second - CUE_LEAD), max(start, stop - 0.6)), 3)
        if step.get("cues"):  # several things in one step, e.g. the quiz options
            entry["cues"] = [at({**step, "cue": word}) for word in step["cues"]]
        out.append(entry)
    return {"hook_end": round(hook_end, 3), "outro_start": round(outro_start, 3), "end": round(end, 3), "steps": out}
