"""Writes the script of a long video: an outline first, then one chapter at a time.

A video is one of two styles, chosen by the topic: "explain" (how something works, for anyone)
or "coding" (something the viewer writes or runs, in whichever language fits). Every scene is
checked for shape and size (so nothing runs off the screen), programs that can be run are run,
and a second AI pass looks for wrong facts. What it still doubts is returned with the script,
and such a video is never uploaded.
"""

from __future__ import annotations

import json
import re
from typing import Any

from engine import accuracy, feedback, gemini_client, long_check, own_facts

TRIES = 3
TITLE_LIMIT = 60  # YouTube cuts longer titles off in search
ICON = "💡"  # drawn when the AI gives no usable picture
STYLES = ("explain", "coding")

FACTS = """Be exactly right; one loose claim loses the viewer's trust. A claim true only under a condition must
state the condition. No "guaranteed", "always", "instantly", "zero" or "100% safe" unless literally true.
Use a number, date, price or company fact only when it is well established; if unsure, leave it out.
Never invent a statistic."""

VOICE_RULES = """Audience: {audience}
Every "say" is one short spoken sentence (40 to 100 characters) in natural Hinglish, so the screen changes often:
Hindi words in Devanagari, technical words in English (Roman). No greetings, no "welcome",
no "subscribe" except in the recap. Talk to one person. Explain WHY, not only what.
All on-screen text is Roman Hinglish or English, never Devanagari.
In a drawing, "lit" is the part this line is talking about, so it moves on as the lines do.
The examples in the shapes below show the form only: take every word and picture from the topic itself.
A "stamp" is a 1 to 3 word verdict slapped on the screen, never a time or a number on its own.
Every "icon" is exactly one emoji that pictures that thing.
Every beat of a chapter also has "point": 2 to 4 words (at most 28 characters) that sum up a detail of that line.
""" + FACTS
AUDIENCES = {
    "explain": "curious Hindi-speaking students and young professionals in India, watching on their phones. They use these\n"
               "technologies every day but have never studied them: assume no coding knowledge, explain a technical word the first\n"
               "time it is said, use everyday examples from India, and never show program code or commands.",
    "coding": "Hindi-speaking students, freshers and junior developers in India who want to build this themselves.",
}


def rules(style: str) -> str:
    return VOICE_RULES.replace("{audience}", AUDIENCES[style])


SHAPES = {
    "code": """A program in an editor.
{"type":"code","language":"python","file":"app.py","lines":["..."],"output":["..."],"beats":[{"say":"...","on":[1,2],"show_output":false,"stamp":{"text":"..."}}]}
language: the one the topic is about (python, javascript, csharp, java, sql, yaml, dockerfile and so on). If the topic names
none, use python. 7 to 12 lines, each at most 60 characters: a small realistic case (orders, users, payments), never a bare demo.
A python, javascript or csharp program is run to check it, so it must be complete, finish by itself, use only the standard
library (C#: .NET 10 top-level statements, no NuGet), read no input or files, use no network and start no server.
output: exactly what it prints, at most 6 lines of at most 30 characters, and exactly one beat has "show_output": true.
For any other language use "output": [] and no "show_output".
"on" is the line numbers lit while that line is said. Each beat explains one more line or why it matters.""",
    "term": """Terminal commands, typed one by one, with a card saying what each does.
{"type":"term","beats":[{"say":"...","run":[{"cmd":"...","out":["..."]}],"card":{"icon":"🚀","title":"...","text":"..."},"stamp":{"text":"...","tone":"red"}}]}
Only real, current commands that do something this chapter teaches, never filler ones. At most 4 commands in the whole
scene, cmd at most 120 characters. out: at most 2 short lines (at most 56 characters) of typical output. card title at most
18 characters, text at most 50.""",
    "compare": """Two code snippets side by side, wrong way and right way.
{"type":"compare","language":"python","left":{"title":"...","lines":["..."],"verdict":"...","tone":"bad"},"right":{"title":"...","lines":["..."],"verdict":"...","tone":"good"},"beats":[{"say":"...","side":0,"verdicts":[0]}]}
Only real code or commands on both sides, never sentences. If neither side is a mistake (two valid choices), give both
tone "" and no wrong/right verdicts. Python on screen never uses await outside an async function. At most 8 lines a side, each at most 34 characters. title at most 20,
verdict at most 24 characters.""",
    "journey": """Something travelling from stop to stop (a message, a video, electricity, an order).
{"type":"journey","title":"...","carrier":"📦","stops":[{"icon":"📱","name":"...","sub":"..."}],"beats":[{"say":"...","show":1,"lit":0}]}
3 to 6 stops, name at most 14 characters, sub at most 20. title at most 30. "carrier" is the emoji of the thing that travels in THIS topic.
"show" is how many stops are visible (never decreases), "lit" the stop it has reached (0 based).""",
    "flow": """A diagram of 2 to 4 boxes, revealed one by one, with data moving between them.
{"type":"flow","nodes":[{"name":"...","sub":"...","icon":"🖥️"}],"beats":[{"say":"...","show":1,"lit":0,"flow":false,"title":"...","stamp":{"text":"..."}}]}
name at most 14 characters, sub at most 20. "show" is how many boxes are visible (never decreases). "lit" is the box being
talked about (0 based). "flow": true makes dots travel. title at most 28 characters.""",
    "versus": """Two things side by side in plain words (myth and fact, old way and new way, safe and risky).
{"type":"versus","left":{"title":"...","icon":"❌","points":["..."],"verdict":"...","tone":"bad"},"right":{"title":"...","icon":"✅","points":["..."],"verdict":"...","tone":"good"},"beats":[{"say":"...","side":0,"verdicts":[]}]}
2 to 4 points a side, each at most 28 characters. title at most 18, verdict at most 20 characters. "side" is the one being
talked about (0 left, 1 right). "verdicts" lists the sides whose verdict is now stamped on.""",
    "numbers": """One to three big numbers that show the size of something. Only well established figures.
{"type":"numbers","title":"...","items":[{"icon":"⚡","value":"2 sec","label":"..."}],"beats":[{"say":"...","show":1,"lit":0}]}
value at most 9 characters, label at most 30. title at most 30. "show" is how many are visible, "lit" the one talked about.""",
    "timeline": """What happened in which year. Only when the topic has a real history you are sure of.
{"type":"timeline","title":"...","items":[{"when":"2016","what":"...","icon":"🚀"}],"beats":[{"say":"...","show":1,"lit":0}]}
3 to 5 items in time order, when at most 8 characters, what at most 28. title at most 30. "show" and "lit" as above.""",
    "cycle": """Steps that repeat in a loop (charging and discharging, how a feed learns from you).
{"type":"cycle","title":"...","items":["..."],"beats":[{"say":"...","show":1,"lit":0}]}
3 to 6 items, each at most 16 characters. title at most 20 characters. "show" is how many are visible (never decreases),
"lit" the one being talked about (0 based).""",
    "layers": """Layers stacked top to bottom (what a signal or a request passes through, levels of protection).
{"type":"layers","title":"...","items":[{"name":"...","sub":"..."}],"beats":[{"say":"...","show":1,"lit":0,"flow":false}]}
3 to 5 items, name at most 20 characters, sub at most 28. title at most 30. "flow": true sends a dot down the layers.""",
    "sequence": """Who says what to whom, in order (phone and bank, phone and tower, you and a fraudster).
{"type":"sequence","actors":["..."],"messages":[{"from":0,"to":1,"text":"..."}],"beats":[{"say":"...","show":1,"lit":0}]}
2 or 3 actors, each at most 16 characters. 3 to 5 messages, text at most 28 characters, from and to are different actor numbers
(0 based). "show" is how many messages are visible, "lit" the message being talked about.""",
    "table": """A comparison table (two or three options against a few points).
{"type":"table","title":"...","columns":["..."],"rows":[["..."]],"beats":[{"say":"...","show":1,"lit":0}]}
2 or 3 columns, the first usually names the point; each header at most 18 characters. 3 to 5 rows, one cell per column,
each at most 22 characters. title at most 30. "show" is how many rows are visible, "lit" the row being talked about.""",
}
# The screens each style may use.
CODE_ONLY = ("code", "term", "compare")
DIAGRAMS = tuple(k for k in SHAPES if k not in CODE_ONLY)
KINDS = {"explain": DIAGRAMS, "coding": CODE_ONLY + ("flow", "cycle", "layers", "sequence", "table")}
# Measured on rendered videos: about 14 spoken characters fill one second, pauses included.
CHARS_PER_SECOND = 14
FRAME_CHARS = 450  # the opening and the ending, whatever the length
LINE_CHARS = 90  # what the AI's spoken lines actually average
MOST_BEATS = 14


def _cut(value, limit: int) -> str:
    """Shortened only between words, never mid-word (the "Azure Functio" bug)."""
    from engine.layouts import _text

    return _text(value, limit)


def beats_for(minutes: int, chapters: int) -> int:
    """How many spoken lines each chapter needs for the video to come out as long as asked."""
    wanted = (minutes * 60 * CHARS_PER_SECOND - FRAME_CHARS) / max(1, chapters)
    return max(6, min(MOST_BEATS - 2, round(wanted / LINE_CHARS)))


def spoken_chars(scene: dict) -> int:
    return sum(len(str(b.get("say", ""))) for b in scene["beats"])


def _ask(prompt: str, fields: tuple[str, ...]) -> dict:
    return gemini_client.generate_json(prompt, required_fields=fields)


def _text(problems: list[str], value: Any, limit: int, name: str, needed: bool = True) -> None:
    if not value and not needed:
        return
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        problems.append(f"{name} must be text of 1 to {limit} characters, got {value!r}"[:200])


def _list(problems: list[str], value: Any, least: int, most: int, name: str) -> list:
    if isinstance(value, list) and least <= len(value) <= most:
        return value
    problems.append(f"{name} must be a list of {least} to {most}")
    return []


def problems_in(scene: Any, kind: str) -> list[str]:
    """What is wrong with the shape or size of a scene; empty when it can be drawn."""
    p: list[str] = []
    if not isinstance(scene, dict) or scene.get("type") != kind:
        return [f'the scene must be an object with "type": "{kind}"']
    beats = scene.get("beats")
    if not isinstance(beats, list) or not 2 <= len(beats) <= MOST_BEATS or not all(isinstance(b, dict) for b in beats):
        return [f"beats must be a list of 2 to {MOST_BEATS} objects"]
    for b in beats:
        _text(p, b.get("say"), 220, "say")
        if b.get("point"):
            _text(p, b["point"], 32, "point")
        stamp = b.get("stamp")
        text = stamp.get("text") if isinstance(stamp, dict) else None
        if isinstance(text, str) and text.strip():  # a label without words is dropped later, not a reason to reject
            _text(p, text, 30, "stamp.text")
    if kind == "hook":
        for b in beats:
            words = b.get("words")
            if not isinstance(words, list) or not 1 <= len(words) <= 2:
                p.append("every hook beat needs 1 or 2 words")
                continue
            for w in words:
                _text(p, w.get("text") if isinstance(w, dict) else None, 18, "words.text")
    elif kind == "code":
        _lines(p, scene.get("lines"), 14, 72, "lines", 4)
    elif kind == "term":
        if not all(isinstance(b.get("run") or [], list) for b in beats):
            return p + ["run must be a list"]
        runs = [r for b in beats for r in (b.get("run") or [])]
        if not 1 <= len(runs) <= 5:
            p.append("a term scene needs 1 to 4 commands")
        for r in runs:
            _text(p, r.get("cmd") if isinstance(r, dict) else None, 130, "cmd")
            _lines(p, r.get("out", []) if isinstance(r, dict) else None, 2, 60, "out")
        for b in beats:
            card = b.get("card")
            if isinstance(card, dict):
                _text(p, card.get("title"), 20, "card.title")
                _text(p, card.get("text"), 60, "card.text")
    elif kind == "compare":
        for side in ("left", "right"):
            s = scene.get(side)
            if not isinstance(s, dict):
                p.append(f"{side} is missing")
                continue
            _text(p, s.get("title"), 22, f"{side}.title")
            _text(p, s.get("verdict"), 26, f"{side}.verdict")
            _lines(p, s.get("lines"), 9, 46, f"{side}.lines", 1)
    elif kind == "versus":
        for side in ("left", "right"):
            s = scene.get(side)
            if not isinstance(s, dict):
                p.append(f"{side} is missing")
                continue
            _text(p, s.get("title"), 20, f"{side}.title")
            _text(p, s.get("verdict"), 22, f"{side}.verdict")
            for point in _list(p, s.get("points"), 2, 4, f"{side}.points"):
                _text(p, point, 30, f"{side}.point")
    else:
        _diagram_problems(p, scene, kind, beats)
    if str(scene.get("language", "")).lower() == "python":
        sides = [scene] if kind == "code" else [scene.get(s) for s in ("left", "right")]
        for side in sides:
            lines = side.get("lines") if isinstance(side, dict) else None
            wrong = accuracy.await_problem(lines) if isinstance(lines, list) else None
            if wrong:
                p.append(wrong)
    return p


def _diagram_problems(p: list[str], scene: dict, kind: str, beats: list[dict]) -> None:
    """A drawing whose parts appear one by one ("show") with one of them lit ("lit")."""
    _text(p, scene.get("title"), 32, "title", needed=False)
    if kind == "cycle":
        things = _list(p, scene.get("items"), 3, 6, "items")
        for item in things:
            _text(p, item, 18, "item")
    elif kind in ("layers", "flow", "journey"):
        key, least, most, limit = {"layers": ("items", 3, 5, 22), "flow": ("nodes", 2, 4, 15),
                                   "journey": ("stops", 3, 6, 15)}[kind]
        things = _list(p, scene.get(key), least, most, key)
        for item in things:
            _text(p, item.get("name") if isinstance(item, dict) else None, limit, f"{key}.name")
            if isinstance(item, dict):
                _text(p, item.get("sub"), 30 if kind == "layers" else 22, f"{key}.sub", needed=False)
    elif kind == "numbers":
        things = _list(p, scene.get("items"), 1, 3, "items")
        for item in things:
            _text(p, item.get("value") if isinstance(item, dict) else None, 10, "item.value")
            _text(p, item.get("label") if isinstance(item, dict) else None, 32, "item.label")
    elif kind == "timeline":
        things = _list(p, scene.get("items"), 3, 5, "items")
        for item in things:
            _text(p, item.get("when") if isinstance(item, dict) else None, 9, "item.when")
            _text(p, item.get("what") if isinstance(item, dict) else None, 30, "item.what")
    elif kind == "sequence":
        actors = _list(p, scene.get("actors"), 2, 3, "actors")
        for actor in actors:
            _text(p, actor, 18, "actor")
        things = _list(p, scene.get("messages"), 3, 5, "messages")
        for m in things:
            ends = [m.get("from"), m.get("to")] if isinstance(m, dict) else []
            if len(ends) != 2 or not all(isinstance(x, int) and 0 <= x < len(actors) for x in ends) or ends[0] == ends[1]:
                p.append("every message needs from and to: two different actor numbers")
                continue
            _text(p, m.get("text"), 30, "message.text")
    elif kind == "table":
        columns = _list(p, scene.get("columns"), 2, 3, "columns")
        for c in columns:
            _text(p, c, 20, "column")
        things = _list(p, scene.get("rows"), 3, 5, "rows")
        for row in things:
            if not isinstance(row, list) or len(row) != len(columns):
                p.append("every row needs one cell per column")
                continue
            for c in row:
                _text(p, c, 24, "cell")
    else:
        p.append(f"unknown kind of scene: {kind}")
        return
    for b in beats:
        show, lit = b.get("show"), b.get("lit", 0)
        if not things or not isinstance(show, int) or not 1 <= show <= len(things):
            p.append(f'every beat needs "show" from 1 to {len(things)}')
        elif not isinstance(lit, int) or not 0 <= lit < show:
            p.append('"lit" must be one of the items already shown')


def _lines(problems: list[str], value: Any, count: int, width: int, name: str, least: int = 0) -> None:
    if not isinstance(value, list) or not least <= len(value) <= count:
        problems.append(f"{name} must be a list of {least} to {count} lines")
        return
    for line in value:
        if not isinstance(line, str) or len(line) > width:
            problems.append(f"{name}: each line at most {width} characters: {line!r}"[:200])


def _emoji(value: Any, spare: str = ICON) -> str:
    """One emoji, or the spare: a word would be drawn as huge text."""
    text = value.strip() if isinstance(value, str) else ""
    return text if 0 < len(text) <= 8 and not any(c.isascii() and c.isalpha() for c in text) else spare


def tidy(scene: dict) -> dict:
    """Drops or repairs the optional fields the page could not draw."""
    if scene["type"] in ("code", "compare"):
        scene["language"] = str(scene.get("language") or "python").strip().lower().replace("c#", "csharp")[:20]
    if scene["type"] == "code":
        output = scene.get("output")
        scene["output"] = [str(x)[:40] for x in output[:6]] if isinstance(output, list) else []
    for key in ("nodes", "stops", "items"):
        for thing in scene.get(key) or []:
            if isinstance(thing, dict) and (key != "items" or "icon" in thing):
                thing["icon"] = _emoji(thing.get("icon"))
    for side in ("left", "right"):
        if isinstance(scene.get(side), dict):
            scene[side]["icon"] = _emoji(scene[side].get("icon"))
    if scene["type"] == "journey":
        scene["carrier"] = _emoji(scene.get("carrier"), "●")
    for beat in scene["beats"]:
        stamp = beat.get("stamp")
        text = stamp.get("text") if isinstance(stamp, dict) else None
        # A label with no words would be drawn as "undefined", and a time code is not a label.
        if "stamp" in beat and (not isinstance(text, str) or not text.strip() or re.match(r"\s*\d{1,2}:\d{2}", text)):
            del beat["stamp"]
        for key in ("on", "verdicts"):
            if key in beat and not isinstance(beat[key], list):
                del beat[key]
        card = beat.get("card")
        if isinstance(card, dict):
            card["icon"] = _emoji(card.get("icon"))
        elif card is not None:
            del beat["card"]
        if "icon" in beat:
            beat["icon"] = _emoji(beat["icon"])
    return scene


# Common Hindi words that are not also English words.
_ROMAN_HINDI = re.compile(r"\b(hai|hain|ka|ki|ke|ko|se|mein|aur|nahi|kya|kaise|yeh|woh|hota|hoti|hote|karta|karti|karte|karo"
                          r"|aap|jab|tab|toh|phir|lekin|agar|isliye|kyunki|bhi|wala)\b", re.I)


def mostly_english(scene: dict) -> bool:
    """True when the narration drifted to plain English. Hinglish comes with Devanagari or
    with Hindi words in English letters ("Dekho kaise ..."); both are fine."""
    says = [str(b.get("say", "")) for b in scene.get("beats") or []]
    plain = sum(not (re.search(r"[\u0900-\u097F]", s) or _ROMAN_HINDI.search(s)) for s in says)
    return bool(says) and plain * 2 > len(says)


def _worth(scene: dict) -> tuple[bool, int]:
    return not mostly_english(scene), spoken_chars(scene)


def _scene(prompt: str, kind: str, least: int = 0) -> dict:
    """Asks for one scene until it has the right shape and at least `least` spoken characters.
    A scene that stays short is still used: a shorter video is better than none."""
    note, longest = "", None
    for _ in range(TRIES):
        try:
            scene = _ask(prompt + note, ("type", "beats"))
        except ValueError as exc:  # not the object asked for: ask again, saying so
            note = f"\n\nYour last reply was rejected ({str(exc)[:120]}). Reply with ONE JSON object, not a list."
            problems = [str(exc)[:200]]
            continue
        problems = problems_in(scene, kind)
        if not problems:
            # A Hinglish scene beats a longer English one.
            if longest is None or _worth(scene) > _worth(longest):
                longest = scene
            if mostly_english(scene):
                problems = ["the lines are in English: write every say in Hinglish, Hindi words in Devanagari"]
            elif spoken_chars(scene) < least:
                problems = [f"too short: {spoken_chars(scene)} spoken characters, write at least {least} by adding beats"]
            else:
                break
        note = "\n\nYour last reply was rejected. Fix these and reply again:\n- " + "\n- ".join(problems[:8])
    if longest is not None:
        return tidy(longest)
    raise ValueError(f"the AI could not write a usable {kind} scene: {'; '.join(problems[:4])}")


def outline(topic: str, minutes: int, style: str = "auto") -> dict:
    count = max(3, min(9, minutes))
    notes = "\n".join(f"- {n}" for n in feedback.recent(15))
    choose = f'The style is "{style}".' if style in STYLES else (
        'Choose the style: "coding" when the viewer wants to write or run something (a language, a library, a developer tool,\n'
        'commands); "explain" for how something works, news, careers, comparisons and everyday technology.')
    prompt = f"""Plan a video of about {minutes} minutes for the YouTube channel Tech Yatra, which explains technology and
teaches coding. Topic: {topic}
{choose}
Audience in the "explain" style: {AUDIENCES["explain"]}
Audience in the "coding" style: {AUDIENCES["coding"]}
Titles and on-screen text are Roman Hinglish or English. {FACTS}{own_facts.about(topic)}
The owner's notes on earlier videos:
{notes or "- none"}

Reply with ONLY this JSON:
{{"style": "explain or coding",
  "title": "searchable YouTube title, at most 60 characters: the words people search first, then a short Hinglish hook; no emoji, no filler like guide",
  "thumbnail_text": "2 or 3 big words (Hinglish or English), not the title again",
  "thumbnail_icons": ["the 1 emoji that best pictures the topic"],
  "description": "3 short lines for YouTube, promising only what the chapters teach",
  "tags": ["..."],
  "chapters": [{{"title": "at most 24 characters", "type": "...", "goal": "what this chapter teaches"}}],
  "next_video": "at most 32 characters"}}
Exactly {count} chapters that tell one story. Do not include an intro or a recap chapter.
In the "explain" style: start with the everyday thing the viewer knows, show what really happens behind it step by step, then
one common myth, mistake or risk, then why it matters. Types allowed: {", ".join(KINDS["explain"])}.
In the "coding" style: start with the problem and a picture of the idea, then do it for real (code; term only if there are
commands the viewer must run), include one common mistake (compare). Types allowed: {", ".join(KINDS["coding"])}.
journey: something travels through stops. flow: parts and what moves between them. versus: two sides in plain words.
numbers: big figures. timeline: years. cycle: a loop. layers: stacked levels. sequence: who says what to whom.
table: comparison. Pick the one that fits the idea, and never use the same diagram type twice."""
    for attempt in range(TRIES):
        plan = _ask(prompt, ("style", "title", "thumbnail_text", "description", "tags", "chapters", "next_video"))
        chosen = style if style in STYLES else str(plan["style"]).strip().lower()
        plan["style"] = chosen if chosen in STYLES else "explain"
        chapters = [c for c in plan["chapters"] if isinstance(c, dict) and c.get("type") in KINDS[plan["style"]] and c.get("title")]
        if len(chapters) >= 3:
            plan["chapters"] = chapters[:9]
            title = str(plan["title"]).strip()
            if len(title) <= TITLE_LIMIT:
                return plan
            if attempt == TRIES - 1:
                plan["title"] = _cut(title, TITLE_LIMIT)
                return plan
            prompt += f"\nThe title \"{title}\" is too long: at most {TITLE_LIMIT} characters."
    raise ValueError("the AI could not plan the chapters")


def chapter_prompt(topic: str, plan: dict, index: int, fix: str = "", beats: int = 7) -> str:
    chapter = plan["chapters"][index]
    toc = "\n".join(f"{n + 1}. {c['title']} ({c['type']}): {c.get('goal', '')}" for n, c in enumerate(plan["chapters"]))
    return f"""You are writing one chapter of a Hinglish video. Video: {plan['title']}. Topic: {topic}
All chapters:
{toc}
Write ONLY chapter {index + 1}. Do not repeat what other chapters teach.
{rules(plan['style'])}{own_facts.about(topic)}

Reply with ONLY one JSON object of this shape:
{SHAPES[chapter['type']]}
Length: {beats} to {beats + 1} beats, each "say" 60 to 100 characters. Fill them with why it matters, a real example and what
goes wrong without it; never repeat a line or add filler.
{fix}"""


def hook_prompt(topic: str, plan: dict) -> str:
    return f"""Write the first 15 seconds of this Hinglish video: {plan['title']}. Topic: {topic}
{rules(plan['style'])}
Line 1: a sharp question or surprising fact about the viewer's own life or work (never a greeting).
Line 2: why it matters to them. Line 3: what they will understand at the end. Line 4: tease one surprise that a chapter really explains.
Spell every on-screen word correctly ("HANG", not "HAANG").
Reply with ONLY this JSON:
{{"type":"hook","beats":[{{"say":"...","icon":"📱","words":[{{"text":"BIG WORDS","tone":"red"}},{{"text":"second line","tone":"grad"}}],"shake":true}}]}}
4 beats. "words" are 1 or 2 huge on-screen texts of at most 18 characters each, Roman letters. tone is "red", "grad" or ""."""


def ending(plan: dict) -> list[dict]:
    """Three things to remember, for coding a checklist to screenshot, and the subscribe screen."""
    coding = plan["style"] == "coding"
    extra = (', "steps":["at most 40 characters"], "needs":["at most 24 characters"], "checklist_say":["...","..."]'
             if coding else "")
    ask = ('steps: 3 or 4 things to do, in order. needs: up to 3 things to install or have first (can be empty).\n'
           'checklist_say: two spoken lines that read the steps and ask the viewer to take a screenshot.' if coding else "")
    prompt = f"""Write the ending of this Hinglish video: {plan['title']}. Chapters: {[c['title'] for c in plan['chapters']]}
{rules(plan['style'])}
Reply with ONLY this JSON: {{"cards":[{{"icon":"🔒","text":"at most 34 characters"}}], "says":["...","...","..."]{extra}}}
Exactly 3 cards and 3 spoken lines, one per card. Every card is a thing from the video worth remembering.
{ask}"""
    needed = (("cards", 3), ("says", 3)) + ((("steps", 3), ("checklist_say", 2)) if coding else ())
    for _ in range(TRIES):
        data = _ask(prompt, tuple(key for key, _ in needed))
        if all(isinstance(data[key], list) and len(data[key]) >= least for key, least in needed):
            break
    else:
        raise ValueError("the AI could not write the ending")
    cards = [{"icon": _emoji(c.get("icon")), "text": _cut(c.get("text", ""), 36)} for c in data["cards"][:3]]
    scenes = [{"type": "recap", "title": "3 baatein yaad rakho", "chapter": "Yaad rakho", "cards": cards,
               "beats": [{"say": _cut(x, 220)} for x in data["says"][:3]]}]
    if coding:
        steps = [_cut(x, 42) for x in data["steps"][:4]]
        needs = data.get("needs") if isinstance(data.get("needs"), list) else []
        lines = [_cut(x, 220) for x in data["checklist_say"][:2]]
        scenes.append({"type": "checklist", "title": "Screenshot le lo", "items": steps, "needs": [_cut(x, 26) for x in needs[:3]],
                       "beats": [{"say": lines[0], "show": 2},
                                 {"say": lines[1], "show": len(steps), "stamp": {"text": "📸 Screenshot!"}}]})
    following = _cut(plan["next_video"], 34)
    scenes.append({"type": "end", "title": "Ab aapki baari", "next": following,
                   "beats": [{"say": f"अगली video: {following}। Subscribe कर लो, ताकि miss ना हो।"}]})
    return scenes


def check_code(scene: dict) -> str:
    """Runs a code scene's program; the screen then shows the real output. Returns "" or what failed."""
    if not long_check.can_run(scene["language"]):
        scene["output"] = []
        for beat in scene["beats"]:
            beat.pop("show_output", None)
        return ""
    ok, out = long_check.run(scene["language"], scene["lines"])
    if ok is None:
        return ""
    if not ok:
        return "the program does not compile or run: " + " | ".join(out)[:600]
    if not out:
        return "the program prints nothing: call your function and print the result"
    scene["output"] = [line[:40] for line in out[:6]]
    return ""


def review(plan: dict, scenes: list[dict], topic: str = "") -> list[dict]:
    """Wrong facts the reviewer sees: [{"chapter": n (1 based, 0 = hook or recap), "problem": "..."}]."""
    body = json.dumps([{"chapter": s.get("number", 0), **{k: v for k, v in s.items() if k != "number"}} for s in scenes],
                      ensure_ascii=False)
    result = _ask(f"""You are a strict fact checker of a technology video. Title: {plan['title']}
Script as JSON:
{body}
{FACTS}{own_facts.about(topic)}
Check every spoken sentence, label, number and year against that, one by one.
List only real problems that would mislead a viewer: a false or outdated fact, a claim true only under an unstated
condition, a doubtful number or date, unsafe advice about money, passwords or devices, wrong or deprecated code, commands
or APIs, a false code comment, narration that contradicts the picture, the code or its output, a secret shown on screen,
a misspelled word on screen, something the opening promises that no chapter delivers. Style is not a problem. Reply with ONLY: {{"problems": [{{"chapter": 1, "problem": "..."}}]}} (empty list if none).""",
                  ("problems",))
    return [x for x in result["problems"] if isinstance(x, dict) and x.get("problem")]


def write(topic: str, minutes: int = 6, style: str = "auto") -> tuple[dict, list[str]]:
    """(script for long_video.render, concerns that stop an upload)."""
    plan = outline(topic, minutes, style)
    print(f"[write] {plan['title']}: {plan['style']} style, {len(plan['chapters'])} chapters")
    hook = _scene(hook_prompt(topic, plan), "hook")
    hook["chapter"] = "Asli sawaal"
    scenes = [hook]
    beats = beats_for(minutes, len(plan["chapters"]))
    least = beats * LINE_CHARS * 4 // 5

    def chapter(index: int, fix: str = "") -> dict:
        kind = plan["chapters"][index]["type"]
        try:
            scene = _scene(chapter_prompt(topic, plan, index, fix, beats), kind, least)
            if kind == "code":
                error = check_code(scene)
                if error:
                    print(f"[write] chapter {index + 1}: {error[:200]}")
                    again = f"\nYour last program failed: {error}\nFix it."
                    scene = _scene(chapter_prompt(topic, plan, index, again, beats), kind, least)
                    error = check_code(scene)
                    if error:
                        raise ValueError(error)
        except ValueError as exc:
            if kind == "flow":
                raise
            # A diagram is better than wrong code on screen, or no video at all.
            print(f"[write] chapter {index + 1}: {str(exc)[:200]}; drawing it as a flow instead")
            plan["chapters"][index]["type"] = "flow"
            scene = _scene(chapter_prompt(topic, plan, index, beats=beats), "flow", least)
        scene.update(chapter=str(plan["chapters"][index]["title"])[:26], number=index + 1)
        return scene

    for i in range(len(plan["chapters"])):
        print(f"[write] chapter {i + 1}: {plan['chapters'][i]['title']} ({plan['chapters'][i]['type']})")
        scenes.append(chapter(i))
    scenes += ending(plan)

    concerns: list[str] = []
    found = review(plan, scenes, topic)
    flagged: dict[int, list[str]] = {}
    for item in found:
        number = item.get("chapter")
        if isinstance(number, int) and 1 <= number <= len(plan["chapters"]):
            flagged.setdefault(number, []).append(str(item["problem"]))
    for number, problems in flagged.items():
        print(f"[write] rewriting chapter {number}: {problems}")
        scenes[number] = chapter(number - 1, "\nA reviewer found these mistakes. Fix them:\n- " + "\n- ".join(problems))
    if found:
        concerns += [f"chapter {x.get('chapter')}: {x['problem']}" for x in review(plan, scenes, topic)]

    for scene in scenes:
        scene.pop("number", None)
    script = {k: plan[k] for k in ("title", "thumbnail_text", "description", "tags")}
    from engine import titles

    script["title"] = titles.clean(str(script["title"]), limit=TITLE_LIMIT)
    icons = plan.get("thumbnail_icons") if isinstance(plan.get("thumbnail_icons"), list) else []
    script.update(thumbnail_icons=[_emoji(x) for x in icons[:1]] or [ICON], poster_at=3.0, intro=True, scenes=scenes)
    print(f"[write] {sum(map(spoken_chars, scenes))} spoken characters; "
          f"about {minutes * 60 * CHARS_PER_SECOND} fill {minutes} minutes")
    return script, concerns
