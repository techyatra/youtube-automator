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

This Short's format: {format_rule}
This Short's subject area: {subject}

Do NOT repeat any of these already-covered topics:
{recent_topics}

What has worked on this channel so far (views after 48 hours or more):
{performance}

Lean towards the kind of topic and hook that did well, and away from what did
badly, but keep variety: do not pick the same pool three times in a row.

{owner_notes}{search_block}Pick from or stay close to these topic pools, but make it SPECIFIC (not the
pool name itself):
{topic_pools}

Respond with ONLY a JSON object, no markdown fences, no commentary:
{{
  "topic": "a specific topic in <= 12 words, in English",
  "angle": "the specific hook for this video in one sentence, in English",
  "pool": "which topic pool this came from",
  "search_term": "the English words a viewer types into YouTube for this topic"
}}
"""


def _performance_summary(performance: dict[str, list[dict]] | None) -> str:
    if not performance or not (performance.get("top") or performance.get("bottom")):
        return "(no data yet - the channel is new, so pick broad-appeal fresher topics)"
    lines = []
    for label in ("top", "bottom"):
        for v in performance.get(label, []):
            lines.append(
                f"- [{label}] {v.get('title')!r} (format: {v.get('format', 'explainer')}, topic: {v.get('topic')}) "
                f"views={v.get('views', 0)} likes={v.get('likes', 0)} comments={v.get('comments', 0)}"
            )
    return "\n".join(lines)


FORMAT_RULES = {
    "editor": (
        "a 40-55 second walk through real code in an editor: pick ONE concrete coding "
        "task developers search for (e.g. 'LINQ GroupBy count', 'async await deadlock', "
        "'SQL window functions'), shown in 6-14 lines of real code."
    ),
    "versus": (
        "a 40-55 second side-by-side comparison of TWO things developers choose between "
        "(e.g. 'abstract class vs interface', 'IEnumerable vs IQueryable', 'SQL vs NoSQL'), "
        "with 3-4 honest differences and a verdict."
    ),
    "flowchart": (
        "a 40-55 second flowchart that lights up step by step: pick ONE flow developers "
        "meet at work (e.g. 'HTTP request to a .NET API', 'CI/CD pipeline from push to deploy', "
        "'JWT login flow', 'how DNS lookup works'), with 4-7 real components."
    ),
    "terminal": (
        "a 40-55 second terminal walkthrough: pick ONE command-line task developers search "
        "for (e.g. 'git rebase interactive', 'docker build and run', 'dotnet ef migrations', "
        "'undo last git commit'), shown as real commands and their output."
    ),
    "explainer": (
        "a 45-60 second narrated explainer. Pick ONE specific, narrow topic that is "
        "concrete and useful today (how something works, a trick, a common mistake, "
        "a before/after, an AI prompt that saves time), not vague ('intro to X')."
    ),
    "grid": (
        "a one-screen animated cheat sheet: a title plus 3-16 labelled tiles, each "
        "tile one item of the same kind (e.g. 'SQL JOIN types', 'LINQ methods', "
        "'top 3 LINQ mistakes'). Pick a topic that naturally IS a set of items "
        "a viewer would screenshot and save: 8-16 items, or 3-5 for a short 'top 3' list."
    ),
    "spotlight": (
        "a list of 3-5 rows that light up one at a time. Pick a topic that is an "
        "ordered sequence or a short ranked list (steps, order of execution, "
        "lifecycle, top 5 interview questions)."
    ),
}


SEARCH_BLOCK = """What viewers type into YouTube: this channel's own search terms and the most
searched topics in its niche. Terms marked "your channel" are proven: people already find
this channel with them, so build on one of those first (a narrower question inside it is
fine, e.g. "linq" -> "LINQ GroupBy vs ToLookup"). Use a "YouTube search" term only when no
channel term fits this Short's format and subject. Keep the English search words in
"search_term", the way a viewer types them (e.g. "events in c#", "linq c#"):
{terms}

"""

INTERVIEW_RULE = """Make this Short ONE interview question developers get asked (for example
"IEnumerable vs IQueryable?", "What is the difference between Task and Thread?"), taken
from the search terms above when one fits. The topic is the question; the angle is the
answer most people get wrong.

"""


def pick_topic(
    *,
    niche_config: dict[str, Any],
    format: str = "explainer",
    subject: str | None = None,
    recent_topics: list[str],
    performance: dict[str, list[dict]] | None = None,
    channel_name: str = "Tech Yatra",
    api_key: str | None = None,
    owner_notes: list[str] | None = None,
    search_terms: list[str] | None = None,
    interview_question: bool = False,
) -> dict[str, str]:
    subj = (niche_config.get("subjects") or {}).get(subject or "", {})
    pools = (
        subj.get(format)
        or subj.get("pools")
        or niche_config.get("format_topic_pools", {}).get(format)
        or niche_config["topic_pools"]
    )
    prompt = PROMPT_TEMPLATE.format(
        subject=subj.get("label", "any of the channel's topics"),
        format_rule=FORMAT_RULES.get(format, FORMAT_RULES["explainer"]),
        channel=channel_name,
        description=niche_config["description"],
        audience=niche_config["audience"],
        tone=niche_config["tone"],
        recent_topics="\n".join(f"- {t}" for t in recent_topics) or "(none yet)",
        performance=_performance_summary(performance),
        topic_pools="\n".join(f"- {p}" for p in pools),
        owner_notes=(
            "The channel owner's feedback on earlier videos (follow anything about topics):\n"
            + "\n".join(f"- {n}" for n in owner_notes) + "\n\n"
        ) if owner_notes else "",
        search_block=(SEARCH_BLOCK.format(terms="\n".join(f"- {t}" for t in search_terms)) if search_terms else "")
        + (INTERVIEW_RULE if interview_question else ""),
    )
    topic = gemini_client.generate_json(
        prompt, required_fields=("topic", "angle", "pool"), api_key=api_key
    )
    topic["subject"] = subject or "explained"
    topic.setdefault("search_term", "")
    return topic


def subject_names(niche_config: dict[str, Any]) -> list[str]:
    return list((niche_config.get("subjects") or {}).keys())


def load_niche_config(niche: str, config_path: Path) -> dict[str, Any]:
    niches = json.loads(config_path.read_text(encoding="utf-8"))
    if niche not in niches:
        raise KeyError(f"Unknown niche `{niche}`. Known: {list(niches)}")
    return niches[niche]
