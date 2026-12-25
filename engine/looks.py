"""The look of a video: background, colours and stage, chosen per video.

Every video gets a look picked from the ones that suit its subject, skipping
the looks of the most recent videos (uploaded and queued), so two videos in a
row, or within the last few, never look the same. The look travels inside the
spec ("look"), so a remake or a later upload keeps it, and the templates paint
the background, titles, panels and 3D stage from it.
"""

from __future__ import annotations

import random
from typing import Any

# dark: light text on a dark background; the 3D stage uses the bright palette.
LOOKS: dict[str, dict[str, Any]] = {
    "midnight": dict(dark=True, bg="radial-gradient(ellipse 70% 45% at 50% 47%, #26324a 0%, #121826 55%, #07090f 100%)",
                     ink="#ffffff", accent="#ffc83d", accent2="#ff7a3d", panel="rgba(8,12,20,.80)", panel_ink="#e8edf6",
                     card="linear-gradient(160deg, #1d2740, #0c111c)", disc="#1a2131", ground="#1a2030", rim="#8fb4ff", beam=True),
    "ocean": dict(dark=True, bg="radial-gradient(ellipse 75% 48% at 50% 46%, #0f4c5c 0%, #0a2c3d 55%, #041520 100%)",
                  ink="#f1fbff", accent="#5eead4", accent2="#38bdf8", panel="rgba(3,22,32,.80)", panel_ink="#e0f7ff",
                  card="linear-gradient(160deg, #0f3b4a, #06202c)", disc="#0d3442", ground="#062430", rim="#7dd3fc", beam=True),
    "plum": dict(dark=True, bg="radial-gradient(ellipse 72% 46% at 50% 46%, #4a2a6b 0%, #2a1740 55%, #12091d 100%)",
                 ink="#fbf7ff", accent="#f0abfc", accent2="#a78bfa", panel="rgba(20,10,32,.80)", panel_ink="#f3e8ff",
                 card="linear-gradient(160deg, #3b2257, #1a0f2a)", disc="#2e1c45", ground="#1d1030", rim="#c4b5fd", beam=True),
    "graphite": dict(dark=True, bg="radial-gradient(ellipse 70% 45% at 50% 46%, #3a3d44 0%, #202227 55%, #0d0e10 100%)",
                     ink="#ffffff", accent="#fb923c", accent2="#facc15", panel="rgba(14,15,18,.82)", panel_ink="#f4f4f5",
                     card="linear-gradient(160deg, #2c2f36, #131417)", disc="#2a2c31", ground="#18191c", rim="#fdba74", beam=False),
    "crimson": dict(dark=True, bg="radial-gradient(ellipse 72% 46% at 50% 46%, #5b1d2b 0%, #33101a 55%, #14060b 100%)",
                    ink="#fff5f6", accent="#fda4af", accent2="#fbbf24", panel="rgba(28,8,14,.82)", panel_ink="#ffe4e6",
                    card="linear-gradient(160deg, #4a1724, #1d0910)", disc="#3a1320", ground="#220a12", rim="#fda4af", beam=True),
    "clay": dict(dark=False, bg="radial-gradient(ellipse 75% 50% at 50% 45%, #fbf6ee 0%, #efe6d8 60%, #e2d6c3 100%)",
                 ink="#263248", accent="#d9822b", accent2="#ff7a3d", panel="rgba(255,255,255,.92)", panel_ink="#263248",
                 card="linear-gradient(160deg, #ffffff, #f4ece0)", disc="#eadfce", ground="#cbb89a", rim="#ffffff", beam=False),
    "paper": dict(dark=False, bg="radial-gradient(ellipse 75% 50% at 50% 45%, #ffffff 0%, #eef3fb 60%, #dde6f5 100%)",
                  ink="#1e2a44", accent="#2563eb", accent2="#7c3aed", panel="rgba(255,255,255,.94)", panel_ink="#1e2a44",
                  card="linear-gradient(160deg, #ffffff, #eaf0fb)", disc="#dfe7f5", ground="#b9c6de", rim="#ffffff", beam=False),
    "sky": dict(dark=False, bg="radial-gradient(ellipse 75% 50% at 50% 42%, #f0f9ff 0%, #d6ecfb 55%, #b8dbf5 100%)",
                ink="#0c2a43", accent="#0369a1", accent2="#0ea5e9", panel="rgba(255,255,255,.93)", panel_ink="#0c2a43",
                card="linear-gradient(160deg, #ffffff, #e0f2fe)", disc="#cfe6f6", ground="#9cc6e4", rim="#ffffff", beam=False),
    "sand": dict(dark=False, bg="radial-gradient(ellipse 75% 50% at 50% 45%, #fff7ed 0%, #fde7d2 60%, #f6cfae 100%)",
                 ink="#3b2418", accent="#c2410c", accent2="#e11d48", panel="rgba(255,255,255,.92)", panel_ink="#3b2418",
                 card="linear-gradient(160deg, #ffffff, #fdebdc)", disc="#f6dcc4", ground="#d9a77f", rim="#ffffff", beam=False),
    "lavender": dict(dark=False, bg="radial-gradient(ellipse 75% 50% at 50% 45%, #faf5ff 0%, #ede4fb 60%, #dccdf5 100%)",
                     ink="#2e1a47", accent="#7c3aed", accent2="#db2777", panel="rgba(255,255,255,.93)", panel_ink="#2e1a47",
                     card="linear-gradient(160deg, #ffffff, #f1e8fd)", disc="#e6dbf8", ground="#bda9e0", rim="#ffffff", beam=False),
}

# Each look also has its own backdrop, so two videos in a row never share the same
# room: spotlight stage, blueprint grid, soft glow, dot paper, stripes or code lines.
BACKDROPS = {
    "midnight": "grid", "ocean": "glow", "plum": "spotlight", "graphite": "stripes", "crimson": "glow",
    "clay": "dots", "paper": "lines", "sky": "glow", "sand": "stripes", "lavender": "dots",
}
for _n, _b in BACKDROPS.items():
    LOOKS[_n]["backdrop"] = _b
    if _b != "spotlight":
        LOOKS[_n]["beam"] = False

SUBJECT_LOOKS = {
    "ai": ["plum", "lavender", "midnight", "ocean", "paper"],
    "cloud": ["sky", "ocean", "paper", "midnight", "lavender"],
    "devops": ["graphite", "sand", "crimson", "midnight", "paper"],
    "programming": ["paper", "midnight", "clay", "ocean", "sand", "graphite"],
}
RECENT = 5  # a look is not used again until this many other videos have gone by


def recent_looks(state: dict | None, queued: list[dict] | None) -> list[str]:
    """Looks of the newest videos, uploaded and waiting in the queue, newest last."""
    names = [v.get("look") for v in (state or {}).get("videos", []) if v.get("look")]
    names += [m.get("look") for m in sorted(queued or [], key=lambda m: m.get("created_at", "")) if m.get("look")]
    return names[-RECENT:]


def pick(subject: str | None, recent: list[str] | None = None, *, avoid: str | None = None, seed: int | None = None) -> dict:
    """A look that suits the subject and isn't among the recent ones."""
    rng = random.Random(seed)
    used = set(recent or []) | ({avoid} if avoid else set())
    preferred = [n for n in SUBJECT_LOOKS.get(subject or "", list(LOOKS)) if n not in used]
    others = [n for n in LOOKS if n not in used and n not in preferred]
    pool = preferred or others or [n for n in LOOKS if n != avoid] or list(LOOKS)
    name = rng.choice(pool[:3]) if preferred else rng.choice(pool)
    return {"name": name, **LOOKS[name]}


def by_name(name: str) -> dict:
    """One look by its name, as stored in a spec (the board's Designs gallery picks these)."""
    if name not in LOOKS:
        raise ValueError(f"unknown look {name!r}; choose one of {', '.join(LOOKS)}")
    return {"name": name, **LOOKS[name]}
