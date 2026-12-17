"""Picks the next video topic with Gemini, avoiding repeats and learning from
how earlier Shorts actually performed on the channel."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engine import gemini_client

PROMPT_TEMPLATE = """You are the YouTube Shorts topic strategist for "{channel}".
Channel: {description}
Audience: {audience}
Tone: {tone}

Pick ONE specific, narrow topic for the next 45-60 second Short. Favor topics
that are concrete and useful today (a trick, an interview question, a common
mistake, a before/after, an AI prompt that saves time), not vague ("intro to X").
The viewer should be able to try or say the thing right after watching.

Do NOT repeat any of these already-covered topics:
{recent_topics}

What has worked on this channel so far (views after 48 hours or more):
{performance}

Lean towards the kind of topic and hook that did well, and away from what did
badly, but keep variety: do not pick the same pool three times in a row.

Pick from or stay close to these topic pools, but make it SPECIFIC (not the
pool name itself):
{topic_pools}

Respond with ONLY a JSON object, no markdown fences, no commentary:
{{
  "topic": "a specific, narrow topic in <= 12 words, in English",
  "angle": "the specific hook for this video in one sentence, in English",
  "pool": "which topic pool this came from"
}}
"""


def _performance_summary(performance: dict[str, list[dict]] | None) -> str:
    if not performance or not (performance.get("top") or performance.get("bottom")):
        return "(no data yet - the channel is new, so pick broad-appeal fresher topics)"
    lines = []
    for label in ("top", "bottom"):
        for v in performance.get(label, []):
            lines.append(
                f"- [{label}] {v.get('title')!r} (topic: {v.get('topic')}, pool: {v.get('pool')}) "
                f"views={v.get('views', 0)} likes={v.get('likes', 0)} comments={v.get('comments', 0)}"
            )
    return "\n".join(lines)


def pick_topic(
    *,
    niche_config: dict[str, Any],
    recent_topics: list[str],
    performance: dict[str, list[dict]] | None = None,
    channel_name: str = "Tech Yatra",
    api_key: str | None = None,
) -> dict[str, str]:
    prompt = PROMPT_TEMPLATE.format(
        channel=channel_name,
        description=niche_config["description"],
        audience=niche_config["audience"],
        tone=niche_config["tone"],
        recent_topics="\n".join(f"- {t}" for t in recent_topics) or "(none yet)",
        performance=_performance_summary(performance),
        topic_pools="\n".join(f"- {p}" for p in niche_config["topic_pools"]),
    )
    return gemini_client.generate_json(
        prompt, required_fields=("topic", "angle", "pool"), api_key=api_key
    )


def load_niche_config(niche: str, config_path: Path) -> dict[str, Any]:
    niches = json.loads(config_path.read_text(encoding="utf-8"))
    if niche not in niches:
        raise KeyError(f"Unknown niche `{niche}`. Known: {list(niches)}")
    return niches[niche]
