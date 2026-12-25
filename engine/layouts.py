"""The layouts that have their own page in templates/layouts/: for each, what
Gemini is asked to write and how the answer is checked and trimmed to fit.

A layout here is picked up by cheatsheet_writer (prompt + cleaner) and by the
renderer (templates/layouts/<name>.html). Its steps share one shape:
{"caption", "say", "voice", "cue", plus the layout's own fields}.
"""

from __future__ import annotations

from typing import Any

ICONS = ("client", "browser", "phone", "user", "api", "server", "db", "cache", "queue", "cloud", "container")
ICON_ALIASES = {"client": "browser"}
SHAPES = ("box", "circle", "db", "cloud", "diamond", "text")

_HEAD = """You write a YouTube Short for "{{channel}}" ({{audience}}).
{intro}

Subject: {{subject}}
Topic: {{topic}}
Angle: {{angle}}
Language for captions and voice: {{lang_name}}

{fields}
- steps: {step_count}. Each step: caption (<= 30 characters, {{lang_name}}), say (what the
  narrator says, 1-2 short sentences, <= 22 words, {{lang_name}}, plain spoken words, no
  symbols), cue (ONE word copied from that step's say, preferably an English tech term:
  the picture for the step appears when the narrator says it){step_fields}
- title_top: 1-3 words in English, the subject (e.g. {{title_top_ex}}); title_bottom: 1-3 words.
- cta: a short save prompt in {{lang_name}} (<= 45 characters), e.g. {{cta_ex}}.
- title: the YouTube title, <= 60 characters. Start with the exact English phrase a
  developer types into YouTube search for this topic, then a short hook in {{lang_name}}.
  No clickbait the video doesn't deliver, no ALL CAPS words, at most one emoji.
- description: first line repeats the search phrase naturally in {{lang_name}} and says
  what the viewer learns; second line adds 2-3 related phrases people also search
  (English tech words); a blank line, then these hashtags only: {{hashtags}}
- tags: 6-10 search phrases: the main phrase, its common variants, the same in
  Hinglish word order, and "<topic> interview question" when it fits.
- hook: first spoken line, <= 10 words, a question that makes a developer keep
  watching (e.g. {{hook_ex}}). Shown big on screen for the first two seconds.
- outro: <= 10 words, asking viewers to follow {{channel}}.
- Every statement and every line of code must be technically correct.

{{voice_rule}}{{owner_notes}}
Respond with ONLY a JSON object, no markdown fences:
{{{{"title": "...", "description": "...", "tags": ["6-10 tags"], "title_top": "...", "title_bottom": "...",
  "cta": "...", "hook": "...", "outro": "...", {example}}}}}
"""


def _prompt(*, intro: str, fields: str, step_count: str, step_fields: str, example: str) -> str:
    """A .format()-ready prompt. `example` is the layout's part of the JSON answer."""
    def esc(text: str) -> str:
        return text.replace("{", "{{").replace("}", "}}")

    return _HEAD.format(intro=esc(intro), fields=esc(fields), step_count=step_count, step_fields=esc(step_fields),
                        example=esc(example))


def _text(value: Any, limit: int) -> str:
    """One line, at most `limit` characters, cut at a word when possible."""
    s = " ".join(str(value or "").split())
    if len(s) <= limit:
        return s
    cut = s[:limit + 1].rsplit(" ", 1)[0]
    return (cut if len(cut) >= limit * 0.6 else s[:limit]).rstrip(" ,.;:")


def _dicts(value: Any) -> list[dict]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _steps(spec: dict, extra=None) -> list[dict]:
    steps = []
    for raw in _dicts(spec.get("steps"))[:6]:
        step = {"caption": _text(raw.get("caption"), 34), "say": str(raw.get("say") or ""),
                "voice": str(raw.get("voice") or ""), "cue": _text(raw.get("cue"), 30)}
        if not (step["say"] or step["caption"]):
            continue
        if extra:
            step.update(extra(raw))
        steps.append(step)
    if len(steps) < 3:
        raise ValueError("Gemini returned fewer than 3 usable steps")
    return steps


def _code(lines: Any, width: int, max_rows: int) -> tuple[list[str], dict[int, list[int]]]:
    """Wraps code to fit, and says which rows (1-based) each source line became."""
    from engine.cheatsheet_writer import _wrap_code

    source = [str(l) for l in lines] if isinstance(lines, list) else str(lines or "").splitlines()
    rows: list[str] = []
    where: dict[int, list[int]] = {}
    for i, line in enumerate(source, start=1):
        parts = _wrap_code(line, width) if line.strip() else [""]
        if len(rows) + len(parts) > max_rows:
            break
        where[i] = list(range(len(rows) + 1, len(rows) + len(parts) + 1))
        rows += parts
    return rows, where


def _phases(steps: list[dict], order: tuple[str, ...]) -> list[dict]:
    """Every phase present and in order; steps without a usable one take their turn."""
    given = [s.get("phase") for s in steps]
    ranks = [order.index(p) for p in given if p in order]
    if len(ranks) != len(steps) or ranks != sorted(ranks) or not set(order) <= set(given):
        n = len(steps)
        for i, s in enumerate(steps):
            s["phase"] = order[min(len(order) - 1, i)] if n <= len(order) else order[round(i * (len(order) - 1) / (n - 1))]
    return steps


def clean_whiteboard(spec: dict) -> dict:
    draw = spec.get("draw") if isinstance(spec.get("draw"), dict) else {}
    shapes, seen = [], set()
    for raw in _dicts(draw.get("shapes"))[:6]:
        sid, label = str(raw.get("id") or f"s{len(shapes) + 1}"), _text(raw.get("label"), 18)
        if label and sid not in seen:
            seen.add(sid)
            kind = str(raw.get("kind") or "box").lower()
            shapes.append({"id": sid, "kind": kind if kind in SHAPES else "box", "label": label,
                           "col": raw.get("col"), "row": raw.get("row")})
    steps = _steps(spec, lambda raw: {"show": [str(x) for x in raw.get("show") or [] if str(x) in seen]})
    if len(shapes) < 2:  # nothing to draw: one box per step's idea
        shapes = [{"id": f"s{i}", "kind": "box", "label": _text(s["caption"], 18), "col": 0, "row": i} for i, s in enumerate(steps[:4])]
        for i, s in enumerate(steps):
            s["show"] = [f"s{i}"] if i < len(shapes) else []
    ids = {s["id"] for s in shapes}
    arrows = [{"from": str(a.get("from")), "to": str(a.get("to")), "label": _text(a.get("label"), 6)}
              for a in _dicts(draw.get("arrows"))
              if str(a.get("from")) in ids and str(a.get("to")) in ids and str(a.get("from")) != str(a.get("to"))]
    spec["draw"], spec["steps"] = {"shapes": shapes, "arrows": arrows[:7]}, steps
    return spec


def clean_archmap(spec: dict) -> dict:
    nodes, seen = [], set()
    for raw in _dicts(spec.get("nodes"))[:6]:
        nid, label = str(raw.get("id") or f"n{len(nodes) + 1}"), _text(raw.get("label"), 14)
        if label and nid not in seen:
            seen.add(nid)
            icon = str(raw.get("icon") or "server").lower()
            icon = ICON_ALIASES.get(icon, icon)
            nodes.append({"id": nid, "icon": icon if icon in ICONS else "server", "label": label,
                          "col": raw.get("col"), "row": raw.get("row")})
    if len(nodes) < 3:
        raise ValueError("Gemini returned fewer than 3 architecture boxes")
    steps = _steps(spec, lambda raw: {"path": [str(x) for x in raw.get("path") or [] if str(x) in seen][:5],
                                      "fail": bool(raw.get("fail"))})
    if not any(s["path"] for s in steps):
        ids = [n["id"] for n in nodes]
        for i, s in enumerate(steps):
            s["path"] = ids[max(0, i):i + 2]
    links = [[str(a), str(b)] for a, b in (l for l in spec.get("links") or [] if isinstance(l, list) and len(l) == 2)
             if str(a) in seen and str(b) in seen]
    spec["nodes"], spec["links"], spec["steps"] = nodes, links[:8], steps
    return spec


def clean_bugfix(spec: dict) -> dict:
    bad, where = _code(spec.get("bad"), 32, 7)
    fixed, _ = _code(spec.get("fixed"), 32, 7)
    if not bad or not fixed or bad == fixed:
        raise ValueError("Gemini didn't return both the buggy and the fixed code")
    try:
        line = int(spec.get("bad_line"))
    except (TypeError, ValueError):
        line = 0
    output = spec.get("output") if isinstance(spec.get("output"), dict) else {}
    spec.pop("bad_line", None)
    spec.update(file=_text(spec.get("file") or "Program.cs", 28), bad=bad, fixed=fixed, bad_lines=where.get(line, []),
                error=_text(spec.get("error") or "Error", 32),
                output={"bad": _text(output.get("bad"), 70), "good": _text(output.get("good"), 70)},
                steps=_phases(_steps(spec, lambda raw: {"phase": str(raw.get("phase") or "")}), ("show", "error", "fix", "output")))
    return spec


def clean_beforeafter(spec: dict) -> dict:
    sides = {}
    for key, label, ms in (("before", "BEFORE", 800), ("after", "AFTER", 100)):
        raw = spec.get(key) if isinstance(spec.get(key), dict) else {}
        code, _ = _code(raw.get("code"), 26, 8)
        if not code:
            raise ValueError(f"Gemini returned no {key} code")
        try:
            value = round(float(raw.get("ms")))
        except (TypeError, ValueError):
            value = ms
        sides[key] = {"label": _text(raw.get("label") or label, 10), "code": code, "ms": value if value > 0 else ms}
    if sides["after"]["ms"] >= sides["before"]["ms"]:
        raise ValueError("the 'after' code must be faster than the 'before' code")
    spec.update(sides)
    spec["unit"] = _text(spec.get("unit") or "ms", 4)
    spec["note"] = _text(spec.get("note") or "illustrative numbers", 40)
    spec["steps"] = _phases(_steps(spec, lambda raw: {"phase": str(raw.get("phase") or "")}), ("before", "after", "race"))
    return spec


def clean_chat(spec: dict) -> dict:
    prompt, reply = _text(spec.get("prompt"), 90), _text(spec.get("reply"), 230)
    if not prompt or not reply:
        raise ValueError("Gemini returned no prompt or no reply")
    mark = " ".join(str(spec.get("highlight") or "").split())
    spec.update(prompt=prompt, reply=reply, highlight=mark if mark and mark in reply else "",
                app=_text(spec.get("app") or "AI Assistant", 24),
                steps=_phases(_steps(spec, lambda raw: {"phase": str(raw.get("phase") or "")}), ("prompt", "reply", "highlight")))
    return spec


# name: (prompt, title example, cleaner)
LAYOUTS: dict[str, tuple[str, str, Any]] = {
    "whiteboard": (_prompt(
        intro="""It explains ONE concept the way a good teacher does at a whiteboard: a simple diagram is
drawn stroke by stroke while the narrator explains. Best for "how X works".""",
        fields="""- draw.shapes: 3 to 6 shapes. Each: id, kind (box, circle, db for a database, cloud,
  diamond for a decision, text for a bare note), label (<= 16 characters), col (0 or 1,
  left or right) and row (0 to 3, top to bottom). Never two shapes in the same col and row.
  A straight top-to-bottom flow keeps every shape in col 0.
- draw.arrows: {from, to, label}, ids of shapes; label optional, <= 6 characters. Join
  neighbouring shapes.""",
        step_count="4 or 5, teaching the idea in order and ending on the takeaway",
        step_fields=", show (ids of the shapes this step draws; every shape drawn exactly once).",
        example='"draw": {"shapes": [{"id": "a", "kind": "box", "label": "...", "col": 0, "row": 0}], '
                '"arrows": [{"from": "a", "to": "b", "label": ""}]},\n  "steps": [{"caption": "...", "say": "...", "cue": "...", "show": ["a"]}]',
    ), '"HOW DNS WORKS"', clean_whiteboard),
    "archmap": (_prompt(
        intro="""It shows an ARCHITECTURE: boxes (client, API, cache, database, queue) appear and connect,
and a request dot travels between them; a failing path flashes red.""",
        fields="""- nodes: 3 to 6 boxes. Each: id, icon (browser, phone, user, api, server, db, cache,
  queue, cloud or container), label (<= 12 characters, the real name: "Orders API",
  "Redis", "SQL DB"), col (0 or 1) and row (0 to 3). Never two in the same col and row.
  Put the client at the top and databases lower down.
- links: the connections, pairs of node ids, e.g. [["web","api"],["api","db"]].""",
        step_count="4 or 5: the normal request first, then what goes wrong or gets faster, then the takeaway",
        step_fields=""", path (2 to 4 node ids the request visits in this step, in order; every hop
  must be a link), fail (true only when the last hop of this path fails).""",
        example='"nodes": [{"id": "web", "icon": "browser", "label": "...", "col": 0, "row": 0}], "links": [["web", "api"]],\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "path": ["web", "api"], "fail": false}]',
    ), '"REDIS CACHE"', clean_archmap),
    "bugfix": (_prompt(
        intro="""It FIXES A BUG on screen: buggy code appears, the bad line turns red with the error, the
code changes into the fixed version which turns green, and an Output panel shows the result.""",
        fields="""- file: a realistic file name (e.g. "OrderService.cs").
- bad: the buggy snippet, 3 to 6 lines, each <= 32 characters, a real mistake developers make.
- bad_line: the 1-based number of the line in `bad` that is wrong.
- fixed: the corrected snippet, 3 to 7 lines, <= 32 characters, keeping unchanged lines
  exactly as they are in `bad`.
- error: the error or symptom, <= 28 characters (e.g. "NullReferenceException").
- output.bad: what the Output panel prints with the bug (<= 60 characters); output.good:
  what it prints once fixed (<= 60 characters).""",
        step_count="exactly 4",
        step_fields=""", phase ("show" the code, then "error", then "fix", then "output", in that
  order).""",
        example='"file": "...", "bad": ["..."], "bad_line": 2, "fixed": ["..."], "error": "...", "output": {"bad": "...", "good": "..."},\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "phase": "show"}]',
    ), '"NULL REFERENCE"', clean_bugfix),
    "beforeafter": (_prompt(
        intro="""It compares SLOW code with FAST code: a split screen with a slider, the slow version on the
left and the fast one on the right, then their timing bars race.""",
        fields="""- before and after: label (<= 10 characters, e.g. "N+1 QUERY", "ONE QUERY"), code (3 to 7
  lines, each <= 26 characters, real code) and ms (a realistic time in milliseconds for the
  same work; after must be much smaller).
- note: "illustrative numbers" unless the topic itself gives measured numbers.""",
        step_count="exactly 3 or 4",
        step_fields=""", phase ("before" for the slow code, then "after" for the fix, then "race"
  for the timing comparison).""",
        example='"before": {"label": "...", "code": ["..."], "ms": 900}, "after": {"label": "...", "code": ["..."], "ms": 60}, "note": "illustrative numbers",\n'
                '  "steps": [{"caption": "...", "say": "...", "cue": "...", "phase": "before"}]',
    ), '"EF CORE SPEED"', clean_beforeafter),
    "chat": (_prompt(
        intro="""It demonstrates an AI CHAT: a developer's prompt types into a chat window, the assistant's
reply streams in, and its most useful part is highlighted. Best for prompting tips and how
LLMs behave. The assistant has no brand name.""",
        fields="""- prompt: what the developer types, <= 80 characters, realistic.
- reply: the assistant's answer, <= 200 characters, plain text, correct and concrete.
- highlight: a short part of the reply (<= 40 characters), copied exactly, that matters most.""",
        step_count="exactly 3 or 4",
        step_fields=""", phase ("prompt" for the question, then "reply" while it answers, then
  "highlight" for the key part).""",
        example='"prompt": "...", "reply": "...", "highlight": "...",\n  "steps": [{"caption": "...", "say": "...", "cue": "...", "phase": "prompt"}]',
    ), '"BETTER PROMPTS"', clean_chat),
}

# The parts of a spec that only these layouts put on screen, so the safety and accuracy check reads them.
SCREEN_KEYS = ("draw", "nodes", "file", "bad", "fixed", "error", "output", "before", "after", "note", "prompt", "reply")
