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

# The four looks. Every one defines the same colours:
#   bg       the backdrop (a gradient; text sits straight on it)
#   surface  cards and panels
#   ink      primary text       muted    secondary text
#   accent   highlight          accent2  second highlight
#   success / danger            code     the code editor theme
# Text colours keep at least WCAG AA contrast (4.5:1) on bg and surface
# (tests/test_looks.py checks it). dark=True also means the bright 3D palette.
CODE_DARK = dict(bg="#0d1117", bar="#161b22", line="#30363d", ink="#e6edf3", num="#848d97",
                 kw="#ff7b72", ty="#79c0ff", st="#a5d6ff", cm="#8b949e", nu="#ffa657")
CODE_LIGHT = dict(bg="#ffffff", bar="#f3f5f9", line="#d8dee6", ink="#1f2937", num="#667085",
                  kw="#b31d28", ty="#0550ae", st="#0a3069", cm="#57606a", nu="#8a3b00")
CODE_INDIGO = dict(bg="#14122f", bar="#1d1a45", line="#3b3782", ink="#eceeff", num="#9497d6",
                   kw="#ff9db0", ty="#7ee7f5", st="#b9f2c8", cm="#a3a6d9", nu="#ffc58a")
CODE_ORANGE = dict(bg="#1f0c04", bar="#2e1207", line="#6b3417", ink="#fff1e6", num="#c29a80",
                   kw="#ff9b85", ty="#ffd479", st="#c5ef9f", cm="#c4a08a", nu="#ffbb70")


def _look(*, label: str, dark: bool, bg: str, surface: str, ink: str, muted: str, accent: str, accent2: str,
          success: str, danger: str, code: dict, ground: str, disc: str, rim: str, backdrop: str) -> dict[str, Any]:
    return dict(label=label, dark=dark, bg=bg, surface=surface, ink=ink, muted=muted, accent=accent,
                accent2=accent2, success=success, danger=danger, code=code,
                # Names the templates paint panels and the 3D stage with.
                panel=surface, panel_ink=ink, card=surface, disc=disc, ground=ground, rim=rim,
                backdrop=backdrop, beam=backdrop == "spotlight")


LOOKS: dict[str, dict[str, Any]] = {
    "dark": _look(label="Dark", dark=True, backdrop="grid",
                  bg="radial-gradient(ellipse 70% 45% at 50% 47%, #1c202a 0%, #101217 55%, #08090b 100%)",
                  surface="#171a21", ink="#ffffff", muted="#aab2bf", accent="#ffc83d", accent2="#ff8a3d",
                  success="#4ade80", danger="#ff7373", code=CODE_DARK,
                  ground="#1a1d24", disc="#1d212a", rim="#8fb4ff"),
    "light": _look(label="Light", dark=False, backdrop="dots",
                   bg="radial-gradient(ellipse 75% 50% at 50% 45%, #fdfcf9 0%, #f7f4ed 60%, #efeae0 100%)",
                   surface="#ffffff", ink="#161a23", muted="#4b5362", accent="#1d4ed8", accent2="#a64b06",
                   success="#146c34", danger="#b3181f", code=CODE_LIGHT,
                   ground="#cfc6b4", disc="#e7e0d2", rim="#ffffff"),
    "indigo": _look(label="Indigo", dark=True, backdrop="glow",
                    bg="radial-gradient(ellipse 75% 48% at 50% 46%, #3730a3 0%, #231f66 55%, #100e2e 100%)",
                    surface="#1e1b4b", ink="#ffffff", muted="#c7cafc", accent="#67e8f9", accent2="#d0c3ff",
                    success="#6ee7b7", danger="#ffb0bb", code=CODE_INDIGO,
                    ground="#1a1745", disc="#2d2880", rim="#a5b4fc"),
    "orange": _look(label="Warm orange", dark=True, backdrop="spotlight",
                    bg="radial-gradient(ellipse 75% 48% at 50% 46%, #93390a 0%, #5c2106 55%, #2a0e03 100%)",
                    surface="#3d1705", ink="#fff8f1", muted="#ffdcbc", accent="#ffc163", accent2="#ffe58f",
                    success="#9ff2b8", danger="#ffbcbc", code=CODE_ORANGE,
                    ground="#2a1005", disc="#5a2408", rim="#fdba74"),
}

# Names used before there were four looks. Queued videos, the channel history and a
# design picked on the board may still carry one.
ALIASES = {
    "midnight": "dark", "graphite": "dark",
    "paper": "light", "clay": "light", "sky": "light", "lavender": "light",
    "ocean": "indigo", "plum": "indigo",
    "crimson": "orange", "sand": "orange",
}

SUBJECT_LOOKS = {
    "ai": ["indigo", "dark", "light", "orange"],
    "cloud": ["light", "indigo", "dark", "orange"],
    "devops": ["dark", "orange", "indigo", "light"],
    "programming": ["light", "dark", "orange", "indigo"],
}
RECENT = 2  # a look is not used again until this many other videos have gone by


def canonical(name: str) -> str:
    """Today's name for a look, accepting the old names."""
    return ALIASES.get(name, name)


def recent_looks(state: dict | None, queued: list[dict] | None) -> list[str]:
    """Looks of the newest videos, uploaded and waiting in the queue, newest last."""
    names = [v.get("look") for v in (state or {}).get("videos", []) if v.get("look")]
    names += [m.get("look") for m in sorted(queued or [], key=lambda m: m.get("created_at", "")) if m.get("look")]
    return [canonical(n) for n in names[-RECENT:]]


def pick(subject: str | None, recent: list[str] | None = None, *, avoid: str | None = None, seed: int | None = None) -> dict:
    """A look that isn't one of the last two (nor `avoid`), leaning to the subject's favourites."""
    rng = random.Random(seed)
    used = {canonical(n) for n in (recent or [])[-RECENT:]} | ({canonical(avoid)} if avoid else set())
    order = SUBJECT_LOOKS.get(subject or "", list(LOOKS))
    pool = [n for n in order if n not in used]  # at most 3 are used up, so never empty
    name = rng.choices(pool, weights=range(len(pool), 0, -1))[0]
    return {"name": name, **LOOKS[name]}


def by_name(name: str) -> dict:
    """One look by its name, as stored in a spec (the board's Designs gallery picks these)."""
    key = canonical(name)
    if key not in LOOKS:
        raise ValueError(f"unknown look {name!r}; choose one of {', '.join(LOOKS)}")
    return {"name": key, **LOOKS[key]}


def resolve(spec: dict) -> dict:
    """The full, current look for a spec: a spec saved with an old, partial or missing
    look is drawn with today's colours."""
    saved = spec.get("look") or {}
    name = canonical(saved.get("name") or ("light" if spec.get("theme") == "clay" else "dark"))
    return by_name(name if name in LOOKS else "dark")
