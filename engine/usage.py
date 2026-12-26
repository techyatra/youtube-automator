"""What each run used, for the board's "AI status" tab.

Each run writes data/usage/<day>_<run>.json, where <day> is the Pacific day (the
Gemini and YouTube daily quotas reset at midnight Pacific). One file per run, so
runs that overlap never touch the same file. Only counts, limits, times and short
reason words are saved: never a key, a token or a raw error message.

Nothing is written outside GitHub Actions, and a failure here never stops a run.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

USAGE_DIR = Path(__file__).resolve().parent.parent / "data" / "usage"


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def pacific_day() -> str:
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def update(change: Callable[[dict], None]) -> None:
    """Applies `change` to this run's usage file."""
    run = os.environ.get("GITHUB_RUN_ID")
    if not run:
        return
    try:
        USAGE_DIR.mkdir(parents=True, exist_ok=True)
        day = pacific_day()
        path = USAGE_DIR / f"{day}_{run}.json"
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {
            "day": day, "run": run, "workflow": os.environ.get("GITHUB_WORKFLOW", ""), "models": {}}
        change(data)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        print(f"[usage] could not record: {exc}")


# ---------------------------------------------------------------- ElevenLabs

def _voice(data: dict) -> dict:
    return data.setdefault("elevenlabs", {"characters": 0, "calls": 0, "videos": 0})


def voice_call(characters: int) -> None:
    def change(data: dict) -> None:
        v = _voice(data)
        v["characters"] += characters
        v["calls"] += 1
        balance = v.get("balance")
        if balance:  # keep the balance read earlier in this run up to date
            balance["used"] += characters
            balance["at"] = now()

    update(change)


def voice_video() -> None:
    def change(data: dict) -> None:
        _voice(data)["videos"] += 1

    update(change)


def voice_balance(used: int, limit: int, reset_unix: int | None) -> None:
    def change(data: dict) -> None:
        v = _voice(data)
        v["balance"] = {"used": used, "limit": limit, "reset_unix": reset_unix, "at": now()}

    update(change)


def voice_error(reason: str) -> None:
    def change(data: dict) -> None:
        _voice(data)["last_error"] = {"at": now(), "error": reason}

    update(change)


# ---------------------------------------------------------------- YouTube

# Google's costs (developers.google.com/youtube/v3/determine_quota_cost). Uploads and
# searches each have their own limit of 100 a day; everything else shares 10,000 units.
def youtube_call(method_id: str) -> None:
    def change(data: dict) -> None:
        y = data.setdefault("youtube", {"units": 0, "uploads": 0, "searches": 0})
        if method_id == "youtube.videos.insert":
            y["uploads"] += 1
        elif method_id == "youtube.search.list":
            y["searches"] += 1
        else:
            y["units"] += 1 if method_id.endswith(".list") else 50
        y["last_at"] = now()

    update(change)


def youtube_error(reason: str) -> None:
    def change(data: dict) -> None:
        y = data.setdefault("youtube", {"units": 0, "uploads": 0, "searches": 0})
        y["last_error"] = {"at": now(), "error": reason}

    update(change)
