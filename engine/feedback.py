"""The owner's feedback on videos, kept in data/feedback.json.

Comment `/feedback ...` on any video's issue (queued or uploaded). The newest
notes are added to Gemini's prompts for topics and for what goes on screen, so
every later video follows them. Delete a line from data/feedback.json to drop
a note. A note that matches a suggestion you skipped on the board is not used,
and when notes repeat each other only the newest one is used.
"""

from __future__ import annotations

import json
import re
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


SUGGESTIONS = PATH.parent / "suggestions.json"
STOP = {"a", "an", "the", "to", "of", "in", "on", "for", "and", "or", "with", "by", "per", "at", "is", "are", "be",
        "your", "each", "every", "it", "its", "this", "that", "from", "into", "as", "than", "rather", "instead"}
# Notes about the same thing in other words. The newest one of each kind is kept.
THEMES = {
    "opening": re.compile(r"\b(first|opening)\s+(\w+\s+)?(two|2|three|3|few)\s+seconds?\b|\bhook\b", re.I),
}


def _stems(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP}


def similar(a: str, b: str) -> bool:
    """True when two notes ask for the same thing: the same theme, or most words shared."""
    for rx in THEMES.values():
        if rx.search(a) and rx.search(b):
            return True
    sa, sb = _stems(a), _stems(b)
    if not sa or not sb:
        return False
    return len(sa & sb) / min(len(sa), len(sb)) >= 0.6


def skipped_texts() -> set[str]:
    """Texts of suggestions the owner skipped on the board (their latest decision)."""
    try:
        items = json.loads(SUGGESTIONS.read_text(encoding="utf-8")).get("items", [])
    except (OSError, ValueError, AttributeError):
        return set()
    out = set()
    for it in items:
        if it.get("status") == "skipped":
            out |= {str(it.get(k) or "").strip().lower() for k in ("text", "title")} - {""}
    return out


def active(notes: list[dict] | None = None) -> list[dict]:
    """The notes in use: skipped suggestions left out, and of notes that repeat each
    other only the newest kept (in its place in time)."""
    notes = [n for n in (load() if notes is None else notes) if n.get("text")]
    skipped = skipped_texts()
    notes = [n for n in notes if n["text"].strip().lower() not in skipped]
    kept: list[dict] = []
    for n in reversed(notes):  # newest first, so the newest wording wins
        if not any(similar(n["text"], k["text"]) for k in kept):
            kept.append(n)
    return list(reversed(kept))


def recent(limit: int = 15) -> list[str]:
    """The newest notes in use, oldest first, as plain lines for a prompt."""
    return [n["text"] for n in active()[-max(0, limit):]]
