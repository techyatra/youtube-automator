"""Half-and-half test of the Shorts opening (owner's choice, Dec 29 2026).

While the test runs, every other new Short gets the "big" opening (the question alone,
full screen, for the first ~1.5 s) and the rest keep today's opening ("card": the
finished picture with the question card on top). Which one a Short got is saved in its
spec and its upload record ("opening"), so the board can show the split and the result
in data/hook_test.json can be filled in from Studio's "stayed to watch" numbers.

settings["hook_test"] = {"start": "YYYY-MM-DD", "end": "YYYY-MM-DD", "after": "card"}
After the end date every new Short gets `after` ("card" until a winner is chosen).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
OPENINGS = ("big", "card")


def _day(text: str | None) -> date | None:
    try:
        return date.fromisoformat(str(text)[:10]) if text else None
    except ValueError:
        return None


def opening(settings: dict, seed: int, today: date | None = None) -> str:
    """'big' or 'card' for a new Short. seed alternates between videos (even = big)."""
    cfg = settings.get("hook_test") or {}
    after = cfg.get("after") if cfg.get("after") in OPENINGS else "card"
    start, end = _day(cfg.get("start")), _day(cfg.get("end"))
    today = today or datetime.now(IST).date()
    if not start or not end or not (start <= today <= end):
        return after
    return "big" if seed % 2 == 0 else "card"
