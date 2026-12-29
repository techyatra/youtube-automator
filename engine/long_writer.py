"""Writes the script of a long video: an outline first, then one chapter at a time.

Every scene is checked for shape and size (so nothing runs off the screen), C# is compiled
and run, and a second AI pass looks for technical mistakes. What it still doubts is returned
with the script, and such a video is never uploaded.
"""

from __future__ import annotations

import json
import re
from typing import Any

from engine import feedback, gemini_client, long_check

ICONS = ("cloud", "folder", "server", "globe", "laptop", "user", "zip", "key", "rocket", "box", "trash")
TRIES = 3

FACTS = """Be technically exact; a developer channel loses trust on one loose claim. Traps to avoid:
async/await does not create a thread or move work to the background (it frees the thread while waiting for I/O;
Task.Run is what moves CPU work); a claim true only under a condition must state the condition; no "guaranteed",
"always", "instantly" or "zero" unless literally true."""

VOICE_RULES = """Audience: Hindi-speaking students, freshers and junior developers in India.
Every "say" is one short spoken sentence (40 to 100 characters) in natural Hinglish, so the screen changes often:
Hindi words in Devanagari, technical words in English (Roman). No greetings, no "welcome",
no "subscribe" except in the recap. Talk to one person. Explain WHY, not only what.
All on-screen text is Roman Hinglish or English, never Devanagari.
A "stamp" is a 1 to 3 word verdict slapped on the screen, never a time or a number on its own.
Every beat of a chapter also has "point": 2 to 4 words (at most 28 characters) that sum up a detail of that line.
""" + FACTS

SHAPES = {
    "code": """A C# program in an editor.
{"type":"code","file":"Program.cs","lines":["..."],"output":["..."],"beats":[{"say":"...","on":[1,2],"show_output":false,"stamp":{"text":"..."}}]}
lines: a COMPLETE .NET 10 console program with top-level statements. No NuGet packages; the ASP.NET Core libraries are available, so add the using lines you need (using Microsoft.Extensions.DependencyInjection;), 7 to 12 lines, each at most 60 characters. Types go below the statements.
Make it a small realistic case from a real app (orders, users, payments), never a bare Start/End demo. Fake slow work with Task.Delay.
Never start a web server or a host, even for ASP.NET topics: show the idea with plain classes. Only your Console.WriteLine calls print.
output: exactly what it prints, at most 6 lines of at most 30 characters. Exactly one beat has "show_output": true.
"on" is the line numbers lit while that line is said. Each beat explains one more line or why it matters. "stamp" is optional, at most 24 characters.""",
    "term": """Terminal commands, typed one by one, with a card saying what each does.
{"type":"term","beats":[{"say":"...","run":[{"cmd":"...","out":["..."]}],"card":{"icon":"rocket","title":"...","text":"..."},"stamp":{"text":"...","tone":"red"}}]}
Only real, current commands (Windows PowerShell) that do something this chapter teaches. Never pad with unrelated ones
(git status, dir, --version, dotnet test or pack when nothing is tested or packed); one command explained well is enough. At most 4 commands in the whole scene, cmd at most 120 characters.
out: at most 2 short lines (at most 56 characters) of typical output. card title at most 18 characters, text at most 50.""",
    "flow": """A diagram of 2 to 4 boxes, revealed one by one, with data moving between them.
{"type":"flow","nodes":[{"name":"...","sub":"...","icon":"server"}],"beats":[{"say":"...","show":1,"lit":0,"flow":false,"title":"...","stamp":{"text":"..."}}]}
name at most 14 characters, sub at most 20. "show" is how many boxes are visible (never decreases). "lit" is the box being
talked about (0 based). "flow": true makes dots travel. title at most 28 characters.""",
    "compare": """Two code snippets side by side, wrong way and right way.
{"type":"compare","left":{"title":"...","lines":["..."],"verdict":"...","tone":"bad"},"right":{"title":"...","lines":["..."],"verdict":"...","tone":"good"},"beats":[{"say":"...","side":0,"verdicts":[0]}]}
Only real code or commands on both sides, never sentences. At most 8 lines a side, each at most 34 characters. title at most 20, verdict at most 24 characters.""",
    "cycle": """Steps that repeat in a loop (request lifecycle, CI/CD, garbage collection).
{"type":"cycle","title":"...","items":["..."],"beats":[{"say":"...","show":1,"lit":0}]}
3 to 6 items, each at most 16 characters. title at most 20 characters. "show" is how many are visible (never decreases),
"lit" the one being talked about (0 based).""",
    "layers": """Layers stacked top to bottom that a request passes through (architecture, middleware, OSI, app tiers).
{"type":"layers","title":"...","items":[{"name":"...","sub":"..."}],"beats":[{"say":"...","show":1,"lit":0,"flow":false}]}
3 to 5 items, name at most 20 characters, sub at most 28. title at most 30. "flow": true sends a dot down the layers.""",
    "sequence": """Who calls whom, in order (HTTP request, login, async call, database query).
{"type":"sequence","actors":["..."],"messages":[{"from":0,"to":1,"text":"..."}],"beats":[{"say":"...","show":1,"lit":0}]}
2 or 3 actors, each at most 16 characters. 3 to 5 messages, text at most 28 characters, from and to are different actor numbers
(0 based). "show" is how many messages are visible, "lit" the message being talked about.""",
    "table": """A comparison table (two or three options against a few points).
{"type":"table","title":"...","columns":["..."],"rows":[["..."]],"beats":[{"say":"...","show":1,"lit":0}]}
2 or 3 columns, the first usually names the point; each header at most 18 characters. 3 to 5 rows, one cell per column,
each at most 22 characters. title at most 30. "show" is how many rows are visible, "lit" the row being talked about.""",
}
DIAGRAMS = ("flow", "cycle", "layers", "sequence", "table")
# Measured on rendered videos: about 14 spoken characters fill one second, pauses included.
CHARS_PER_SECOND = 14
FRAME_CHARS = 700  # the opening and the ending, whatever the length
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


def _lines(problems: list[str], value: Any, count: int, width: int, name: str, least: int = 0) -> None:
    if not isinstance(value, list) or not least <= len(value) <= count:
        problems.append(f"{name} must be a list of {least} to {count} lines")
        return
    for line in value:
        if not isinstance(line, str) or len(line) > width:
            problems.append(f"{name}: each line at most {width} characters: {line!r}"[:200])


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
        _lines(p, scene.get("lines"), 14, 72, "lines", 6)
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
            if card:
                _text(p, card.get("title"), 20, "card.title")
                _text(p, card.get("text"), 60, "card.text")
    elif kind == "flow":
        nodes = scene.get("nodes")
        if not isinstance(nodes, list) or not 2 <= len(nodes) <= 4:
            return p + ["nodes must be 2 to 4 objects"]
        for n in nodes:
            _text(p, n.get("name"), 15, "node.name")
            _text(p, n.get("sub"), 22, "node.sub", needed=False)
        for b in beats:
            if not isinstance(b.get("show"), int) or not 1 <= b["show"] <= len(nodes):
                p.append(f'every flow beat needs "show" from 1 to {len(nodes)}')
            _text(p, b.get("title"), 30, "title", needed=False)
    elif kind in ("cycle", "layers", "sequence", "table"):
        _diagram_problems(p, scene, kind, beats)
    elif kind == "compare":
        for side in ("left", "right"):
            s = scene.get(side)
            if not isinstance(s, dict):
                p.append(f"{side} is missing")
                continue
            _text(p, s.get("title"), 22, f"{side}.title")
            _text(p, s.get("verdict"), 26, f"{side}.verdict")
            _lines(p, s.get("lines"), 9, 46, f"{side}.lines", 1)
    return p


def tidy(scene: dict) -> dict:
    """Drops or repairs the optional fields the page could not draw."""
    if scene["type"] == "code":
        output = scene.get("output")
        scene["output"] = [str(x)[:40] for x in output[:6]] if isinstance(output, list) else []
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
        if isinstance(card, dict) and card.get("icon") not in ICONS:
            card["icon"] = "box"
        elif card is not None and not isinstance(card, dict):
            del beat["card"]
    return scene


def _list(problems: list[str], value: Any, least: int, most: int, name: str) -> list:
    if isinstance(value, list) and least <= len(value) <= most:
        return value
    problems.append(f"{name} must be a list of {least} to {most}")
    return []


def _diagram_problems(p: list[str], scene: dict, kind: str, beats: list[dict]) -> None:
    _text(p, scene.get("title"), 32, "title", needed=False)
    if kind == "cycle":
        things = _list(p, scene.get("items"), 3, 6, "items")
        for item in things:
            _text(p, item, 18, "item")
    elif kind == "layers":
        things = _list(p, scene.get("items"), 3, 5, "items")
        for item in things:
            _text(p, item.get("name") if isinstance(item, dict) else None, 22, "item.name")
            if isinstance(item, dict):
                _text(p, item.get("sub"), 30, "item.sub", needed=False)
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
    else:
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
    for b in beats:
        show, lit = b.get("show"), b.get("lit", 0)
        if not things or not isinstance(show, int) or not 1 <= show <= len(things):
            p.append(f'every beat needs "show" from 1 to {len(things)}')
        elif not isinstance(lit, int) or not 0 <= lit < show:
            p.append('"lit" must be one of the items already shown')


def _scene(prompt: str, kind: str, least: int = 0) -> dict:
    """Asks for one scene until it has the right shape and at least `least` spoken characters.
    A scene that stays short is still used: a shorter video is better than none."""
    note, longest = "", None
    for _ in range(TRIES):
        scene = _ask(prompt + note, ("type", "beats"))
        problems = problems_in(scene, kind)
        if not problems:
            if longest is None or spoken_chars(scene) > spoken_chars(longest):
                longest = scene
            if spoken_chars(scene) >= least:
                break
            problems = [f"too short: {spoken_chars(scene)} spoken characters, write at least {least} by adding beats"]
        note = "\n\nYour last reply was rejected. Fix these and reply again:\n- " + "\n- ".join(problems[:8])
    if longest is not None:
        return tidy(longest)
    raise ValueError(f"the AI could not write a usable {kind} scene: {'; '.join(problems[:4])}")


def outline(topic: str, minutes: int) -> dict:
    count = max(3, min(9, minutes))
    notes = "\n".join(f"- {n}" for n in feedback.recent(15))
    prompt = f"""Plan a YouTube tutorial of about {minutes} minutes for the channel Tech Yatra. Topic: {topic}
{VOICE_RULES}
The owner's notes on earlier videos:
{notes or "- none"}

Reply with ONLY this JSON:
{{"title": "searchable YouTube title, at most 90 characters",
  "thumbnail_text": "at most 4 punchy words",
  "description": "3 short lines for YouTube",
  "tags": ["..."],
  "chapters": [{{"title": "at most 24 characters", "type": "code, term, compare, flow, cycle, layers, sequence or table", "goal": "what this chapter teaches"}}],
  "next_video": "at most 32 characters"}}
Exactly {count} chapters in teaching order: start with the problem and a picture of the idea (a diagram), then do it for real
(code for C#; term only if the topic really has commands the viewer must run), include one common mistake (compare). Do not include an intro or a recap chapter.
Diagram types: flow (parts and data), cycle (a loop), layers (stacked tiers), sequence (who calls whom), table (comparison).
Pick the one that fits the idea, and never use the same diagram type twice."""
    for _ in range(TRIES):
        plan = _ask(prompt, ("title", "thumbnail_text", "description", "tags", "chapters", "next_video"))
        chapters = [c for c in plan["chapters"] if isinstance(c, dict) and c.get("type") in SHAPES and c.get("title")]
        if len(chapters) >= 3:
            plan["chapters"] = chapters[:9]
            return plan
    raise ValueError("the AI could not plan the chapters")


def chapter_prompt(topic: str, plan: dict, index: int, fix: str = "", beats: int = 7) -> str:
    chapter = plan["chapters"][index]
    toc = "\n".join(f"{n + 1}. {c['title']} ({c['type']}): {c.get('goal', '')}" for n, c in enumerate(plan["chapters"]))
    return f"""You are writing one chapter of a Hinglish YouTube tutorial. Video: {plan['title']}. Topic: {topic}
All chapters:
{toc}
Write ONLY chapter {index + 1}. Do not repeat what other chapters teach.
{VOICE_RULES}
Icons you may use: {", ".join(ICONS)}.

Reply with ONLY one JSON object of this shape:
{SHAPES[chapter['type']]}
Length: {beats} to {beats + 1} beats, each "say" 60 to 100 characters. Fill them with why it matters, a real example and what
goes wrong without it; never repeat a line or add filler.
{fix}"""


def hook_prompt(topic: str, plan: dict) -> str:
    return f"""Write the first 15 seconds of this Hinglish YouTube tutorial: {plan['title']}. Topic: {topic}
{VOICE_RULES}
Line 1: a sharp question or surprising claim about the viewer's own problem (never a greeting).
Line 2: why it matters to them. Line 3: what they will be able to do at the end. Line 4: tease one mistake shown later.
Reply with ONLY this JSON:
{{"type":"hook","beats":[{{"say":"...","icon":"rocket","words":[{{"text":"BIG WORDS","tone":"red"}},{{"text":"second line","tone":"grad"}}],"shake":true}}]}}
4 beats. Each beat also has "icon": the picture for it, one of {", ".join(ICONS)}.
"words" are 1 or 2 huge on-screen texts of at most 18 characters each, Roman letters. tone is "red", "grad" or ""."""


def ending(plan: dict) -> list[dict]:
    """Recap cards, a checklist to screenshot, and the subscribe screen."""
    prompt = f"""Write the ending of this Hinglish tutorial: {plan['title']}. Chapters: {[c['title'] for c in plan['chapters']]}
{VOICE_RULES}
Reply with ONLY this JSON: {{"cards":[{{"icon":"rocket","text":"at most 34 characters"}}], "says":["...","...","..."],
"steps":["at most 40 characters"], "needs":["at most 24 characters"], "checklist_say":["...","..."]}}
Exactly 3 cards (icons: {", ".join(ICONS)}) and 3 spoken lines, one per card. Every card is a lesson from the video.
steps: 3 or 4 things to do, in order. needs: up to 3 things to install or have first (can be empty).
checklist_say: two spoken lines that read the steps and ask the viewer to take a screenshot."""
    for _ in range(TRIES):
        data = _ask(prompt, ("cards", "says", "steps", "checklist_say"))
        if all(isinstance(data[key], list) and len(data[key]) >= least
               for key, least in (("cards", 3), ("says", 3), ("steps", 3), ("checklist_say", 2))):
            break
    else:
        raise ValueError("the AI could not write the ending")
    cards = [{"icon": c.get("icon") if c.get("icon") in ICONS else "box", "text": _cut(c.get("text", ""), 36)}
             for c in data["cards"][:3]]
    recap = {"type": "recap", "title": "3 baatein yaad rakho", "chapter": "Yaad rakho", "cards": cards,
             "beats": [{"say": _cut(x, 220)} for x in data["says"][:3]]}
    steps = [_cut(x, 42) for x in data["steps"][:4]]
    needs = data.get("needs") if isinstance(data.get("needs"), list) else []
    lines = [_cut(x, 220) for x in data["checklist_say"][:2]]
    checklist = {"type": "checklist", "title": "Screenshot le lo", "items": steps, "needs": [_cut(x, 26) for x in needs[:3]],
                 "beats": [{"say": lines[0], "show": 2},
                           {"say": lines[1], "show": len(steps), "stamp": {"text": "📸 Screenshot!"}}]}
    following = _cut(plan["next_video"], 34)
    end = {"type": "end", "title": "Ab aapki baari", "next": following,
           "beats": [{"say": f"अगली video: {following}। Subscribe कर लो, ताकि miss ना हो।"}]}
    return [recap, checklist, end]


def check_code(scene: dict) -> str:
    """Runs a code scene's program; the screen then shows the real output. Returns "" or what failed."""
    ok, out = long_check.run_csharp(scene["lines"])
    if ok is None:
        return ""
    if not ok:
        return "the program does not compile or run: " + " | ".join(out)[:600]
    scene["output"] = [line[:40] for line in out[:6]]
    return ""


def review(plan: dict, scenes: list[dict]) -> list[dict]:
    """Technical mistakes the reviewer sees: [{"chapter": n (1 based, 0 = hook or recap), "problem": "..."}]."""
    body = json.dumps([{"chapter": s.get("number", 0), **{k: v for k, v in s.items() if k != "number"}} for s in scenes],
                      ensure_ascii=False)
    result = _ask(f"""You are a strict technical reviewer of a developer tutorial (C#, .NET, Azure, DevOps, AI). Title: {plan['title']}
Script as JSON:
{body}
{FACTS}
Check every spoken sentence and every box label of a diagram against that, one by one.
List only real problems that would mislead a viewer: wrong or deprecated commands, flags or APIs, a claim that is false
or true only under an unstated condition, narration that contradicts the code or its output, a secret shown on screen,
a command on screen that has nothing to do with what is being taught.
Style is not a problem. Reply with ONLY: {{"problems": [{{"chapter": 1, "problem": "..."}}]}} (empty list if none).""",
                  ("problems",))
    return [x for x in result["problems"] if isinstance(x, dict) and x.get("problem")]


def write(topic: str, minutes: int = 6) -> tuple[dict, list[str]]:
    """(script for long_video.render, concerns that stop an upload)."""
    plan = outline(topic, minutes)
    print(f"[write] {plan['title']}: {len(plan['chapters'])} chapters")
    hook = _scene(hook_prompt(topic, plan), "hook")
    hook["chapter"] = "Asli problem"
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
            print(f"[write] chapter {index + 1}: {str(exc)[:200]}; drawing it as a diagram instead")
            plan["chapters"][index]["type"] = "flow"
            scene = _scene(chapter_prompt(topic, plan, index, beats=beats), "flow", least)
        scene.update(chapter=str(plan["chapters"][index]["title"])[:26], number=index + 1)
        return scene

    for i in range(len(plan["chapters"])):
        print(f"[write] chapter {i + 1}: {plan['chapters'][i]['title']}")
        scenes.append(chapter(i))
    scenes += ending(plan)

    concerns: list[str] = []
    found = review(plan, scenes)
    flagged: dict[int, list[str]] = {}
    for item in found:
        number = item.get("chapter")
        if isinstance(number, int) and 1 <= number <= len(plan["chapters"]):
            flagged.setdefault(number, []).append(str(item["problem"]))
    for number, problems in flagged.items():
        print(f"[write] rewriting chapter {number}: {problems}")
        scenes[number] = chapter(number - 1, "\nA reviewer found these mistakes. Fix them:\n- " + "\n- ".join(problems))
    if found:
        concerns += [f"chapter {x.get('chapter')}: {x['problem']}" for x in review(plan, scenes)]

    for scene in scenes:
        scene.pop("number", None)
    script = {k: plan[k] for k in ("title", "thumbnail_text", "description", "tags")}
    script.update(poster_at=3.0, intro=True, scenes=scenes)
    print(f"[write] {sum(map(spoken_chars, scenes))} spoken characters; "
          f"about {minutes * 60 * CHARS_PER_SECOND} fill {minutes} minutes")
    return script, concerns
