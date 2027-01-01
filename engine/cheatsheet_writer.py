"""ConceptReel: Gemini writes a cheat-sheet spec: a one-screen animated grid, or a
spotlight list that lights up one row at a time. The animations come from a
fixed library in templates/cheatsheet.html, so Gemini only picks which
animation fits each item; it never writes drawing code."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from engine import accuracy, channel, gemini_client, packaging, screen_text, voice_text, own_facts
from engine.layouts import LAYOUTS, MAX_STEPS, MIN_STEPS, SCREEN_KEYS
from engine.layouts import _text as _fit

ROOT = Path(__file__).resolve().parent.parent

# The spoken budget of a 50 to 60 second Short (hook and every line; about 2.5 words a second).
# The closing line (the A-or-B outro plus a comment ask, about 14 words; engine/narration.py) comes on top of these.
MIN_WORDS, MAX_WORDS = 140, 152  # fewer words would stretch the pauses between lines
ATTEMPTS = 4  # how often a script outside the budget is written again


class BadScript(ValueError):
    """No script with the right number of steps and words after every attempt."""

ANIMATIONS = """
- filter: items that don't match fall away (spam filter, search filters, SQL WHERE)
- map: every item changes shape and colour (photo filter, format change, map())
- sort: items line up smallest to largest (sort by price, ORDER BY)
- group: same-coloured items cluster together (folders by date, GROUP BY)
- distinct: duplicate items disappear (removing duplicate contacts or photos)
- take: the first n items stay (top results, LIMIT). params: {"n": 1-4}
- skip: the first n items are dropped (skip ad, next page). params: {"n": 1-4}
- first: only the first item is picked (best match, first search result)
- count: items collapse into one number (total bill, count, average). params: {"text": "the result, e.g. 5 or MAX"}
- check: items are checked one by one, then a verdict (PIN check, verification). params: {"text": "true or false"}
- join: two overlapping circles A and B with one region lit. params: {"variant": "inner|left|right|full|left_only|right_only|symmetric"}
  (SQL INNER/LEFT/RIGHT/FULL JOIN, Union=full, Intersect=inner, Except=left_only)
- stack: last in, first out. params: {"variant": "push|pop|peek"}
- queue: first in, first out. params: {"variant": "enqueue|dequeue"}
- flow: something moves between two boxes. params: {"from": "<=8 chars", "to": "<=8 chars", "variant": "one_way|round_trip"}
  (a payment: Phone->Bank, a message: You->Friend, request and reply: round_trip, git push)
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
        caption_ex='"bank checks your PIN", "phone to router"',
        title_bottom_ex='"IN MOTION", "CHEAT SHEET", "IN 1 SCREEN"',
        cta_ex='"Save this, you will need it"',
        hook_ex='"Why does your query return duplicates?"',
    ),
    "hinglish": dict(
        lang_name="simple Hinglish (Hindi in Roman script, tech words in English)",
        caption_ex='"bank PIN check karta hai", "phone se router"',
        title_bottom_ex='"IN MOTION", "CHEAT SHEET", "IN 1 SCREEN"',
        cta_ex='"Save karo, kaam aayega"',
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

MIN_TILES = 3  # a "top 3" list is a grid of 3 big tiles

GRID_PROMPT = """You design a one-screen animated "visual cheat sheet" YouTube Short for
"{channel}" ({audience}). The whole topic fits on one screen: a bold two-line
title and a grid of labelled tiles. Each tile shows ONE item with a tiny looping
animation picked from a fixed library. Viewers pause, screenshot and save it.

Subject area: {subject}
Topic: {topic}
Angle: {angle}

Rules:
- {min_tiles} to {max_tiles} tiles. Each tile is one concrete item of the topic
  (for "ways to pay": UPI, Card, Wallet...). Same kind of thing in every tile.
  Use 3 to 5 big tiles when the topic or the owner's feedback asks for a short list
  ("top 3", "3 mistakes"); otherwise use 8 to 16.
- label: the exact technical name, <= 13 characters, in English (e.g. "UPI PIN", "5G", "404").
- caption: what it does, in {lang_name}, <= 22 characters
  (e.g. {caption_ex}).
- anim + params: pick the animation that shows what the item DOES. Every
  pairing must be technically correct. Use "badge" when nothing else fits.
  Available animations:
{animations}
- title_top: 1-3 words in English, the subject (e.g. "PHONE FEATURES").
- title_bottom: 1-3 words, the hook (e.g. {title_bottom_ex}).
- subtitle: one short line in {lang_name} (<= 40 characters).
- cta: a short save prompt in {lang_name} (<= 45 characters), e.g. {cta_ex}.
- title: the YouTube title, <= 60 characters. Start with the exact English phrase a
  person types into YouTube search for this topic (e.g. "UPI PIN Safety",
  "Wi-Fi vs Mobile Data", "How GPS Works"), then a short hook in {lang_name}. No clickbait the
  video doesn't deliver, no ALL CAPS words, at most one emoji.
- description: first line repeats the search phrase naturally in {lang_name} and says
  what the viewer learns; second line adds 2-3 related phrases people also search
  (English tech words); a blank line, then these hashtags only: {hashtags}
- tags: 6-10 search phrases: the main phrase, its common variants and misspellings, the
  same in Hinglish word order, and "<topic> kaise kaam karta hai" when it fits.
Voice-over (read aloud by a narrator, in {lang_name}, plain words, no symbols or code):
- hook: the first spoken line, <= 12 words, a question or a surprising fact that
  makes a student keep watching (e.g. {hook_ex}).
- narration: 10 or 11 short spoken sentences that walk through the grid, 140 to 150 words.
- outro: <= 10 words, an A-or-B question about this topic with two short options a viewer can answer in one word in the comments (e.g. "UPI ya card, aap kya use karte ho?"); it is spoken at the end and asked again in the first comment
  (shown on the end banner; the video's spoken ending is added for you).

{voice_rule}{owner_notes}
Respond with ONLY a JSON object, no markdown fences:
{{"title": "...", "description": "...", "tags": ["6-10 tags"],
  "title_top": "...", "title_bottom": "...", "subtitle": "...", "cta": "...",
  "hook": "...", "narration": "...", "outro": "...",
  "tiles": [{{"label": "...", "caption": "...", "anim": "...", "params": {{}}}}]}}
"""

SPOTLIGHT_PROMPT = """You design a "spotlight" YouTube Short for "{channel}" ({audience}).
The screen shows a title and 7-8 rows. One row at a time lights up with a
coloured glow (while it is spoken about) while the others stay dim, like a
countdown or a step-by-step list. Viewers save it to revise later.

Subject area: {subject}
Topic: {topic}
Angle: {angle}

Rules:
- 7 or 8 rows, in a meaningful order (steps in order, or easiest to hardest).
- label: the technical name, <= 18 characters, English.
- meaning: what it means or when to use it, in {lang_name}, <= 55 characters.
- anim + params: OPTIONAL small animation on the left of the row, from this library
  (leave both out if nothing fits well):
{animations}
- title_top (1-3 words, English subject), title_bottom (1-3 word hook),
  subtitle (<= 40 chars, {lang_name}), cta (<= 45 chars save prompt, {lang_name}).
- title: the YouTube title, <= 60 characters. Start with the exact English phrase a
  person types into YouTube search for this topic (e.g. "UPI PIN Safety",
  "Wi-Fi vs Mobile Data", "How GPS Works"), then a short hook in {lang_name}. No clickbait the
  video doesn't deliver, no ALL CAPS words, at most one emoji.
- description: first line repeats the search phrase naturally in {lang_name} and says
  what the viewer learns; second line adds 2-3 related phrases people also search
  (English tech words); a blank line, then these hashtags only: {hashtags}
- tags: 6-10 search phrases: the main phrase, its common variants and misspellings, the
  same in Hinglish word order, and "<topic> kaise kaam karta hai" when it fits.
Voice-over (read aloud by a narrator, in {lang_name}, plain words, no symbols or code):
- hook: the first spoken line, <= 12 words, a question or a surprising fact that
  makes a student keep watching (e.g. {hook_ex}).
- say (in every row): what the narrator says while that row is lit, 2 short
  sentences, 18 to 20 words. Explain the idea simply; don't just repeat the label.
- outro: <= 10 words, an A-or-B question about this topic with two short options a viewer can answer in one word in the comments (e.g. "UPI ya card, aap kya use karte ho?"); it is spoken at the end and asked again in the first comment
  (shown on the end banner; the video's spoken ending is added for you).

{voice_rule}{owner_notes}
Respond with ONLY a JSON object, no markdown fences:
{{"title": "...", "description": "...", "tags": ["6-10 tags"],
  "title_top": "...", "title_bottom": "...", "subtitle": "...", "cta": "...",
  "hook": "...", "outro": "...",
  "rows": [{{"label": "...", "meaning": "...", "say": "...", "anim": "...", "params": {{}}}}]}}
"""


STORY_PROMPT = """You write a short visual lesson (a YouTube Short) for "{channel}" ({audience}).
It teaches ONE concept properly, step by step, on a small 3D stage: a few zones
(a stack, a heap, a server, a database...) where objects drop in, move, get
copied, point at each other or fly between zones, while a narrator explains.
By the end, the viewer should understand how the thing actually works, the way a
good teacher would draw it on a whiteboard. Don't list features; build one
mental model, with a real example for each step (a code line only for a coding topic).

Subject area: {subject}
Topic: {topic}
Angle: {angle}

Stage vocabulary (use only these):
- zones: 1 to 3, each {{"id": "short_id", "kind": KIND, "label": "<= 10 chars, shown on a plate"}}
  KIND: stack (items pile up, last in on top), pool (a round platform, e.g. heap,
  memory, cache, bank), box (a glass container, e.g. phone storage, app, wallet,
  Docker image), row (items in a line, e.g. queue, array, pipeline),
  server, client (a laptop), database, cloud.
- actions inside a step (they play in order, about 0.2 s apart):
  {{"do": "add", "id": "x", "zone": "zone_id", "label": "<= 12 chars", "shape": "block|cube|ball|card|chip", "color": COLOR}}
  {{"do": "copy", "from": "x", "id": "y", "zone": "zone_id", "label": "..."}}   (a duplicate flies over)
  {{"do": "move", "id": "x", "zone": "zone_id"}}
  {{"do": "remove", "id": "x"}}
  {{"do": "label", "id": "x", "label": "new text"}}   (value changes)
  {{"do": "highlight", "id": "x"}}   (glows for this step)
  {{"do": "link", "from": "x", "to": "y_or_zone"}}   (a glowing arrow: reference, dependency, points to)
  {{"do": "unlink", "from": "x", "to": "y"}}
  {{"do": "send", "from": "x_or_zone", "to": "y_or_zone", "label": "<= 10 chars"}}   (a packet flies: request, response, message, event)
  COLOR: green, blue, purple, orange, teal, pink, yellow, red
- An id must be added before it is used, and never used after it is removed.
- At most 6 items in one zone at a time.

Pick the stage that fits this kind of topic, so the picture explains it:
- A comparison (X vs Y): two zones side by side, one for X and one for Y, and run the
  same action on both so the difference shows.
- A process, lifecycle or pipeline: a row, with one item moving along it step by step.
- A request or architecture flow: client, server, database and cloud zones, with send
  for each request and response.
- A data structure: its real shape (stack, row, pool, box).
- Memory, references or dependencies: link arrows between the items.

Teach in this order across the steps:
1. the problem or question, in a real situation from daily life or work,
2. the core idea,
3. a concrete example with a real code line or a real system,
4. the common mistake, and how to avoid it,
5. the last step: a one-line takeaway to remember.

Rules:
- 7 to 9 steps. Each step: caption (<= 34 characters, {lang_name}, the idea of this
  step), code (only for a coding topic: one real, correct line, <= 32 characters, or "" if none fits),
  say (what the narrator says, 2 short, complete sentences, 17 to 19 words (end each sentence properly, e.g. with hai; never drop words to hit the count), {lang_name},
  plain words, no symbols), actions (1 to 5).
- hook: first spoken line, <= 10 words, a question that makes a student keep
  watching (e.g. {hook_ex}).
- outro: <= 10 words, an A-or-B question about this topic with two short options a viewer can answer in one word in the comments (e.g. "UPI ya card, aap kya use karte ho?"); it is spoken at the end and asked again in the first comment
  (shown on the end banner; the video's spoken ending is added for you).
- title_top: 1-3 words, the concept (e.g. "UPI PAYMENT"); title_bottom: 1-3 words
  (e.g. "IN HINDI", "EXPLAINED", "IN 1 MINUTE").
- cta: a short save prompt in {lang_name} (<= 45 characters), e.g. {cta_ex}.
- title: the YouTube title, <= 60 characters. Start with the exact English phrase a
  person types into YouTube search for this topic (e.g. "UPI PIN Safety",
  "Wi-Fi vs Mobile Data", "How GPS Works"), then a short hook in {lang_name}. No clickbait the
  video doesn't deliver, no ALL CAPS words, at most one emoji.
- description: first line repeats the search phrase naturally in {lang_name} and says
  what the viewer learns; second line adds 2-3 related phrases people also search
  (English tech words); a blank line, then these hashtags only: {hashtags}
- tags: 6-10 search phrases: the main phrase, its common variants and misspellings, the
  same in Hinglish word order, and "<topic> kaise kaam karta hai" when it fits.
- Every statement must be technically correct.
{voice_rule}{owner_notes}
Respond with ONLY a JSON object, no markdown fences:
{{"title": "...", "description": "...", "tags": ["6-10 tags"],
  "title_top": "...", "title_bottom": "...", "cta": "...", "hook": "...", "outro": "...",
  "zones": [{{"id": "...", "kind": "...", "label": "..."}}],
  "steps": [{{"caption": "...", "code": "...", "say": "...", "actions": [{{"do": "...", "id": "..."}}]}}]}}
"""

def word_count(spec: dict) -> int:
    """Words the narrator will say (the outro is never read)."""
    lines = [spec.get("hook"), spec.get("narration")]
    lines += [x.get("say") for x in [*(spec.get("steps") or []), *(spec.get("rows") or [])]]
    return sum(len(str(x).split()) for x in lines if x)


def budget_problem(spec: dict) -> str | None:
    """Why this script would not make a good 50 to 60 second Short, or None."""
    items = spec.get("steps") or spec.get("rows")
    words = word_count(spec)
    problems = []
    if items is not None and not MIN_STEPS <= len(items) <= MAX_STEPS:
        problems.append(f"it has {len(items)} usable steps, it needs {MIN_STEPS} to {MAX_STEPS}")
    if words < MIN_WORDS:
        problems.append(f"the hook and spoken lines are only {words} words, they need {MIN_WORDS} to {MAX_WORDS}: "
                        "make every say longer with a real detail or example")
    elif words > MAX_WORDS:
        problems.append(f"the hook and spoken lines are {words} words, they need {MIN_WORDS} to {MAX_WORDS}: "
                        "make every say shorter")
    if problems and items is not None:  # smaller models follow a per-line target better than a total
        problems.append("write exactly 8 items, and make each say two complete sentences of about 9 or 10 words each")
    return "; ".join(problems) or None


def draft_lines(spec: dict) -> str:
    """The rejected draft's spoken lines with their lengths. A small model fixes its own
    lines far better than it writes to a total."""
    lines = [x.get("say") for x in [*(spec.get("steps") or []), *(spec.get("rows") or [])]]
    listed = "\n".join(f"- ({len(str(s).split())} words) {s}" for s in lines if s)
    return f"\nThe spoken lines of that answer were:\n{listed}\nKeep their facts and make each one about 19 words. Finish every sentence: never cut words off to hit the count." if listed else ""


LENGTHEN_PROMPT = """These are the spoken lines of a short tech video about "{topic}", in {lang_name}:
{lines}

Write ONE more sentence of about {extra} words to follow each line: a real, correct detail or
example that continues it. Do not repeat the line. Name no new package or command.
{voice_rule}Respond with ONLY a JSON object, no markdown fences, one entry per line in the same order:
{{"extra": [{{"say": "...", "voice": "..."}}]}}
"""


def lengthen(spec: dict, common: dict, api_key: str | None) -> dict:
    """Adds a sentence to every spoken line of a draft that is only too short. Smaller
    models can't write to a word total, but can do this."""
    lines = [x for x in (spec.get("steps") or spec.get("rows") or []) if x.get("say")]
    short = MIN_WORDS - word_count(spec)
    if short <= 0 or len(lines) < MIN_STEPS:
        return spec
    prompt = LENGTHEN_PROMPT.format(
        topic=common["topic"], lang_name=common["lang_name"], voice_rule=common["voice_rule"],
        extra=max(5, (short + 10) // len(lines) + 1), lines="\n".join(f"- {x['say']}" for x in lines))
    extra = _ask(prompt, ("extra",), api_key).get("extra") or []
    if len(extra) != len(lines):
        return spec
    # Shortest lines first, and only until the script is long enough: models often write
    # more than they were asked for.
    for line, more in sorted(zip(lines, extra), key=lambda pair: len(str(pair[0]["say"]).split())):
        total = word_count(spec)
        if total >= MIN_WORDS + 3:
            break
        more = more if isinstance(more, dict) else {"say": more}
        added = str(more.get("say") or "").strip()
        if not added or total + len(added.split()) > MAX_WORDS:
            continue
        if any(voice_text.same_sentence(added, old) for old in voice_text.sentences(line["say"])):
            continue  # the model sent the line back instead of a new sentence
        if line.get("voice"):  # the narrator reads this copy, so it has to grow too
            more_voice = str(more.get("voice") or "").strip()
            if not more_voice:
                continue  # a Roman sentence after a Devanagari one is read in another accent
            line["voice"] = f"{line['voice']} {more_voice}"
        line["say"] = f"{line['say']} {added}"
    return spec


def owner_notes_block(notes: list[str] | None, redo_note: str | None = None) -> str:
    """The channel owner's own feedback, added to the prompt so later videos follow it."""
    lines = []
    if notes:
        lines.append("\nThe channel owner gave this feedback on earlier videos. Follow it unless it")
        lines.append("contradicts a rule above:")
        lines += [f"- {n}" for n in notes]
    if redo_note:
        lines.append("\nThis is a remake of an earlier version of this video. The owner asked for:")
        lines.append(f"- {redo_note}")
    return "\n".join(lines) + ("\n" if lines else "")


ZONE_KINDS = {"stack", "pool", "box", "row", "server", "client", "database", "cloud"}
ACTIONS = {"add", "copy", "move", "remove", "label", "highlight", "link", "unlink", "send"}


def clean_story(spec: dict, max_steps: int = MAX_STEPS) -> dict:
    """Keeps only zones and actions the stage can draw, and drops actions that
    refer to things that don't exist (yet, or any more)."""
    zones = []
    for z in spec.get("zones", [])[:3]:
        if not isinstance(z, dict) or not z.get("id"):
            continue
        kind = str(z.get("kind", "")).lower()
        zones.append({"id": str(z["id"]), "kind": kind if kind in ZONE_KINDS else "pool", "label": _fit(z.get("label"), 12)})
    if not zones:
        raise ValueError("Gemini returned a story with no zones")
    zone_ids = {z["id"] for z in zones}
    alive: set[str] = set()
    steps = []
    for st in spec.get("steps", [])[:max_steps]:
        acts = []
        for a in st.get("actions", [])[:6]:
            if not isinstance(a, dict) or a.get("do") not in ACTIONS:
                continue
            d = a["do"]
            known = alive | zone_ids
            if d in ("add", "copy"):
                if not a.get("id") or a["id"] in alive or a["id"] in zone_ids or a.get("zone") not in zone_ids:
                    continue
                if d == "copy" and a.get("from") not in alive:
                    a["do"] = "add"
                alive.add(a["id"])
            elif d == "move":
                if a.get("id") not in alive or a.get("zone") not in zone_ids:
                    continue
            elif d == "remove":
                if a.get("id") not in alive:
                    continue
                alive.discard(a["id"])
            elif d in ("label", "highlight"):
                if a.get("id") not in alive:
                    continue
            elif d in ("link", "unlink", "send"):
                if a.get("from") not in known or a.get("to") not in known:
                    continue
            if "label" in a:
                a["label"] = _fit(a["label"], 14)
            acts.append(a)
        if acts:
            steps.append({"caption": _fit(st.get("caption"), 40), "code": str(st.get("code", "") or "")[:40],
                          "say": str(st.get("say", "")), "voice": str(st.get("voice", "") or ""), "actions": acts})
    if len(steps) < 3:
        raise ValueError("Gemini returned fewer than 3 usable story steps")
    spec["zones"], spec["steps"] = zones, steps
    return spec


def _clean_item(item: dict) -> dict:
    anim = str(item.get("anim") or "").strip().lower()
    params = item.get("params") if isinstance(item.get("params"), dict) else {}
    if anim and anim not in VALID:
        params = {"text": _fit(item.get("label", "?"), 14)}
        anim = "badge"
    item["anim"] = anim or None
    item["params"] = params
    return item


EDITOR_PROMPT = """You write a YouTube Short for "{channel}" ({audience}) that teaches ONE
coding idea by walking through real code in an editor. The screen is a code editor: the
snippet types in line by line, and each step lights up the lines it talks about with a
short note beside them.

Subject: {subject}
Topic: {topic}
Angle: {angle}
Language for captions and voice: {lang_name}

- editor.file: a realistic file name (e.g. "app.py", "query.sql", "index.js").
- editor.lines: the snippet, 6 to 14 lines, each <= 34 characters, real working code a
  developer would write at work (real names, not foo/bar). Include one line that shows
  the common mistake as a comment when it fits.
- steps: 7 to 9. Each step: caption, lines (1-based line numbers it explains, in
  order through the snippet), note (<= 30 characters, what those lines do), say.
  Teach in this order: the problem in a real situation, the core lines, a concrete
  detail, the common mistake, a one-line takeaway.
- title_top: 1-3 words in English, the subject (e.g. {title_top_ex}); title_bottom: 1-3 words.
- cta: a short save prompt in {lang_name} (<= 45 characters), e.g. {cta_ex}.
- title: the YouTube title, <= 60 characters. Start with the exact English phrase a
  person types into YouTube search for this topic, then a short hook in {lang_name}.
  No clickbait the video doesn't deliver, no ALL CAPS words, at most one emoji.
- description: first line repeats the search phrase naturally in {lang_name} and says
  what the viewer learns; second line adds 2-3 related phrases people also search
  (English tech words); a blank line, then these hashtags only: {hashtags}
- tags: 6-10 search phrases: the main phrase, its common variants, the same in
  Hinglish word order, and "<topic> kaise kaam karta hai" when it fits.
- hook: first spoken line, <= 10 words, a question that makes a developer keep
  watching (e.g. {hook_ex}). Shown big on screen for the first two seconds.
- The last step's line ends by answering the hook's question in a few words, so a viewer who
  watches again hears the question right after its answer and the Short loops smoothly.
- outro: <= 10 words, an A-or-B question about this topic with two short options a viewer can answer in one word in the comments (e.g. "UPI ya card, aap kya use karte ho?"); it is spoken at the end and asked again in the first comment
  (shown on the end banner; the video's spoken ending is added for you).
- Each step's "say": what the narrator says, 2 short, complete sentences, 17 to 19 words (end each sentence properly, e.g. with hai; never drop words to hit the count), {lang_name},
  plain spoken words, no symbols. "caption": <= 30 characters, {lang_name}.

{voice_rule}{owner_notes}
Respond with ONLY a JSON object, no markdown fences:
{{"title": "...", "description": "...", "tags": ["6-10 tags"], "title_top": "...", "title_bottom": "...",
  "cta": "...", "hook": "...", "outro": "...", "editor": {{"file": "...", "lines": ["..."]}},
  "steps": [{{"caption": "...", "lines": [1, 2], "note": "...", "say": "..."}}]}}
"""


VERSUS_PROMPT = """You write a YouTube Short for "{channel}" ({audience}) that compares TWO things
side by side. The screen is split into two cards, left and right, with a VS badge.
Each step adds one point to both cards at the same time; the last step is the verdict
across both.

Subject: {subject}
Topic: {topic}
Angle: {angle}
Language for captions and voice: {lang_name}

- versus.left and versus.right: the two names, <= 16 characters each, in English.
- steps: 7 or 8. Steps 1 to n-1: caption (the question being compared), left and right
  (<= 28 characters each, the honest answer for each side, in {lang_name}), say.
  Last step: caption, side "both", point (<= 60 characters, when to use which), say.
  Compare what people actually decide on: behaviour, speed, cost, when to use.
  In steps 1 to n-1 the first sentence of say is about the left one and the second about the right.
- title_top: 1-3 words in English, the subject (e.g. {title_top_ex}); title_bottom: 1-3 words.
- cta: a short save prompt in {lang_name} (<= 45 characters), e.g. {cta_ex}.
- title: the YouTube title, <= 60 characters. Start with the exact English phrase a
  person types into YouTube search for this topic, then a short hook in {lang_name}.
  No clickbait the video doesn't deliver, no ALL CAPS words, at most one emoji.
- description: first line repeats the search phrase naturally in {lang_name} and says
  what the viewer learns; second line adds 2-3 related phrases people also search
  (English tech words); a blank line, then these hashtags only: {hashtags}
- tags: 6-10 search phrases: the main phrase, its common variants, the same in
  Hinglish word order, and "<topic> kaise kaam karta hai" when it fits.
- hook: first spoken line, <= 10 words, a question that makes a developer keep
  watching (e.g. {hook_ex}). Shown big on screen for the first two seconds.
- The last step's line ends by answering the hook's question in a few words, so a viewer who
  watches again hears the question right after its answer and the Short loops smoothly.
- outro: <= 10 words, an A-or-B question about this topic with two short options a viewer can answer in one word in the comments (e.g. "UPI ya card, aap kya use karte ho?"); it is spoken at the end and asked again in the first comment
  (shown on the end banner; the video's spoken ending is added for you).
- Each step's "say": what the narrator says, 2 short, complete sentences, 17 to 19 words (end each sentence properly, e.g. with hai; never drop words to hit the count), {lang_name},
  plain spoken words, no symbols. "caption": <= 30 characters, {lang_name}.

{voice_rule}{owner_notes}
Respond with ONLY a JSON object, no markdown fences:
{{"title": "...", "description": "...", "tags": ["6-10 tags"], "title_top": "...", "title_bottom": "...",
  "cta": "...", "hook": "...", "outro": "...", "versus": {{"left": "...", "right": "..."}},
  "steps": [{{"caption": "...", "left": "...", "right": "...", "say": "..."}},
            {{"caption": "...", "side": "both", "point": "...", "say": "..."}}]}}
"""


FLOWCHART_PROMPT = """You write a YouTube Short for "{channel}" ({audience}) that explains how
something FLOWS: a request, a pipeline, a login. The screen is a flowchart: boxes joined by
arrows, all shown dimmed at first; each step lights up the box(es) it talks about and a dot
travels along the arrow that leads there.

Subject: {subject}
Topic: {topic}
Angle: {angle}
Language for captions and voice: {lang_name}

- flow.nodes: 4 to 7 boxes, in the order the flow visits them. Each: label (<= 16
  characters, the real name: "Phone", "UPI app", "PIN check", "Bank server"), sub
  (optional, <= 20 characters, what it does), kind ("start", "box", "decision", "store"
  for a database or cache, "end"), row (0-5, top to bottom) and col (0, 1 or 2, left to
  right; 1 is the middle). A straight flow keeps every box in col 1, one per row. Use
  cols 0 and 2 only for a real branch (e.g. a decision's yes and no), never two boxes in
  the same row and col.
- flow.edges: the arrows, {{"from": n, "to": n, "label": "..."}} with 1-based box numbers;
  label is optional, <= 10 characters ("yes", "no", "401", "token"). Arrows go down or
  sideways; one arrow may go back up for a retry or a loop.
- steps: 7 to 9. Each step: caption, nodes (1-based box numbers it lights up, usually one
  new box, in flow order; several steps may stay on one box), note (<= 30 characters, what happens there), say. The steps
  walk the flow from start to end; the last step can light the whole path as the takeaway.
- Pick a flow people really meet (a UPI payment, an OTP login, opening a website, a
  WhatsApp message, CI/CD from push to deploy) with real component names.
- title_top: 1-3 words in English, the subject (e.g. {title_top_ex}); title_bottom: 1-3 words.
- cta: a short save prompt in {lang_name} (<= 45 characters), e.g. {cta_ex}.
- title: the YouTube title, <= 60 characters. Start with the exact English phrase a
  person types into YouTube search for this topic, then a short hook in {lang_name}.
  No clickbait the video doesn't deliver, no ALL CAPS words, at most one emoji.
- description: first line repeats the search phrase naturally in {lang_name} and says
  what the viewer learns; second line adds 2-3 related phrases people also search
  (English tech words); a blank line, then these hashtags only: {hashtags}
- tags: 6-10 search phrases: the main phrase, its common variants, the same in
  Hinglish word order, and "<topic> kaise kaam karta hai" when it fits.
- hook: first spoken line, <= 10 words, a question that makes a developer keep
  watching (e.g. {hook_ex}). Shown big on screen for the first two seconds.
- The last step's line ends by answering the hook's question in a few words, so a viewer who
  watches again hears the question right after its answer and the Short loops smoothly.
- outro: <= 10 words, an A-or-B question about this topic with two short options a viewer can answer in one word in the comments (e.g. "UPI ya card, aap kya use karte ho?"); it is spoken at the end and asked again in the first comment
  (shown on the end banner; the video's spoken ending is added for you).
- Each step's "say": what the narrator says, 2 short, complete sentences, 17 to 19 words (end each sentence properly, e.g. with hai; never drop words to hit the count), {lang_name},
  plain spoken words, no symbols. "caption": <= 30 characters, {lang_name}.

{voice_rule}{owner_notes}
Respond with ONLY a JSON object, no markdown fences:
{{"title": "...", "description": "...", "tags": ["6-10 tags"], "title_top": "...", "title_bottom": "...",
  "cta": "...", "hook": "...", "outro": "...",
  "flow": {{"nodes": [{{"label": "...", "sub": "...", "kind": "box", "row": 0, "col": 1}}],
           "edges": [{{"from": 1, "to": 2, "label": ""}}]}},
  "steps": [{{"caption": "...", "nodes": [1], "note": "...", "say": "..."}}]}}
"""


TERMINAL_PROMPT = """You write a YouTube Short for "{channel}" ({audience}) that teaches a
command-line workflow. The screen is a real terminal: commands type in after a "$" prompt
and their output prints line by line; each step types the next command(s) and lights up
the lines it talks about, with a short note under the terminal.

Subject: {subject}
Topic: {topic}
Angle: {angle}
Language for captions and voice: {lang_name}

- terminal.title: the window title, e.g. "bash - ~/order-api" (<= 28 characters).
- terminal.lines: 10 to 20 lines in the order they appear. Each: kind ("cmd" for a command
  the developer types, without the "$"; "out" for normal output; "ok" for a success line;
  "err" for an error; "info" for a hint or warning) and text (<= 40 characters). Real
  commands and realistic, shortened output (git, docker, npm, kubectl, ping, ipconfig). A cmd
  may end with a short "# comment". Show the common mistake as an "err" line when it fits.
- steps: 7 to 9. Each step: caption, lines (1-based line numbers it types and explains,
  in order: usually one cmd plus its output lines), note (<= 30 characters), say.
  Teach in this order: the situation, the main command, what the output means, the
  mistake or a useful flag, a one-line takeaway.
- title_top: 1-3 words in English, the subject (e.g. {title_top_ex}); title_bottom: 1-3 words.
- cta: a short save prompt in {lang_name} (<= 45 characters), e.g. {cta_ex}.
- title: the YouTube title, <= 60 characters. Start with the exact English phrase a
  person types into YouTube search for this topic, then a short hook in {lang_name}.
  No clickbait the video doesn't deliver, no ALL CAPS words, at most one emoji.
- description: first line repeats the search phrase naturally in {lang_name} and says
  what the viewer learns; second line adds 2-3 related phrases people also search
  (English tech words); a blank line, then these hashtags only: {hashtags}
- tags: 6-10 search phrases: the main phrase, its common variants, the same in
  Hinglish word order, and "<topic> kaise kaam karta hai" when it fits.
- hook: first spoken line, <= 10 words, a question that makes a developer keep
  watching (e.g. {hook_ex}). Shown big on screen for the first two seconds.
- The last step's line ends by answering the hook's question in a few words, so a viewer who
  watches again hears the question right after its answer and the Short loops smoothly.
- outro: <= 10 words, an A-or-B question about this topic with two short options a viewer can answer in one word in the comments (e.g. "UPI ya card, aap kya use karte ho?"); it is spoken at the end and asked again in the first comment
  (shown on the end banner; the video's spoken ending is added for you).
- Each step's "say": what the narrator says, 2 short, complete sentences, 17 to 19 words (end each sentence properly, e.g. with hai; never drop words to hit the count), {lang_name},
  plain spoken words, no symbols. "caption": <= 30 characters, {lang_name}.

{voice_rule}{owner_notes}
Respond with ONLY a JSON object, no markdown fences:
{{"title": "...", "description": "...", "tags": ["6-10 tags"], "title_top": "...", "title_bottom": "...",
  "cta": "...", "hook": "...", "outro": "...",
  "terminal": {{"title": "...", "lines": [{{"kind": "cmd", "text": "..."}}, {{"kind": "out", "text": "..."}}]}},
  "steps": [{{"caption": "...", "lines": [1, 2], "note": "...", "say": "..."}}]}}
"""


EDITOR_WIDTH = 38      # characters that fit one editor row at the template's font size
EDITOR_MAX_ROWS = 16   # rows that fit above the captions


def _wrap_code(line: str, width: int = EDITOR_WIDTH) -> list[str]:
    """Splits a long code line at a space, dot, comma or bracket so nothing is cut off.
    Continuation rows are indented four more spaces, as an IDE's soft wrap shows them."""
    line = line.rstrip()
    if len(line) <= width:
        return [line]
    indent = " " * (len(line) - len(line.lstrip()) + 4)
    rows, cur = [], line
    while len(cur) > width:
        floor = len(cur) - len(cur.lstrip()) + 6
        # Break after a space, comma or bracket, or before a method call's dot (LINQ style);
        # never inside a word. A dot only wins when no good space is near the end.
        soft = max(cur.rfind(ch, floor, width) + 1 for ch in " ,(")
        calls = [m.start() for m in re.finditer(r"\.(?=[A-Z]\w*\()", cur) if floor < m.start() < width]
        cut = soft if soft > floor + (width - floor) // 2 or not calls else max(calls[-1], soft)
        cut = cut if cut > floor else width
        rows.append(cur[:cut].rstrip())
        cur = indent + cur[cut:].lstrip()
    rows.append(cur)
    return rows


def clean_editor(spec: dict) -> dict:
    ed = spec.get("editor") or {}
    source = [str(l) for l in (ed.get("lines") or [])][:15]
    if len(source) < 4:
        raise ValueError("Gemini returned too little code for the editor layout")
    rows, nums, where = [], [], {}
    for i, line in enumerate(source, start=1):
        parts = _wrap_code(line)
        if len(rows) + len(parts) > EDITOR_MAX_ROWS:
            break
        where[i] = list(range(len(rows) + 1, len(rows) + len(parts) + 1))
        rows += parts
        nums += [str(i)] + [""] * (len(parts) - 1)
    if len(where) < 4:
        raise ValueError("Gemini returned code too long for the editor layout")
    steps = []
    for st in (spec.get("steps") or [])[:MAX_STEPS]:
        picked = [int(n) for n in (st.get("lines") or []) if str(n).isdigit() and int(n) in where]
        shown = [r for n in picked[:6] for r in where[n]]
        if not shown:
            continue
        steps.append({"caption": _fit(st.get("caption"), 40), "lines": shown, "note": _fit(st.get("note"), 40),
                      "say": str(st.get("say", "")), "voice": str(st.get("voice", "") or "")})
    if len(steps) < 3:
        raise ValueError("Gemini returned fewer than 3 usable editor steps")
    spec["editor"] = {"file": str(ed.get("file") or "app.py")[:28], "lines": rows, "nums": nums}
    spec["steps"] = steps
    return spec


def _whole_words(text: str, limit: int) -> str:
    """Cut to `limit` characters without breaking a word."""
    return text if len(text) <= limit else text[:limit + 1].rsplit(" ", 1)[0].rstrip(" ,;:")


def clean_versus(spec: dict) -> dict:
    v = spec.get("versus") or {}
    if not v.get("left") or not v.get("right"):
        raise ValueError("Gemini didn't name the two sides")
    steps = []
    for st in (spec.get("steps") or [])[:MAX_STEPS]:
        base = {"caption": _fit(st.get("caption"), 40), "say": str(st.get("say", "")), "voice": str(st.get("voice", "") or "")}
        if st.get("side") == "both":
            steps.append({**base, "side": "both", "point": _whole_words(str(st.get("point", "")), 90)})
        elif st.get("left") or st.get("right"):
            steps.append({**base, "left": _fit(st.get("left"), 34), "right": _fit(st.get("right"), 34)})
    if len(steps) < 3:
        raise ValueError("Gemini returned fewer than 3 usable comparison steps")
    spec["versus"] = {"left": _fit(v["left"], 18), "right": _fit(v["right"], 18)}
    spec["steps"] = steps
    return spec


FLOW_KINDS = {"start", "box", "decision", "store", "end"}


def _int(v, lo: int, hi: int) -> int | None:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if lo <= n <= hi else None


def clean_flowchart(spec: dict) -> dict:
    f = spec.get("flow") or {}
    raw = [n for n in (f.get("nodes") or []) if isinstance(n, dict) and str(n.get("label") or "").strip()][:7]
    if len(raw) < 3:
        raise ValueError("Gemini returned fewer than 3 flowchart boxes")
    nodes = []
    for n in raw:
        kind = str(n.get("kind") or "box").lower()
        nodes.append({"label": _fit(n["label"], 18), "sub": _fit(n.get("sub"), 24),
                      "kind": kind if kind in FLOW_KINDS else "box",
                      "row": _int(n.get("row"), 0, 5), "col": _int(n.get("col"), 0, 2)})
    # Missing, clashing or too many rows: fall back to a straight column, one box per row.
    cells = [(n["row"], n["col"]) for n in nodes]
    if None in [c for cell in cells for c in cell] or len(set(cells)) < len(cells):
        nodes = nodes[:6]
        for i, n in enumerate(nodes):
            n["row"], n["col"] = i, 1
    edges = []
    for e in f.get("edges") or []:
        if not isinstance(e, dict):
            continue
        a, b = _int(e.get("from"), 1, len(nodes)), _int(e.get("to"), 1, len(nodes))
        if a and b and a != b and not any(x["from"] == a - 1 and x["to"] == b - 1 for x in edges):
            edges.append({"from": a - 1, "to": b - 1, "label": _fit(e.get("label"), 12)})
    if not edges:
        edges = [{"from": i, "to": i + 1, "label": ""} for i in range(len(nodes) - 1)]
    steps = []
    for st in (spec.get("steps") or [])[:MAX_STEPS]:
        picked = [n - 1 for n in (_int(x, 1, len(nodes)) for x in (st.get("nodes") or [])) if n]
        if not picked:
            continue
        steps.append({"caption": _fit(st.get("caption"), 40), "nodes": sorted(set(picked), key=picked.index),
                      "note": _fit(st.get("note"), 40), "say": str(st.get("say", "")), "voice": str(st.get("voice", "") or "")})
    if len(steps) < 3:
        raise ValueError("Gemini returned fewer than 3 usable flowchart steps")
    spec["flow"] = {"nodes": nodes, "edges": edges}
    spec["steps"] = steps
    return spec


TERM_KINDS = {"cmd", "out", "ok", "err", "info"}
TERM_WIDTH = 42      # characters that fit one terminal row at the template's font size
TERM_MAX_ROWS = 40   # the screen shows the last 14 and scrolls, like a real shell


def clean_terminal(spec: dict) -> dict:
    tm = spec.get("terminal") or {}
    source = []
    for ln in (tm.get("lines") or [])[:20]:
        if isinstance(ln, str):
            ln = {"kind": "out", "text": ln}
        if not isinstance(ln, dict):
            continue
        kind = str(ln.get("kind") or "out").lower()
        text = str(ln.get("text") or "").rstrip()
        if kind == "cmd":
            text = re.sub(r"^\s*(\$|>|PS>)\s*", "", text)
            if len(text) > TERM_WIDTH - 2 and " # " in text:
                text = text.split(" # ", 1)[0].rstrip()  # a comment that doesn't fit is dropped, not wrapped
        source.append({"k": kind if kind in TERM_KINDS else "out", "t": text})
    if len(source) < 3 or not any(l["k"] == "cmd" for l in source):
        raise ValueError("Gemini returned too little for the terminal layout")
    rows, where = [], {}
    for i, line in enumerate(source, start=1):
        width = TERM_WIDTH - 2 if line["k"] == "cmd" else TERM_WIDTH
        parts = _wrap_code(line["t"], width) if line["t"] else [""]
        if len(rows) + len(parts) > TERM_MAX_ROWS:
            break
        where[i] = list(range(len(rows), len(rows) + len(parts)))
        rows += [{"k": line["k"], "t": part, **({"cont": True} if j else {})} for j, part in enumerate(parts)]
    steps, upto = [], 0
    for st in (spec.get("steps") or [])[:MAX_STEPS]:
        picked = [n for n in (_int(x, 1, len(source)) for x in (st.get("lines") or [])) if n and n in where]
        if not picked:
            continue
        # A step prints everything up to the last line it names, so output never comes before its command.
        top = max(picked)
        reveal = [r for n in range(upto + 1, top + 1) for r in where.get(n, [])]
        upto = max(upto, top)
        steps.append({"caption": _fit(st.get("caption"), 40), "lines": [r for n in picked for r in where[n]],
                      "reveal": reveal, "note": _fit(st.get("note"), 40),
                      "say": str(st.get("say", "")), "voice": str(st.get("voice", "") or "")})
    if len(steps) < 3:
        raise ValueError("Gemini returned fewer than 3 usable terminal steps")
    spec["terminal"] = {"title": str(tm.get("title") or "bash")[:30], "rows": rows}
    spec["steps"] = steps
    return spec


VOICE_RULE = """For the narrator's voice (Hinglish only): next to every spoken line (hook, each "say",
narration, outro) add the same sentence written in Devanagari Hindi, keeping English tech
words in English letters (e.g. "Copilot आपका code कैसे predict करता है?"). Put it in a field
named "voice" (for steps and rows), "hook_voice", "narration_voice" and "outro_voice". The
Hindi voice reads Devanagari naturally; Roman Hindi makes it sound foreign. In these voice
fields write numbers as words (two, ten) and spell tech terms the way they are said: "dot net",
"A P I", "U P I", "G P S". Keep each voice line to one short paragraph, and write
each sentence once (never the Roman and the Devanagari copy together). Speak like a
confident Indian developer teaching a friend: short sentences, no filler.
"""


# Layouts drawn by templates/explain.html: Gemini prompt, title example, cleaner.
EXPLAIN_LAYOUTS = {
    "editor": (EDITOR_PROMPT, '"PYTHON LOOPS"', clean_editor),
    "versus": (VERSUS_PROMPT, '"WIFI vs DATA"', clean_versus),
    "flowchart": (FLOWCHART_PROMPT, '"OTP LOGIN"', clean_flowchart),
    "terminal": (TERMINAL_PROMPT, '"GIT BRANCH"', clean_terminal),
    **LAYOUTS,  # one page each, in templates/layouts/
}
FORMATS = ("story", "grid", "spotlight", *EXPLAIN_LAYOUTS)


QUESTION_RULE = """
Title and opening (these win over the title and hook rules above):
- title: a question that keeps the viewer's exact English search words{search_hint}, then a
  short {lang_name} hook, e.g. "UPI PIN safe hai? Log yahan galti karte hain".
  Put the question mark straight after the search words. <= 60 characters.
- hook: the interview question itself (or the error message), <= 10 words. It is shown in
  big text from the first second, so it must make sense without the rest of the video.
"""


def question_title(title: str, search_term: str | None = None) -> str:
    """Makes sure the title reads as a question that starts with the search words."""
    t = (title or "").strip()
    if "?" in t or not t:
        return t
    if search_term and t.lower().startswith(search_term.lower().strip()):
        n = len(search_term.strip())
        rest = t[n:].lstrip(" :-|,")
        return f"{t[:n]}? {rest}".strip()[:100]
    m = re.search(r"\s*(?::|\s-\s|\s\|\s)\s*", t)
    if m:
        return f"{t[:m.start()]}? {t[m.end():]}".strip()[:100]
    return (t + "?")[:100]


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
    owner_notes: list[str] | None = None,
    redo_note: str | None = None,
    search_term: str | None = None,
) -> dict[str, Any]:
    """A spec inside the step and word budget, written again (up to ATTEMPTS times) until it
    is. redo_note: the owner's note, or why the last video was the wrong length.
    search_term: what viewers type into YouTube for this topic; the title keeps it."""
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
        owner_notes=owner_notes_block(owner_notes, redo_note) + own_facts.about(f"{topic} {angle}"),
        voice_rule=VOICE_RULE + screen_text.RULE if language == "hinglish" else "",
        **LANGUAGES[language],
    )
    problem, draft = None, ""
    for attempt in range(1, ATTEMPTS + 1):
        retry = "" if not problem else f"\nYour last answer was rejected: {problem}. Write the whole JSON again.{draft}\n"
        try:
            rules = QUESTION_RULE.format(
                lang_name=LANGUAGES[language]["lang_name"],
                search_hint=f' (here: "{search_term}")' if search_term else "")
            spec = voice_text.tidy_spec(_write_once(
                format, {**common, "owner_notes": common["owner_notes"] + rules + accuracy.ACCURACY_RULES + retry}, api_key))
            if budget_problem(spec):
                spec = voice_text.tidy_spec(lengthen(spec, common, api_key))
            problem = budget_problem(spec)
            draft = draft_lines(spec) if problem else ""
        except ValueError as exc:  # unusable answer: too few boxes, no answer to the quiz...
            problem = str(exc)
        if not problem:
            break
        print(f"[script] attempt {attempt} of {ATTEMPTS} rejected: {problem}")
    else:
        raise BadScript(f"the script was rejected {ATTEMPTS} times, last because {problem}")
    if language == "hinglish":
        screen_text.to_english(spec, api_key)
    spec["title"] = question_title(spec["title"], search_term)
    spec["language"] = language
    spec["subject"] = subject or "programming"
    spec["brand"] = channel_name
    packaging.apply(spec, search_term=search_term, topic=topic, root=channel.ROOT,
                    subject_tags=subj.get("hashtags"), language=language, brand=niche_config.get("brand_hashtag", "#TechYatra"))
    print(f"[script] {len(spec.get('steps') or spec.get('rows') or [])} steps, {word_count(spec)} spoken words")
    return spec


def _ask(prompt: str, required: tuple[str, ...], api_key: str | None) -> dict[str, Any]:
    """Gemini's raw answer, refused when it names something that isn't real. Checked
    before cleaning, which wraps and cuts lines."""
    spec = gemini_client.generate_json(prompt, required_fields=required, api_key=api_key)
    wrong = accuracy.problem(spec)
    if wrong:
        raise ValueError(wrong)
    return spec


def _write_once(format: str, common: dict, api_key: str | None) -> dict[str, Any]:
    if format in EXPLAIN_LAYOUTS:
        prompt, example, clean = EXPLAIN_LAYOUTS[format]
        spec = _ask(prompt.format(title_top_ex=example, **common),
                    ("title", "description", "tags", "title_top", "steps"), api_key)
        spec = clean(spec)
        spec["layout"] = format
        spec["seconds_per_step"] = 4
        format = "story"  # same timing and voice plan as a story; the layout picks the template
    elif format == "story":
        spec = _ask(STORY_PROMPT.format(**common),
                    ("title", "description", "tags", "title_top", "zones", "steps"), api_key)
        spec = clean_story(spec)
        spec["seconds_per_step"] = 4
    elif format == "spotlight":
        spec = _ask(SPOTLIGHT_PROMPT.format(**common),
                    ("title", "description", "tags", "title_top", "rows"), api_key)
        spec["rows"] = [_clean_item(r) for r in spec["rows"][:MAX_STEPS]]
        if len(spec["rows"]) < 3:
            raise ValueError("Gemini returned fewer than 3 spotlight rows")
        spec["seconds_per_row"] = 3
    else:
        spec = _ask(GRID_PROMPT.format(min_tiles=MIN_TILES, max_tiles=16, **common),
                    ("title", "description", "tags", "title_top", "tiles"), api_key)
        tiles = [_clean_item(t) for t in spec["tiles"][:16]]
        for t in tiles:
            t["anim"] = t["anim"] or "badge"
            if t["anim"] == "badge" and not t["params"].get("text"):
                t["params"]["text"] = _fit(t.get("label", "?"), 14)
        if len(tiles) < MIN_TILES:
            raise ValueError(f"Gemini returned fewer than {MIN_TILES} grid tiles")
        spec["tiles"] = tiles
        spec["seconds"] = 12
    spec["format"] = format
    return spec


def as_scenes(spec: dict) -> list[dict]:
    """A narration-like view of the spec, so the safety check and the social
    caption writer can read it the same way as a narrated script."""
    if spec.get("steps"):
        scenes = [{"type": "title", "narration": spec.get("hook", ""), "visual": {}}]
        scenes += [{"type": "item", "narration": st.get("say", ""), "visual": {"code": st.get("code", ""), **{k: st[k] for k in ("note", "ops") if st.get(k)}}}
                   for st in spec["steps"]]
        shown = {k: spec[k] for k in SCREEN_KEYS if spec.get(k) and spec.get("layout") in LAYOUTS}
        if shown:
            scenes[0]["visual"] = shown
        return scenes
    items = spec.get("tiles") or spec.get("rows") or []
    scenes = [{"type": "title", "narration": f"{spec.get('title_top', '')} {spec.get('title_bottom', '')}: {spec.get('subtitle', '')}", "visual": {}}]
    for it in items:
        text = " - ".join(x for x in (it.get("label"), it.get("caption") or it.get("meaning")) if x)
        visual = {"anim": it.get("anim"), "params": it.get("params")}
        if it.get("code"):
            visual["code"] = it["code"]
        scenes.append({"type": "item", "narration": text, "visual": visual})
    return scenes
