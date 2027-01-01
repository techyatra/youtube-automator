"""Suggestions the owner can approve on the board, kept in data/suggestions.json.

The weekly report and the check after each upload produce plain-text advice.
`add()` turns each piece into one of three kinds:

- "setting": a change to a known setting (allowed keys below). Approving it on
  the board writes data/overrides.json, which load_settings() merges over the
  settings file, so the next video uses it.
- "note": guidance for how videos are written (hook, title, pacing, topic
  choice). Approving it adds it to data/feedback.json, which every new video's
  prompts already read.
- "code": anything that needs a change to the program. Approving it opens an
  issue labelled change-request, to become a pull request the owner merges.

Nothing is applied until the owner presses Approve.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine import channel

ROOT = Path(__file__).resolve().parent.parent
PATH = channel.DATA_DIR / "suggestions.json"
OVERRIDES = channel.DATA_DIR / "overrides.json"

# Settings a suggestion may change, with a check for the new value.
ALLOWED: dict[str, Any] = {
    "publish_hours_ist": lambda v: isinstance(v, list) and 0 < len(v) <= 4 and all(isinstance(h, int) and 6 <= h <= 23 for h in v),
    "video_length_seconds_target": lambda v: isinstance(v, int) and 20 <= v <= 180,
    "formats": lambda v: isinstance(v, dict) and set(v) <= {"story", "grid", "spotlight", "explainer"} and all(isinstance(x, int) and 0 <= x <= 5 for x in v.values()),
    "subjects": lambda v: isinstance(v, dict) and set(v) <= {"programming", "ai", "devops", "cloud", "explained", "ai_tools", "ai_everyday", "ai_future", "coding", "architecture"} and all(isinstance(x, int) and 0 <= x <= 5 for x in v.values()),
}

PROMPT = """You turn advice about a YouTube channel's videos into actions a program can apply.
The channel makes English Shorts about programming, AI, DevOps and cloud.

Current settings:
{settings}

Settings you may change (key: meaning):
- publish_hours_ist: list of hours (6 to 23, IST) when videos go public, rotated
- video_length_seconds_target: target seconds for a Short (20 to 180)
- formats: weights 0 to 5 for story, grid, spotlight, explainer
- subjects: weights 0 to 5 for explained (tech explained simply), ai_tools (AI tools and tech careers), ai_everyday (AI for everyone), ai (LLMs, agents, workflows), devops (DevOps, CI/CD, core concepts), cloud (cloud, AWS and Azure), ai_future (what AI can and cannot do, its future and impact on other sectors), coding (coding concepts, no single language), architecture (workflows and system design); programming is kept at 0

For each piece of advice below, answer with one action:
- kind "setting" with "key" and the full new "value" when the advice maps cleanly to one setting
- kind "note" when it is guidance on writing (hooks, titles, pacing, examples, topic choice);
  "text" is a one-line instruction a script writer can follow
- kind "code" when it needs a new feature or a program change
Keep "title" under 80 characters, in plain words for the channel owner.

Advice:
{advice}

Respond with ONLY JSON, no markdown:
{{"actions": [{{"advice_index": 0, "kind": "setting|note|code", "title": "...", "text": "...", "key": "...", "value": null}}]}}
"""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load() -> list[dict]:
    if PATH.is_file():
        return json.loads(PATH.read_text(encoding="utf-8")).get("items", [])
    return []


def save(items: list[dict]) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps({"items": items[-200:]}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def overrides() -> dict:
    if OVERRIDES.is_file():
        try:
            data = json.loads(OVERRIDES.read_text(encoding="utf-8"))
        except ValueError:
            return {}
        return {k: v for k, v in data.items() if k in ALLOWED and ALLOWED[k](v)}
    return {}


def merge_settings(settings: dict) -> dict:
    """The settings with every approved, valid override applied."""
    out = dict(settings)
    out.update(overrides())
    return out


def _id(text: str) -> str:
    return hashlib.sha1(text.strip().lower().encode()).hexdigest()[:10]


def classify(advice: list[str], settings: dict) -> list[dict]:
    """One action per piece of advice. Without Gemini, everything becomes a note."""
    from engine import gemini_client

    current = {k: settings.get(k) for k in ALLOWED}
    actions: list[dict] = []
    try:
        data = gemini_client.generate_json(
            PROMPT.format(settings=json.dumps(current), advice="\n".join(f"{i}. {a}" for i, a in enumerate(advice))),
            required_fields=("actions",),
        )
        for a in data.get("actions", []):
            if not isinstance(a, dict):
                continue
            i = a.get("advice_index")
            if not isinstance(i, int) or not 0 <= i < len(advice):
                continue
            kind = a.get("kind")
            if kind == "setting" and not (a.get("key") in ALLOWED and ALLOWED[a["key"]](a.get("value"))):
                kind = "note"
            if kind not in ("setting", "note", "code"):
                kind = "note"
            item = {"advice": advice[i], "kind": kind, "title": str(a.get("title") or advice[i])[:120],
                    "text": str(a.get("text") or advice[i])[:500]}
            if kind == "setting":
                item.update(key=a["key"], value=a["value"], was=current.get(a["key"]))
            actions.append(item)
    except Exception as e:  # noqa: BLE001
        print(f"[suggestions] Gemini didn't answer ({e}); saving them as notes.")
    done = {a["advice"] for a in actions}
    for a in advice:
        if a not in done:
            actions.append({"advice": a, "kind": "note", "title": a[:120], "text": a[:500]})
    return actions


def add(advice: list[str], *, source: str, settings: dict, link: str | None = None) -> list[dict]:
    """Adds new suggestions (skipping ones already listed) and returns those added."""
    advice = [a.strip() for a in advice if a and a.strip()]
    items = load()
    seen = {i["id"] for i in items}
    fresh = [a for a in advice if _id(a) not in seen]
    if not fresh:
        return []
    added = []
    for a in classify(fresh, settings):
        item = {"id": _id(a["advice"]), "at": _now(), "source": source, "link": link, "status": "open", **a}
        items.append(item)
        added.append(item)
    save(items)
    return added
