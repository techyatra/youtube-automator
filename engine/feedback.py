"""The owner's feedback on videos, kept in data/feedback.json.

Comment `/feedback ...` on any video's issue (queued or uploaded). The newest
notes are added to Gemini's prompts for topics and for what goes on screen, so
every later video follows them. Delete a line from data/feedback.json to drop
a note.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "data" / "feedback.json"


def load() -> list[dict]:
    if PATH.is_file():
        return json.loads(PATH.read_text(encoding="utf-8")).get("notes", [])
    return []


def add(text: str, *, issue: int | None = None, title: str | None = None) -> dict:
    notes = load()
    note = {
        "text": text.strip()[:500],
        "issue": issue,
        "video": title,
        "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    notes.append(note)
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps({"notes": notes}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return note


def recent(limit: int = 15) -> list[str]:
    """The newest notes, oldest first, as plain lines for a prompt."""
    return [n["text"] for n in load()[-max(0, limit):] if n.get("text")]
