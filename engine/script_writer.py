"""Turns a topic into a structured, scene-by-scene script for the renderer."""

from __future__ import annotations

from typing import Any

from engine import accuracy, gemini_client
from engine.cheatsheet_writer import ATTEMPTS, MAX_WORDS, MIN_WORDS, BadScript

SCENE_TYPES = """
- "title_card": big title text. visual: {"title": str, "subtitle": str}
- "text_point": one short statement/kinetic text on screen. visual: {"text": str}
- "code_snippet": a short code block (<=6 lines, <=34 chars per line). visual: {"code": str, "language": str}
- "comparison": two-column before/after or wrong/right. visual: {"left_label": str, "left_text": str, "right_label": str, "right_text": str}
- "stat_card": one big number/fact. visual: {"stat": str, "label": str}
- "outro_card": closing CTA. visual: {"title": str, "subtitle": str}
"""

PROMPT_TEMPLATE = """Write a {target_seconds}-second YouTube Short script for "{channel}".

Topic: {topic}
Angle: {angle}
Audience: {audience}
Tone: {tone}

Language rules (important):
- narration: {narration_language}
- on-screen text inside "visual": {on_screen_language}. Keep it SHORT, at most
  7 words per line, because it is read on a phone in one glance.
- title: {on_screen_language}, <= 70 characters, curiosity-driven, no clickbait lies.
- description: 2-3 sentences in {description_language}, then a blank line, then
  these hashtags exactly: {hashtags}

Story rules:
- The hook (first scene) must grab attention in under 3 seconds: a bold claim,
  a surprising fact, a common mistake, or a direct question. No "namaste dosto"
  style warm-up and no self-introduction.
- Write narration as natural spoken sentences, the way a senior developer talks
  to a junior, not bullet fragments.
- Build the middle as one short argument or demo, not a list of unrelated facts.
- Every technical claim must be correct for current versions. If unsure, choose
  a simpler claim you are sure about.
- End with this call to action, worked naturally into the outro_card:
  "{cta}"
- 7 to 9 scenes total, 130 to 150 spoken words across all of them (the video
  must be 50 to 60 seconds).
- Use these scene types only:
{scene_types}

Respond with ONLY a JSON object, no markdown fences, no commentary:
{{
  "title": "...",
  "description": "...",
  "tags": ["6 to 10 relevant tags, mixing English and Hindi search terms"],
  "scenes": [
    {{"type": "title_card", "narration": "...", "visual": {{...fields for this type...}}}},
    ...
  ]
}}
"""


def write_script(
    *,
    topic: str,
    angle: str,
    niche_config: dict[str, Any],
    target_seconds: int = 55,
    channel_name: str = "Tech Yatra",
    api_key: str | None = None,
) -> dict[str, Any]:
    language = niche_config.get("language", {})
    narration_language = language.get("narration", "English")
    on_screen_language = language.get("on_screen", "English")
    prompt = PROMPT_TEMPLATE.format(
        channel=channel_name,
        topic=topic,
        angle=angle,
        audience=niche_config["audience"],
        tone=niche_config["tone"],
        target_seconds=target_seconds,
        narration_language=narration_language,
        on_screen_language=on_screen_language,
        description_language="simple Hinglish (Roman script)" if "Hindi" in narration_language else "English",
        hashtags=" ".join(niche_config.get("hashtags", ["#Shorts"])),
        cta=niche_config.get("cta", "Subscribe for more"),
        scene_types=SCENE_TYPES,
    )
    problem = ""
    for _ in range(ATTEMPTS):
        retry = f"\nYour last answer was rejected: {problem}. Write the whole JSON again." if problem else ""
        data = gemini_client.generate_json(
            prompt + accuracy.ACCURACY_RULES + retry, required_fields=("title", "description", "tags", "scenes"), api_key=api_key
        )
        words = sum(len(str(s.get("narration") or "").split()) for s in data["scenes"])
        wrong = accuracy.problem(data)
        if not wrong and 7 <= len(data["scenes"]) <= 9 and MIN_WORDS <= words <= MAX_WORDS:
            break
        problem = wrong or f"it has {len(data['scenes'])} scenes and {words} spoken words"
    else:
        raise BadScript(f"the script was rejected {ATTEMPTS} times, last because {problem}")
    if "#shorts" not in data["description"].lower():
        data["description"] = data["description"].rstrip() + "\n\n#Shorts"
    return data
