"""ConceptReel: Gemini writes a cheat-sheet spec: a one-screen animated grid, or a
spotlight list that lights up one row at a time. The animations come from a
fixed library in templates/cheatsheet.html, so Gemini only picks which
animation fits each item; it never writes drawing code."""

from __future__ import annotations

from typing import Any

from engine import gemini_client

ANIMATIONS = """
- filter: items that don't match fall away (LINQ Where, SQL WHERE, filter())
- map: every item changes shape and colour (Select, map(), projection)
- sort: items line up smallest to largest (OrderBy, ORDER BY, sort())
- group: same-coloured items cluster together (GroupBy, GROUP BY)
- distinct: duplicate items disappear (Distinct, SELECT DISTINCT, HashSet)
- take: the first n items stay (Take, TOP, LIMIT). params: {"n": 1-4}
- skip: the first n items are dropped (Skip, OFFSET). params: {"n": 1-4}
- first: only the first item is picked (First, FirstOrDefault, find())
- count: items collapse into one number (Count, Sum, Max, Min, Average). params: {"text": "the result, e.g. 5 or MAX"}
- check: items are checked one by one, then a verdict (Any, All, Contains, validation). params: {"text": "true or false"}
- join: two overlapping circles A and B with one region lit. params: {"variant": "inner|left|right|full|left_only|right_only|symmetric"}
  (SQL INNER/LEFT/RIGHT/FULL JOIN, Union=full, Intersect=inner, Except=left_only)
- stack: last in, first out. params: {"variant": "push|pop|peek"}
- queue: first in, first out. params: {"variant": "enqueue|dequeue"}
- flow: something moves between two boxes. params: {"from": "<=8 chars", "to": "<=8 chars", "variant": "one_way|round_trip"}
  (git push: Local->GitHub, git pull: GitHub->Local, HTTP request/response: round_trip, deploy, API call)
- git: commit history. params: {"variant": "branch|merge"}
- loop: a spinning arrow (for, while, retry, polling, event loop). params: {"text": "<=5 chars"}
- layers: 2-4 stacked bars appear one by one (architecture tiers, lifecycle order, middleware). params: {"items": ["<=12 chars", ...]}
- balance: a load balancer sends requests to 3 servers in turn (nginx, ALB, round robin). params: {"text": "<=5 chars, e.g. LB"}
- scale: copies appear or go away (autoscaling, Kubernetes replicas, scale out/in). params: {"variant": "up|down", "text": "<=10 chars"}
- container: app, libraries and runtime packed into one box (Docker image, container, packaging). params: {"text": "<=12 chars image name", "items": ["<=10 chars" x3]}
- pipeline: 2-4 stages light up in order with ticks (CI/CD, build-test-deploy, any ordered process). params: {"items": ["<=7 chars", ...]}
- cache: a request is served by the cache (hit) or goes on to the database (miss) (Redis, CDN, memoization). params: {"variant": "hit|miss", "from": "<=8", "text": "<=8 cache name", "to": "<=8"}
- lock: a padlock closes or opens (authentication, authorization, encryption, HTTPS, JWT, secrets, IAM). params: {"variant": "lock|unlock", "text": "<=6 chars, optional"}
- neural: signals light up layers of neurons (neural network, deep learning, training, inference)
- tokens: text split into token chips; "predict" adds the next token (tokenization, LLM next-token prediction, autocomplete). params: {"variant": "split|predict", "items": ["<=7 chars", ... up to 4]}
- cloud: something moves up to the cloud, or down from it (deploy, upload to S3/Blob, backup, restore, sync). params: {"variant": "upload|download", "text": "<=7 chars", "from": "<=5 chars"}
- pulse: a heartbeat line (monitoring, health check, uptime, logs, alerts). params: {"variant": "up|down", "text": "<=7 chars"}
- split: one big box breaks into small services (microservices vs monolith, modules, sharding). params: {"text": "<=9 chars", "items": ["<=6 chars" x3]}
- vector: dots grouped by meaning, a query finds its nearest neighbours (embeddings, vector DB, semantic search, RAG retrieval, clustering). params: {"text": "<=9 chars, optional"}
- clock: a clock hand going round (cron jobs, schedulers, timeouts, TTL, rate limits per minute). params: {"text": "<=7 chars"}
- badge: a keyword, command or code shown big (anything the others don't fit: status codes, keywords). params: {"text": "<=14 chars"}
"""

# On-screen text and voice-over language. English is the default.
LANGUAGES = {
    "english": dict(
        lang_name="simple English",
        caption_ex='"only matching rows", "local to GitHub"',
        title_bottom_ex='"IN MOTION", "CHEAT SHEET", "IN 1 SCREEN"',
        cta_ex='"Save this before your next interview"',
        hook_ex='"Why does your query return duplicates?"',
    ),
    "hinglish": dict(
        lang_name="simple Hinglish (Hindi in Roman script, tech words in English)",
        caption_ex='"sirf matching rows", "local se GitHub"',
        title_bottom_ex='"IN MOTION", "CHEAT SHEET", "1 SCREEN MEIN"',
        cta_ex='"Save karo, interview se pehle kaam aayega"',
        hook_ex='"Query mein duplicate kyun aa rahe hain?"',
    ),
}


def normalize_language(language: str | None) -> str:
    lang = (language or "english").strip().lower()
    return lang if lang in LANGUAGES else "english"


VALID = {
    "filter", "map", "sort", "group", "distinct", "take", "skip", "first", "count", "check",
    "join", "stack", "queue", "flow", "git", "loop", "layers", "badge",
    "balance", "scale", "container", "pipeline", "cache", "lock", "neural", "tokens", "cloud",
    "pulse", "split", "vector", "clock",
}

GRID_PROMPT = """You design a one-screen animated "visual cheat sheet" YouTube Short for
"{channel}" ({audience}). The whole topic fits on one screen: a bold two-line
title and a grid of labelled tiles. Each tile shows ONE item with a tiny looping
animation picked from a fixed library. Viewers pause, screenshot and save it.

Subject area: {subject}
Topic: {topic}
Angle: {angle}

Rules:
- {min_tiles} to {max_tiles} tiles. Each tile is one concrete item of the topic
  (for "LINQ methods": Where, Select, OrderBy...). Same kind of thing in every tile.
- label: the exact technical name, <= 13 characters, in English (e.g. "WHERE", "git push", "404").
- caption: what it does, in {lang_name}, <= 22 characters
  (e.g. {caption_ex}).
- anim + params: pick the animation that shows what the item DOES. Every
  pairing must be technically correct. Use "badge" when nothing else fits.
  Available animations:
{animations}
- title_top: 1-3 words in English, the subject (e.g. "SQL JOINS").
- title_bottom: 1-3 words, the hook (e.g. {title_bottom_ex}).
- subtitle: one short line in {lang_name} (<= 40 characters).
- cta: a short save prompt in {lang_name} (<= 45 characters), e.g. {cta_ex}.
- title: YouTube title in {lang_name}, <= 70 characters.
- description: 2 sentences in {lang_name}, a blank line, then these hashtags: {hashtags}
Voice-over (read aloud by a narrator, in {lang_name}, plain words, no symbols or code):
- hook: the first spoken line, <= 12 words, a question or a surprising fact that
  makes a student keep watching (e.g. {hook_ex}).
- narration: 2-3 short spoken sentences that tie the grid together, <= 45 words.
- outro: a closing line, <= 12 words, asking viewers to follow {channel} for more.

Respond with ONLY a JSON object, no markdown fences:
{{"title": "...", "description": "...", "tags": ["6-10 tags"],
  "title_top": "...", "title_bottom": "...", "subtitle": "...", "cta": "...",
  "hook": "...", "narration": "...", "outro": "...",
  "tiles": [{{"label": "...", "caption": "...", "anim": "...", "params": {{}}}}]}}
"""

SPOTLIGHT_PROMPT = """You design a "spotlight" YouTube Short for "{channel}" ({audience}).
The screen shows a title and 3-5 rows. One row at a time lights up with a
coloured glow (about 3 seconds each) while the others stay dim, like a
countdown or a step-by-step list. Viewers save it to revise later.

Subject area: {subject}
Topic: {topic}
Angle: {angle}

Rules:
- 3 to 5 rows, in a meaningful order (steps in order, or easiest to hardest).
- label: the technical name, <= 18 characters, English.
- meaning: what it means or when to use it, in {lang_name}, <= 55 characters.
- code: OPTIONAL tiny example, 1-2 lines, <= 30 characters per line, must be correct.
- anim + params: OPTIONAL small animation on the left of the row, from this library
  (leave both out if nothing fits well):
{animations}
- title_top (1-3 words, English subject), title_bottom (1-3 word hook),
  subtitle (<= 40 chars, {lang_name}), cta (<= 45 chars save prompt, {lang_name}).
- title: YouTube title in {lang_name}, <= 70 characters.
- description: 2 sentences in {lang_name}, a blank line, then these hashtags: {hashtags}
Voice-over (read aloud by a narrator, in {lang_name}, plain words, no symbols or code):
- hook: the first spoken line, <= 12 words, a question or a surprising fact that
  makes a student keep watching (e.g. {hook_ex}).
- say (in every row): what the narrator says while that row is lit, 1-2 short
  sentences, <= 22 words. Explain the idea simply; don't just repeat the label.
- outro: a closing line, <= 12 words, asking viewers to follow {channel} for more.

Respond with ONLY a JSON object, no markdown fences:
{{"title": "...", "description": "...", "tags": ["6-10 tags"],
  "title_top": "...", "title_bottom": "...", "subtitle": "...", "cta": "...",
  "hook": "...", "outro": "...",
  "rows": [{{"label": "...", "meaning": "...", "code": "...", "say": "...", "anim": "...", "params": {{}}}}]}}
"""


def _clean_item(item: dict) -> dict:
    anim = str(item.get("anim") or "").strip().lower()
    params = item.get("params") if isinstance(item.get("params"), dict) else {}
    if anim and anim not in VALID:
        params = {"text": str(item.get("label", "?"))[:14]}
        anim = "badge"
    item["anim"] = anim or None
    item["params"] = params
    return item


def write_cheatsheet(
    *,
    format: str,
    topic: str,
    angle: str,
    niche_config: dict[str, Any],
    subject: str | None = None,
    channel_name: str = "Tech Yatra",
    api_key: str | None = None,
    language: str | None = None,
) -> dict[str, Any]:
    language = normalize_language(language)
    subj = (niche_config.get("subjects") or {}).get(subject or "", {})
    hashtags = list(niche_config.get("hashtags", ["#Shorts"]))
    hashtags += [h for h in subj.get("hashtags", []) if h not in hashtags]
    if language == "english":
        hashtags = [h for h in hashtags if h.lower() != "#hindi"]
    common = dict(
        channel=channel_name,
        audience=niche_config["audience"],
        subject=subj.get("label", subject or "programming"),
        topic=topic,
        angle=angle,
        animations=ANIMATIONS,
        hashtags=" ".join(hashtags),
        **LANGUAGES[language],
    )
    if format == "spotlight":
        spec = gemini_client.generate_json(
            SPOTLIGHT_PROMPT.format(**common),
            required_fields=("title", "description", "tags", "title_top", "rows"),
            api_key=api_key,
        )
        spec["rows"] = [_clean_item(r) for r in spec["rows"][:5]]
        if len(spec["rows"]) < 3:
            raise ValueError("Gemini returned fewer than 3 spotlight rows")
        spec["seconds_per_row"] = 3
    else:
        spec = gemini_client.generate_json(
            GRID_PROMPT.format(min_tiles=8, max_tiles=16, **common),
            required_fields=("title", "description", "tags", "title_top", "tiles"),
            api_key=api_key,
        )
        tiles = [_clean_item(t) for t in spec["tiles"][:16]]
        for t in tiles:
            t["anim"] = t["anim"] or "badge"
            if t["anim"] == "badge" and not t["params"].get("text"):
                t["params"]["text"] = str(t.get("label", "?"))[:14]
        if len(tiles) < 4:
            raise ValueError("Gemini returned fewer than 4 grid tiles")
        spec["tiles"] = tiles
        spec["seconds"] = 12
    spec["format"] = format
    spec["language"] = language
    spec["subject"] = subject or "programming"
    spec["brand"] = channel_name
    if "#shorts" not in spec["description"].lower():
        spec["description"] = spec["description"].rstrip() + "\n\n#Shorts"
    return spec


def as_scenes(spec: dict) -> list[dict]:
    """A narration-like view of the spec, so the safety check and the social
    caption writer can read it the same way as a narrated script."""
    items = spec.get("tiles") or spec.get("rows") or []
    scenes = [{"type": "title", "narration": f"{spec.get('title_top', '')} {spec.get('title_bottom', '')}: {spec.get('subtitle', '')}", "visual": {}}]
    for it in items:
        text = " - ".join(x for x in (it.get("label"), it.get("caption") or it.get("meaning")) if x)
        visual = {"anim": it.get("anim"), "params": it.get("params")}
        if it.get("code"):
            visual["code"] = it["code"]
        scenes.append({"type": "item", "narration": text, "visual": visual})
    return scenes
